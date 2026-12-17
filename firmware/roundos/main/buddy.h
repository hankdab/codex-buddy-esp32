#pragma once
#include <stdint.h>
#include <stdbool.h>
#include "esp_codec_dev.h"
#include "lvgl.h"

// Each block is independently decodable: predictor, step index, 319 nibbles.
#define BUDDY_BLOCK 163
#define BUDDY_SAMPLES 320
#define BUDDY_MAX_BLOCKS 1500
#define BUDDY_TIMEOUT_MS 18000
enum buddy_phase {B_IDLE,B_WORK,B_WAIT,B_DONE,B_FAILED,B_STOP,B_ASR,B_ERROR,B_SENT};
typedef struct {
    uint32_t task, elapsed;
    int quota, phase, done, total;
    uint16_t reset_minutes;
    char detail[100];
    uint64_t seen;
    bool linked, ready, recording, uploading, bluetooth, navigating;
    uint8_t pad_status, weather;
    char project[80];
    int level, seconds;
    char notice[60];
    int64_t notice_until;
} buddy_state_t;

void buddy_service_init(void);
void buddy_connected(uint16_t conn);
void buddy_offline(void);
void buddy_subscribe(uint16_t attr, bool on);
void buddy_tick(void);
void ble_link_enable(bool on);
void buddy_screen(lv_obj_t *root, lv_event_cb_t back, int home);
void buddy_refresh(void);
void buddy_exit(void);
void buddy_audio_init(void);
void buddy_capture(esp_codec_dev_handle_t mic);
void buddy_project(int direction);
void buddy_press(void);
void buddy_release(bool cancel);
void buddy_snapshot(buddy_state_t *out);
void buddy_record_request(void);
void buddy_encode(const int16_t *pcm,uint8_t *block);
