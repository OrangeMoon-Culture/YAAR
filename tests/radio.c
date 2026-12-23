/* Foreground radio manager, controller failures and late callbacks. No radio
 * packets are transmitted. This fake controller accepts only local test data. */
#include "board.h"
#include <string.h>
#include <stdio.h>
#include <sys/types.h>
#include <stdlib.h>
#define BT_UUID_128_ENCODE(part,...) ((part)&255),(((part)>>8)&255),0,0,0,0,0,0,0,0,0,0,0,0,0,0
#define BT_DATA_BYTES(t,...) {t,1,NULL}
#define BT_DATA(t,p,n) {t,n,p}
#define BT_GATT_SERVICE_DEFINE(name,...) int name
#define BT_CONN_CB_DEFINE(name) struct bt_conn_cb name
#define BT_GAP_MS_TO_ADV_INTERVAL(v) ((v)*8/5)
#define BT_GATT_ERR(n) (-(n))
#define K_NO_WAIT 0
#define K_MSGQ_DEFINE(name,sz,n,align) struct q name={.size=sz,.limit=n}
enum {BT_DATA_FLAGS=1,BT_DATA_UUID128_ALL,BT_DATA_NAME_COMPLETE,BT_DATA_SVC_DATA128,
 BT_HCI_ERR_REMOTE_USER_TERM_CONN,BT_ATT_ERR_INVALID_ATTRIBUTE_LEN,BT_ATT_ERR_WRITE_NOT_PERMITTED,
 BT_ATT_ERR_INVALID_OFFSET,BT_ATT_ERR_INSUFFICIENT_RESOURCES};
enum {BT_LE_ADV_OPT_NONE,BT_LE_ADV_OPT_CONN,BT_LE_SCAN_TYPE_PASSIVE,BT_LE_SCAN_OPT_NONE,
      BT_GATT_WRITE_FLAG_CMD=4,BT_GATT_WRITE_FLAG_PREPARE=8,BT_SECURITY_L2=2};
