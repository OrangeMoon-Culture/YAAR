#include "board.h"
#include <string.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/hci.h>
#include <zephyr/random/random.h>
#include <zephyr/sys/atomic.h>

#define UUID_BYTES(part) BT_UUID_128_ENCODE(part,0x6497,0x4a4c,0x8f17,0x2d452fd4db7b)
#define CONTROL_ID BT_UUID_DECLARE_128(UUID_BYTES(0x56934110))
#define PIPE_ID BT_UUID_DECLARE_128(UUID_BYTES(0x56934111))
static const uint8_t discover_uuid[16]={UUID_BYTES(0x56934100)};
static const uint8_t control_uuid[16]={UUID_BYTES(0x56934110)};
static const struct bt_data ctrl_ad[]={
 BT_DATA_BYTES(BT_DATA_FLAGS,BT_LE_AD_GENERAL|BT_LE_AD_NO_BREDR),
 BT_DATA(BT_DATA_UUID128_ALL,control_uuid,sizeof control_uuid),
};
static const struct bt_data scan_rsp[]={BT_DATA(BT_DATA_NAME_COMPLETE,YAAR_LABEL,sizeof(YAAR_LABEL)-1)};
struct sighting { uint32_t at; uint8_t p[EP_LEN]; int8_t db; };
K_MSGQ_DEFINE(sightings,sizeof(struct sighting),80,4);
static atomic_t discarded,security_error,accepting;
static uint8_t data[16+EP_LEN]={UUID_BYTES(0x56934100)};
static const struct bt_data beacon_ad[]={BT_DATA(BT_DATA_SVC_DATA128,data,sizeof data)};
BUILD_ASSERT(sizeof data+2==31);

static struct {
 struct k_spinlock lock;
 struct bt_conn *conn;
 bool dropped,busy,unread;
 uint8_t request[YAAR_RX],reply[YAAR_TX];
 uint16_t written,length;
} pipe;
static bool ready,controlling,advertising,scanning,attempted,stopping,closing;
static unsigned current,active_ms;
static uint32_t control_at,activity,last_ad,last_try,reboot_at;
static struct ep_cadence cadence;

static void connected(struct bt_conn *conn,uint8_t err){
 if(err){atomic_set(&security_error,1);k_sem_give(&y_wake);return;}
 k_spinlock_key_t lk=k_spin_lock(&pipe.lock);
 if(pipe.conn){
  k_spin_unlock(&pipe.lock,lk);
  (void)bt_conn_disconnect(conn,BT_HCI_ERR_REMOTE_USER_TERM_CONN);
  return;
 }
 pipe.conn=bt_conn_ref(conn);
 pipe.busy=true;pipe.unread=false;pipe.dropped=false;
 pipe.length=pipe.written=0;
 k_spin_unlock(&pipe.lock,lk);
 k_sem_give(&y_wake);
}
static void disconnected(struct bt_conn *conn,uint8_t reason){
 ARG_UNUSED(reason);
 k_spinlock_key_t lk=k_spin_lock(&pipe.lock);
 if(conn==pipe.conn)pipe.dropped=true;
 k_spin_unlock(&pipe.lock,lk);
 k_sem_give(&y_wake);
}
static void encrypted(struct bt_conn *conn,bt_security_t level,enum bt_security_err err){
 ARG_UNUSED(conn);
 if(err||level<BT_SECURITY_L2)atomic_set(&security_error,1);
 k_sem_give(&y_wake);
}
static void recycled(void){k_sem_give(&y_wake);}
BT_CONN_CB_DEFINE(yaar_callbacks)={.connected=connected,.disconnected=disconnected,
                                   .security_changed=encrypted,.recycled=recycled};

