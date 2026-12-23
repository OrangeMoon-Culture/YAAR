#include "lamp_policy.h"
#include "optics.h"
#include <string.h>

/* Apply last, including diagnostic frames. Limit the sum of linear duty codes,
 * not the peak converter or motor current. Preserve the request in s->cfg. */
void y_light_budget(struct ep_output *o,bool limit){
 if(!limit)return;
 unsigned sum=0;
 for(unsigned i=0;i<EP_PIXELS;i++)for(unsigned j=0;j<3;j++)sum+=o->pixel[i][j];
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
 memset(o->pixel,0,sizeof o->pixel);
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
enum y_lamp_result y_lamp_update(struct y_device *d,struct y_ring *r,uint32_t now,const uint8_t *rgb){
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
 }else result=y_ring_render(r,now,rgb);
 y_lamp_status(d,r,result);
 return result;
}
