#include "nav_core.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static int send(nav_receiver_t *r,const char *json,uint64_t t){size_t n=strlen(json);uint8_t frame[800]={n&255,n>>8};memcpy(frame+2,json,n);int count=0;for(size_t i=0;i<n+2;i++){int k=nav_feed(r,frame+i,1,t);if(k<0)return k;count+=k;}return count;}
int main(void){nav_receiver_t r;nav_init(&r);
    const char *hello="{\"v\":1,\"session\":\"test\",\"seq\":0,\"kind\":\"hello\"}";
    const char *nav="{\"v\":1,\"session\":\"test\",\"seq\":2,\"kind\":\"nav\",\"status\":\"active\",\"turn\":\"right\",\"instruction\":\"右转，进入湖滨路\",\"distance_m\":120,\"remaining_m\":2400,\"eta_s\":1080}";
    assert(send(&r,hello,0)==-1);nav_connect(&r);assert(send(&r,hello,0)==1);
    assert(send(&r,"{\"v\":1,\"session\":\"test\",\"seq\":1,\"kind\":\"time\",\"epoch_s\":1794042000}",0)==1);
    assert(r.state.time_epoch==1794042000);assert(send(&r,nav,1)==1);
    assert(!strcmp(r.state.instruction,"右转，进入湖滨路"));assert(send(&r,nav,2)==0);
    assert(nav_snapshot(&r,8001).phase==NAV_ACTIVE);assert(nav_snapshot(&r,8002).phase==NAV_STALE);assert(!nav_snapshot(&r,8002).instruction[0]);
    assert(send(&r,"{\"v\":1,\"session\":\"bad\",\"seq\":3,\"kind\":\"stop\"}",3)==-1);
    assert(r.state.seq==2);uint8_t bad[]={255,255};assert(nav_feed(&r,bad,2,0)==-1);
    assert(send(&r,"{\"v\":1,\"session\":\"test\",\"seq\":3,\"kind\":\"stop\"}",3)==1);assert(nav_snapshot(&r,4).phase==NAV_STOPPED);
    nav_disconnect(&r);assert(!nav_snapshot(&r,5).instruction[0]);assert(send(&r,nav,5)==-1);
    nav_connect(&r);assert(send(&r,hello,5)==1);assert(send(&r,"{\"v\":1,\"session\":\"test\",\"seq\":1,\"kind\":\"stop\"}junk",5)==-1);
    puts("PASS native receiver: byte fragmentation, UTF-8, time, sequence, session, freshness, malformed frame, stop, disconnect");
}