static ssize_t read_pipe(struct bt_conn *conn,const struct bt_gatt_attr *attr,
                         void *buf,uint16_t len,uint16_t offset){
 uint8_t tmp[YAAR_TX]={0};
 uint16_t n=1;
 k_spinlock_key_t lk=k_spin_lock(&pipe.lock);
 if(conn==pipe.conn&&!pipe.busy&&pipe.length&&!pipe.dropped){
  n=pipe.length;memcpy(tmp,pipe.reply,n);
  if(offset<n&&(unsigned)offset+len>=n)pipe.unread=false;
 }
 k_spin_unlock(&pipe.lock,lk);
 return bt_gatt_attr_read(conn,attr,buf,len,offset,tmp,n);
}
static ssize_t write_pipe(struct bt_conn *conn,const struct bt_gatt_attr *attr,const void *buf,
                          uint16_t len,uint16_t offset,uint8_t flags){
 ARG_UNUSED(attr);
 if(!len||offset+len>YAAR_RX)return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
 if(flags&BT_GATT_WRITE_FLAG_CMD)return BT_GATT_ERR(BT_ATT_ERR_WRITE_NOT_PERMITTED);
 if(flags&BT_GATT_WRITE_FLAG_PREPARE)return 0;
 if(offset)return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
 k_spinlock_key_t lk=k_spin_lock(&pipe.lock);
 if(conn!=pipe.conn||pipe.dropped||pipe.busy||pipe.unread||!pipe.length){
  k_spin_unlock(&pipe.lock,lk);return BT_GATT_ERR(BT_ATT_ERR_INSUFFICIENT_RESOURCES);
 }
 pipe.busy=true;pipe.written=len;
 memcpy(pipe.request,buf,len);
 k_spin_unlock(&pipe.lock,lk);
 k_sem_give(&y_wake);
 return len;
}
BT_GATT_SERVICE_DEFINE(control_service,
 BT_GATT_PRIMARY_SERVICE(CONTROL_ID),
 BT_GATT_CHARACTERISTIC(PIPE_ID,BT_GATT_CHRC_READ|BT_GATT_CHRC_WRITE,
   BT_GATT_PERM_READ_ENCRYPT|BT_GATT_PERM_WRITE_ENCRYPT|BT_GATT_PERM_PREPARE_WRITE,
   read_pipe,write_pipe,NULL)
);

static void received(const bt_addr_le_t *addr,int8_t db,uint8_t type,struct net_buf_simple *buf){
 ARG_UNUSED(addr);ARG_UNUSED(type);
 if(!atomic_get(&accepting))return;
 const uint8_t *f=buf->data;
 if(buf->len!=31||f[0]!=30||f[1]!=BT_DATA_SVC_DATA128||memcmp(f+2,discover_uuid,16)||
    (f[18]>>4)!=EP_VERSION||db< -100||db>10)return;
 struct sighting sight={.at=k_uptime_get_32(),.db=db};
 memcpy(sight.p,f+18,EP_LEN);
 if(k_msgq_put(&sightings,&sight,K_NO_WAIT))atomic_inc(&discarded);
 k_sem_give(&y_wake);
}
static void publish(const uint8_t *p,size_t size){
 k_spinlock_key_t lk=k_spin_lock(&pipe.lock);
 memcpy(pipe.reply,p,size);pipe.length=(uint16_t)size;pipe.busy=false;pipe.unread=true;
 k_spin_unlock(&pipe.lock,lk);
}
/* Main thread owns badge, pass and all flash operations. The host RX thread
 * never waits for a flash page or display operation. One command in flight. */
