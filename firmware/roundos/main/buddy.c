#include "device.h"
#include "battery.h"
#include "buddy.h"
#include "quota_reset.h"
#include "pad_input.h"
#include "buddy_wire.h"
#include "host/ble_hs.h"
#include "esp_timer.h"
#include "esp_random.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "freertos/task.h"
#include "esp_crc.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>

#define UUID(n) BLE_UUID128_INIT(0x0c,0x75,0x2e,0xa3,0xb5,0x43,0x33,0xa1,0x8e,0x4d,0x7e,0x6a,n,0xb0,0x94,0x7a)
const ble_uuid128_t buddy_uuid=UUID(0);
static const ble_uuid128_t display_uuid=UUID(1),voice_uuid=UUID(2);
static uint16_t voice_handle,peer=BLE_HS_CONN_HANDLE_NONE;
static buddy_state_t state={.quota=-1};
static uint8_t pad_seq;
static bool pad_active;
static uint8_t project_seq, project_index;
static bool project_pending;
static int64_t project_at;
static uint8_t *audio;
static bool subscribed,held,cancelled,capturing,finished,send_end;
static uint32_t stream,heard,crc;
static uint16_t written,sent;
static int64_t sent_at;
static uint32_t tones;
static bool mic_ok;
#define LOCK() xSemaphoreTake(model_lock,portMAX_DELAY)
#define UNLOCK() xSemaphoreGive(model_lock)
static int64_t now_ms(void){return esp_timer_get_time()/1000;}
static void notice(const char *s){snprintf(state.notice,sizeof(state.notice),"%s",s);state.notice_until=now_ms()+2500;}
static void cancel_voice(void){
    held=false;cancelled=true;finished=false;send_end=false;
    state.recording=state.uploading=false;state.level=0;
}
void buddy_connected(uint16_t conn){LOCK();peer=conn;subscribed=false;UNLOCK();}
void buddy_offline(void){
    LOCK();peer=BLE_HS_CONN_HANDLE_NONE;subscribed=false;pad_active=false;cancel_voice();
    state=(buddy_state_t){.quota=-1};
    project_pending=false;project_index=project_seq=0;UNLOCK();
}
void buddy_subscribe(uint16_t attr,bool on){
    if(attr!=voice_handle)return;
    LOCK();subscribed=on;if(!on){pad_active=false;cancel_voice();state.linked=state.ready=false;}UNLOCK();
}
void buddy_project(int direction){
    uint8_t msg[3];uint16_t conn;
    LOCK();
    if(project_pending||!state.linked||!subscribed||capturing||state.recording||state.uploading){
        UNLOCK();return;
    }
    project_pending=true;project_at=now_ms();conn=peer;
    if(++project_seq==0)project_seq=1;
    msg[0]='P';msg[1]=project_seq;msg[2]=direction>0?1:0;
    UNLOCK();
    struct os_mbuf *om=ble_hs_mbuf_from_flat(msg,sizeof(msg));
    if(!om||ble_gatts_notify_custom(conn,voice_handle,om)){
        LOCK();project_pending=false;notice("切换失败");UNLOCK();
    }
}
bool buddy_pointer(pad_action_t a){
    uint16_t conn;
    uint8_t packet[7]={'M',a.op,0};
    LOCK();
    if(a.op==PAD_EXIT)pad_active=false;
    bool available=subscribed&&state.linked&&peer!=BLE_HS_CONN_HANDLE_NONE&&
        (a.op==PAD_EXIT||a.op==PAD_ENTER||pad_active);
    if(a.op==PAD_ENTER&&(project_pending||state.recording||state.uploading))available=false;
    conn=peer;
    packet[2]=++pad_seq;
    UNLOCK();
    if(!available)return false;
    struct ble_gap_conn_desc desc;
    if(ble_gap_conn_find(conn,&desc)||!desc.sec_state.encrypted)return false;
    int16_t dx=a.dx,dy=a.dy;
    memcpy(packet+3,&dx,2);memcpy(packet+5,&dy,2);
    struct os_mbuf *om=ble_hs_mbuf_from_flat(packet,sizeof(packet));
    if(!om||ble_gatts_notify_custom(conn,voice_handle,om))return false;
    if(a.op==PAD_ENTER){LOCK();pad_active=conn==peer&&subscribed;UNLOCK();}
    return true;
}
void buddy_snapshot(buddy_state_t *out){
    LOCK();
    *out=state;
    out->bluetooth=device_settings.bluetooth;
    nav_phase_t phase=receiver.state.phase;
    out->navigating=(phase==NAV_ACTIVE||phase==NAV_GPS||phase==NAV_OFF_ROUTE)
        &&now_ms()-receiver.state.last_nav_ms<=NAV_TIMEOUT_MS;
    UNLOCK();
}

