#pragma once
#include "pad.h"
#include "esp_lcd_touch.h"

esp_err_t pad_read(esp_lcd_touch_handle_t,esp_lcd_touch_point_data_t *,uint8_t *,uint8_t,void *);
bool buddy_contacts(contacts_t f,bool valid);
bool buddy_pointer(pad_action_t action);
