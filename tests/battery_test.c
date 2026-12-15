#include "battery.h"
#include <assert.h>
int main(void){
    battery_t b=battery_decode(0x20,0,100);
    assert(b.usb && !b.present && !b.charging && b.percent==-1);
    b=battery_decode(0x28,0x20,73);
    assert(b.present && b.charging && b.usb && b.percent==73);
    b=battery_decode(0x08,0x40,0);
    assert(b.present && !b.charging && !b.usb && b.percent==0);
    b=battery_decode(0x28,0,100);
    assert(b.present && !b.charging && b.usb && b.percent==100);
    b=battery_decode(0x08,0x40,255);
    assert(b.percent==-1);
    return 0;
}
