#pragma once
#include "pad.h"

enum { QUICK_NONE, QUICK_SWITCH, QUICK_CLOSE };
typedef struct {
    bool armed, open, drain, tracking;
    finger_t start;
    int64_t since, changed;
} quick_link_t;

// Extends past the artwork into empty space without overlapping the meter.
static inline bool quick_title(int x, int y) {
    return x>=142 && x<324 && y>=55 && y<113;
}
static inline bool quick_held(quick_link_t *q, int x, int y, int64_t ms) {
    if(!q->armed)return false;
    if(!quick_title(x,y)||dist2(q->start,(finger_t){0,x,y})>16*16){
        q->armed=false;
        return false;
    }
    if(ms-q->since<800)return false;
    *q=(quick_link_t){.open=true,.drain=true,.changed=ms};
    return true;
}
static inline int quick_target(int x,int y) {
    if(x>=280&&x<=391&&y>=145&&y<=228)return QUICK_SWITCH;
    if(x<61||x>=405||y<129||y>=337)return QUICK_CLOSE;
    return QUICK_NONE;
}
// Modal gestures never reach the LVGL home bar, voice or mouse handlers.
static inline int quick_contact(quick_link_t *q,contacts_t f,bool valid,int64_t ms) {
    if(!valid||f.count>1){
        q->drain=true;
        q->tracking=false;
        return QUICK_NONE;
    }
    if(!f.count){
        bool tap=q->tracking&&!q->drain&&ms-q->since<600;
        q->tracking=q->drain=false;
        return tap?quick_target(q->start.x,q->start.y):QUICK_NONE;
    }
    if(q->drain)return QUICK_NONE;
    q->changed=ms;
    if(!q->tracking){
        q->start=f.p[0];q->since=ms;q->tracking=true;
    }else if(q->start.id!=f.p[0].id||dist2(q->start,f.p[0])>16*16||
             quick_target(q->start.x,q->start.y)!=quick_target(f.p[0].x,f.p[0].y)){
        q->drain=true;
        q->tracking=false;
    }
    return QUICK_NONE;
}
