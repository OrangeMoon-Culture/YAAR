/* Browser bench, never compiled into a physical board.
 * Device 0 has the complete control protocol and NOR journal. Devices 1..3
 * share the radio/LED engine in volatile memory. Link RSSI is an input, not range.
 */
#include "link.h"
#include "optics.h"
#include "screen.h"
#include "controls.h"
#include "mock_ring.h"
#include "mock_window.h"
#include "pouch.h"
#include "lamp_policy.h"
#include <tinycrypt/hmac.h>
#include <string.h>
#define N 4
#define EXPORT(name) __attribute__((export_name(#name)))
static struct ep nodes[N];
static struct y_device control;
static struct ep_log journal;
static struct y_buttons keys[N];
static struct y_pack packs[N];
static struct y_cc cc;
static bool advertised;
static uint32_t cc_at;
/* Simulate a constant CC voltage on one pin between JS updates. This exercises
 * the input classifier. There is no TIMER/PPI or analog supply in the bench. */
static void sample_cc(void){
 struct ep *s=&nodes[0];
 if(!s->usb||!packs[0].on||!advertised||s->now-cc_at>250u){
  cc_at=s->now;
  control.usb_high=y_cc_step(&cc,cc_at,false,0,0);
  return;
 }
 while(s->now-cc_at>=Y_CC_PERIOD_MS){
  cc_at+=Y_CC_PERIOD_MS;
  control.usb_high=y_cc_step(&cc,cc_at,true,1100,10);
 }
}
EXPORT(source) int sim_source(unsigned high){
 if(high>1||nodes[0].connected||nodes[0].usb)return 0;
 advertised=high;sample_cc();return 1;
}
static bool thermal[N];
static struct lamp_model lamps[N];
static uint8_t nor[EP_STORAGE_SIZE],io[512],reply[YAAR_TX];
static bool window;
static struct mock_window light;
static struct pouch sample_box;
static void refresh_lamp(unsigned i){
 if(!i&&y_daylight(control.model)){
  struct y_window_io port=window_bus(&light);
  light.now=nodes[0].now;
  light.emitting=lamps[i].ring.active||lamps[i].ring.uncertain;
  if(sample_box.enabled){
   pouch_poll(&sample_box,&control,&light,lamps[i].regs+0x14);
   struct ep_output view;
   ep_render(&nodes[0],&view);
   sample_box.indicator=window?(light.now%500<250?EP_BLUE:EP_DARK):view.indicator;
  }else y_window_poll(&control,&port,light.emitting);
 }
 lamp_poll(lamps+i,i?NULL:&control);
}
EXPORT(pouch) int sim_pouch(unsigned profile,unsigned ambient,unsigned gain,unsigned pct,unsigned floor){
 if(!pouch_stage(&sample_box,&control,&light,profile,ambient,gain,pct,floor))return 0;
 light.leak=light.fault=0;
 return 1;
}
EXPORT(view_pouch) uint8_t *sim_view_pouch(void){
 if(!sample_box.enabled)return NULL;
 pouch_status(&sample_box,&control,lamps[0].regs+0x14,io);
 return io;
}
EXPORT(ambient) int sim_ambient(uint32_t input,unsigned fault,uint32_t leak){
 if(!y_daylight(control.model)||input>150000000u||fault>6||leak>10000000u)return 0;
 if(sample_box.enabled)return 0;
 light.input=input;light.leak=leak;light.fault=fault;
 return 1;
}
EXPORT(sun) uint8_t *sim_sun(void){
 if(!y_daylight(control.model))return NULL;
 y_window_info(&control,io);
 return io;
}
static uint32_t battery_at[N];
static uint32_t flash_rev,window_at,last_tx[N];
/* One previous virtual foreground refresh. The browser bench has perfect
 * links; it models the age of a broadcast, not collisions or radio windows. */
static struct buffered_beat {
 uint8_t p[EP_LEN];uint32_t at;bool valid;
} beat[N];
static int rssi[N][N];
static const uint8_t test_key[16]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16};
/* Synthetic I2C register maps. The firmware polls these through the identical
 * battery, clock, checkpoint and policy code used by the ARM builds. */
