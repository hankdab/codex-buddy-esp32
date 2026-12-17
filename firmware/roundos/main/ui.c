#include "device.h"
#include "buddy.h"
#include "standby.h"
#include "esp_log.h"
#include "lvgl.h"
#include "bsp/esp-bsp.h"
#include "esp_timer.h"
#include "esp_sntp.h"
#include <time.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <math.h>

LV_FONT_DECLARE(ui_font);LV_FONT_DECLARE(ui_digits);
LV_IMAGE_DECLARE(app_navigation);LV_IMAGE_DECLARE(app_settings);
enum {HOME,APPS,NAV,SETTINGS,WIFI,BLUETOOTH,TIME,SOUND,DISPLAY,EDITOR,BUDDY};
static int page;
static lv_obj_t *root,*clock_hour,*clock_minute,*clock_date,*nav_title,*nav_distance,*nav_instruction,*nav_meta,*nav_badge,*nav_arrow,*status_label,*volume_label,*editor;
static nav_phase_t last_phase=NAV_IDLE;
static char last_instruction[121];static double last_distance=1000000;
static int edit_field;static char wifi_name[33],wifi_password[65],manual_time[32];
static const lv_point_precise_t right_points[]={{15,94},{15,40},{88,40},{65,17},{88,40},{65,63}};
static const lv_point_precise_t left_points[]={{85,94},{85,40},{12,40},{35,17},{12,40},{35,63}};
static const lv_point_precise_t straight_points[]={{50,98},{50,10},{25,35},{50,10},{75,35}};
static const lv_point_precise_t uturn_points[]={{85,95},{85,20},{20,20},{20,88},{2,70},{20,88},{38,70}};
static void show(int next);
static lv_obj_t *label(lv_obj_t *parent,const char *text,int x,int y,int w,const lv_font_t *font,uint32_t color){
    lv_obj_t *o=lv_label_create(parent);lv_label_set_text(o,text);lv_obj_set_pos(o,x,y);lv_obj_set_width(o,w);lv_obj_set_style_text_font(o,font,0);lv_obj_set_style_text_color(o,lv_color_hex(color),0);lv_obj_set_style_text_align(o,LV_TEXT_ALIGN_CENTER,0);lv_label_set_long_mode(o,LV_LABEL_LONG_WRAP);return o;
}
static void go(lv_event_t *e){show((int)(intptr_t)lv_event_get_user_data(e));}
static lv_obj_t *button(lv_obj_t *parent,const char *text,int x,int y,int w,int h,uint32_t color,lv_event_cb_t cb,int arg){
    lv_obj_t *o=lv_button_create(parent);lv_obj_set_pos(o,x,y);lv_obj_set_size(o,w,h);lv_obj_set_style_bg_color(o,lv_color_hex(color),0);lv_obj_set_style_radius(o,24,0);lv_obj_set_style_border_width(o,0,0);lv_obj_set_style_shadow_width(o,0,0);lv_obj_set_style_pad_all(o,0,0);
    if(text){lv_obj_t *t=label(o,text,0,0,w,!strcmp(text,LV_SYMBOL_LEFT)?&lv_font_montserrat_24:&ui_font,0xffffff);lv_obj_center(t);}
    if(cb){lv_obj_add_event_cb(o,cb,LV_EVENT_CLICKED,(void *)(intptr_t)arg);}
    return o;
}
static void top(const char *title,int back){label(root,title,125,50,216,&ui_font,0xf4f4f7);button(root,LV_SYMBOL_LEFT,80,42,47,47,0x252529,go,back);}
static void home_bar(void){lv_obj_t *b=button(root,NULL,183,419,100,35,0x050505,go,HOME);lv_obj_t *line=lv_obj_create(b);lv_obj_remove_style_all(line);lv_obj_set_size(line,64,5);lv_obj_center(line);lv_obj_set_style_bg_color(line,lv_color_hex(0x8a8a90),0);lv_obj_set_style_bg_opa(line,LV_OPA_COVER,0);lv_obj_set_style_radius(line,5,0);}
static lv_obj_t *body(void){lv_obj_t *o=lv_obj_create(root);lv_obj_remove_style_all(o);lv_obj_set_pos(o,77,111);lv_obj_set_size(o,312,284);lv_obj_set_scroll_dir(o,LV_DIR_VER);lv_obj_set_scrollbar_mode(o,LV_SCROLLBAR_MODE_AUTO);return o;}
static void row(lv_obj_t *parent,const char *text,int y,int dest){lv_obj_t *b=button(parent,NULL,0,y,307,64,0x1d1d20,go,dest);lv_obj_t *t=label(b,text,18,18,252,&ui_font,0xf5f5f7);lv_obj_set_style_text_align(t,LV_TEXT_ALIGN_LEFT,0);label(b,LV_SYMBOL_RIGHT,269,19,22,LV_FONT_DEFAULT,0x85858b);}
static void save_toggle(lv_event_t *e){int kind=(int)(intptr_t)lv_event_get_user_data(e);bool on=lv_obj_has_state(lv_event_get_target_obj(e),LV_STATE_CHECKED);
    if(kind==1)device_wifi_enable(on);else if(kind==2)ble_link_enable(on);else{
        xSemaphoreTake(model_lock,portMAX_DELAY);if(kind==3)device_settings.auto_time=on;else if(kind==4)device_settings.muted=on;else if(kind==5)device_settings.nav_sounds=on;xSemaphoreGive(model_lock);
        if(kind==3&&!on&&esp_sntp_enabled()){esp_sntp_stop();}
        if(kind==3&&on&&!esp_sntp_enabled()){esp_sntp_setoperatingmode(SNTP_OPMODE_POLL);esp_sntp_setservername(0,"pool.ntp.org");esp_sntp_init();}
        device_save();device_audio_update(false);
    }
}
static void switch_row(lv_obj_t *parent,const char *text,int y,bool checked,int kind){lv_obj_t *o=button(parent,NULL,0,y,307,62,0x1d1d20,NULL,0);lv_obj_t *t=label(o,text,16,17,210,&ui_font,0xf5f5f7);lv_obj_set_style_text_align(t,LV_TEXT_ALIGN_LEFT,0);lv_obj_t *sw=lv_switch_create(o);lv_obj_set_pos(sw,238,15);lv_obj_set_size(sw,52,32);lv_obj_set_style_bg_color(sw,lv_color_hex(0x30d158),LV_PART_INDICATOR|LV_STATE_CHECKED);if(checked)lv_obj_add_state(sw,LV_STATE_CHECKED);lv_obj_add_event_cb(sw,save_toggle,LV_EVENT_VALUE_CHANGED,(void *)(intptr_t)kind);}
static void changed_slider(lv_event_t *e){int what=(int)(intptr_t)lv_event_get_user_data(e);int value=lv_slider_get_value(lv_event_get_target_obj(e));xSemaphoreTake(model_lock,portMAX_DELAY);if(what==0)device_settings.volume=value;else device_settings.brightness=value;xSemaphoreGive(model_lock);if(volume_label)lv_label_set_text_fmt(volume_label,"%d%%",value);if(what==1)bsp_display_brightness_set(value);if(lv_event_get_code(e)==LV_EVENT_RELEASED){device_save();device_audio_update(false);}}
static void slider(lv_obj_t *parent,int y,int what,int value){lv_obj_t *s=lv_slider_create(parent);lv_obj_set_pos(s,19,y);lv_obj_set_size(s,269,10);lv_slider_set_range(s,what?15:0,100);lv_slider_set_value(s,value,LV_ANIM_OFF);lv_obj_set_style_bg_color(s,lv_color_hex(0x78aaff),LV_PART_INDICATOR);lv_obj_set_style_bg_color(s,lv_color_white(),LV_PART_KNOB);lv_obj_add_event_cb(s,changed_slider,LV_EVENT_VALUE_CHANGED,(void *)(intptr_t)what);lv_obj_add_event_cb(s,changed_slider,LV_EVENT_RELEASED,(void *)(intptr_t)what);}
static void tone(lv_event_t *e){device_audio_update(true);if(status_label)lv_label_set_text(status_label,audio_ready?"正在试听提示音":"扬声器未就绪");}
static void join_wifi(lv_event_t *e){esp_err_t err=device_wifi_join(wifi_name,wifi_password);if(status_label)lv_label_set_text(status_label,err==ESP_OK?"正在连接…":"检查名称和密码长度");}
static void apply_time(lv_event_t *e){int y,m,d,h,min;struct tm t={0};if(sscanf(manual_time,"%d-%d-%d %d:%d",&y,&m,&d,&h,&min)!=5||y<2020||y>2099||m<1||m>12||d<1||d>31||h<0||h>23||min<0||min>59){lv_label_set_text(status_label,"格式：年-月-日 时:分");return;}
    t.tm_year=y-1900;t.tm_mon=m-1;t.tm_mday=d;t.tm_hour=h;t.tm_min=min;time_t epoch=mktime(&t);if(t.tm_year!=y-1900||t.tm_mon!=m-1||t.tm_mday!=d){lv_label_set_text(status_label,"日期无效");return;}
    xSemaphoreTake(model_lock,portMAX_DELAY);device_settings.auto_time=false;xSemaphoreGive(model_lock);if(esp_sntp_enabled())esp_sntp_stop();device_set_time(epoch);device_save();show(TIME);
}
static void editor_done(lv_event_t *e){if(lv_event_get_code(e)==LV_EVENT_READY){const char *s=lv_textarea_get_text(editor);if(strlen(s)>(edit_field==0?32:edit_field==1?63:24)){lv_label_set_text(status_label,"内容超出长度限制");return;}if(edit_field==0)snprintf(wifi_name,sizeof(wifi_name),"%s",s);else if(edit_field==1)snprintf(wifi_password,sizeof(wifi_password),"%s",s);else snprintf(manual_time,sizeof(manual_time),"%s",s);}show(edit_field==2?TIME:WIFI);}
static void edit(lv_event_t *e){edit_field=(int)(intptr_t)lv_event_get_user_data(e);show(EDITOR);}
static screen_idle_t screen;
bool ui_consume_wake(uint64_t now, bool valid, unsigned fingers){
    return screen_consume(&screen,now,valid,fingers);
}
static bool screen_standby(uint64_t now, nav_phase_t phase, int brightness){
    buddy_state_t buddy;
    buddy_snapshot(&buddy);
    bool navigation=phase==NAV_ACTIVE || phase==NAV_GPS || phase==NAV_OFF_ROUTE;
    bool sleep=screen_should_sleep(&screen,now,buddy.recording,buddy.uploading,navigation);
    if(sleep==screen.asleep)return sleep;

    // CO5300 DISPON/DISPOFF retains panel memory and keeps touch + BLE alive.
    // Commit only on success. A failed wake is retried on the next tick.
    esp_err_t err=device_display_power(!sleep);
    if(err!=ESP_OK){
        ESP_LOGW("panel","Power change failed: %s",esp_err_to_name(err));
        screen.last_use=now;
        return screen.asleep;
    }
    screen.asleep=sleep;
    lv_display_enable_invalidation(lv_display_get_default(),!sleep);
    if(!sleep){
        bsp_display_brightness_set(brightness);
        lv_obj_invalidate(root);
    }
    ESP_LOGI("panel","Display %s",sleep?"off":"on");
    return sleep;
}
static void refresh(lv_timer_t *timer){
    xSemaphoreTake(model_lock,portMAX_DELAY);nav_state_t s=nav_snapshot(&receiver,esp_timer_get_time()/1000);device_settings_t cfg=device_settings;char wifi[80];strcpy(wifi,wifi_status);xSemaphoreGive(model_lock);
    buddy_tick();
    // Keep BLE and audio timeouts running even when no frames are rendered.
    if(screen_standby(esp_timer_get_time()/1000,s.phase,cfg.brightness))return;
    if(page==BUDDY)buddy_refresh();
    if(s.phase==NAV_ACTIVE&&last_phase!=NAV_ACTIVE&&(page==HOME||page==APPS)){last_phase=s.phase;show(NAV);return;}
    time_t epoch=time(NULL);struct tm tm;localtime_r(&epoch,&tm);
    if(page==HOME){if(epoch>1577836800){lv_label_set_text_fmt(clock_hour,"%02d",tm.tm_hour);lv_label_set_text_fmt(clock_minute,"%02d",tm.tm_min);lv_label_set_text_fmt(clock_date,"%d月%d日",tm.tm_mon+1,tm.tm_mday);}else{lv_label_set_text(clock_hour,"--");lv_label_set_text(clock_minute,"--");lv_label_set_text(clock_date,"等待手机同步时间");}}
    if(page==NAV){
        bool live=s.phase==NAV_ACTIVE||s.phase==NAV_ARRIVED;if(!live||s.phase==NAV_ARRIVED)lv_obj_add_flag(nav_arrow,LV_OBJ_FLAG_HIDDEN);else lv_obj_remove_flag(nav_arrow,LV_OBJ_FLAG_HIDDEN);
        const char *title="等待 iPhone";
        if(!cfg.bluetooth)title="蓝牙已关闭";else switch(s.phase){case NAV_ACTIVE:title="";break;case NAV_ARRIVED:title="已到达";break;case NAV_GPS:title="等待精确定位";break;case NAV_OFF_ROUTE:title="正在重新规划";break;case NAV_DISCONNECTED:case NAV_STALE:title="连接已中断";break;case NAV_STOPPED:title="导航已结束";break;default:break;}
        lv_label_set_text(nav_title,title);lv_label_set_text(nav_badge,s.demo?"测试数据 · 非实时导航":"骑行导航");
        if(live&&cfg.bluetooth){
            if(s.phase==NAV_ARRIVED)lv_label_set_text(nav_distance,LV_SYMBOL_OK);
            else if(s.distance_m>=1000)lv_label_set_text_fmt(nav_distance,"%.1f km",s.distance_m/1000);else lv_label_set_text_fmt(nav_distance,"%.0f m",s.distance_m);
            lv_label_set_text(nav_instruction,s.instruction);lv_label_set_text_fmt(nav_meta,"%.0f 分钟 · %.1f 公里",ceil(s.eta_s/60),s.remaining_m/1000);
            switch(s.turn){case TURN_LEFT:lv_line_set_points(nav_arrow,left_points,6);break;case TURN_RIGHT:lv_line_set_points(nav_arrow,right_points,6);break;case TURN_UTURN:lv_line_set_points(nav_arrow,uturn_points,7);break;default:lv_line_set_points(nav_arrow,straight_points,5);break;}
        }else{lv_label_set_text(nav_distance,"");lv_label_set_text(nav_meta,"");lv_label_set_text(nav_instruction,s.phase==NAV_STALE||s.phase==NAV_DISCONNECTED?"请检查手机和蓝牙连接":"在 RoundNav 中选择目的地");}
    }
    if(page==WIFI&&status_label)lv_label_set_text(status_label,wifi);
    if(page==BLUETOOTH&&status_label){
        buddy_state_t buddy;buddy_snapshot(&buddy);
        lv_label_set_text(status_label,!cfg.bluetooth?"蓝牙已关闭":buddy.linked?"已连接 Mac":s.connected?"蓝牙已连接":"等待 Mac 或 iPhone");
    }
    if(s.phase==NAV_ACTIVE&&s.distance_m<=80&&cfg.nav_sounds&&
       (last_phase!=NAV_ACTIVE||strcmp(last_instruction,s.instruction)||last_distance>80))device_audio_update(true);
    last_phase=s.phase;last_distance=s.distance_m;strcpy(last_instruction,s.instruction);
}
static void show(int next){
    if(page==BUDDY)buddy_exit();
    page=next;lv_obj_clean(root);clock_hour=clock_minute=clock_date=nav_title=nav_distance=nav_instruction=nav_meta=nav_badge=nav_arrow=status_label=volume_label=NULL;
    lv_obj_set_style_bg_color(root,lv_color_hex(page==HOME?0x071429:0x050505),0);lv_obj_set_style_bg_grad_color(root,lv_color_hex(0x193e7e),0);lv_obj_set_style_bg_grad_dir(root,page==HOME?LV_GRAD_DIR_HOR:LV_GRAD_DIR_NONE,0);
    device_settings_t cfg;xSemaphoreTake(model_lock,portMAX_DELAY);cfg=device_settings;xSemaphoreGive(model_lock);
    if(page==BUDDY){
        buddy_screen(root,go,HOME);
    }else if(page==HOME){
        clock_date=label(root,"",90,58,286,&ui_font,0xd1ddf0);clock_hour=label(root,"--",80,108,180,&ui_digits,0xf0f4ff);clock_minute=label(root,"--",118,198,180,&ui_digits,0x78aaff);
        lv_obj_t *b=button(root,NULL,284,216,86,86,0x142d55,go,NAV);lv_obj_t *im=lv_image_create(b);lv_image_set_src(im,&app_navigation);lv_image_set_scale(im,166);lv_obj_center(im);
        button(root,"Codex",142,316,182,51,0x2259a4,go,BUDDY);
        button(root,"应用",139,380,85,52,0x17283d,go,APPS);button(root,"设置",234,380,90,52,0x17283d,go,SETTINGS);
    }else if(page==APPS){
        label(root,"应用",145,50,176,&ui_font,0xffffff);
        int positions[]={84,250};const void *images[]={&app_navigation,&app_settings};const char *names[]={"导航","设置"};
        for(int i=0;i<2;i++){lv_obj_t *b=button(root,NULL,positions[i],157,132,132,0x050505,go,i?SETTINGS:NAV);lv_obj_t *im=lv_image_create(b);lv_image_set_src(im,images[i]);lv_obj_center(im);label(root,names[i],positions[i],308,132,&ui_font,0xf0f0f5);}home_bar();
    }else if(page==NAV){
        top("导航",APPS);nav_badge=label(root,"骑行导航",80,99,306,&ui_font,0x8c8c98);nav_title=label(root,"",70,155,326,&ui_font,0xffffff);
        nav_arrow=lv_line_create(root);lv_obj_set_pos(nav_arrow,183,130);lv_obj_set_style_line_width(nav_arrow,9,0);lv_obj_set_style_line_rounded(nav_arrow,true,0);lv_obj_set_style_line_color(nav_arrow,lv_color_hex(0x78aaff),0);
        nav_distance=label(root,"",70,244,326,&lv_font_montserrat_48,0xffffff);nav_instruction=label(root,"",73,307,320,&ui_font,0xe6e6ed);lv_obj_set_height(nav_instruction,58);lv_label_set_long_mode(nav_instruction,LV_LABEL_LONG_SCROLL_CIRCULAR);nav_meta=label(root,"",73,377,320,&ui_font,0x92929d);home_bar();
    }else if(page==SETTINGS){
        top("设置",APPS);lv_obj_t *b=body();row(b,"Wi-Fi",0,WIFI);row(b,"蓝牙",72,BLUETOOTH);row(b,"日期与时间",144,TIME);row(b,"声音",216,SOUND);row(b,"显示亮度",288,DISPLAY);home_bar();
    }else if(page==WIFI){
        top("Wi-Fi",SETTINGS);lv_obj_t *b=body();switch_row(b,"Wi-Fi",0,cfg.wifi,1);button(b,wifi_name[0]?wifi_name:"网络名称",0,75,307,54,0x232329,edit,0);button(b,wifi_password[0]?"密码已填写":"Wi-Fi 密码",0,140,307,54,0x232329,edit,1);button(b,"连接网络",0,207,307,54,0x2676ef,join_wifi,0);status_label=label(b,"",0,275,307,&ui_font,0x92929d);home_bar();
    }else if(page==BLUETOOTH){
        top("蓝牙",SETTINGS);lv_obj_t *b=body();switch_row(b,"蓝牙",0,cfg.bluetooth,2);label(b,"RoundOS",0,101,307,&lv_font_montserrat_24,0xf4f4f8);status_label=label(b,"",0,155,307,&ui_font,0xa0a0ae);label(b,"连接后同步骑行导航和时间",0,214,307,&ui_font,0x747480);home_bar();
    }else if(page==TIME){
        top("日期与时间",SETTINGS);lv_obj_t *b=body();switch_row(b,"自动同步",0,cfg.auto_time,3);button(b,manual_time[0]?manual_time:"输入日期与时间",0,83,307,64,0x232329,edit,2);button(b,"应用手动时间",0,165,307,54,0x2676ef,apply_time,0);status_label=label(b,"中国标准时间 UTC+8",0,240,307,&ui_font,0x92929d);home_bar();
    }else if(page==SOUND){
        top("声音",SETTINGS);lv_obj_t *b=body();volume_label=label(b,"",0,6,307,&lv_font_montserrat_48,0xf1f2f7);lv_label_set_text_fmt(volume_label,"%d%%",cfg.volume);slider(b,86,0,cfg.volume);switch_row(b,"静音",126,cfg.muted,4);switch_row(b,"导航提示音",198,cfg.nav_sounds,5);button(b,"试听提示音",0,275,307,54,0x2676ef,tone,0);status_label=label(b,"",0,346,307,&ui_font,0x92929d);home_bar();
    }else if(page==DISPLAY){
        top("显示亮度",SETTINGS);lv_obj_t *b=body();volume_label=label(b,"",0,36,307,&lv_font_montserrat_48,0xf1f2f7);lv_label_set_text_fmt(volume_label,"%d%%",cfg.brightness);slider(b,141,1,cfg.brightness);home_bar();
    }else if(page==EDITOR){
        top(edit_field==0?"网络名称":edit_field==1?"Wi-Fi 密码":"日期与时间",edit_field==2?TIME:WIFI);
        editor=lv_textarea_create(root);lv_obj_set_pos(editor,77,105);lv_obj_set_size(editor,312,60);lv_textarea_set_one_line(editor,true);lv_obj_set_style_text_font(editor,&ui_font,0);lv_textarea_set_max_length(editor,edit_field==0?32:edit_field==1?63:24);lv_textarea_set_password_mode(editor,edit_field==1);
        lv_textarea_set_text(editor,edit_field==0?wifi_name:edit_field==1?wifi_password:manual_time);
        status_label=label(root,"",77,167,312,&ui_font,0xff7777);
        lv_obj_t *kb=lv_keyboard_create(root);lv_obj_set_pos(kb,65,190);lv_obj_set_size(kb,336,190);lv_keyboard_set_textarea(kb,editor);lv_obj_add_event_cb(kb,editor_done,LV_EVENT_READY,NULL);lv_obj_add_event_cb(kb,editor_done,LV_EVENT_CANCEL,NULL);
    }
    refresh(NULL);
}
void ui_start(void){screen.last_use=esp_timer_get_time()/1000;root=lv_screen_active();lv_obj_set_style_text_font(root,&ui_font,0);lv_obj_remove_flag(root,LV_OBJ_FLAG_SCROLLABLE);strcpy(wifi_name,device_settings.ssid);strcpy(wifi_password,device_settings.password);show(BUDDY);lv_timer_create(refresh,125,NULL);}