static uint32_t u32(const uint8_t *p){uint32_t n;memcpy(&n,p,4);return n;}
static uint16_t u16(const uint8_t *p){return p[0]|(p[1]<<8);}
static int access_cb(uint16_t conn,uint16_t attr,struct ble_gatt_access_ctxt *ctxt,void *arg){
    if(ctxt->op==BLE_GATT_ACCESS_OP_READ_CHR){
        battery_t power=battery_snapshot();
        char status[352],reset[8];
        LOCK();
        buddy_reset_tag(reset,state.linked && state.quota>=0 ? state.reset_minutes : 0);
        int n=snprintf(status,sizeof(status),"{\"v\":2,\"linked\":%d,\"quota\":%d,\"phase\":%d,\"mic\":%d,\"speaker\":%d,\"chimes\":%lu,\"muted\":%d,\"volume\":%d,\"task\":%lu,\"ready\":%d,\"played\":%lu,\"build\":\"0.9.6\",\"reset\":\"%s\",\"bat\":%d,\"chg\":%d,\"usb\":%d,\"proj\":%d,\"pad\":%d,\"ps\":%d,\"wx\":%d,\"asleep\":%d}",
            state.linked,state.quota,state.phase,mic_ok,audio_ready,(unsigned long)tones,device_settings.muted,device_settings.volume,(unsigned long)state.task,state.ready,(unsigned long)completed_tones,reset,power.percent,power.charging,power.usb,project_index,pad_active,state.pad_status,state.weather,device_display_asleep());
        UNLOCK();
        if(n<0||n>=(int)sizeof(status))return BLE_ATT_ERR_INSUFFICIENT_RES;
        return os_mbuf_append(ctxt->om,status,n)?BLE_ATT_ERR_INSUFFICIENT_RES:0;
    }
    uint8_t b[120];uint16_t n=0;
    if(ctxt->op!=BLE_GATT_ACCESS_OP_WRITE_CHR||OS_MBUF_PKTLEN(ctxt->om)>sizeof(b)||
       ble_hs_mbuf_to_flat(ctxt->om,b,sizeof(b),&n)||n<1)return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    if(b[0]=='P'&&n>=4&&n-3<sizeof(state.project)&&!memchr(b+3,0,n-3)){
        LOCK();
        if(b[1]!=0&&b[1]!=project_seq){UNLOCK();return BLE_ATT_ERR_VALUE_NOT_ALLOWED;}
        if(!project_pending||b[1]){
            memcpy(state.project,b+3,n-3);state.project[n-3]=0;
            project_index=b[2];project_pending=false;
            state.notice_until=0;
        }
        UNLOCK();return 0;
    }
    if(b[0]=='W'&&n==2&&b[1]<=5){
        LOCK();state.weather=b[1];UNLOCK();
        return 0;
    }
    if(b[0]=='M'&&n==2&&b[1]<=3){
        LOCK();
        state.pad_status=b[1];
        UNLOCK();return 0;
    }
    // An ACK releases exactly one transmitted recording, never an in-progress one.
    if(b[0]=='K'&&n==5){
        LOCK();
        if(stream==u32(b+1)&&finished&&sent==written){cancel_voice();state.ready=false;}
        UNLOCK();return 0;
    }
    // Q v1: flags bit 0 = voice ready, bit 1 = minutes until the quota resets.
    if(n<19||b[0]!='Q'||b[1]!=1||(b[2]>100&&b[2]!=255)||b[3]>B_SENT||
       u16(b+6)>u16(b+8)||n-19>=sizeof(state.detail)||memchr(b+19,0,n-19))return BLE_ATT_ERR_VALUE_NOT_ALLOWED;
    uint32_t task=u32(b+10);
    bool room=ble_att_mtu(conn)>=174;
    LOCK();
    bool play=state.linked&&now_ms()-state.seen<BUDDY_TIMEOUT_MS&&task&&task!=heard&&
        state.task==task&&(state.phase==B_WORK||state.phase==B_WAIT||state.phase==B_SENT)&&b[3]==B_DONE;
    if(play){heard=task;tones++;}
    state.linked=true;state.seen=now_ms();state.quota=b[2]==255?-1:b[2];
    state.reset_minutes=buddy_reset_minutes(u16(b+4),b[18]);
    state.phase=b[3];state.done=u16(b+6);state.total=u16(b+8);state.task=task;state.elapsed=u32(b+14);
    state.ready=(b[18]&1)&&subscribed&&mic_ok&&room;
    memcpy(state.detail,b+19,n-19);state.detail[n-19]=0;
    UNLOCK();
    if(play){ESP_LOGI("buddy","Task complete, chime requested");device_audio_update(true);}
    return 0;
}
const struct ble_gatt_svc_def buddy_services[]={
    {.type=BLE_GATT_SVC_TYPE_PRIMARY,.uuid=&buddy_uuid.u,.characteristics=(struct ble_gatt_chr_def[]){
        {.uuid=&display_uuid.u,.access_cb=access_cb,.flags=BLE_GATT_CHR_F_WRITE|BLE_GATT_CHR_F_WRITE_ENC|BLE_GATT_CHR_F_READ|BLE_GATT_CHR_F_READ_ENC},
        {.uuid=&voice_uuid.u,.access_cb=access_cb,.val_handle=&voice_handle,.flags=BLE_GATT_CHR_F_NOTIFY|BLE_GATT_CHR_F_NOTIFY_INDICATE_ENC},
        {0}}},{0}};

