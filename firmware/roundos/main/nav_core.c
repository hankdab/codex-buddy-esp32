#include "nav_core.h"
#include "cJSON.h"
#include <math.h>
#include <string.h>

static const char *string(const cJSON *j,const char *key) {
    const cJSON *v=cJSON_GetObjectItemCaseSensitive(j,key);
    return cJSON_IsString(v)?v->valuestring:NULL;
}
static bool number(const cJSON *j,const char *key,double lo,double hi,double *out) {
    const cJSON *v=cJSON_GetObjectItemCaseSensitive(j,key);
    if(!cJSON_IsNumber(v)||!isfinite(v->valuedouble)||v->valuedouble<lo||v->valuedouble>hi)return false;
    *out=v->valuedouble;return true;
}
static bool utf8(const unsigned char *s) {
    while(*s){uint32_t n=*s++,min;int count;
        if(n<0x80)continue;
        if(n>=0xc2&&n<=0xdf){n&=31;count=1;min=0x80;}
        else if(n>=0xe0&&n<=0xef){n&=15;count=2;min=0x800;}
        else if(n>=0xf0&&n<=0xf4){n&=7;count=3;min=0x10000;}else return false;
        while(count--){if((*s&0xc0)!=0x80)return false;n=(n<<6)|(*s++&63);}
        if(n<min||n>0x10ffff||(n>=0xd800&&n<=0xdfff))return false;
    }return true;
}
void nav_init(nav_receiver_t *r){memset(r,0,sizeof(*r));r->state.seq=-1;r->state.phase=NAV_IDLE;}
void nav_connect(nav_receiver_t *r){nav_init(r);r->state.connected=true;r->state.phase=NAV_WAITING;}
void nav_disconnect(nav_receiver_t *r){nav_init(r);r->state.phase=NAV_DISCONNECTED;}
static int accept(nav_receiver_t *r,const char *body,uint64_t now_ms) {
    if(!r->state.connected)return -1;
    const char *end=NULL;cJSON *j=cJSON_ParseWithOpts(body,&end,true);
    if(!j||!cJSON_IsObject(j)){cJSON_Delete(j);return -1;}
    int result=-1;double version,seq,value;
    const char *kind=string(j,"kind"),*session=string(j,"session");
    if(!number(j,"v",1,1,&version)||!number(j,"seq",0,9007199254740991.,&seq)||floor(seq)!=seq||
       !kind||!session||!strlen(session)||strlen(session)>64||!utf8((const unsigned char *)session))goto done;
    nav_state_t next=r->state;
    if(!strcmp(kind,"hello")){
        if(next.session[0]&&strcmp(session,next.session))goto done;
        if(next.session[0]&&seq<=next.seq){result=0;goto done;}
        strcpy(next.session,session);next.seq=(int64_t)seq;next.phase=NAV_WAITING;
        next.instruction[0]=0;next.demo=cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(j,"demo"));
    }else{
        if(!next.session[0]||strcmp(session,next.session))goto done;
        if(seq<=next.seq){result=0;goto done;}
        if(!strcmp(kind,"time")){
            if(!number(j,"epoch_s",1577836800.,4102444800.,&value)||floor(value)!=value)goto done;
            next.time_epoch=(int64_t)value;
        }else if(!strcmp(kind,"stop")){next.phase=NAV_STOPPED;next.instruction[0]=0;}
        else if(!strcmp(kind,"nav")){
            const char *status=string(j,"status"),*turn=string(j,"turn"),*instruction=string(j,"instruction");
            if(!status||!turn||!instruction||strlen(instruction)>120||!utf8((const unsigned char *)instruction))goto done;
            if(!strcmp(status,"active"))next.phase=NAV_ACTIVE;
            else if(!strcmp(status,"arrived"))next.phase=NAV_ARRIVED;
            else if(!strcmp(status,"waiting_gps"))next.phase=NAV_GPS;
            else if(!strcmp(status,"off_route"))next.phase=NAV_OFF_ROUTE;else goto done;
            if(!strcmp(turn,"left"))next.turn=TURN_LEFT;
            else if(!strcmp(turn,"right"))next.turn=TURN_RIGHT;
            else if(!strcmp(turn,"straight"))next.turn=TURN_STRAIGHT;
            else if(!strcmp(turn,"uturn"))next.turn=TURN_UTURN;
            else if(!strcmp(turn,"arrive"))next.turn=TURN_ARRIVE;else goto done;
            if(!number(j,"distance_m",0,1e6,&next.distance_m)||!number(j,"remaining_m",0,1e7,&next.remaining_m)||!number(j,"eta_s",0,864000,&next.eta_s))goto done;
            strcpy(next.instruction,instruction);next.last_nav_ms=now_ms;
        }else goto done;
        next.seq=(int64_t)seq;
    }
    r->state=next;result=1;
done:cJSON_Delete(j);return result;
}
int nav_feed(nav_receiver_t *r,const uint8_t *data,size_t length,uint64_t now_ms) {
    if(!data||length>4096||!r->state.connected)return -1;
    int accepted=0;
    for(size_t i=0;i<length;i++){
        r->frame[r->used++]=data[i];
        if(r->used==2){r->expected=(size_t)(r->frame[0]|r->frame[1]<<8);
            if(r->expected<2||r->expected>NAV_MAX_BODY){r->used=r->expected=0;return -1;}}
        if(r->used>=2&&r->used==r->expected+2){
            /* Embedded NUL and trailing JSON must not silently truncate a frame. */
            if(memchr(r->frame+2,0,r->expected)){r->used=r->expected=0;return -1;}
            r->frame[r->used]=0;
            int n=accept(r,(char *)r->frame+2,now_ms);r->used=r->expected=0;
            if(n<0){return -1;}
            accepted+=n;
        }
    }return accepted;
}
nav_state_t nav_snapshot(const nav_receiver_t *r,uint64_t now_ms){
    nav_state_t s=r->state;
    if(s.connected&&(s.phase==NAV_ACTIVE||s.phase==NAV_ARRIVED||s.phase==NAV_GPS||s.phase==NAV_OFF_ROUTE)&&now_ms-s.last_nav_ms>NAV_TIMEOUT_MS)s.phase=NAV_STALE;
    if(s.phase!=NAV_ACTIVE&&s.phase!=NAV_ARRIVED){s.instruction[0]=0;s.distance_m=s.remaining_m=s.eta_s=0;s.turn=TURN_STRAIGHT;}
    return s;
}
const char *nav_phase_name(nav_phase_t p){static const char *names[]={"idle","waiting","active","arrived","waiting_gps","off_route","stopped","disconnected","stale"};return (unsigned)p<sizeof(names)/sizeof(*names)?names[p]:"idle";}