typedef unsigned bt_security_t;
typedef unsigned bt_addr_le_t;
typedef int k_spinlock_key_t;
enum bt_security_err {BT_SECURITY_ERR_SUCCESS,BT_SECURITY_ERR_UNSPECIFIED};
struct bt_conn {unsigned refs;};
struct bt_conn_cb {
 void (*connected)(struct bt_conn *,uint8_t);
 void (*disconnected)(struct bt_conn *,uint8_t);
 void (*security_changed)(struct bt_conn *,bt_security_t,enum bt_security_err);
 void (*recycled)(void);
};
struct bt_data {unsigned type,len;const void *ptr;};
struct bt_le_adv_param {unsigned id,options,interval_min,interval_max;};
struct bt_le_scan_param {unsigned type,options,interval,window;};
struct net_buf_simple {const uint8_t *data;unsigned len;};
struct bt_gatt_attr {unsigned index;};
struct k_spinlock {int held;};
struct q {size_t size,limit,used;uint8_t storage[80][32];};
enum {BT_ID_DEFAULT=0};
typedef void (*listener)(const bt_addr_le_t *,int8_t,uint8_t,struct net_buf_simple *);
static listener scanner;
static struct bt_conn phone;
static uint32_t ms;
static unsigned adv_ticks,scan_ticks,window_ticks,updates;
static bool update_error;
static unsigned start_count,nonces,secured,disconnects,fail_adv_stop,fail_scan_stop;
static bool tx,connectable,fail_scan_start;
struct ep pass;
struct y_device badge;
struct k_sem y_wake;
static struct ep_nvm unused_storage;
uint32_t k_uptime_get_32(void){return ms;}
static void atomic_inc(atomic_t *p){++*p;}
static int k_spin_lock(struct k_spinlock *k){assert(!k->held);k->held=1;return 0;}
static void k_spin_unlock(struct k_spinlock *k,int key){assert(!key&&k->held);k->held=0;}
static int k_msgq_put(struct q *q,const void *p,int wait){
 assert(!wait&&q->limit==80&&q->size<=32);
 if(q->used==q->limit)return -ENOMSG;
 memcpy(q->storage[q->used++],p,q->size);return 0;
}
static int k_msgq_get(struct q *q,void *p,int wait){
 assert(!wait);
 if(!q->used)return -ENOMSG;
 memcpy(p,q->storage[0],q->size);
 memmove(q->storage,q->storage+1,--q->used*sizeof(q->storage[0]));return 0;
}
static size_t k_msgq_num_used_get(struct q *q){return q->used;}
static void k_msgq_purge(struct q *q){q->used=0;}
static struct bt_conn *bt_conn_ref(struct bt_conn *c){c->refs++;return c;}
static void bt_conn_unref(struct bt_conn *c){assert(c->refs);c->refs--;}
static int bt_conn_disconnect(struct bt_conn *c,unsigned reason){
 assert(c==&phone&&reason==BT_HCI_ERR_REMOTE_USER_TERM_CONN);disconnects++;return 0;
}
static int bt_conn_set_security(struct bt_conn *c,unsigned level){
 assert(c==&phone&&c->refs&&level==BT_SECURITY_L2);secured++;return 0;
}
static int bt_gatt_attr_read(struct bt_conn *c,const struct bt_gatt_attr *attr,void *buf,uint16_t n,
                             uint16_t offset,const void *data,size_t size){
 assert(c&&attr&&!offset&&n>=size);memcpy(buf,data,size);return (int)size;
}
static int sys_csrand_get(void *p,size_t n){
 assert(n==16);memset(p,0xAC,n);nonces++;return 0;
}
static int bt_enable(void *arg){assert(!arg);return 0;}
static int bt_le_adv_start(const struct bt_le_adv_param *p,const struct bt_data *ad,size_t n,
                            const struct bt_data *rsp,size_t r){
 assert(!tx&&!scanner&&p->interval_max>p->interval_min&&p->interval_min);
 connectable=p->options==BT_LE_ADV_OPT_CONN;
 if(connectable)assert(n==2&&ad[1].type==BT_DATA_UUID128_ALL&&rsp&&r==1);
 else assert(n==1&&ad[0].len==29&&!rsp&&!r&&ep_profile_id(&pass)!=EP_OFF);
 adv_ticks=p->interval_min;start_count++;tx=true;return 0;
}
static int bt_le_adv_update_data(const struct bt_data *ad,size_t n,void *rsp,size_t r){
 assert(tx&&!connectable&&ad->len==29&&n==1&&!rsp&&!r);updates++;return update_error?-EIO:0;
}
static int bt_le_adv_stop(void){
 if(fail_adv_stop){fail_adv_stop--;return -EIO;}
 tx=connectable=false;return 0;
}
static int bt_le_scan_start(const struct bt_le_scan_param *p,listener fn){
 assert(!scanner&&tx&&!connectable&&p->window<=p->interval);
 if(fail_scan_start)return -ENOMEM;
 scan_ticks=p->interval;window_ticks=p->window;scanner=fn;return 0;
}
static int bt_le_scan_stop(void){
 if(fail_scan_stop){fail_scan_stop--;return -EBUSY;}
 scanner=NULL;return 0;
}

#include "../firmware/app/src/ble.c"

