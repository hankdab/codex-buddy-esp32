#include "pad_input.h"
#include "device.h"
#include "esp_lcd_panel_io.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// The BSP limits its own read routine to one point. Keep its IRQ, coordinate
// orientation and controller initialization. Read one full frame per interrupt.
esp_err_t pad_read(esp_lcd_touch_handle_t tp,esp_lcd_touch_point_data_t *points,
                   uint8_t *count,uint8_t max_count,void *ctx) {
    static esp_lcd_touch_point_data_t previous;
    static uint8_t previous_count;
    static int64_t last_good;
    const uint8_t reg=0;
    uint8_t buf[28];
    contacts_t f={0};
    bool valid=false;
    *count=0;
    if(!max_count)return ESP_ERR_INVALID_SIZE;
    for(int attempt=0;attempt<2&&!valid;attempt++){
        if(esp_lcd_panel_io_tx_param(tp->io,0xd0,&reg,1)!=ESP_OK)continue;
        vTaskDelay(pdMS_TO_TICKS(2));
        if(esp_lcd_panel_io_rx_param(tp->io,-1,buf,sizeof buf)==ESP_OK)valid=contacts_decode(buf,&f);
    }
    int64_t now=esp_timer_get_time()/1000;
    // Filter before cached points, pad gestures, LVGL clicks and voice.
    if(ui_consume_wake(now,valid,f.count)){
        previous_count=0;
        return ESP_OK;
    }
    if(!valid&&now-last_good<90){
        *count=previous_count;points[0]=previous;
        return ESP_OK;
    }
    if(valid)last_good=now;
    bool taken=buddy_contacts(valid?f:(contacts_t){0},valid);
    if(valid&&f.count&&!taken) {
        *count=1;
        points[0]=(esp_lcd_touch_point_data_t){.track_id=f.p[0].id,.x=f.p[0].x,.y=f.p[0].y,.strength=1};
        previous=points[0];
    }
    previous_count=*count;
    return ESP_OK;
}
