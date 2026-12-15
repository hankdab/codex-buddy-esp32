#include "device.h"
#include "buddy.h"
#include "nvs.h"
#include "esp_log.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_sntp.h"
#include "esp_codec_dev.h"
#include "bsp/esp-bsp.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include <math.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>

SemaphoreHandle_t model_lock;
nav_receiver_t receiver;
device_settings_t device_settings={.volume=30,.brightness=80,.nav_sounds=true,.bluetooth=true,.wifi=false,.auto_time=true};
char wifi_status[80]="Wi-Fi 已关闭";
bool audio_ready=false;
uint32_t completed_tones;
static QueueHandle_t audio_queue;
static nvs_handle_t nvs;
static int retry_count;
static bool wifi_started;
static void sound_task(void *arg){
    esp_codec_dev_handle_t speaker=bsp_audio_codec_speaker_init();
    esp_codec_dev_sample_info_t info={.sample_rate=16000,.channel=2,.bits_per_sample=16};
    if(!speaker||esp_codec_dev_open(speaker,&info)!=ESP_OK){ESP_LOGE("audio","Speaker init failed");vTaskDelete(NULL);return;}
    esp_codec_dev_handle_t mic=bsp_audio_codec_microphone_init();
    if(mic)buddy_audio_init();
    audio_ready=true;
    uint8_t tone;
    int16_t samples[320*2];
    for(;;){
        if(xQueueReceive(audio_queue,&tone,pdMS_TO_TICKS(1000))!=pdTRUE)tone=0;
        if(tone==2){buddy_capture(mic);continue;}
        xSemaphoreTake(model_lock,portMAX_DELAY);int vol=device_settings.volume;bool muted=device_settings.muted;xSemaphoreGive(model_lock);
        esp_codec_dev_set_out_mute(speaker,muted);esp_codec_dev_set_out_vol(speaker,muted?0:vol);
        if(!tone||muted||vol==0)continue;
        int block=0;
        for(;block<12;block++){
            xSemaphoreTake(model_lock,portMAX_DELAY);bool silent=device_settings.muted||device_settings.volume==0;xSemaphoreGive(model_lock);
            if(silent)break;
            float freq=block<6?660:880;
            for(int i=0;i<320;i++){int k=block%6*320+i;float envelope=sinf(3.14159265f*k/1920.f);int16_t sample=3900*envelope*sinf(2*3.14159265f*freq*k/16000.f);samples[i*2]=samples[i*2+1]=sample;}
            if(esp_codec_dev_write(speaker,samples,sizeof(samples))!=ESP_OK){ESP_LOGW("audio","Write failed");break;}
        }
        if(block==12){xSemaphoreTake(model_lock,portMAX_DELAY);completed_tones++;xSemaphoreGive(model_lock);}
    }
}
void buddy_record_request(void){
    uint8_t cmd=2;
    if(!audio_queue||xQueueSendToFront(audio_queue,&cmd,0)!=pdTRUE)buddy_release(true);
}
void device_audio_update(bool tone){uint8_t cmd=tone?1:0;if(audio_queue)xQueueSend(audio_queue,&cmd,0);}
void device_set_time(int64_t epoch){struct timeval tv={.tv_sec=epoch};settimeofday(&tv,NULL);}
static void wifi_event(void *arg,esp_event_base_t base,int32_t id,void *data){
    xSemaphoreTake(model_lock,portMAX_DELAY);bool on=device_settings.wifi;xSemaphoreGive(model_lock);
    if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_START){if(on&&device_settings.ssid[0])esp_wifi_connect();}
    else if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_DISCONNECTED){
        xSemaphoreTake(model_lock,portMAX_DELAY);snprintf(wifi_status,sizeof(wifi_status),"%s",on?"未连接，请检查网络或密码":"Wi-Fi 已关闭");xSemaphoreGive(model_lock);
        if(on&&retry_count++<3)esp_wifi_connect();
    }else if(base==IP_EVENT&&id==IP_EVENT_STA_GOT_IP){
        retry_count=0;xSemaphoreTake(model_lock,portMAX_DELAY);snprintf(wifi_status,sizeof(wifi_status),"已连接 %s",device_settings.ssid);bool automatic=device_settings.auto_time;xSemaphoreGive(model_lock);
        if(automatic&&!esp_sntp_enabled()){esp_sntp_setoperatingmode(SNTP_OPMODE_POLL);esp_sntp_setservername(0,"pool.ntp.org");esp_sntp_init();}
    }
}
void device_save(void){device_settings_t copy;xSemaphoreTake(model_lock,portMAX_DELAY);copy=device_settings;xSemaphoreGive(model_lock);nvs_set_blob(nvs,"settings",&copy,sizeof(copy));nvs_commit(nvs);}
void device_wifi_enable(bool on){
    xSemaphoreTake(model_lock,portMAX_DELAY);device_settings.wifi=on;snprintf(wifi_status,sizeof(wifi_status),"%s",on?"未连接":"Wi-Fi 已关闭");xSemaphoreGive(model_lock);
    if(on&&!wifi_started){wifi_started=true;esp_wifi_start();}else if(!on&&wifi_started){wifi_started=false;esp_wifi_stop();}
    device_save();
}
esp_err_t device_wifi_join(const char *ssid,const char *password){
    size_t n=strlen(ssid),p=strlen(password);if(!n||n>32||(p&&(p<8||p>63)))return ESP_ERR_INVALID_ARG;
    wifi_config_t config={0};memcpy(config.sta.ssid,ssid,n);memcpy(config.sta.password,password,p);
    config.sta.pmf_cfg.capable=true;
    esp_wifi_disconnect();esp_err_t err=esp_wifi_set_config(WIFI_IF_STA,&config);if(err!=ESP_OK)return err;
    xSemaphoreTake(model_lock,portMAX_DELAY);memcpy(device_settings.ssid,config.sta.ssid,n);device_settings.ssid[n]=0;memcpy(device_settings.password,config.sta.password,p);device_settings.password[p]=0;snprintf(wifi_status,sizeof(wifi_status),"正在连接…");device_settings.wifi=true;xSemaphoreGive(model_lock);
    retry_count=0;if(!wifi_started){wifi_started=true;err=esp_wifi_start();}else err=esp_wifi_connect();device_save();return err;
}
void device_init(void){
    model_lock=xSemaphoreCreateMutex();nav_init(&receiver);
    ESP_ERROR_CHECK(nvs_open("roundos",NVS_READWRITE,&nvs));size_t size=sizeof(device_settings);device_settings_t stored;
    if(nvs_get_blob(nvs,"settings",&stored,&size)==ESP_OK&&size==sizeof(stored)&&stored.volume>=0&&stored.volume<=100&&stored.brightness>=15&&stored.brightness<=100){device_settings=stored;device_settings.ssid[32]=0;device_settings.password[64]=0;}
    setenv("TZ","CST-8",1);tzset();
    ESP_ERROR_CHECK(esp_netif_init());ESP_ERROR_CHECK(esp_event_loop_create_default());esp_netif_create_default_wifi_sta();
    wifi_init_config_t config=WIFI_INIT_CONFIG_DEFAULT();ESP_ERROR_CHECK(esp_wifi_init(&config));esp_wifi_set_storage(WIFI_STORAGE_RAM);esp_wifi_set_mode(WIFI_MODE_STA);
    esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,wifi_event,NULL);esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,wifi_event,NULL);
    if(device_settings.wifi){if(device_settings.ssid[0])device_wifi_join(device_settings.ssid,device_settings.password);else device_wifi_enable(true);}
}
void device_audio_start(void){audio_queue=xQueueCreate(4,sizeof(uint8_t));xTaskCreate(sound_task,"round_audio",10240,NULL,4,NULL);}


