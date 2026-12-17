#include "device.h"
#include "esp_timer.h"
#include "esp_log.h"
#include "esp_system.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "host/ble_hs.h"
#include "buddy.h"
#include "buddy_wire.h"
#include "host/util/util.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

static const ble_uuid128_t service_uuid=BLE_UUID128_INIT(0x0c,0x75,0x2e,0xa3,0xb5,0x43,0x33,0xa1,0x8e,0x4d,0x7e,0x6a,0x00,0xe0,0x94,0x7a);
static const ble_uuid128_t write_uuid=BLE_UUID128_INIT(0x0c,0x75,0x2e,0xa3,0xb5,0x43,0x33,0xa1,0x8e,0x4d,0x7e,0x6a,0x01,0xe0,0x94,0x7a);
static const ble_uuid128_t status_uuid=BLE_UUID128_INIT(0x0c,0x75,0x2e,0xa3,0xb5,0x43,0x33,0xa1,0x8e,0x4d,0x7e,0x6a,0x02,0xe0,0x94,0x7a);
static uint8_t address_type;
static uint16_t connection=BLE_HS_CONN_HANDLE_NONE;
static bool synced;
static struct ble_npl_event toggle_event;
void ble_store_config_init(void);
static void advertise(void);
static int access_cb(uint16_t conn,uint16_t attr,struct ble_gatt_access_ctxt *ctxt,void *arg){
    if(ctxt->op==BLE_GATT_ACCESS_OP_WRITE_CHR){
        uint8_t data[512];uint16_t length=0;if(OS_MBUF_PKTLEN(ctxt->om)>sizeof(data))return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
        if(ble_hs_mbuf_to_flat(ctxt->om,data,sizeof(data),&length))return BLE_ATT_ERR_UNLIKELY;
        xSemaphoreTake(model_lock,portMAX_DELAY);int64_t old_epoch=receiver.state.time_epoch;
        int n=nav_feed(&receiver,data,length,esp_timer_get_time()/1000);
        nav_state_t snapshot=nav_snapshot(&receiver,esp_timer_get_time()/1000);
        bool apply_time=device_settings.auto_time&&snapshot.time_epoch!=old_epoch&&snapshot.time_epoch>0;xSemaphoreGive(model_lock);
        if(apply_time)device_set_time(snapshot.time_epoch);
        if(n>0)ESP_LOGI("nav","accepted seq=%" PRId64 " phase=%s demo=%d",snapshot.seq,nav_phase_name(snapshot.phase),snapshot.demo);
        return n<0?BLE_ATT_ERR_VALUE_NOT_ALLOWED:0;
    }
    if(ctxt->op==BLE_GATT_ACCESS_OP_READ_CHR){
        char value[300];xSemaphoreTake(model_lock,portMAX_DELAY);nav_state_t s=nav_snapshot(&receiver,esp_timer_get_time()/1000);int volume=device_settings.volume;bool muted=device_settings.muted;xSemaphoreGive(model_lock);
        int n=snprintf(value,sizeof(value),"{\"build\":\"0.9.0\",\"phase\":\"%s\",\"seq\":%" PRId64 ",\"demo\":%s,\"distance_m\":%.0f,\"volume\":%d,\"muted\":%s,\"audio\":%s,\"heap\":%lu}",nav_phase_name(s.phase),s.seq,s.demo?"true":"false",s.distance_m,volume,muted?"true":"false",audio_ready?"true":"false",(unsigned long)esp_get_free_heap_size());
        return os_mbuf_append(ctxt->om,value,n)?BLE_ATT_ERR_INSUFFICIENT_RES:0;
    }return BLE_ATT_ERR_UNLIKELY;
}
static const struct ble_gatt_svc_def services[]={
    {.type=BLE_GATT_SVC_TYPE_PRIMARY,.uuid=&service_uuid.u,.characteristics=(struct ble_gatt_chr_def[]){
        {.uuid=&write_uuid.u,.access_cb=access_cb,.flags=BLE_GATT_CHR_F_WRITE|BLE_GATT_CHR_F_WRITE_ENC},
        {.uuid=&status_uuid.u,.access_cb=access_cb,.flags=BLE_GATT_CHR_F_READ|BLE_GATT_CHR_F_READ_ENC},{0}}},{0}};
