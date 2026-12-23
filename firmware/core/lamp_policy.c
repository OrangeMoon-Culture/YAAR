#include "lamp_policy.h"
#include "optics.h"
#include <string.h>

/* Apply last, including diagnostic frames. Limit the sum of linear duty codes,
 * not the peak converter or motor current. Preserve the request in s->cfg. */
void y_light_budget(struct ep_output *o,bool limit){
 if(!limit)return;
 unsigned sum=0;
 for(unsigned i=0;i<EP_PIXELS;i++)for(unsigned j=0;j<3;j++)sum+=o->pixel[i][j];
 if(o->crest>sum)sum=o->crest;
 if(sum<=Y_USB_PWM)return;
 for(unsigned i=0;i<EP_PIXELS;i++)for(unsigned j=0;j<3;j++)
  o->pixel[i][j]=(uint8_t)((unsigned)o->pixel[i][j]*Y_USB_PWM/sum);
}
void y_test_pattern(struct y_device *d,struct ep_output *o){
 struct ep *s=d->s;
 uint32_t age=s->now-d->test_at;
 if(!d->test)return;
 if(!s->connected||!ep_high_load(s)||age>(d->test==5?1500u:3000u)){
  d->test=0;d->probe=false;return;
 }
 memset(o->pixel,0,sizeof o->pixel);o->crest=0;
 o->motor=d->test==4&&age<85;
 if(d->test==5){
  for(unsigned i=0;i<EP_PIXELS;i++)o->pixel[i][1]=24;
 }else if(d->test<=3){
  for(unsigned i=0;i<EP_PIXELS;i++)o->pixel[i][d->test-1]=72;
 }
}
void y_lamp_status(struct y_device *d,const struct y_ring *r,enum y_lamp_result result){
 if(!d)return;
 d->lamp_hold=y_ring_held(r);
 d->lamp_failed=r->failed;
 if(result==Y_LAMP_RAIL)d->faults|=YF_LED_RAIL;
 if(result==Y_LAMP_BUS)d->faults|=YF_LED;
}
/* Bridge short internal blanks (e.g. the 200 ms heartbeat gap) without
 * cold-starting the converter. End an effect before the long idle sleep. */
static enum y_blank keep_rail(const struct ep *s){
 if(!s||!s->bound||s->connected||s->asleep||s->cfg.mode==EP_PAUSED||!s->cfg.brightness)
  return Y_BLANK_OFF;
 if(s->daylight_limit&&!s->daylight_cap)return Y_BLANK_OFF;
 if(s->confirmed||s->alert||s->armed||s->targeting)return Y_GAP;
 if(s->cfg.mode==EP_TEAM)return s->message_visible||s->trend||s->guard_state==2?Y_GAP:Y_BLANK_OFF;
 if(s->cfg.mode!=EP_SYNC||(s->cfg.options&EP_QUIET))return Y_BLANK_OFF;
 /* The previous lit frame can precede the 200 ms heart gap by one poll.
  * Reserve up to 100 ms there only. Never bridge a cover or a zero cap. */
 if(s->cfg.effect==EP_HEART&&!(s->cfg.options&EP_REDUCE_FLASH)&&!s->cue_row&&!s->tone&&
    !s->locating&&!s->reminding&&s->phase>=250&&s->phase<450)return Y_HEART_GAP;
 return Y_GAP;
}
enum y_lamp_result y_lamp_update(struct y_device *d,struct y_ring *r,const struct ep *s,uint32_t now,const uint8_t *rgb){
 uint8_t mapped[Y_COLOURS];
 if(d&&y_raw_glass(d->model)&&rgb){y_apfa_reverse(mapped,rgb);rgb=mapped;}
 bool testing=d&&d->test==5&&d->s->connected;
 if(r->probing&&!testing){
  enum y_lamp_result stop=y_ring_off(r);
  if(stop){y_lamp_status(d,r,stop);return stop;}
 }
 enum y_lamp_result result;
 if(testing&&d->probe){
  d->probe=false;
  result=y_ring_probe(r,now,rgb);
 }else result=y_ring_render(r,now,rgb,keep_rail(s));
 if(d&&(r->active||r->uncertain))d->day.contaminated=true;
 y_lamp_status(d,r,result);
 return result;
}
