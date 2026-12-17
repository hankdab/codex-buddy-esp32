#include "quick_link.h"
#include <assert.h>
#include <stdio.h>
static contacts_t point(int x,int y){return (contacts_t){.count=1,.p={{0,x,y}}};}
int main(void){
    assert(quick_title(142,55)&&quick_title(323,112)&&quick_title(233,80));
    assert(!quick_title(233,40)&&!quick_title(292,126)&&!quick_title(239,220));
    quick_link_t q={.armed=true,.start={0,233,84},.since=100};
    assert(!quick_held(&q,233,84,899));
    assert(!quick_held(&q,256,84,900)&&!q.armed);
    q.armed=true;
    assert(quick_held(&q,232,85,900)&&q.open&&q.drain);
    contacts_t up={0},sw=point(339,188);
    assert(!quick_contact(&q,sw,true,910));
    assert(!quick_contact(&q,up,true,970));
    assert(!quick_contact(&q,sw,true,1000));
    assert(quick_contact(&q,up,true,1090)==QUICK_SWITCH);
    for(int i=0;i<4;i++){
        assert(!quick_contact(&q,sw,true,1200));
        if(i==0)quick_contact(&q,point(369,188),true,1220);
        if(i==1)quick_contact(&q,up,false,1220);
        if(i==2)quick_contact(&q,(contacts_t){.count=2},true,1220);
        assert(!quick_contact(&q,up,true,i==3?1850:1300));
    }
    assert(!quick_contact(&q,point(233,365),true,2000));
    assert(quick_contact(&q,up,true,2080)==QUICK_CLOSE);
    puts("Codex title hold and separate Bluetooth switch tap passed");
}