static bool bluetooth_enabled(void){
    xSemaphoreTake(model_lock,portMAX_DELAY);
    bool on=device_settings.bluetooth;
    xSemaphoreGive(model_lock);
    return on;
}
static int gap_event(struct ble_gap_event *event,void *arg){
    switch(event->type){
        case BLE_GAP_EVENT_CONNECT:
            if(event->connect.status==0&&!bluetooth_enabled()){
                ble_gap_terminate(event->connect.conn_handle,BLE_ERR_REM_USER_CONN_TERM);
                break;
            }
            if(event->connect.status==0){connection=event->connect.conn_handle;buddy_connected(connection);xSemaphoreTake(model_lock,portMAX_DELAY);nav_connect(&receiver);xSemaphoreGive(model_lock);ESP_LOGI("ble","Connected; security=%d",ble_gap_security_initiate(connection));}
            else {advertise();}
            break;
        case BLE_GAP_EVENT_SUBSCRIBE:buddy_subscribe(event->subscribe.attr_handle,event->subscribe.cur_notify);break;
        case BLE_GAP_EVENT_DISCONNECT:
            buddy_offline();
            connection=BLE_HS_CONN_HANDLE_NONE;xSemaphoreTake(model_lock,portMAX_DELAY);nav_disconnect(&receiver);xSemaphoreGive(model_lock);ESP_LOGI("ble","Disconnected");advertise();break;
        case BLE_GAP_EVENT_ADV_COMPLETE:advertise();break;
        case BLE_GAP_EVENT_REPEAT_PAIRING:return BLE_GAP_REPEAT_PAIRING_IGNORE;
        case BLE_GAP_EVENT_ENC_CHANGE:ESP_LOGI("ble","Encryption status=%d",event->enc_change.status);break;
        default:break;
    }return 0;
}
static void advertise(void){
    if(!synced||!bluetooth_enabled()||connection!=BLE_HS_CONN_HANDLE_NONE||ble_gap_adv_active())return;
    struct ble_hs_adv_fields fields={0};fields.flags=BLE_HS_ADV_F_DISC_GEN|BLE_HS_ADV_F_BREDR_UNSUP;
    fields.uuids128=(ble_uuid128_t *)&service_uuid;fields.num_uuids128=1;fields.uuids128_is_complete=0;
    fields.name=(uint8_t *)"RoundOS";fields.name_len=7;fields.name_is_complete=1;
    int err=ble_gap_adv_set_fields(&fields);if(err){ESP_LOGE("ble","adv fields=%d",err);return;}
    struct ble_hs_adv_fields scan={0};
    scan.uuids128=(ble_uuid128_t *)&buddy_uuid;scan.num_uuids128=1;
    scan.uuids128_is_complete=0;ble_gap_adv_rsp_set_fields(&scan);
    struct ble_gap_adv_params params={.conn_mode=BLE_GAP_CONN_MODE_UND,.disc_mode=BLE_GAP_DISC_MODE_GEN};
    err=ble_gap_adv_start(address_type,NULL,BLE_HS_FOREVER,&params,gap_event,NULL);ESP_LOGI("ble","Advertising=%d",err);
}
static void apply_toggle(struct ble_npl_event *event){
    xSemaphoreTake(model_lock,portMAX_DELAY);bool on=device_settings.bluetooth;xSemaphoreGive(model_lock);
    if(on)advertise();else{ble_gap_adv_stop();if(connection!=BLE_HS_CONN_HANDLE_NONE)ble_gap_terminate(connection,BLE_ERR_REM_USER_CONN_TERM);xSemaphoreTake(model_lock,portMAX_DELAY);nav_disconnect(&receiver);xSemaphoreGive(model_lock);}
}
void ble_link_enable(bool on){
    xSemaphoreTake(model_lock,portMAX_DELAY);device_settings.bluetooth=on;xSemaphoreGive(model_lock);
    ble_npl_eventq_put(nimble_port_get_dflt_eventq(),&toggle_event);device_save();
}
static void on_sync(void){ble_hs_util_ensure_addr(0);ble_hs_id_infer_auto(0,&address_type);synced=true;advertise();}
static void on_reset(int reason){buddy_offline();synced=false;connection=BLE_HS_CONN_HANDLE_NONE;xSemaphoreTake(model_lock,portMAX_DELAY);nav_disconnect(&receiver);xSemaphoreGive(model_lock);ESP_LOGW("ble","Reset %d",reason);}
static void host_task(void *arg){nimble_port_run();nimble_port_freertos_deinit();}
void ble_link_init(void){
    ESP_ERROR_CHECK(nimble_port_init());ble_npl_event_init(&toggle_event,apply_toggle,NULL);ble_svc_gap_init();ble_svc_gatt_init();
    ble_hs_cfg.sync_cb=on_sync;ble_hs_cfg.reset_cb=on_reset;ble_hs_cfg.store_status_cb=ble_store_util_status_rr;
    ble_hs_cfg.sm_io_cap=BLE_HS_IO_NO_INPUT_OUTPUT;ble_hs_cfg.sm_bonding=1;ble_hs_cfg.sm_sc=1;
    ble_hs_cfg.sm_our_key_dist=BLE_SM_PAIR_KEY_DIST_ENC|BLE_SM_PAIR_KEY_DIST_ID;ble_hs_cfg.sm_their_key_dist=ble_hs_cfg.sm_our_key_dist;
    assert(ble_gatts_count_cfg(services)==0);assert(ble_gatts_add_svcs(services)==0);buddy_service_init();ble_svc_gap_device_name_set("RoundOS");ble_store_config_init();nimble_port_freertos_init(host_task);
}
