#include "standby.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    screen_idle_t s = {.last_use=1234};
    // Normal UI updates and empty sensor frames must not extend five minutes.
    for (uint64_t now=1234; now<301234; now+=125) {
        assert(!screen_consume(&s,now,true,0));
        assert(!screen_should_sleep(&s,now,false,false,false));
    }
    assert(screen_should_sleep(&s,301234,false,false,false));
    s.asleep=true;
    assert(screen_consume(&s,301235,false,2));
    assert(screen_should_sleep(&s,301236,false,false,false));
    assert(screen_consume(&s,301237,true,1));
    assert(!screen_should_sleep(&s,301237,false,false,false));
    s.asleep=false;
    assert(screen_consume(&s,301257,false,0));
    assert(screen_consume(&s,301260,true,2));
    assert(screen_consume(&s,302300,true,1));
    assert(screen_consume(&s,302320,true,0));
    assert(!screen_consume(&s,302335,true,1));
    assert(!screen_consume(&s,302400,true,0));
    assert(!screen_should_sleep(&s,602334,false,false,false));
    assert(screen_should_sleep(&s,602335,false,false,false));
    assert(!screen_should_sleep(&s,602335,true,false,false));
    assert(!screen_should_sleep(&s,902335,false,true,false));
    assert(!screen_should_sleep(&s,1202335,false,false,true));
    assert(screen_should_sleep(&s,1502335,false,false,false));
    // A complete quick tap may arrive before the next LVGL timer tick.
    s.asleep=true;
    uint64_t t=(1ULL<<32)+23;
    assert(screen_consume(&s,t,true,2));
    assert(screen_consume(&s,t+45,true,0));
    assert(!screen_should_sleep(&s,t+90,false,false,false));
    s.asleep=false;
    assert(!screen_consume(&s,t+101,true,1));
    assert(screen_should_sleep(&s,t+300101,false,false,false));
    puts("Five-minute timeout, wake suppression, activity exceptions and long uptime passed");
}
