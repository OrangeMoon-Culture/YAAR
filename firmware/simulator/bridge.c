/* Browser bench, never compiled into a physical board.
 * Device 0 has the complete control protocol and NOR journal. Devices 1..3
 * share the radio/LED engine in volatile memory. Link RSSI is an input, not range.
 */
#include "link.h"
#include "controls.h"
#include <tinycrypt/hmac.h>
#include <string.h>
#define N 4
#define EXPORT(name) __attribute__((export_name(#name)))
static struct ep nodes[N];
static struct y_device control;
static struct ep_log journal;
static struct y_buttons keys[N];
static struct y_pack packs[N];
static bool thermal[N];
static uint32_t battery_at[N];
static uint8_t nor[EP_STORAGE_SIZE],io[512],reply[YAAR_TX];
static uint32_t flash_rev,window_at,last_tx[N];
static bool window;
static int rssi[N][N];
static const uint8_t test_key[16]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16};
static int put(void *ctx,uint32_t off,const void *buf,size_t n){
 (void)ctx;
 if(off>sizeof nor||n>sizeof nor-off)return -1;
 for(size_t i=0;i<n;i++)nor[off+i]&=((const uint8_t *)buf)[i];
 flash_rev++;return 0;
}
static int erase(void *ctx,uint32_t off,size_t n){
 (void)ctx;
 if(off>sizeof nor||n>sizeof nor-off)return -1;
 memset(nor+off,255,n);flash_rev++;return 0;
}
static int hmac256(const uint8_t *key,size_t n,const uint8_t *data,size_t bytes,uint8_t out[32]){
 struct tc_hmac_state_struct state;
 return tc_hmac_set_key(&state,key,n)&&tc_hmac_init(&state)&&tc_hmac_update(&state,data,bytes)&&
        tc_hmac_final(out,32,&state)?0:-1;
}
static struct ep_nvm nvm={nor,NULL,put,erase};
EXPORT(buffer) uint8_t *sim_buffer(void){return io;}
EXPORT(nv) uint8_t *sim_nv(void){return nor;}
EXPORT(nv_size) unsigned nv_size(void){return EP_STORAGE_SIZE;}
EXPORT(revision) unsigned revision(void){return flash_rev;}
EXPORT(boot) int sim_boot(unsigned model,unsigned resume,uint32_t epoch,uint32_t generation){
 if(model<1||model>2)return -1;
 if(!resume)memset(nor,255,sizeof nor);
 window=false;flash_rev=0;
 for(unsigned i=0;i<N;i++){
  uint8_t id[6]={0xee,0x10,0x01,0x02,0x00,(uint8_t)(i+1)};
  ep_init(&nodes[i],id,0,generation,true);
  ep_clock(&nodes[i],epoch);
  y_keys_init(&keys[i],0,0);
  last_tx[i]=0;thermal[i]=true;battery_at[i]=0;packs[i]=(struct y_pack){0};
  for(unsigned j=0;j<N;j++)rssi[i][j]=-127;
 }
 struct ep *s=&nodes[0];
 struct y_port port={.mac=hmac256};
 y_init(&control,s,&nvm,port,(uint8_t)model,test_key);
 if(ep_mount(&journal,nvm,s))return -1;
 if(resume){
  if(y_restore(&control))return -1;
 }else{
  for(unsigned i=0;i<16;i++)control.salt[i]=(uint8_t)(16+i);
  if(model==2)control.salt[15]=32;
  s->cfg.mode=EP_RADAR;s->cfg.brightness=142;s->cfg.color=1;s->pending=s->cfg;
  if(y_persist(&control))return -1;
 }
 return y_rotate(&control)<0?-1:0;
}
static void actions(unsigned i){
 struct ep *s=&nodes[i];
 if(!i){
  if(s->actions&EP_W_LINK){window=true;window_at=s->now;}
  if(s->actions&EP_W_PAGE){
   if(control.panel&&(control.cards&(1<<s->page))){
    control.screen=ep_high_load(s)&&s->battery>=3750?Y_DONE:Y_NEED_POWER;
    s->actions|=EP_W_SAVE;
   }else if(!s->connected)s->page^=1;
  }
  if((s->actions&EP_W_SAVE)&&!s->connected)y_persist(&control);
 }
 s->actions=0;
}
EXPORT(link) void sim_link(unsigned a,unsigned b,int db){
 if(a<N&&b<N&&a!=b&&db>=-127&&db<=10)rssi[a][b]=db;
}
EXPORT(identity) void sim_identity(unsigned i){
 if(i>0&&i<N)ep_identity(&nodes[i],io);
}
EXPORT(configure) int sim_config(unsigned i){
 if(i>=N||nodes[i].connected)return 0;
 struct ep_config c={io[0]&15,io[0]>>4,io[1],io[2],ep_get16(io+3),
                     io[5],io[6],ep_get16(io+7),ep_get16(io+9)};
 if(!ep_configure(&nodes[i],&c))return 0;
 actions(i);return 1;
}
EXPORT(press) void sim_press(unsigned i,unsigned code){
 if(i<N&&code<=EP_RIGHT_DOUBLE){ep_press(&nodes[i],code);actions(i);}
}
EXPORT(keys) int sim_keys(unsigned i,unsigned mask,uint32_t t){
 if(i>=N)return -1;
 int code=y_keys_step(&keys[i],mask&3,t);
 if(code>=0)sim_press(i,(unsigned)code);
 return code;
}
EXPORT(power) void sim_power(unsigned i,unsigned mv,unsigned usb){
 if(i>=N)return;
 thermal[i]=usb!=2;
 battery_at[i]=nodes[i].now;
 bool ready=y_pack_step(&packs[i],nodes[i].now,usb!=0,thermal[i],mv,true);
 ep_supply(&nodes[i],mv,usb!=0,ready);
}
EXPORT(tick) void sim_tick(uint32_t now){
 uint8_t frames[N][EP_LEN];
 bool send[N]={0};
 if(window&&now-window_at>=90000)window=false;
 for(unsigned i=0;i<N;i++){
  struct ep *s=&nodes[i];ep_tick(s,now);
  if(s->usb){
   bool fresh=now-battery_at[i]>=(packs[i].on?1000u:250u);
   if(fresh)battery_at[i]=now;
   bool ready=y_pack_step(&packs[i],now,true,thermal[i],s->battery,fresh);
   ep_supply(s,s->battery,true,ready);
  }
 }
 if(control.screen==Y_NEED_POWER&&ep_high_load(&nodes[0])&&nodes[0].battery>=3750)
  control.screen=Y_DONE;
 (void)y_rotate(&control);
 for(unsigned i=0;i<N;i++){
  unsigned p=ep_profile_id(&nodes[i]);
  if(!p||(!i&&window)||now-last_tx[i]<ep_profiles[p].adv)continue;
  send[i]=ep_make(&nodes[i],frames[i]);last_tx[i]=now;
 }
 for(unsigned i=0;i<N;i++)if(send[i]){
  for(unsigned j=0;j<N;j++)if(rssi[i][j]>=-100&&(j||!window)){
   ep_receive(&nodes[j],frames[i],EP_LEN,rssi[i][j]);
  }
 }
 for(unsigned i=0;i<N;i++)actions(i);
}
EXPORT(state) uint8_t *sim_state(unsigned i){
 if(i>=N)return NULL;
 struct ep *s=&nodes[i];
 struct ep_output out;
 ep_render(s,&out);
 if(!i&&window)out.indicator=s->now%500<250?EP_BLUE:EP_DARK;
 memset(io,0,64);memcpy(io,out.pixel,30);
 io[30]=out.indicator;io[31]=out.motor;io[32]=out.trend;io[33]=out.timer_pc;
 io[34]=out.topic;io[35]=out.signal;io[36]=out.fault;
 io[37]=s->cfg.mode;io[38]=s->cfg.effect;io[39]=(uint8_t)ep_profile_id(s);
 ep_put16(io+40,s->count);ep_put16(io+42,s->battery);
 io[44]=s->page;io[45]=s->armed;io[46]=s->confirmed;io[47]=s->targeting;
 io[48]=s->connected;io[49]=!i&&window;io[50]=s->low;io[51]=s->asleep;
 ep_put16(io+52,s->phase);ep_put16(io+54,s->cfg.team);
 io[56]=s->guard_state;io[57]=s->cfg.brightness;io[58]=s->cfg.color;
 io[59]=s->cfg.options;io[60]=s->cfg.topics;io[61]=s->bound;io[62]=s->timer_on;io[63]=s->restricted;
 return io;
}
EXPORT(open_session) uint8_t *sim_open(void){
 if(!window||nodes[0].connected||nodes[0].asleep)return NULL;
 y_open(&control,io,reply);window=false;
 return reply;
}
EXPORT(close_session) void sim_close(void){
 if(nodes[0].connected){y_close(&control);actions(0);}
 window=false;
}
EXPORT(exchange) unsigned sim_exchange(unsigned n){
 if(n>YAAR_RX)return 0;
 unsigned len=(unsigned)y_handle(&control,io,n,reply);
 memcpy(io,reply,len);actions(0);
 return len;
}
EXPORT(page) const uint8_t *sim_page(unsigned p){
 if(p>1)return NULL;
 return ep_load(&nvm,(enum ep_file)p,EP_PAPER_BYTES);
}