static struct meter {
 uint8_t rtc[256],fg[256];
 uint32_t epoch,base_ms,soc_at;
 int32_t start,rate;
 int fault;
} meter;
static void be(unsigned reg,unsigned value){
 meter.fg[reg]=(uint8_t)(value>>8);meter.fg[reg+1]=(uint8_t)value;
}
static int instrument_read(void *ctx,uint8_t addr,uint8_t reg,uint8_t *p,size_t n){
 (void)ctx;
 struct ep *s=&nodes[0];
 if(n+reg>256)return -1;
 if(addr==Y_RTC){
  if(meter.fault==4)return -1;
  if(reg==1&&!y_calendar_encode(meter.epoch+(s->now-meter.base_ms)/1000u,meter.rtc+1))return -1;
  memcpy(p,meter.rtc+reg,n);
 }else if(addr==Y_GAUGE){
  if(meter.fault==1)return -1;
  if(reg==2){
   uint32_t age=s->now-meter.soc_at;
   int64_t soc=meter.start+((int64_t)meter.rate*208*256*age)/3600000000LL;
   be(2,(meter.fault==2?4200u:s->battery)*64u/5u);
   be(4,soc<0?0:soc>25600?25600:(unsigned)soc);
   be(0x16,(unsigned)meter.rate);
  }
  memcpy(p,meter.fg+reg,n);
 }else return -1;
 return 0;
}
static int instrument_write(void *ctx,uint8_t addr,uint8_t reg,const uint8_t *p,size_t n){
 (void)ctx;
 if(reg+n>256||addr!=Y_RTC||meter.fault==4)return -1;
 if(reg==13&&n==1)meter.rtc[13]&=*p;
 else memcpy(meter.rtc+reg,p,n);
 if(reg==1&&n==7){meter.epoch=y_calendar_decode(p);meter.base_ms=nodes[0].now;}
 return 0;
}
static const struct y_bus instruments={NULL,instrument_read,instrument_write};
static void energy_poll(void){y_energy_poll(&control.energy,&nodes[0],control.salt);}
EXPORT(inject) int inject(unsigned soc,int rate,int fault){
 if(soc>25600u||rate< -500||rate>500||fault<0||fault>4)return 0;
 meter.start=(int32_t)soc;meter.rate=rate;meter.fault=fault;meter.soc_at=nodes[0].now;
 if(fault==3)meter.rtc[13]|=3;
 control.energy.inspected=control.energy.measured=nodes[0].now-60000u;
 energy_poll();return 1;
}
EXPORT(plan) int plan(uint32_t duration,unsigned reserve){
 struct ep *s=&nodes[0];
 if(s->connected||duration>86400u)return 0;
 return y_energy_goal(&control.energy,s,control.salt,duration?ep_time(s)+duration:0,reserve);
}
/* A simulator observation point. Only the authenticated control session can
 * change the simulated agenda, as on the hardware targets. */
EXPORT(agenda_info) uint8_t *agenda_info(void){
 y_agenda_info(&control,io);
 return io;
}
EXPORT(health) uint8_t *health(void){
 y_energy_health(&control.energy,&nodes[0],io);
 return io;
}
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
 if(!y_valid_model(model))return -1;
 light=(struct mock_window){.conf=1,.input=300000};
 sample_box=(struct pouch){0};
 if(!resume){memset(nor,255,sizeof nor);memset(&meter,0,sizeof meter);}
 meter.base_ms=meter.soc_at=0;meter.epoch=epoch;meter.fault=0;
 meter.start=74*256;meter.rate=-15;be(8,0x11);
 meter.rtc[15]=27;meter.rtc[17]=Y_RTC_MARK;meter.rtc[0xc0]=0x40;
 window=false;flash_rev=0;advertised=false;cc_at=0;cc=(struct y_cc){0};
 for(unsigned i=0;i<N;i++){
  uint8_t id[6]={0xee,0x10,0x01,0x02,0x00,(uint8_t)(i+1)};
  /* On resume a missing settings sector means unbound, like main.c. */
  ep_init(&nodes[i],id,0,generation,i!=0||!resume);
  lamp_init(&lamps[i],&nodes[i]);
  ep_clock(&nodes[i],epoch);
  y_keys_init(&keys[i],0,0);
  beat[i].valid=false;last_tx[i]=0;thermal[i]=true;battery_at[i]=0;packs[i]=(struct y_pack){0};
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
  control.salt[15]=(uint8_t)(30+model);
  s->cfg.mode=EP_RADAR;s->cfg.brightness=142;s->cfg.color=1;s->pending=s->cfg;
  if(y_persist(&control))return -1;
 }
 y_energy_start(&control.energy,s,instruments,control.salt,true);
 return y_rotate(&control)<0?-1:0;
}
static void actions(unsigned i){
 struct ep *s=&nodes[i];
 if(!i){
  energy_poll();
  if(s->actions&EP_W_LINK){window=true;window_at=s->now;}
  if(s->actions&EP_W_CANCEL)window=false;
  y_agenda_poll(&control);
  y_screen_keys(&control);
  /* A simulated panel has no physical BUSY line. It still observes the same
   * authorization, revision and 180 s refresh policy as a mounted module. */
  if(y_screen_begin(&control))y_screen_finish(&control,Y_DONE);
  if((s->actions&EP_W_SAVE)&&!s->connected)y_persist(&control);
 }
 s->actions=0;
 refresh_lamp(i);
}
EXPORT(link) void sim_link(unsigned a,unsigned b,int db){
 if(a<N&&b<N&&a!=b&&db>=-127&&db<=10)rssi[a][b]=db;
}
EXPORT(identity) int sim_identity(unsigned i,unsigned model){
 if(!i||i>=N||!y_valid_model(model))return 0;
 nodes[i].edge_lights=y_raw_glass(model);
 ep_identity(&nodes[i],io);
 return 1;
}
EXPORT(configure) int sim_config(unsigned i){
 if(i>=N||nodes[i].connected)return 0;
 struct ep_config c={io[0]&15,io[0]>>4,io[1],io[2],ep_get16(io+3),
                     io[5],io[6],ep_get16(io+7),ep_get16(io+9)};
 if(!ep_configure(&nodes[i],&c))return 0;
 beat[i].valid=false;
 actions(i);return 1;
}
/* Simulated knob, unavailable to GATT and all boards. Keep the exact
 * transmitter, receiver and rendering code. Only choose the phase at entry. */