static bool service(uint32_t now){
 uint8_t req[YAAR_RX],reply[YAAR_TX];
 unsigned n=0;
 k_spinlock_key_t lk=k_spin_lock(&pipe.lock);
 struct bt_conn *conn=pipe.conn;
 bool drop=pipe.dropped;
 if(conn&&drop){
  pipe.conn=NULL;pipe.dropped=false;pipe.length=pipe.written=0;
  memset(pipe.request,0,sizeof pipe.request);memset(pipe.reply,0,sizeof pipe.reply);
 }else if(conn&&pipe.written){
  n=pipe.written;memcpy(req,pipe.request,n);pipe.written=0;
 }
 k_spin_unlock(&pipe.lock,lk);
 bool error=atomic_set(&security_error,0)!=0;
 if(!conn){
  if(error&&current==EP_CONTROL)closing=true;
  return false;
 }
 bool consent=controlling&&current==EP_CONTROL;
 if(current==EP_CONTROL){advertising=false;current=EP_OFF;}
 controlling=false;
 if(drop){
  if(pass.connected)y_close(&badge);
  bt_conn_unref(conn);stopping=false;attempted=false;
  return false;
 }
 /* A late callback after timeout or a local cancellation cannot open a
  * configuration session. Do not consume a nonce or process a command. */
 if(!pass.connected&&!consent){
  if(!stopping){
   int rc=bt_conn_disconnect(conn,BT_HCI_ERR_REMOTE_USER_TERM_CONN);
   if(!rc||rc==-ENOTCONN)stopping=true;
  }
  return true;
 }
 if(!pass.connected&&!stopping){
  uint8_t nonce[16]={0};
  if(sys_csrand_get(nonce,sizeof nonce)){badge.faults|=YF_KEY;error=true;}
  if(!error){
   y_open(&badge,nonce,reply);
   if(!badge.closed)publish(reply,20);
   activity=now;
   int rc=bt_conn_set_security(conn,BT_SECURITY_L2);
   if(rc&&rc!=-EBUSY&&rc!=-EALREADY)error=true;
  }
 }else if(n&&!stopping){
  size_t size=y_handle(&badge,req,n,reply);
  publish(reply,size);
  activity=k_uptime_get_32();
  if(badge.reboot&&!reboot_at)reboot_at=activity;
 }
 if(!stopping&&(error||badge.closed||pass.asleep||
     k_uptime_get_32()-activity>(badge.authenticated?180000u:30000u))){
  int rc=bt_conn_disconnect(conn,BT_HCI_ERR_REMOTE_USER_TERM_CONN);
  if(rc==0||rc==-ENOTCONN)stopping=true;
 }
 return true;
}

static bool stop_adv(void){
 atomic_set(&accepting,0);
 /* Failure is not an acknowledgement. Retry the outstanding controller
  * operation before considering any new role, even if EP_OFF was selected. */
 if(advertising&&!bt_le_adv_stop())advertising=false;
 if(scanning&&!bt_le_scan_stop())scanning=false;
 k_msgq_purge(&sightings);
 if(advertising||scanning){
  if(!closing)k_sem_give(&y_wake);
  closing=true;badge.faults|=YF_RADIO;
  return false;
 }
 closing=false;current=EP_OFF;
 return true;
}
static int start_scan(unsigned next){
 const struct ep_profile *p=&ep_profiles[next];
 const struct bt_le_scan_param param={.type=BT_LE_SCAN_TYPE_PASSIVE,.options=BT_LE_SCAN_OPT_NONE,
                                      .interval=p->interval,.window=p->window};
 int rc=bt_le_scan_start(&param,received);
 if(!rc){scanning=true;atomic_set(&accepting,1);}
 return rc;
}
/* At the end of the sync acquisition window only the scan parameters change.
 * Preserve TX, PDU refresh and valid samples already queued. A failed stop
 * never authorizes a second start. Re-enter the full stop path on mode change. */
