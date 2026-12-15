#include <assert.h>
#include "gesture.h"
int main(void) {
    assert(inside_pet(233,246));
    assert(!inside_pet(137,246));
    assert(!inside_pet(233,350));
    assert(!inside_pet(233,92));
    assert(swipe_direction(-55,1)==SWIPE_LEFT);
    assert(swipe_direction(90,20)==SWIPE_RIGHT);
    assert(swipe_direction(5,-80)==SWIPE_UP);
    assert(swipe_direction(0,55)==SWIPE_DOWN);
    assert(swipe_direction(55,55)==SWIPE_NONE);
    assert(swipe_direction(-54,0)==SWIPE_NONE);
    assert(swipe_direction(-65,-50)==SWIPE_NONE);
    return 0;
}