EXPORT(stagger) int sim_stagger(unsigned i,unsigned offset){
 if(i>=N||offset>=EP_BEAT_MS)return 0;
 struct ep *s=&nodes[i];
 if(s->cfg.mode!=EP_SYNC||s->cfg.effect>EP_BREATHE||s->connected||s->asleep||
    !s->bound||(!i&&window))return 0;
 struct ep_config cfg=s->cfg;
 uint8_t actions_before=s->actions;
 if(!ep_configure(s,&cfg))return 0;
 s->actions=actions_before;
 beat[i].valid=false;s->phase=(uint16_t)offset;last_tx[i]=s->now;
 /* The simulated shift changes neither NOR configuration nor the wall clock. */
 refresh_lamp(i);
 return 1;
}
EXPORT(press) void sim_press(unsigned i,unsigned code){
 if(i<N&&code<=EP_RIGHT_DOUBLE){beat[i].valid=false;ep_press(&nodes[i],code);actions(i);}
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
 if(!i){sample_cc();energy_poll();}
 refresh_lamp(i);
}
EXPORT(rail) int sim_rail(unsigned i,unsigned fault){
 if(i>=N||fault>3||nodes[i].connected)return 0;
 struct lamp_model *m=&lamps[i];
 /* A forced stuck-high line or an I2C fault is tested at the next cold init. */
 if(fault>1)y_ring_off(&m->ring);
 m->fault=(uint8_t)fault;
 refresh_lamp(i);
 return 1;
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
   bool before=packs[i].on;
   bool ready=y_pack_step(&packs[i],now,true,thermal[i],s->battery,fresh);
   ep_supply(s,s->battery,true,ready);
   if(!i&&!before&&ready)cc_at=now;
  }
 }
 sample_cc();energy_poll();
 (void)y_rotate(&control);
 for(unsigned i=0;i<N;i++){
  unsigned p=ep_profile_id(&nodes[i]);
  struct buffered_beat *ad=beat+i;
  if(!p||(!i&&window)){ad->valid=false;continue;}
  if(p!=EP_SYNC_RX&&p!=EP_SYNC_WAKE)ad->valid=false;
  if(now-last_tx[i]<ep_advert_ms(&nodes[i],p))continue;
  if(ad->valid&&now-ad->at<=80&&!memcmp(nodes[i].id,ad->p+1,6)){
   memcpy(frames[i],ad->p,EP_LEN);send[i]=true;
  }else send[i]=ep_make(&nodes[i],frames[i]);
  last_tx[i]=now;
 }
 for(unsigned i=0;i<N;i++)if(send[i]){
  for(unsigned j=0;j<N;j++)if(rssi[i][j]>=-100&&(j||!window)){
   ep_receive(&nodes[j],frames[i],EP_LEN,rssi[i][j]);
  }
 }
 for(unsigned i=0;i<N;i++){
  actions(i);
  unsigned p=ep_profile_id(nodes+i);
  beat[i].valid=(i||!window)&&(p==EP_SYNC_RX||p==EP_SYNC_WAKE)&&ep_make(nodes+i,beat[i].p);
  beat[i].at=now;
 }
}
/* Fill an empty, volatile peer only. No GATT equivalent and no route to
 * node zero's simulated nonvolatile journal. Generated packets represent
 * already-heard advertisements, not a reception or collision model. */