static void poll(unsigned dt){
 ms+=dt;ep_tick(&pass,ms);
 if(pass.actions&EP_W_LINK){pass.actions&=~EP_W_LINK;radio_control();}
 radio_poll();
}
static void button(unsigned b){ep_press(&pass,b);poll(1);}
static void packet(void){
 uint8_t beacon[31]={30,BT_DATA_SVC_DATA128};
 memcpy(beacon+2,discover_uuid,16);beacon[18]=16|EP_BEACON;beacon[20]=123;
 struct net_buf_simple buf={beacon,31};
 received(NULL,-45,0,&buf);
}
static void arrive(void){
 assert(tx&&connectable);tx=connectable=false;
 yaar_callbacks.connected(&phone,0);assert(phone.refs);
}
static void drop(void){
 yaar_callbacks.disconnected(&phone,0);poll(1);assert(!phone.refs&&!pass.connected);
}
static void quiet(void){
 assert(!scanner&&!tx&&!radio_control_active()&&!advertising&&!scanning&&!closing&&current==EP_OFF);
}
static void stop_trials(void){
 unsigned trials=0;
 for(unsigned a=0;a<5;a++)for(unsigned b=0;b<5;b++){
  badge.faults=0;
  struct ep_config c=pass.cfg;c.mode=EP_RADAR;
  assert(ep_configure(&pass,&c));poll(1000);
  assert(accepting&&tx&&scanner);
  packet();assert(sightings.used==1);
  unsigned n=start_count;
  fail_adv_stop=a;fail_scan_stop=b;button(EP_BOTH_LONG);
  assert(!accepting&&!sightings.used&&pass.cfg.mode==EP_PAUSED);
  assert(!!(badge.faults&YF_RADIO)==!!(a||b));
  assert(tx==!!a&&!!scanner==!!b&&closing==!!(a||b));
  packet();assert(!sightings.used);
  button(EP_LEFT_LONG);
  assert(pass.cfg.mode==EP_SOLO);
  for(unsigned i=0;i<6;i++)poll(20);
  quiet();assert(start_count==n&&!pass.count);
  ++trials;
 }
 printf("PASS %u advertising/scanning stop failure combinations, queued and late frames discarded, no profile restart\n",trials);
}
static void windows(void){
 for(unsigned key=0;key<=EP_RIGHT_DOUBLE;key++){
  if(key==EP_RIGHT_LONG||key==EP_BOTH_LONG)continue;
  button(key);quiet();
 }
 assert(pass.cfg.mode==EP_SOLO&&!pass.count);
 button(EP_RIGHT_LONG);assert(connectable);
 poll(89999);assert(connectable);
 poll(1);quiet();
 button(EP_RIGHT_LONG);button(EP_LEFT);quiet();
 button(EP_RIGHT_LONG);button(EP_BOTH_LONG);quiet();
 assert(pass.cfg.mode==EP_PAUSED&&ep_solo_lock(&pass));
 button(EP_RIGHT);quiet();button(EP_BOTH_LONG);quiet();
 for(unsigned i=0;i<2;i++){
  unsigned before=disconnects;
  button(EP_RIGHT_LONG);arrive();
  if(i)poll(90000);else button(EP_LEFT);
  assert(!nonces&&!pass.connected&&disconnects==before+1);
  drop();quiet();
 }
 button(EP_RIGHT_LONG);arrive();poll(1);
 assert(pass.connected&&nonces==1&&secured==1&&phone.refs==1);
 uint8_t hello[20];struct bt_gatt_attr attr={0};
 assert(read_pipe(&phone,&attr,hello,sizeof hello,0)==20&&hello[0]==0x79);
 assert(write_pipe(&phone,&attr,hello,0,0,0)<0);
 poll(30001);assert(stopping);
 drop();quiet();
 puts("PASS solo key lock, explicit 90 s window, cancel, pause, late callback veto, permitted GATT hello, 30 s idle disconnect");
}
static void partial(void){
 pass.actions=0;badge.faults=0;
 struct ep_config c=pass.cfg;c.mode=EP_RADAR;
 assert(ep_configure(&pass,&c));
 fail_scan_start=true;fail_adv_stop=3;poll(1000);
 assert(tx&&!scanner&&closing&&!accepting);
 unsigned n=start_count;poll(5);poll(5);assert(start_count==n&&tx);
 poll(5);assert(!tx);
 fail_scan_start=false;poll(500);assert(tx&&scanner&&start_count==n+1);
 for(unsigned i=0;i<94;i++)packet();
 assert(sightings.used==80);poll(1);
 assert(pass.count==1&&badge.drops==14&&sightings.used==68);
 button(EP_BOTH_LONG);quiet();assert(!sightings.used);
 puts("PASS partial scan setup, stop retries, 80-frame queue limit, bounded drain and purge on local pause");
}
static void group_delay(void){
 struct ep_config cfg=pass.cfg;cfg.mode=EP_TEAM;cfg.team=27;cfg.options|=EP_RELAY;
 assert(ep_configure(&pass,&cfg));poll(1000);
 uint8_t frame[31]={30,BT_DATA_SVC_DATA128};
 memcpy(frame+2,discover_uuid,16);
 uint8_t *p=frame+18;p[0]=16|EP_TEAM;p[1]=77;p[7]=27;p[9]=(3<<4)|EP_PHOTO;p[10]=9;p[12]=77;
 struct net_buf_simple data_in={frame,31};
 received(NULL,-45,0,&data_in);poll(501);assert(!pass.message_visible);
 uint32_t actual=ms;
 received(NULL,-45,0,&data_in);poll(340);
 assert(pass.message_visible&&pass.msg.due==actual+7700&&pass.msg.until==actual+7600);
 assert(pass.team_seen==actual&&pass.forwarding);
 poll(7260);assert(!pass.forwarding&&pass.message_visible);
 poll(3100);assert(!pass.message_visible);
 button(EP_BOTH_LONG);quiet();
 puts("PASS BLE callback time debits 340 ms of foreground delay, stale and late frames cannot extend a photo");
}
static void settle_failures(void){
 struct ep_config c=pass.cfg;c.mode=EP_SYNC;c.effect=EP_HEART;c.options=EP_REDUCE_FLASH;
 for(unsigned mode=0;mode<3;mode++){
  poll(61000);assert(ep_configure(&pass,&c));poll(1);
  assert(tx&&scanner&&accepting&&current==EP_SYNC_WAKE);
  unsigned n=start_count;badge.faults=0;
  fail_scan_stop=2;
  poll(3999);
  assert(scanner&&tx&&!accepting&&start_count==n&&(badge.faults&YF_RADIO));
  packet();assert(!sightings.used);
  poll(40);assert(scanner&&tx&&!accepting&&start_count==n);
  fail_scan_start=true;
  poll(40);assert(!scanner&&!scanning&&tx&&!accepting&&start_count==n);
  fail_scan_start=false;
  if(mode==1){button(EP_BOTH_LONG);quiet();continue;}
  poll(499);assert(!scanner&&tx&&!accepting);
  poll(1);assert(scanner&&tx&&accepting&&start_count==n&&current==EP_SYNC_RX);
  assert(window_ticks==107&&scan_ticks==643);
  if(mode==2){
   fail_scan_stop=1;button(EP_BOTH_LONG);
   assert(closing&&!accepting&&!tx&&scanner);poll(1);quiet();
  }else{button(EP_BOTH_LONG);quiet();}
 }
 puts("PASS listening window switch preserves TX, two stop failures, restart backoff and local cancellation");
}
static void refresh_periods(void){
 struct ep_config c=pass.cfg;c.mode=EP_SYNC;c.effect=EP_BREATHE;c.options=EP_REDUCE_FLASH;
 poll(61000);assert(ep_configure(&pass,&c));poll(1);
 assert(tx&&scanner&&accepting&&current==EP_SYNC_WAKE);
 unsigned resets=start_count,writes=updates;
 poll(37);assert(updates==writes);
 poll(1);assert(updates==++writes);
 assert(ep_get16(data+25)==(pass.phase+1995)%2000);
 for(unsigned t=0;t<200;t++){
  poll(43);assert(updates==++writes&&adv_ticks==256&&start_count==resets);
  if(t==0)assert(ep_get16(data+25)==(pass.phase+1996)%2000);
  if(t>=10)assert(ep_get16(data+25)==(pass.phase+1997)%2000);
 }
 assert(current==EP_SYNC_RX);
 poll(80);assert(ep_get16(data+25)!=(pass.phase+16)%2000);
 for(unsigned t=0;t<70;t++)poll(80);
 assert(ep_get16(data+25)==(pass.phase+16)%2000);
 poll(97);assert(ep_get16(data+25)==pass.phase);
 badge.faults=0;update_error=true;poll(42);
 assert(!scanner&&!tx&&(badge.faults&YF_RADIO)&&current==EP_OFF);
 update_error=false;poll(500);
 assert(scanner&&tx&&current==EP_SYNC_RX&&start_count==resets+1);
 button(EP_LEFT);assert(current==EP_PASSIVE&&!scanner&&tx);
 writes=updates;
 for(unsigned t=0;t<100;t++)poll(65);
 assert(updates==writes&&ep_get16(data+25)==0);
 button(EP_BOTH_LONG);quiet();
 puts("PASS sync PDU refresh at 38 ms, 200 battery loops, slow and stalled hosts, update failure, stable solid");
}
static void receipt_periods(void){
 struct ep_config cfg=pass.cfg;cfg.mode=EP_RADAR;
 assert(ep_configure(&pass,&cfg));poll(1000);
 assert(current==EP_NORMAL&&adv_ticks==288&&scan_ticks==428&&window_ticks==107);
 pass.confirmed=pass.fast_reply=true;pass.touched_at=ms;
 unsigned n=start_count;poll(1);
 assert(current==EP_NORMAL&&adv_ticks==160&&scan_ticks==428&&window_ticks==107&&start_count==n+1);
 poll(5698);assert(start_count==n+1);
 fail_adv_stop=1;poll(1);assert(closing&&!accepting);
 poll(1);assert(adv_ticks==288&&start_count==n+2&&scanner);
 pass.confirmed=pass.fast_reply=true;pass.touched_at=ms;poll(1);
 assert(adv_ticks==160);
 ep_battery(&pass,3480,false);poll(1);assert(adv_ticks==288);
 ep_battery(&pass,3850,false);poll(1);assert(adv_ticks==288);
 button(EP_BOTH_LONG);quiet();
 cfg.mode=EP_TEAM;cfg.team=27;
 assert(ep_configure(&pass,&cfg));poll(1000);
 assert(adv_ticks==192&&scan_ticks==340&&window_ticks==158);
 cfg.mode=EP_SYNC;cfg.effect=EP_HEART;
 assert(ep_configure(&pass,&cfg));poll(1000);
 assert(adv_ticks==256&&scan_ticks==160&&window_ticks==116);
 unsigned seen_start=start_count;
 poll(2999);assert(start_count==seen_start&&current==EP_SYNC_WAKE);
 poll(1);assert(current==EP_SYNC_RX&&start_count==seen_start);
 assert(adv_ticks==256&&scan_ticks==643&&window_ticks==107);
 button(EP_BOTH_LONG);quiet();
 puts("PASS radar receipt keeps RX, 4 s sync acquisition keeps TX, stop retry, no battery bounce restart");
}
static void invitations(void){
 struct ep_config cfg=pass.cfg;cfg.mode=EP_RADAR;cfg.options|=EP_AUTO;
 pass.policy=EP_HAND;assert(ep_configure(&pass,&cfg));poll(1200);
 quiet();button(EP_LEFT_LONG);quiet();button(EP_RIGHT);quiet();
 unsigned n=start_count,rx=pass.count;
 for(unsigned i=0;i<30;i++)poll(1000);
 assert(start_count==n);
 for(unsigned i=0;i<5;i++){
  badge.faults=0;
  button(EP_LEFT);assert(current==EP_BURST&&tx&&scanner&&accepting&&!connectable);
  packet();assert(sightings.used==1);
  fail_adv_stop=i;fail_scan_stop=4-i;
  button(i%2?EP_LEFT:EP_RIGHT);
  assert(!accepting&&radio_stopping()&&!sightings.used&&(badge.faults&YF_RADIO));
  packet();assert(!sightings.used);
  for(unsigned j=0;j<4;j++)poll(15);
  quiet();assert(!pass.armed&&pass.count==rx&&start_count==++n);
 }
 button(EP_LEFT);poll(14998);assert(current==EP_BURST);poll(1);quiet();
 button(EP_RIGHT_LONG);assert(tx&&connectable);poll(90000);quiet();
 button(EP_RIGHT_LONG);arrive();unsigned count=nonces;button(EP_RIGHT);
 assert(!pass.connected&&nonces==count);drop();quiet();
 button(EP_RIGHT_LONG);arrive();poll(1);assert(pass.connected&&nonces==count+1);
 drop();quiet();button(EP_BOTH_LONG);quiet();button(EP_BOTH_LONG);quiet();
 assert(ep_hand_lock(&pass)&&pass.cfg.mode==EP_RADAR);
 puts("PASS hand-only idle, 5 stop retry combinations, purged sightings, invitation and maintenance expiry, late/accepted connection");
}
int main(void){
 ms=UINT32_MAX-70000u;
 ep_init(&pass,(uint8_t[]){1,2,3,4,5,6},ms,1,true);
 badge.s=&pass;badge.ready=true;badge.model=YAAR_MODEL;badge.n=&unused_storage;
 assert(!radio_init());
 stop_trials();windows();partial();receipt_periods();group_delay();settle_failures();refresh_periods();invitations();
 return 0;
}