static void settle_sync(unsigned next,uint32_t now){
 atomic_set(&accepting,0);
 if(scanning){
  if(bt_le_scan_stop()){
   badge.faults|=YF_RADIO;return;
  }
  scanning=false;
 }
 if(attempted&&now-last_try<500)return;
 int rc=start_scan(next);
 attempted=rc!=0;last_try=now;
 if(rc)badge.faults|=YF_RADIO;
 else current=next;
}
static int start_adv(unsigned next){
 const struct ep_profile *p=&ep_profiles[next];
 unsigned period=ep_advert_ms(&pass,next);
 const uint16_t units=BT_GAP_MS_TO_ADV_INTERVAL(period);
 const struct bt_le_adv_param adv={
  .id=BT_ID_DEFAULT,.options=next==EP_CONTROL?BT_LE_ADV_OPT_CONN:BT_LE_ADV_OPT_NONE,
  .interval_min=units,.interval_max=units+8,
 };
 int rc;
 if(next==EP_CONTROL){
  rc=bt_le_adv_start(&adv,ctrl_ad,ARRAY_SIZE(ctrl_ad),scan_rsp,ARRAY_SIZE(scan_rsp));
 }else{
  if(!ep_make(&pass,data+16))return -EINVAL;
  rc=bt_le_adv_start(&adv,beacon_ad,ARRAY_SIZE(beacon_ad),NULL,0);
 }
 if(rc)return rc;
 advertising=true;
 if(p->window){
  rc=start_scan(next);
  if(rc){stop_adv();return rc;}
 }
 memset(&cadence,0,sizeof cadence);
 current=next;active_ms=period;last_ad=k_uptime_get_32();return 0;
}
int radio_init(void){
 ready=bt_enable(NULL)==0;
 return ready?0:-EIO;
}
void radio_control(void){
 if(!pass.connected&&badge.ready&&!pass.asleep){
  controlling=true;control_at=k_uptime_get_32();attempted=false;
 }
}
bool radio_control_active(void){return controlling;}
bool radio_stopping(void){return closing;}
void radio_poll(void){
 if(!ready)return;
 uint32_t now=k_uptime_get_32();
 ep_tick(&pass,now); /* Account for power / NVM delay before a request or disconnect. */
 if(pass.actions&EP_W_CANCEL){
  pass.actions&=~EP_W_CANCEL;
  controlling=false;
 }
 if(pass.asleep||now-control_at>=90000u)controlling=false;
 if(service(now))return;
 unsigned next=controlling?EP_CONTROL:ep_profile_id(&pass);
 if(!closing&&advertising&&current==EP_SYNC_WAKE&&next==EP_SYNC_RX&&
    active_ms==ep_advert_ms(&pass,next)){
  settle_sync(next,now);
 }else if(next!=current||closing||(next!=EP_OFF&&active_ms!=ep_advert_ms(&pass,next))||
          (next!=EP_OFF&&ep_profiles[next].window&&!scanning)){
  if(!stop_adv())return;
  if(next==EP_OFF)return;
  if(attempted&&now-last_try<500)return;
  int rc=start_adv(next);
  attempted=rc!=0;last_try=now;
  if(rc&&rc!=-ENOMEM&&rc!=-EAGAIN)badge.faults|=YF_RADIO;
 }
 if(current==EP_OFF||current==EP_CONTROL)return;
 struct sighting sight;
 for(unsigned i=0;i<12&&!k_msgq_get(&sightings,&sight,K_NO_WAIT);i++){
  uint32_t time=k_uptime_get_32();
  if(time-sight.at>EP_QUEUE_MS){atomic_inc(&discarded);continue;}
  ep_tick(&pass,time);
  ep_receive_at(&pass,sight.p,sizeof sight.p,sight.db,sight.at);
 }
 if(k_msgq_num_used_get(&sightings))k_sem_give(&y_wake);
 unsigned lost=(unsigned)atomic_set(&discarded,0);
 if(lost){badge.drops+=lost;badge.faults|=YF_OVERRUN;}
 /* Dynamic lights already render at 40 ms intervals. The 45 ms gate
  * otherwise skips every other refresh on an idle battery-powered board.
  * This does not change the over-the-air advertising interval. */
 bool rhythm=current==EP_SYNC_RX||current==EP_SYNC_WAKE;
 uint32_t stamp=k_uptime_get_32(),elapsed=stamp-last_ad;
 if(elapsed<(rhythm?EP_SYNC_REFRESH_MS:45u))return;
 ep_tick(&pass,stamp);
 uint8_t frame[EP_LEN];
 unsigned estimate=rhythm?ep_period(&cadence,elapsed):0;
 if(ep_make_after(&pass,frame,estimate)&&memcmp(frame,data+16,EP_LEN)){
  memcpy(data+16,frame,EP_LEN);
  if(bt_le_adv_update_data(beacon_ad,ARRAY_SIZE(beacon_ad),NULL,0)){
   badge.faults|=YF_RADIO;stop_adv();
  }
 }
 last_ad=k_uptime_get_32();
}
bool radio_reboot(void){
 return badge.reboot&&k_uptime_get_32()-reboot_at>=2000;
}
void radio_off(void){
 if(ready)stop_adv();
 controlling=false;
}
