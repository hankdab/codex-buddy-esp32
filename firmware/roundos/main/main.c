#include "device.h"
#include "pad_input.h"
#include "battery.h"
#include "nvs_flash.h"
#include "bsp/esp-bsp.h"
#include "bsp/touch.h"
#include "esp_log.h"
#include "esp_lcd_panel_ops.h"
#include <stdatomic.h>
#include "esp_system.h"
#include "esp_heap_caps.h"
#include "freertos/task.h"

static esp_lcd_panel_handle_t panel;
static atomic_bool panel_off;
bool device_display_asleep(void) { return atomic_load(&panel_off); }
esp_err_t device_display_power(bool on) {
    esp_err_t err=esp_lcd_panel_disp_on_off(panel,on);
    if(err==ESP_OK)atomic_store(&panel_off,!on);
    return err;
}

static void round_area(lv_event_t *event){
    lv_area_t *area=lv_event_get_param(event);
    area->x1&=~1;area->y1&=~1;area->x2|=1;area->y2|=1;
}
static lv_display_t *start_display(void){
    esp_lv_adapter_config_t adapter=ESP_LV_ADAPTER_DEFAULT_CONFIG();
    adapter.task_stack_size=32768;adapter.stack_in_psram=true;
    ESP_ERROR_CHECK(esp_lv_adapter_init(&adapter));
    esp_lcd_panel_io_handle_t io;
    /* Small internal buffers avoid a large PSRAM-to-DMA bounce allocation on every flush. */
    bsp_display_config_t hardware={.max_transfer_sz=BSP_LCD_H_RES*12*2};
    ESP_ERROR_CHECK(bsp_display_new(&hardware,&panel,&io));
    esp_lv_adapter_display_config_t config={
        .panel=panel,.panel_io=io,
        .profile={.interface=ESP_LV_ADAPTER_PANEL_IF_OTHER,.rotation=ESP_LV_ADAPTER_ROTATE_0,
            .hor_res=BSP_LCD_H_RES,.ver_res=BSP_LCD_V_RES,.buffer_height=12,
            .use_psram=false,.require_double_buffer=true},
        .tear_avoid_mode=ESP_LV_ADAPTER_TEAR_AVOID_MODE_NONE};
    lv_display_t *display=esp_lv_adapter_register_display(&config);assert(display);
    lv_display_add_event_cb(display,round_area,LV_EVENT_INVALIDATE_AREA,NULL);
    bsp_display_cfg_t touch_config={0};touch_config.touch_flags.mirror_x=1;touch_config.touch_flags.mirror_y=1;
    esp_lcd_touch_handle_t touch;ESP_ERROR_CHECK(bsp_touch_new(&touch_config,&touch));
    esp_lv_adapter_touch_config_t input=ESP_LV_ADAPTER_TOUCH_DEFAULT_CONFIG(display,touch);
    input.callbacks.custom_touch_read=pad_read;
    assert(esp_lv_adapter_register_touch(&input));
    return display;
}
void app_main(void){
    esp_err_t err=nvs_flash_init();
    if(err==ESP_ERR_NVS_NO_FREE_PAGES||err==ESP_ERR_NVS_NEW_VERSION_FOUND){ESP_ERROR_CHECK(nvs_flash_erase());err=nvs_flash_init();}
    ESP_ERROR_CHECK(err);
    device_init();
    if(!start_display()){ESP_LOGE("roundos","Display failed");return;}
    battery_poll();
    device_audio_start();
    bsp_display_backlight_on();bsp_display_brightness_set(device_settings.brightness);
    ESP_LOGI("roundos","Building UI");
    bsp_display_lock(-1);ui_start();bsp_display_unlock();
    ESP_LOGI("roundos","Starting Bluetooth");
    ble_link_init();
    ESP_ERROR_CHECK(esp_lv_adapter_start());
    ESP_LOGI("roundos","READY RoundOS 0.9.6, ESP32-S3 AMOLED 1.75C, free_heap=%lu",(unsigned long)esp_get_free_heap_size());
    for(;;){vTaskDelay(pdMS_TO_TICKS(10000));battery_poll();ESP_LOGI("health","heap=%lu dma_free=%u dma_largest=%u",(unsigned long)esp_get_free_heap_size(),heap_caps_get_free_size(MALLOC_CAP_DMA),heap_caps_get_largest_free_block(MALLOC_CAP_DMA));}
}
