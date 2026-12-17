#pragma once
#include <stdbool.h>
#include <stdint.h>

#define DISPLAY_IDLE_MS (5u * 60u * 1000u)

// Only the LVGL task changes this state. A BLE update is never a touch.
typedef struct {
    uint64_t last_use;
    bool asleep;
    bool drain;
} screen_idle_t;

// Return true for the complete wake gesture, through the last finger up.
// An invalid controller frame is not proof that the user lifted their hand.
static inline bool screen_consume(screen_idle_t *s, uint64_t now, bool valid, unsigned fingers) {
    if (valid && fingers) {
        s->last_use = now;
        if (s->asleep) s->drain = true;
    }
    bool consume = s->asleep || s->drain;
    if (valid && !fingers) s->drain = false;
    return consume;
}

static inline bool screen_should_sleep(screen_idle_t *s, uint64_t now,
                                       bool recording, bool uploading, bool navigating) {
    if (recording || uploading || navigating) s->last_use = now;
    return now - s->last_use >= DISPLAY_IDLE_MS;
}
