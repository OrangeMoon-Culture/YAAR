/* Start gates for short, mutually exclusive loads. Also used by the virtual bench.
 * Thresholds refer to the indicated BAT voltage, not an ideal cell. See engineering/transfer.py. */
#ifndef YAAR_DEMAND_H
#define YAAR_DEMAND_H
#include "echo.h"
#define Y_RING_MIN_MV 3650
#define Y_PANEL_MIN_MV 3750
#define Y_MOTOR_MIN_MV 3550
#define Y_CHARGE_BIAS_MV 150u
#define Y_RING_MAX_MV 4280
#define Y_SETTLE_MS 300u
#define Y_SAMPLE_LIMIT_MS 4u
/* Start callbacks return zero on success or a negative driver error. Only
 * return this code if EN has definitely not been asserted. */
#define Y_POWER_DEFER 2
enum y_load {Y_LOAD_RING,Y_LOAD_PAPER,Y_LOAD_MOTOR};

static inline unsigned y_minimum(enum y_load type,bool usb){
 unsigned base;
 switch(type){
 case Y_LOAD_RING:base=Y_RING_MIN_MV;break;
 case Y_LOAD_PAPER:base=Y_PANEL_MIN_MV;break;
 case Y_LOAD_MOTOR:base=Y_MOTOR_MIN_MV;break;
 default:return UINT16_MAX;
 }
 return base+(usb?Y_CHARGE_BIAS_MV:0);
}

static inline bool y_may_start(const struct ep *s,enum y_load type){
 return ep_high_load(s)&&s->battery>=y_minimum(type,s->usb);
}

/* PG can fall while the 1M / 470k sense node still remembers the charging voltage.
 * Latch until a full settling interval has elapsed. Clear it once, even across wrap. */
struct y_path { uint32_t changed; bool usb,waiting; };
static inline void y_path_read(struct y_path *p,bool usb,uint32_t now){
 if(p->usb!=usb){
  p->usb=usb;p->changed=now;p->waiting=true;
 }else if(p->waiting&&now-p->changed>=Y_SETTLE_MS)p->waiting=false;
}

static inline bool y_fresh_start(const struct ep *s,enum y_load type,const struct y_path *p,
                                int mv,int pg,int thermal,uint32_t delay_ms){
 if(!y_may_start(s,type)||p->waiting||p->usb!=s->usb||pg!=(int)s->usb)return false;
 if(thermal<0||(s->usb&&thermal!=1))return false;
 return delay_ms<=Y_SAMPLE_LIMIT_MS&&mv>=0&&mv<=Y_RING_MAX_MV&&(unsigned)mv>=y_minimum(type,s->usb);
}
#endif
