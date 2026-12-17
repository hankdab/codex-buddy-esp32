#pragma once
#include "nav_core.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "esp_err.h"

typedef struct {int volume,brightness;bool muted,nav_sounds,bluetooth,wifi,auto_time;char ssid[33],password[65];} device_settings_t;
extern SemaphoreHandle_t model_lock;
extern nav_receiver_t receiver;
extern device_settings_t device_settings;
extern char wifi_status[80];
extern bool audio_ready;
extern uint32_t completed_tones;
void device_init(void);
void device_save(void);
void device_audio_start(void);
void device_audio_update(bool tone);
void device_wifi_enable(bool on);
esp_err_t device_wifi_join(const char *ssid,const char *password);
void device_set_time(int64_t epoch);
void ble_link_init(void);
void ble_link_enable(bool on);
esp_err_t device_display_power(bool on);
bool device_display_asleep(void);
bool ui_consume_wake(uint64_t now, bool valid, unsigned fingers);
void ui_start(void);
