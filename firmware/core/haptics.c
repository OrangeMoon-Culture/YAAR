/* SLOS854D §§8.3.12.4, 8.5, 8.6. No GO, OTP, calibration or ROM library writes.
 * Use signed RTP, open loop at 236.19 Hz. A software reset after a fast, full
 * rail cycle also handles REG retention. It cannot repair a slow VDD ramp. */
#include "haptics.h"
#include "controls.h"
enum { STATUS=0, MODE=1, RTP=2, CLAMP=0x17, FEEDBACK=0x1a, CTRL1=0x1b,
       CTRL2=0x1c, CTRL3=0x1d, PERIOD=0x20 };
enum { IDLE=0, RTP_MODE=5, STANDBY=0x40, RESET=0x80, FULL=0x7f };
static const uint8_t settings[][2]={
 {RTP,0}, {CLAMP,Y_LRA_CLAMP}, {FEEDBACK,0xb6}, /* LRA */
 {CTRL1,0x10}, /* no startup boost; 2.1 ms half-cycle */
 {CTRL2,0xf5}, /* bidirectional, POR timing */
 {CTRL3,0xa1}, /* compensation on, signed RTP, symmetric, open-loop */
 {PERIOD,Y_LRA_PERIOD}
};
_Static_assert(Y_LRA_SETUP_MS+10u<Y_LRA_CUTOFF_MS,"RTP setup margin");
_Static_assert(Y_LRA_CUTOFF_MS+10u<Y_MOTOR_LEASE_MS,"hardware lease margin");
typedef const struct y_haptic_port Port;
typedef struct y_lra Motor;
static uint32_t now(Port *p){return p->now(p->bus.ctx);}
static bool timely(Motor *h,Port *p){
 if(h->fault)return false;
 if(now(p)-h->start<(h->running?Y_LRA_CUTOFF_MS:Y_LRA_SETUP_MS))return true;
 h->fault=Y_LRA_TIME;
 return false;
}
static bool write1(Motor *h,Port *p,uint8_t reg,uint8_t v){
 if(!timely(h,p))return false;
 if(p->bus.write(p->bus.ctx,Y_DRV,reg,&v,1)){h->fault=Y_LRA_BUS;return false;}
 return timely(h,p);
}
static bool read1(Motor *h,Port *p,uint8_t reg,uint8_t *v){
 if(!timely(h,p))return false;
 if(p->bus.read(p->bus.ctx,Y_DRV,reg,v,1)){h->fault=Y_LRA_BUS;return false;}
 return timely(h,p);
}
static bool status(Motor *h,Port *p){
 uint8_t v;
 if(!read1(h,p,STATUS,&v))return false;
 if((v&0xe0)!=0xe0)h->fault=Y_LRA_PART;
 else if(v&0x0b)h->fault=Y_LRA_DRIVER; /* diagnostic, thermal, overcurrent */
 return !h->fault;
}
static bool expect(Motor *h,Port *p,uint8_t reg,uint8_t wanted){
 uint8_t v;
 if(!read1(h,p,reg,&v))return false;
 if(v!=wanted)h->fault=Y_LRA_CONFIG;
 return !h->fault;
}
static bool set(Motor *h,Port *p,uint8_t reg,uint8_t val){
 return write1(h,p,reg,val)&&expect(h,p,reg,val);
}
static bool start(Motor *h,Port *p){
 p->delay(p->bus.ctx,Y_LRA_RAMP_MS);
 if(!status(h,p)||!write1(h,p,MODE,RESET))return false;
 p->delay(p->bus.ctx,2);
 if(!expect(h,p,MODE,STANDBY)||!status(h,p)||!set(h,p,MODE,IDLE))return false;
 for(unsigned i=0;i<sizeof(settings)/sizeof(settings[0]);i++){
  if(!set(h,p,settings[i][0],settings[i][1]))return false;
 }
 /* Register input remains zero through the mode switch. The last two
  * checks immediately precede the only nonzero RTP command. */
 if(!set(h,p,MODE,RTP_MODE)||!status(h,p)||!expect(h,p,CLAMP,Y_LRA_CLAMP))return false;
 return set(h,p,RTP,FULL)&&status(h,p);
}
/* Leave a full transaction window (2.2 ms STOP limit plus timebase and
 * scheduling margin) before each optional shutdown operation. A delayed
 * reply to an operation we actually started is still a latched fault. */
#define IO_MARGIN_MS 4u
static bool room(const Motor *h,Port *p,unsigned need){
 return now(p)-h->start<=Y_LRA_CUTOFF_MS-need;
}
static enum y_lra_result off(Motor *h,Port *p){
 /* On error or late wakeup skip all remaining I/O. PPI also clears ON if
  * the CPU is stalled. The bus port never drives a logic high. */
 if(h->running&&!h->fault&&room(h,p,IO_MARGIN_MS)&&status(h,p)&&
    room(h,p,IO_MARGIN_MS)&&write1(h,p,RTP,0)&&
    room(h,p,IO_MARGIN_MS)&&write1(h,p,MODE,IDLE)&&room(h,p,2u+IO_MARGIN_MS)){
  p->delay(p->bus.ctx,2);
  if(room(h,p,IO_MARGIN_MS))(void)write1(h,p,MODE,STANDBY);
 }
 p->cut(p->bus.ctx);
 h->off=now(p);h->cooling=true;h->running=false;
 return h->fault;
}
enum y_lra_result y_haptic(Motor *h,Port *p,bool requested){
 uint32_t t=now(p);
 if(h->cooling&&t-h->off>=Y_LRA_COOL_MS)h->cooling=false;
 if(!requested){
  h->held=false;
  return h->running?off(h,p):h->fault;
 }
 if(h->running){
  if(t-h->start>=Y_LRA_CUTOFF_MS)return off(h,p);
  if(t-h->last_check>=Y_LRA_POLL_MS){
   if(!room(h,p,3u*IO_MARGIN_MS))return off(h,p);
   if(!status(h,p)||!expect(h,p,MODE,RTP_MODE)||!expect(h,p,CLAMP,Y_LRA_CLAMP))return off(h,p);
   h->last_check=now(p);
  }
  return h->fault;
 }
 if(h->held||h->fault)return h->fault;
 h->held=true;
 if(h->cooling)return Y_LRA_OK;
 int rc=p->arm(p->bus.ctx);
 if(rc<0){h->fault=Y_LRA_LINES;return off(h,p);}
 if(!rc)return Y_LRA_OK;
 h->start=t;
 if(!start(h,p))return off(h,p);
 h->last_check=now(p);h->running=true;
 return Y_LRA_OK;
}