void buddy_press(void){
    LOCK();
    if(project_pending||!state.linked||!state.ready||!subscribed||!audio||capturing||state.uploading||state.recording){
        notice(!state.linked?"请连接 Mac":!mic_ok?"话筒未就绪":"稍后再试");UNLOCK();return;
    }
    stream=esp_random()&0x3fffffffU;written=sent=0;crc=0;finished=send_end=cancelled=false;
    held=state.recording=true;state.seconds=0;state.notice_until=0;
    UNLOCK();
    buddy_record_request();
}
void buddy_release(bool cancel){
    LOCK();held=false;
    if(cancel&&state.recording){cancel_voice();notice("已取消");}
    UNLOCK();
}
void buddy_audio_init(void){
    audio=heap_caps_malloc(BUDDY_BLOCK*BUDDY_MAX_BLOCKS,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    LOCK();mic_ok=audio!=NULL;UNLOCK();
}
void buddy_capture(esp_codec_dev_handle_t mic){
    LOCK();if(!held||!state.recording){cancel_voice();UNLOCK();return;}capturing=true;UNLOCK();
    esp_codec_dev_sample_info_t info={.sample_rate=16000,.channel=2,.bits_per_sample=16};
    int16_t stereo[640],mono[320];
    bool opened=mic&&esp_codec_dev_open(mic,&info)==ESP_OK;
    bool ok=opened&&esp_codec_dev_set_in_gain(mic,24.0f)==ESP_OK;
    while(ok){
        LOCK();bool more=held&&!cancelled&&written<BUDDY_MAX_BLOCKS;UNLOCK();
        if(!more)break;
        if(esp_codec_dev_read(mic,stereo,sizeof(stereo))!=ESP_OK){ok=false;break;}
        int peak=0;
        for(int i=0;i<320;i++){mono[i]=((int)stereo[2*i]+stereo[2*i+1])/2;int v=abs(mono[i]);if(v>peak)peak=v;}
        uint8_t block[BUDDY_BLOCK];buddy_encode(mono,block);
        LOCK();
        if(!cancelled){
            memcpy(audio+(size_t)written*BUDDY_BLOCK,block,sizeof(block));
            crc=esp_crc32_le(crc,block,sizeof(block));written++;
            state.level=peak;state.seconds=written/50;
        }
        UNLOCK();
    }
    if(opened)esp_codec_dev_close(mic);
    LOCK();capturing=false;
    if(!ok||cancelled||written<18||held){
        if(!cancelled)notice(!ok?"录音失败":held?"超过 30 秒，已取消":"语音太短");
        cancel_voice();
    }else{
        state.recording=false;state.uploading=true;finished=true;sent_at=now_ms();
    }
    UNLOCK();
}
void buddy_tick(void){
    uint16_t drop=BLE_HS_CONN_HANDLE_NONE;
    LOCK();
    if(project_pending&&now_ms()-project_at>3500){
        project_pending=false;state.linked=false;drop=peer;
    }
    if(state.linked&&now_ms()-state.seen>BUDDY_TIMEOUT_MS){
        state.linked=state.ready=false;state.quota=-1;pad_active=false;
        cancel_voice();drop=peer;
    }
    if(finished&&now_ms()-sent_at>15000){cancel_voice();notice("传输超时，未确认");}
    UNLOCK();
    if(drop!=BLE_HS_CONN_HANDLE_NONE)ble_gap_terminate(drop,BLE_ERR_REM_USER_CONN_TERM);
}
static void transmit(void *arg){
    for(;;){
        uint8_t packet[7+BUDDY_BLOCK];int len=0;uint16_t conn,index;uint32_t id;
        LOCK();conn=peer;id=stream;index=sent;
        if(subscribed&&state.linked&&!cancelled&&(state.recording||finished)){
            memcpy(packet+1,&id,4);memcpy(packet+5,&index,2);
            if(index<written){
                packet[0]='A';memcpy(packet+7,audio+(size_t)index*BUDDY_BLOCK,BUDDY_BLOCK);len=sizeof(packet);
            }else if(finished&&!send_end){
                packet[0]='E';memcpy(packet+7,&crc,4);len=11;
            }
        }
        UNLOCK();
        int delay=12;
        if(len){
            struct ble_gap_conn_desc desc;
            if(!ble_gap_conn_find(conn,&desc)&&desc.sec_state.encrypted){
                struct os_mbuf *om=ble_hs_mbuf_from_flat(packet,len);
                if(om&&!ble_gatts_notify_custom(conn,voice_handle,om)){
                    LOCK();
                    if(id==stream&&peer==conn&&!cancelled){if(packet[0]=='A')sent++;else send_end=true;}
                    UNLOCK();delay=4;
                }
            }
        }
        vTaskDelay(pdMS_TO_TICKS(delay));
    }
}
void buddy_service_init(void){
    ESP_ERROR_CHECK(ble_gatts_count_cfg(buddy_services));ESP_ERROR_CHECK(ble_gatts_add_svcs(buddy_services));
    BaseType_t started=xTaskCreate(transmit,"buddy_tx",4096,NULL,4,NULL);assert(started==pdPASS);
}
