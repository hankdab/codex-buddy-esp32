#include "pad.h"
#include <assert.h>
#include <stdio.h>
static contacts_t one(int x,int y){ return (contacts_t){1,{{0,x,y}}}; }
static contacts_t two(int y){return (contacts_t){2,{{0,93,y},{1,350,y}}};}
int main(void) {
    contacts_t up={0},decoded;
    uint8_t report[28]={0x16,25,12,2,0,2,0xab,6,3,12,0x9d,0};
    assert(contacts_decode(report,&decoded)&&decoded.count==2);
    assert(decoded.p[0].x==409&&decoded.p[0].y==261);
    assert(decoded.p[1].x==66&&decoded.p[1].y==272);
    report[7]=0;assert(contacts_decode(report,&decoded)&&decoded.count==1);
    report[0]=0;assert(contacts_decode(report,&decoded)&&decoded.count==0);
    report[6]=0;assert(!contacts_decode(report,&decoded));
    pad_t g={0};
    assert(!pad_step(&g,one(120,150),0).consume);
    assert(pad_step(&g,two(150),10).consume);
    assert(pad_step(&g,two(151),709).op==PAD_NONE);
    assert(pad_step(&g,two(149),710).op==PAD_ENTER);
    assert(pad_step(&g,two(149),2000).op==PAD_NONE);
    assert(pad_step(&g,one(125,155),2010).op==PAD_NONE);
    assert(pad_step(&g,up,2020).op==PAD_NONE&&g.on);
    assert(pad_step(&g,one(150,150),2200).consume);
    assert(pad_step(&g,one(151,151),2270).op==PAD_NONE);
    assert(pad_step(&g,up,2280).op==PAD_CLICK);
    assert(pad_step(&g,up,2290).op==PAD_NONE);
    pad_step(&g,one(110,140),2500);
    pad_action_t a=pad_step(&g,one(135,140),2530);
    assert(a.op==PAD_MOVE&&a.dx==25&&a.dy==0);
    assert(pad_step(&g,up,2550).op==PAD_NONE);
    pad_step(&g,one(235,177),2650);
    assert(pad_step(&g,up,3100).op==PAD_NONE);
    pad_step(&g,two(240),3150);
    a=pad_step(&g,two(200),3200);
    assert(a.op==PAD_WHEEL&&a.dx==0&&a.dy==-40);
    assert(pad_step(&g,two(200),3900).op==PAD_NONE&&g.on);
    assert(pad_step(&g,one(110,200),3960).op==PAD_NONE);
    assert(pad_step(&g,up,3990).op==PAD_NONE);
    pad_step(&g,two(220),4200);
    assert(pad_step(&g,two(220),4900).op==PAD_EXIT);
    assert(pad_step(&g,one(150,150),5000).consume);
    assert(pad_step(&g,up,5100).consume);
    assert(!pad_step(&g,one(110,110),5200).consume&&!g.on);
    assert(pad_step(&g,(contacts_t){.count=3},5300).consume);
    assert(pad_step(&g,up,5400).op==PAD_NONE);
    puts("pad tests passed");
}