// Shared BSP I2C bus. Only read AXP2101 status, never program rails or charging.
#include "battery.h"
#include "driver/i2c_master.h"
static i2c_master_dev_handle_t pmu;
static battery_t latest_battery={.percent=-1};

battery_t battery_snapshot(void) {
    xSemaphoreTake(model_lock,portMAX_DELAY);
    battery_t b=latest_battery;
    xSemaphoreGive(model_lock);
    return b;
}
static bool read_pmu(uint8_t reg,uint8_t *data,size_t count){
    return pmu && i2c_master_transmit_receive(pmu,&reg,1,data,count,40)==ESP_OK;
}

void battery_poll(void){
    if(!pmu){
        i2c_master_bus_handle_t bus=bsp_i2c_get_handle();
        i2c_device_config_t config={.dev_addr_length=I2C_ADDR_BIT_LEN_7,
            .device_address=0x34,.scl_speed_hz=100000};
        if(!bus||i2c_master_bus_add_device(bus,&config,&pmu)!=ESP_OK)return;
    }
    uint8_t id=0,status[2]={0},soc=255;
    battery_t b={.percent=-1};
    if(read_pmu(0x03,&id,1)&&id==0x4a&&read_pmu(0x00,status,2)){
        if((status[0]&8)&&!read_pmu(0xa4,&soc,1))soc=255;
        b=battery_decode(status[0],status[1],soc);
    }
    xSemaphoreTake(model_lock,portMAX_DELAY);
    latest_battery=b;
    xSemaphoreGive(model_lock);
    ESP_LOGI("power","AXP id=%02x battery=%d percent=%d charging=%d usb=%d",
        id,b.present,b.percent,b.charging,b.usb);
}
