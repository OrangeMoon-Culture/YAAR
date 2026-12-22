#include "controls.h"

void y_keys_init(struct y_buttons *k,uint8_t raw,uint32_t now){
 *k=(struct y_buttons){.raw=raw,.stable=raw,.boot=raw!=0,.edge=now};
}
bool y_keys_active(const struct y_buttons *k){
 return k->raw||k->stable||k->pending;
}
static int single(unsigned code){return code==1?EP_LEFT:EP_RIGHT;}
int y_keys_step(struct y_buttons *k,uint8_t bits,uint32_t now){
 uint8_t raw=bits&3;
 int event=-1;
 if(raw!=k->raw){k->raw=raw;k->edge=now;}
 if(k->raw!=k->stable&&now-k->edge>=Y_KEY_DEBOUNCE_MS){
  uint8_t prev=k->stable;
  k->stable=k->raw;
  if(k->boot){
   if(!raw)k->boot=false;
   return -1;
  }
  if(!prev&&raw){
   k->second=k->pending&&k->pending==raw&&k->edge-k->up<=Y_KEY_DOUBLE_MS;
   if(k->pending&&!k->second)event=single(k->pending);
   k->pending=0;k->gesture=raw;k->down=k->edge;k->fired=false;
  }else if(!raw){
   if(!k->fired&&k->gesture){
    if(prev==k->gesture&&k->edge-k->down>=Y_KEY_HOLD_MS)
     event=prev==1?EP_LEFT_LONG:prev==2?EP_RIGHT_LONG:EP_BOTH_LONG;
    else if(k->gesture==3)event=EP_BOTH;
    else if(k->second)event=k->gesture==1?EP_DOUBLE:EP_RIGHT_DOUBLE;
    else{k->pending=k->gesture;k->up=k->edge;}
   }
   k->gesture=0;
  }else if(!k->fired&&raw==3&&k->gesture!=3&&k->edge-k->down<=Y_KEY_CHORD_MS){
   k->gesture=3;k->down=k->edge;k->second=false;
  }else if(!k->fired&&k->gesture==3&&prev==3&&raw!=3){
   event=k->edge-k->down>=Y_KEY_HOLD_MS?EP_BOTH_LONG:EP_BOTH;
   k->fired=true;
  }else if(k->gesture!=3&&raw!=k->gesture){
   /* A rolling or late two-key press is ambiguous. Consume until all keys are up. */
   k->fired=true;
  }
 }
 if(k->gesture&&raw==k->gesture&&k->stable==raw&&!k->fired&&now-k->down>=Y_KEY_HOLD_MS){
  k->fired=true;
  event=raw==1?EP_LEFT_LONG:raw==2?EP_RIGHT_LONG:EP_BOTH_LONG;
 }
 if(k->pending&&!raw&&!k->stable&&now-k->up>Y_KEY_DOUBLE_MS){
  event=single(k->pending);k->pending=0;
 }
 return event;
}

bool y_pack_step(struct y_pack *p,uint32_t now,bool usb,bool thermal,unsigned mv,bool fresh){
 if(!usb||!thermal||mv<2400||mv>4280){
  *p=(struct y_pack){0};return false;
 }
 if(p->good&&now-p->fresh>1500u)*p=(struct y_pack){0};
 if(fresh){
  if(!p->good)p->since=now;
  if(p->good<3)++p->good;
  p->fresh=now;
 }
 p->on=p->good>=3&&now-p->since>=800u;
 return p->on;
}
/* Reject invalid ADC results, open ports and two live CC lines. */
unsigned y_cc_side(int a,int b){
 if(a>=720&&a<=2120&&b>=0&&b<150)return 1;
 if(b>=720&&b<=2120&&a>=0&&a<150)return 2;
 return 0;
}
bool y_cc_step(struct y_cc *c,uint32_t now,bool power_good,int a,int b){
 unsigned side=power_good?y_cc_side(a,b):0;
 if(!side||c->side!=side||now-c->last>Y_CC_PERIOD_MS*2+4){
  c->since=now;c->side=(uint8_t)side;c->on=false;
 }else if(now-c->since>=Y_CC_QUALIFY_MS)c->on=true;
 c->last=now;
 return c->on;
}
uint16_t y_adc_mv(unsigned raw,bool battery){
 /* 12-bit SAADC, internal 600 mV, gain 1/6. Battery divider 1M / 470k. */
 if(raw>=4095)return UINT16_MAX;
 unsigned num=battery?147:1,den=(battery?47:1)*4096;
 return (uint16_t)((raw*3600u*num+den/2)/den);
}
