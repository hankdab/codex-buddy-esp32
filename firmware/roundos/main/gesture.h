#pragma once
#include <stdlib.h>
enum { SWIPE_NONE, SWIPE_LEFT, SWIPE_RIGHT, SWIPE_UP, SWIPE_DOWN };
static inline int swipe_direction(int dx,int dy){
    if(abs(dx)>=55 && 10*abs(dx)>13*abs(dy))return dx<0?SWIPE_LEFT:SWIPE_RIGHT;
    if(abs(dy)>=55 && 10*abs(dy)>13*abs(dx))return dy<0?SWIPE_UP:SWIPE_DOWN;
    return SWIPE_NONE;
}
static inline int inside_pet(int x,int y){return abs(x-233)<96&&abs(y-246)<104;}
