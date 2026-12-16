#pragma once
#include <stdint.h>
#include <stdio.h>

// In older Q packets this field was the full window, not a countdown.
#define BUDDY_RESET_FLAG 0x02u
static inline uint16_t buddy_reset_minutes(uint16_t minutes, uint8_t flags) {
    return (flags & BUDDY_RESET_FLAG) ? minutes : 0;
}

// Input is remaining minutes rounded up by the Mac, refreshed on its heartbeat.
// Leave the prefix empty if Codex has supplied no reset time.
static inline void buddy_reset_tag(char out[8], uint16_t minutes) {
    unsigned unit = minutes >= 1440 ? 1440 : minutes >= 60 ? 60 : 1;
    if (!minutes) { out[0] = 0; return; }
    snprintf(out, 8, "%u%c", (minutes + unit - 1) / unit,
             unit == 1440 ? 'd' : unit == 60 ? 'h' : 'm');
}
