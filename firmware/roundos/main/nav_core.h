#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define NAV_MAX_BODY 768
#define NAV_TIMEOUT_MS 8000
typedef enum { NAV_IDLE, NAV_WAITING, NAV_ACTIVE, NAV_ARRIVED, NAV_GPS, NAV_OFF_ROUTE,
               NAV_STOPPED, NAV_DISCONNECTED, NAV_STALE } nav_phase_t;
typedef enum { TURN_STRAIGHT, TURN_LEFT, TURN_RIGHT, TURN_UTURN, TURN_ARRIVE } nav_turn_t;
typedef struct {
    bool connected, demo;
    nav_phase_t phase;
    nav_turn_t turn;
    char session[65], instruction[121];
    int64_t seq, time_epoch;
    double distance_m, remaining_m, eta_s;
    uint64_t last_nav_ms;
} nav_state_t;
typedef struct {
    nav_state_t state;
    uint8_t frame[NAV_MAX_BODY+3];
    size_t used, expected;
} nav_receiver_t;
void nav_init(nav_receiver_t *r);
void nav_connect(nav_receiver_t *r);
void nav_disconnect(nav_receiver_t *r);
/* -1 malformed, 0 incomplete/duplicate, otherwise accepted message count. */
int nav_feed(nav_receiver_t *r, const uint8_t *data, size_t length, uint64_t now_ms);
nav_state_t nav_snapshot(const nav_receiver_t *r, uint64_t now_ms);
const char *nav_phase_name(nav_phase_t phase);
