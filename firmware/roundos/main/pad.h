#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>

typedef struct { int id,x,y; } finger_t;
typedef struct { int count; finger_t p[2]; } contacts_t;
enum { PAD_NONE, PAD_ENTER, PAD_EXIT, PAD_MOVE, PAD_WHEEL, PAD_CLICK };
typedef struct { int op,dx,dy; bool consume; } pad_action_t;
typedef struct {
    bool on, drain, multi, displaced;
    uint32_t start;
    contacts_t origin,last;
} pad_t;

// CST9217 data report. Release records count towards the raw length, not active contacts.
static inline bool contacts_decode(const uint8_t b[28],contacts_t *f) {
    *f=(contacts_t){0};
    int count=b[5]&127;
    if(count>5||b[6]!=0xab||b[0]==0xab)return false;
    for(int i=0;i<count;i++) {
        const uint8_t *p=b+5*i+(i?2:0);
        if((p[0]&15)!=6)continue;
        int id=p[0]>>4,x=(p[1]<<4)+(p[3]>>4),y=(p[2]<<4)+(p[3]&15);
        if(x>466||y>466)return false;
        if(f->count<2)f->p[f->count]=(finger_t){id,466-x,466-y};
        f->count++;
    }
    if(f->count==2) {
        if(f->p[0].id==f->p[1].id)return false;
        if(f->p[0].id>f->p[1].id){finger_t a=f->p[0];f->p[0]=f->p[1];f->p[1]=a;}
    }
    return true;
}
static inline int dist2(finger_t a,finger_t b) {
    int x=a.x-b.x,y=a.y-b.y;
    return x*x+y*y;
}
static inline pad_action_t pad_step(pad_t *g,contacts_t f,uint32_t ms) {
    const int n=f.count;
    pad_action_t a={.consume=g->on||g->drain||g->multi||n>=2};
    if(!n) {
        if(g->on&&!g->drain&&!g->multi&&!g->displaced&&g->last.count==1&&ms-g->start<=260)
            a.op=PAD_CLICK;
        *g=(pad_t){.on=g->on};
        return a;
    }
    if(n>2)g->drain=true;
    if(g->drain)return a;
    if(n==2)g->multi=true;
    if(n==1&&g->multi){g->last.count=0;return a;}
    const contacts_t p=g->last;
    g->last=f;
    if(p.count!=n||p.p[0].id!=f.p[0].id||(n==2&&p.p[1].id!=f.p[1].id)){
        if(p.count==n){g->drain=true;return a;}
        g->origin=f;g->start=ms;g->displaced=false;
        return a;
    }
    int dx=0,dy=0;
    for(int i=0;i<n;i++){
        if(dist2(f.p[i],g->origin.p[i])>(n==1?9*9:18*18))g->displaced=true;
        dx+=f.p[i].x-p.p[i].x;
        dy+=f.p[i].y-p.p[i].y;
    }
    if(n==2&&!g->displaced&&ms-g->start>=700&&dist2(f.p[0],f.p[1])>=48*48) {
        g->on=!g->on;g->drain=true;
        a.op=g->on?PAD_ENTER:PAD_EXIT;
    } else if(g->on&&g->displaced) {
        a.dx=dx/n;a.dy=dy/n;
        if((a.dx||a.dy)&&abs(a.dx)<=175&&abs(a.dy)<=175)a.op=n==1?PAD_MOVE:PAD_WHEEL;
    }
    return a;
}
