#include "buddy.h"
#include "quota_reset.h"
#include "battery.h"
#include "gesture.h"
#include "pad_input.h"
#include "assets/weather.inc"
#include "esp_timer.h"
#include <stdio.h>
#include <string.h>

LV_FONT_DECLARE(ui_font);
LV_FONT_DECLARE(buddy_status);
extern const lv_image_dsc_t buddy_sprites[];
static lv_obj_t *ring,*quota,*activity,*power,*project,*bar,*fill,*pet,*brand,*wave[11];
static lv_obj_t *sky;
static uint8_t sky_mode,sky_frame;
static void draw_weather(lv_event_t *e){
    if(!sky_mode)return;
    lv_layer_t *layer=lv_event_get_layer(e);
    const lv_area_t *clip=&layer->_clip_area;
    int first=skies[sky_mode][sky_frame].start;
    int end=first+skies[sky_mode][sky_frame].count;
    lv_draw_image_dsc_t d;
    lv_draw_image_dsc_init(&d);
    for(int i=first;i<end;i++){
        const lv_image_dsc_t *img=&buddy_sprites[drops[i].id];
        int x=drops[i].x,y=drops[i].y;
        lv_area_t box={x,y,x+img->header.w-1,y+img->header.h-1};
        if(box.y1>clip->y2||box.y2<clip->y1||box.x1>clip->x2||box.x2<clip->x1)continue;
        d.src=img;
        d.opa=drops[i].opa;
        lv_draw_image(layer,&d,&box);
    }
}
static void update_weather(uint8_t kind,int64_t ms){
    if(kind>5)kind=0;
    uint8_t frame=(ms/125)%64;
    if(kind==sky_mode&&(!kind||frame==sky_frame))return;
    sky_mode=kind;sky_frame=frame;
    lv_obj_invalidate(sky);
}
static bool pushed,aborted,moved,pet_start,shown,suppress;
static pad_t pad;
static lv_obj_t *pad_art,*pad_mode,*home_btn;
static int64_t pad_last;
static bool pad_visible;
static void visible(lv_obj_t *o,bool yes){
    if(yes)lv_obj_remove_flag(o,LV_OBJ_FLAG_HIDDEN);
    else lv_obj_add_flag(o,LV_OBJ_FLAG_HIDDEN);
}
bool buddy_contacts(contacts_t f,bool valid){
    if(!shown)return false;
    int64_t ms=esp_timer_get_time()/1000;
    if(!valid)pad.drain=true;
    pad_action_t a=pad_step(&pad,f,(uint32_t)ms);
    suppress=a.consume;
    if(suppress){
        if(pushed)buddy_release(true);
        pushed=false;aborted=true;
    }
    if(a.op==PAD_ENTER&&!buddy_pointer(a))pad.on=false;
    else if(a.op!=PAD_ENTER&&a.op!=PAD_NONE)buddy_pointer(a);
    if(pad.on)pad_last=ms;
    return suppress;
}
static lv_point_t origin;
static int old_quota=-2,old_frame=-1;
static int64_t happy_until;
static const uint32_t mint=0x39f5cb,orange=0xffb159;
static lv_obj_t *shape(lv_obj_t *parent,int x,int y,int w,int h,int r,uint32_t color){
    lv_obj_t *o=lv_obj_create(parent);lv_obj_remove_style_all(o);
    lv_obj_remove_flag(o,LV_OBJ_FLAG_SCROLLABLE|LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_pos(o,x,y);lv_obj_set_size(o,w,h);lv_obj_set_style_radius(o,r,0);
    lv_obj_set_style_bg_color(o,lv_color_hex(color),0);lv_obj_set_style_bg_opa(o,LV_OPA_COVER,0);return o;
}
static lv_obj_t *text(lv_obj_t *root,int y,int w,const lv_font_t *font,uint32_t color){
    lv_obj_t *o=lv_label_create(root);lv_label_set_text(o,"");lv_obj_set_width(o,w);
    lv_obj_set_pos(o,(466-w)/2,y);lv_obj_set_style_text_font(o,font,0);
    lv_obj_set_style_text_color(o,lv_color_hex(color),0);lv_obj_set_style_text_align(o,LV_TEXT_ALIGN_CENTER,0);
    lv_label_set_long_mode(o,LV_LABEL_LONG_DOT);lv_obj_set_height(o,font->line_height+2);return o;
}
static void title(lv_obj_t *o,const char *s){if(strcmp(lv_label_get_text(o),s))lv_label_set_text(o,s);}
static void press_cb(lv_event_t *e){
    lv_event_code_t code=lv_event_get_code(e);
    if(suppress||pad.on)return;
    if(code==LV_EVENT_PRESSED){
        lv_indev_get_point(lv_indev_active(),&origin);
        aborted=pushed=moved=false;pet_start=inside_pet(origin.x,origin.y);
    }
    if(code==LV_EVENT_SHORT_CLICKED&&!moved&&!aborted){
        if(pet_start)happy_until=esp_timer_get_time()/1000+950;
        buddy_refresh();
    }
    if(code==LV_EVENT_LONG_PRESSED&&pet_start&&!moved&&!aborted){
        pushed=true;buddy_press();buddy_refresh();
    }
    if(code==LV_EVENT_PRESSING&&!aborted){
        lv_point_t p;lv_indev_get_point(lv_indev_active(),&p);
        int dx=p.x-origin.x,dy=p.y-origin.y;
        if(pushed){
            if(!inside_pet(p.x,p.y)){aborted=true;buddy_release(true);buddy_refresh();}
            return;
        }
        if(abs(dx)>16||abs(dy)>16)moved=true;
        int step=swipe_direction(dx,dy);
        if(step!=SWIPE_NONE){
            aborted=true;
            if(step==SWIPE_UP||step==SWIPE_DOWN)buddy_project(step==SWIPE_UP?1:-1);
            buddy_refresh();
        }
    }
    if(code==LV_EVENT_PRESS_LOST||code==LV_EVENT_RELEASED){
        if(pushed)buddy_release(aborted||code==LV_EVENT_PRESS_LOST);
        pushed=false;buddy_refresh();
    }
}
static lv_obj_t *art(lv_obj_t *parent,int x,int y,int frame){
    lv_obj_t *o=lv_image_create(parent);lv_image_set_src(o,&buddy_sprites[frame]);
    lv_obj_set_pos(o,x,y);lv_obj_add_flag(o,LV_OBJ_FLAG_CLICKABLE);return o;
}
void buddy_exit(void){
    if(pushed)buddy_release(true);
    if(pad.on)buddy_pointer((pad_action_t){.op=PAD_EXIT});
    pad=(pad_t){0};pushed=aborted=shown=suppress=pad_visible=false;
}
static void home_click(lv_event_t *e){
    if(!suppress&&!pad.on)lv_obj_send_event(lv_event_get_target(e),LV_EVENT_READY, NULL);
}
void buddy_screen(lv_obj_t *root,lv_event_cb_t back,int home){
    shown=true;old_quota=-2;old_frame=-1;happy_until=0;
    lv_obj_set_style_bg_color(root,lv_color_hex(0x000000),0);
    ring=lv_arc_create(root);lv_obj_remove_style_all(ring);lv_obj_set_size(ring,452,452);lv_obj_center(ring);
    lv_obj_remove_flag(ring,LV_OBJ_FLAG_CLICKABLE|LV_OBJ_FLAG_SCROLLABLE);
    lv_arc_set_rotation(ring,105);lv_arc_set_bg_angles(ring,0,330);lv_arc_set_range(ring,0,100);
    lv_obj_set_style_arc_color(ring,lv_color_hex(0x213037),LV_PART_MAIN);
    lv_obj_set_style_arc_width(ring,19,LV_PART_MAIN);lv_obj_set_style_arc_width(ring,19,LV_PART_INDICATOR);
    lv_obj_set_style_arc_rounded(ring,true,LV_PART_MAIN);lv_obj_set_style_arc_rounded(ring,true,LV_PART_INDICATOR);
    lv_obj_set_style_bg_color(ring,lv_color_white(),LV_PART_KNOB);
    lv_obj_set_style_radius(ring,LV_RADIUS_CIRCLE,LV_PART_KNOB);
    lv_obj_set_style_pad_all(ring,-4,LV_PART_KNOB);
    brand=art(root,159,63,41);
    quota=text(root,117,152,&lv_font_montserrat_20,mint);
    lv_obj_set_x(quota,68);lv_obj_set_style_text_align(quota,LV_TEXT_ALIGN_RIGHT,0);
    shape(root,232,120,2,18,1,0x364049);
    power=text(root,117,147,&lv_font_montserrat_20,0xf3f6fc);
    lv_obj_set_x(power,246);lv_obj_set_style_text_align(power,LV_TEXT_ALIGN_LEFT,0);
    sky_mode=sky_frame=0;
    sky=shape(root,34,145,398,201,0,0);
    lv_obj_set_style_bg_opa(sky,LV_OPA_TRANSP,0);
    lv_obj_add_event_cb(sky,draw_weather,LV_EVENT_DRAW_MAIN,NULL);
    pet=art(root,pet_pos[0][0],pet_pos[0][1],0);
    project=text(root,336,264,&ui_font,0xabbcd2);
    activity=text(root,372,258,&buddy_status,0xf4f8ff);
    bar=shape(root,141,408,184,5,2,0x1c2732);fill=shape(bar,0,0,48,5,2,mint);
    for(int i=0;i<11;i++){
        wave[i]=shape(root,170+i*12,379,6,5,3,0xff686f);
        lv_obj_add_flag(wave[i],LV_OBJ_FLAG_HIDDEN);
    }
    lv_obj_t *surface=shape(root,0,0,466,426,0,0);
    lv_obj_set_style_bg_opa(surface,LV_OPA_TRANSP,0);
    lv_obj_add_flag(surface,LV_OBJ_FLAG_CLICKABLE|LV_OBJ_FLAG_PRESS_LOCK);
    lv_obj_add_event_cb(surface,press_cb,LV_EVENT_ALL,NULL);
    pad_art=art(root,137,146,42);
    lv_obj_remove_flag(pad_art,LV_OBJ_FLAG_CLICKABLE);
    visible(pad_art,false);
    pad_mode=shape(root,164,67,138,42,21,0x133c3c);
    lv_obj_t *pad_text=text(pad_mode,5,124,&ui_font,mint);
    lv_obj_set_x(pad_text,7);title(pad_text,"触控板");
    visible(pad_mode,false);
    home_btn=shape(root,176,428,114,35,20,0x000000);
    lv_obj_add_flag(home_btn,LV_OBJ_FLAG_CLICKABLE);
    lv_obj_add_event_cb(home_btn,home_click,LV_EVENT_CLICKED,NULL);
    lv_obj_add_event_cb(home_btn,back,LV_EVENT_READY,(void *)(intptr_t)home);
    shape(home_btn,28,8,58,5,3,0x85929e);
    lv_obj_move_to_index(ring,-1);
}
// At the bottom of the dial the ring narrows quickly. Longer prompts
// get a single, wider line above the arc. Keep room for descenders and the bar.
static int status_width(const char *s){
    lv_point_t size;
    lv_text_get_size(&size,s,&buddy_status,0,0,LV_COORD_MAX,LV_TEXT_FLAG_NONE);
    return size.x;
}
static void caption(const char *name,const char *message){
    bool two_lines=*name&&*message&&status_width(message)<=220;
    int y=two_lines?372:359;
    if(lv_obj_get_y(activity)!=y)lv_obj_set_y(activity,y);
    int project_y=*message?336:348;
    if(lv_obj_get_y(project)!=project_y)lv_obj_set_y(project,project_y);
    title(project,(two_lines||!*message)?name:"");
    title(activity,message);
}
void buddy_refresh(void){

    static const char *phases[]={"","","等待确认","已完成","任务失败","已中止","","",""};
    buddy_state_t s;buddy_snapshot(&s);int64_t ms=esp_timer_get_time()/1000;
    char a[150]="";int q=s.linked?s.quota:-1;
    if(pad.on&&(!s.linked||ms-pad_last>120000)){
        buddy_pointer((pad_action_t){.op=PAD_EXIT});
        pad.on=false;pad.drain=pad.last.count!=0;
    }
    if(pad_visible!=pad.on){
        pad_visible=pad.on;
        visible(pad_art,pad.on);visible(pad_mode,pad.on);
        visible(brand,!pad.on);visible(pet,!pad.on);visible(project,!pad.on);visible(home_btn,!pad.on);
    }
    update_weather(pad.on||!s.linked?0:s.weather,ms);
    battery_t battery=battery_snapshot();
    uint32_t power_color=0xe6ebf3;
    if(!battery.present)title(power,battery.usb?LV_SYMBOL_USB " USB":"--");
    else{
        int pct=battery.percent;
        if(battery.charging)power_color=0x87ef96;
        else if(pct>=0&&pct<=20)power_color=orange;
        const char *icon=pct>=90?LV_SYMBOL_BATTERY_FULL:pct>=65?LV_SYMBOL_BATTERY_3:
            pct>=40?LV_SYMBOL_BATTERY_2:pct>=10?LV_SYMBOL_BATTERY_1:LV_SYMBOL_BATTERY_EMPTY;
        if(pct>=0)snprintf(a,sizeof(a),"%s%s %d%%",battery.charging?LV_SYMBOL_CHARGE:"",icon,pct);
        else snprintf(a,sizeof(a),"%s --",battery.charging?LV_SYMBOL_CHARGE:icon);
        title(power,a);
    }
    if(lv_color_to_u32(lv_obj_get_style_text_color(power,0))!=lv_color_to_u32(lv_color_hex(power_color)))
        lv_obj_set_style_text_color(power,lv_color_hex(power_color),0);
    if(q!=old_quota){
        old_quota=q;
        lv_arc_set_value(ring,q<0?0:q);
        lv_obj_set_style_bg_opa(ring,q>0?LV_OPA_COVER:LV_OPA_TRANSP,LV_PART_KNOB);
        uint32_t c=q>=0&&q<=15?orange:mint;
        lv_obj_set_style_arc_color(ring,lv_color_hex(c),LV_PART_INDICATOR);
        lv_obj_set_style_text_color(quota,lv_color_hex(q<0?0x9baaba:c),0);
    }
    if(q<0)title(quota,"--");
    else{
        char reset[8];
        buddy_reset_tag(reset,s.reset_minutes);
        snprintf(a,sizeof(a),"%s%s%d%%",reset,*reset?"  ":"",q);
        title(quota,a);
    }
    if(pad.on){
        lv_obj_add_flag(bar,LV_OBJ_FLAG_HIDDEN);
        for(int i=0;i<11;i++)lv_obj_add_flag(wave[i],LV_OBJ_FLAG_HIDDEN);
        caption("",s.pad_status==1?"双指长按退出":s.pad_status==2?"请在 Mac 授权":s.pad_status==3?"请在 Mac 确认":"请检查 Mac 助手");
        return;
    }
    for(int i=0;i<11;i++){
        if(!s.recording){lv_obj_add_flag(wave[i],LV_OBJ_FLAG_HIDDEN);continue;}
        int level=LV_MIN(32,s.level/360);
        int height=6+((i*7+ms/140)%11+5)*(7-abs(i-5))*(level+4)/105;
        lv_obj_set_height(wave[i],height);lv_obj_set_y(wave[i],381-height/2);
        lv_obj_remove_flag(wave[i],LV_OBJ_FLAG_HIDDEN);
    }
    uint32_t secs=s.elapsed+((s.linked&&s.phase==B_WORK)?(ms-s.seen)/1000:0);
    bool working=s.phase==B_WORK||s.phase==B_ASR||s.uploading||s.phase==B_SENT;
    int t=ms%1100;
    int idle=t<280?0:t<390?1:t<500?2:t<640?3:t<780?4:5;
    int frame=s.recording?12+LV_MIN(3,(int)(ms%700)/140):
        ms<happy_until?16+LV_MIN(4,(int)(ms%840)/140):
        !s.linked?idle:working&&s.phase!=B_SENT?6+LV_MIN(5,(int)(ms%820)/120):
        s.phase==B_DONE?16+LV_MIN(4,(int)(ms%840)/140):
        s.phase==B_FAILED||s.phase==B_ERROR?21+LV_MIN(7,(int)(ms%1220)/140):
        s.phase==B_WAIT?29+LV_MIN(5,(int)(ms%1010)/150):
        s.phase==B_SENT?35+LV_MIN(5,(int)(ms%1030)/150):idle;
    if(frame!=old_frame){lv_image_set_src(pet,&buddy_sprites[frame]);
        lv_obj_set_pos(pet,pet_pos[frame][0],pet_pos[frame][1]);old_frame=frame;}
    int width=0,x=0;
    a[0]=0;
    if(!s.linked)snprintf(a,sizeof(a),"未连接 Mac");
    else if(s.recording){caption("","");lv_obj_add_flag(bar,LV_OBJ_FLAG_HIDDEN);return;}
    else if(ms<s.notice_until)snprintf(a,sizeof(a),"%s",s.notice);
    else{
        const char *name=strstr(s.detail," · ");
        name=name?name+strlen(" · "):s.detail;
        if(s.phase==B_WORK&&s.total){
            snprintf(a,sizeof(a),"%s  %d / %d",name,s.done,s.total);
            if(status_width(a)>220)snprintf(a,sizeof(a),"%s  %d%%",name,100*s.done/s.total);
        }
        else if(s.phase==B_WORK){
            if(secs>=360000)snprintf(a,sizeof(a),"%s  %luh",name,(unsigned long)secs/3600);
            else if(secs>=6000)snprintf(a,sizeof(a),"%s  %luh %lum",name,(unsigned long)secs/3600,(unsigned long)secs/60%60);
            else snprintf(a,sizeof(a),"%s  %02lu:%02lu",name,(unsigned long)secs/60,(unsigned long)secs%60);
        }
        else if(s.phase==B_ERROR||(s.phase==B_IDLE&&(!s.ready||strstr(s.detail,"配对码"))))snprintf(a,sizeof(a),"%s",s.detail);
        else snprintf(a,sizeof(a),"%s",phases[s.phase]);
        if(s.phase==B_DONE)width=184;
        else if(s.phase==B_WORK&&s.total)width=184*s.done/s.total;
        else if(working){width=54;x=abs((int)(ms/7%260)-130);}
    }
    caption(s.linked&&strcmp(s.project," ")?s.project:"",a);
    if(width>0||working){
        lv_obj_remove_flag(bar,LV_OBJ_FLAG_HIDDEN);
        if(width>0){lv_obj_remove_flag(fill,LV_OBJ_FLAG_HIDDEN);lv_obj_set_width(fill,width);lv_obj_set_x(fill,x);}
        else lv_obj_add_flag(fill,LV_OBJ_FLAG_HIDDEN);
    }else lv_obj_add_flag(bar,LV_OBJ_FLAG_HIDDEN);
}
