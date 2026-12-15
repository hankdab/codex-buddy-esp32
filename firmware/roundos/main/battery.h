#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    int percent;
    bool present,charging,usb;
} battery_t;

static inline battery_t battery_decode(uint8_t status, uint8_t direction, uint8_t soc) {
    const bool present = (status & (1u << 3)) != 0;
    return (battery_t) {
        .percent = present && soc<=100 ? (int)soc : -1,
        .present = present,
        .charging = present && (direction>>5)==1,
        .usb = (status & (1u << 5)) != 0,
    };
}
battery_t battery_snapshot(void);
void battery_poll(void);