EXPORT(visitors) int sim_visitors(unsigned i,unsigned rule,unsigned n,unsigned every){
 if(!i||i>=N||rule>EP_HAND||n>6000||every>6000)return 0;
 struct ep *s=&nodes[i];
 if(s->connected||s->store.put||s->count||s->armed||s->confirmed||s->cfg.mode!=EP_RADAR)return 0;
 s->policy=(uint8_t)rule;s->held=0;
 for(unsigned j=1;j<=n;j++){
  if(!ep_profiles[ep_profile_id(s)].window)break;
  uint8_t p[EP_LEN]={EP_VERSION<<4|EP_BEACON,0xab,0xd2};
  ep_put32(p+3,j);p[7]=every&&j%every==0?1:2;
  ep_receive(s,p,sizeof p,-68);
 }
 actions(i);return 1;
}
EXPORT(tally) uint8_t *sim_tally(unsigned i){
 if(!i||i>=N)return NULL;
 const struct ep *s=&nodes[i];
 memset(io,0,14);
 for(unsigned n=0;n<s->count;n++){
  const struct ep_record *r=&s->records[n];
  unsigned j=r->kind==EP_NEAR&&r->topic?0:r->kind;
  if(j<=EP_TIMER)ep_put16(io+j*2,ep_get16(io+j*2)+1);
 }
 return io;
}
EXPORT(state) uint8_t *sim_state(unsigned i){
 if(i>=N)return NULL;
 struct ep *s=&nodes[i];
 struct ep_output out;
 ep_render(s,&out);
 if(!i&&window)out.indicator=s->now%500<250?EP_BLUE:EP_DARK;
 struct lamp_model *m=&lamps[i];
 if(!i)y_test_pattern(&control,&out);
 memset(io,0,102);
 io[97]=s->policy;io[98]=s->held;io[99]=ep_hand_lock(s);
 uint32_t left=s->armed?15000u-(s->now-s->armed_at):
               s->confirmed?EP_RECEIPT_MS-(s->now-s->touched_at):0;
 ep_put16(io+100,(uint16_t)left);
 ep_put16(io+83,(uint16_t)(1000+s->phase_debt));
 io[85]=s->sync_hops;
 ep_put16(io+86,s->sync_hops?(uint16_t)(s->now-s->last_sync):0);
 ep_put16(io+88,s->leader);io[90]=s->sync_tag;
 uint32_t own=ep_crc(0,s->id,6);
 ep_put16(io+91,(uint16_t)own);io[93]=(uint8_t)((own>>16)&7u);
 ep_put16(io+94,out.crest);
 io[96]=s->sync_met;
 io[82]=s->echoed;
 io[77]=s->peek_band;io[78]=s->peek_row;io[79]=s->peek_lead;
 io[80]=s->peek_dark;io[81]=ep_solo_lock(s);
 io[74]=s->cue_row;io[75]=s->cue_lead;io[76]=s->cue_dark;
 if(s->edge_lights)y_apfa_reverse(io,m->regs+0x14);
 else memcpy(io,m->regs+0x14,30);
 io[72]=!i&&control.usb_high;io[73]=i?s->usb:y_usb_limit(&control);
 io[65]=m->reason;io[66]=m->ring.active;io[67]=m->fault;
 ep_put16(io+68,m->starts);ep_put16(io+70,m->frames);
 io[30]=out.indicator;io[31]=out.motor;io[32]=out.trend;io[33]=out.timer_pc;
 io[34]=out.topic;io[35]=out.signal;io[36]=out.fault;
 io[37]=s->cfg.mode;io[38]=s->cfg.effect;io[39]=(uint8_t)ep_profile_id(s);
 ep_put16(io+40,s->count);ep_put16(io+42,s->battery);
 io[44]=s->page;io[45]=s->armed;io[46]=s->confirmed;io[47]=s->targeting;
 io[48]=s->connected;io[49]=!i&&window;io[50]=s->low;io[51]=s->asleep;
 ep_put16(io+52,s->phase);ep_put16(io+54,s->cfg.team);
 io[56]=s->guard_state;io[57]=s->cfg.brightness;io[58]=s->cfg.color;
 io[59]=s->cfg.options;io[60]=s->cfg.topics;io[61]=s->bound;io[62]=s->timer_on;io[63]=s->restricted;io[64]=s->conserve;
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
