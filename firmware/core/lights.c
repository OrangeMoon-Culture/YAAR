#include "echo.h"
#include "demand.h"
#include "optics.h"
#include <string.h>
static const uint8_t colors[][3]={
 {242,244,255},{28,218,255},{255,166,32},{150,82,255},
 {29,245,135},{255,75,101},{255,229,65},{74,117,251}
};
static uint8_t ease(unsigned p){
 unsigned x=p<=1000?p:2000-p;
 return (uint8_t)(x*x*(3000u-2*x)/4000000u);
}
static unsigned isqrt(uint32_t x){
 uint32_t r=0;
 for(uint32_t b=128;b;b>>=1)if((r+b)*(r+b)<=x)r+=b;
 return r;
}
static uint8_t heart(unsigned p,bool reduced){
 if(reduced)return (uint8_t)(60+ease(p)*3/4);
 if(p<250)return 255;
 if(p<450)return 0;
 if(p<700)return 255;
 return (uint8_t)isqrt((2000-p)*65025u/1300u);
}
static void set(struct ep_output *o,unsigned i,unsigned color,unsigned level){
 if(i>=EP_PIXELS)return;
 for(int chan=0;chan<3;chan++)
  o->pixel[i][chan]=(uint8_t)((colors[color&7][chan]*level+127)/255);
}
static void fill(struct ep_output *o,unsigned color,unsigned level){
 for(unsigned i=0;i<EP_PIXELS;i++)set(o,i,color,level);
}
static void pattern(const struct ep *s,struct ep_output *o,bool *cue,unsigned *envelope){
 uint32_t now=s->now;
 unsigned p=s->phase;
 bool reduced=s->cfg.options&EP_REDUCE_FLASH;
 if(s->locating){fill(o,2,80+ease(p)*2/3);return;}
 if(s->connected||!s->bound||s->cfg.mode==EP_PAUSED)return;
 if(s->cfg.mode==EP_SOLO){
  if(s->cfg.options&EP_QUIET)return;
  if(s->peek_band){
   if(s->peek_dark)return;
   /* Right column from the top = time band. Left = matching itinerary row,
    * or the entire left column for the standalone timer. */
   if(s->peek_band==EP_SPLIT){
    set(o,4,3,180);set(o,5,3,180);
   }else{
    if(s->peek_row)set(o,10u-s->peek_row,s->peek_lead?2:1,220);
    else for(unsigned i=5;i<10;i++)set(o,i,4,170);
    for(unsigned i=0;i<s->peek_band;i++)set(o,i,0,230);
   }
   return;
  }
 }
 if(s->confirmed){
  uint32_t t=now-s->touched_at;
  if(t<1200) {
   if(reduced){for(unsigned i=0;i<=t/120;i++)set(o,i,3,225);}
   else if((t/200)%2==0)fill(o,3,255);
  }else if(t<EP_RECEIPT_MS){
   unsigned level=t<5200?255:(EP_RECEIPT_MS-t)/2;
   fill(o,3,level);
   if(s->echoed){
    /* Two separate white tips. A dark notch below each tip remains visible
     * without hue discrimination. The lower three rows stay violet. */
    set(o,0,0,level);set(o,9,0,level);
    set(o,1,3,0);set(o,8,3,0);
   }
  }
  return;
 }
 if(s->reminding){fill(o,4,40+ease(p)*3/4);return;}
 if(s->cue_row&&!s->armed&&!s->targeting&&
    !(s->cfg.mode==EP_TEAM&&(s->message_visible||s->guard_state==2))){
  uint32_t elapsed=now-s->cue_at;
  /* Keep the boost off between the short haptic pulses. Both pass designs
   * use the same logical top-to-bottom pairing as the printable schedule. */
  if(s->cue_dark||(s->cue_pulse&&elapsed<380))return;
  *cue=true;
  unsigned row=s->cue_row-1u;
  unsigned level=s->cue_lead?85+ease((elapsed%2400u)*5/6)*2/3:248;
  unsigned color=s->cue_lead?2:1;
  if(!s->cue_lead)fill(o,color,18);
  set(o,row,color,level);set(o,9-row,color,level);
  return;
 }
 if(s->cfg.mode==EP_TEAM) {
  if(s->message_visible){
   int32_t left=(int32_t)(s->msg.due-now);
   if(s->msg.cmd==EP_PHOTO){
    if(left<=0)fill(o,0,210);
    else for(int i=0;i<10;i++)set(o,i,2,(int32_t)(i*800)<left?180:0);
   }else {
    unsigned color=s->msg.cmd==EP_CALL?1:s->msg.cmd==EP_READY?4:2;
    fill(o,color,60+ease(p)/2);
   }
  }else if(s->guard_state==2)fill(o,2,10+ease(p)/4);
  else if(s->trend&&p<650){
   for(unsigned i=0;i<s->trend;i++){set(o,i,1,90);set(o,9-i,1,90);}
  }
  return;
 }
 if(s->armed||s->targeting){
  unsigned n=s->targeting?1+(now-s->near_at)/500:1;
  for(unsigned i=0;i<n&&i<10;i++)set(o,i,3,160);
  return;
 }
 if(s->cfg.mode==EP_SOLO||(s->cfg.options&EP_QUIET))return;
 if(s->cfg.mode==EP_SYNC){
  unsigned br=s->cfg.effect==EP_HEART?heart(p,reduced):
              s->cfg.effect==EP_BREATHE?102+ease(p)*3/5:255;
  *envelope=br;return;
 }
 if(s->alert){
  unsigned value=heart((now-s->alert_at)%2000,reduced);
  if(!s->topic)fill(o,s->cfg.color,value);
  else {
   /* One of four locations remains visible without colour perception. */
   unsigned k=s->topic==1?0:s->topic==2?1:s->topic==4?2:3;
   fill(o,s->cfg.color,value/10);set(o,k,1+k,value);set(o,9-k,1+k,value);
  }
  return;
 }
 if(s->timer_on) {
  for(unsigned i=0;i<10;i++)if(i*10<o->timer_pc)set(o,i,1,32);
 }else if(s->cfg.mode==EP_ANCHOR){
  set(o,(p/200)%10,2,120);
 }
}
/* Apply current limits at the crest, before modulation. Limiting each
 * interpolated frame independently would flatten white breathing at the top.
 * The sum of five PWM codes on each side is rounded just once. Send the
 * residual from the middle out in mirror pairs. No temporal dithering. */
static void rhythm_pixels(const struct ep *s,struct ep_output *o,unsigned bright,unsigned level){
 if(!bright||!level)return;
 uint8_t v[3];
 memcpy(v,colors[s->cfg.color&7],3);
 if(s->edge_lights)y_apfa_mix(v);
 unsigned div=EP_PIXELS*(v[0]+v[1]+v[2]);
 if(div<12u*255)div=12u*255;
 unsigned strongest=v[0]>=v[1]?0:1;
 if(v[2]>v[strongest])strongest=2;
 unsigned visible=0,maximum=0,area=div/2u;
 static const uint8_t order[]={3,1,0,2,4};
 for(unsigned k=0;k<3;k++){
  /* Round cumulative peaks, so even at minimum brightness the side
   * cannot exceed six full channels. Scale only after fixing this mix. */
  area+=v[k]*bright*12u*5u;
  unsigned crest=area/div-maximum;
  unsigned count=(crest*level+127u)/255u;
  maximum+=crest;
  visible+=count;
  for(unsigned i=0;i<5;i++)
   o->pixel[i][k]=o->pixel[9-i][k]=(uint8_t)(count/5+(order[i]<count%5));
 }
 if(!visible)o->pixel[2][strongest]=o->pixel[7][strongest]=1;
 /* Retreat to three mirrored pairs at the bottom in cover mode. The two
  * closest lamps account for most of the white-pouch return. Keep the
  * original crest for USB budgeting, so other pixels cannot get brighter. */
 if(s->daylight_limit&&s->daylight_shade){
  for(unsigned i=0;i<2;i++)for(unsigned k=0;k<3;k++){
   unsigned v=o->pixel[i][k]*(255u-s->daylight_shade);
   o->pixel[i][k]=o->pixel[9-i][k]=(uint8_t)((v+127u)/255u);
  }
 }
 o->crest=(uint16_t)(2u*maximum);
}
void ep_render(const struct ep *s,struct ep_output *o){
 memset(o,0,sizeof(*o));o->page=s->page;
 if(s->asleep)return;
 uint32_t t=s->now;
 o->trend=s->trend;o->topic=s->alert?s->topic:0;
 o->signal=s->message_visible?s->last_cmd:0;
 o->fault=s->io_fault?2:s->count>=EP_CAP?1:0;
 if(s->timer_on&&s->timer_ms){
  uint32_t elapsed=t-s->timer_at;
  if(elapsed<s->timer_ms)o->timer_pc=(uint8_t)(100-elapsed*100/s->timer_ms);
 }
 if(s->connected)o->indicator=EP_BLUE;
 else if(!s->bound)o->indicator=(t%600<200)?EP_BLUE:EP_DARK;
 else if(o->fault)o->indicator=EP_AMBER;
 else if(s->low)o->indicator=(t%1000<200)?EP_AMBER:EP_DARK;
 else if(s->feedback)o->indicator=EP_GREEN;
 else if(s->cfg.mode==EP_RADAR&&(!ep_hand_lock(s)||s->armed||s->confirmed)&&t%3000<130)o->indicator=EP_BLUE;
 else if(s->cfg.mode==EP_TEAM&&t%2000<200)o->indicator=EP_BLUE;
 else if(s->cfg.mode==EP_SYNC&&t%2000<120)o->indicator=EP_GREEN;
 uint32_t pulse=t-s->tone_at;
 if(s->tone&&s->haptic&&y_may_start(s,Y_LOAD_MOTOR)&&pulse<700){
  if(s->haptic==EP_SPLIT){
   o->motor=(pulse<85||(pulse>=550&&pulse<635));
   return;
  }
  if(pulse/220u<s->haptic&&pulse%220u<85)o->motor=1;
  /* The gaps are part of one tactile signal, not separate opportunities
   * for a boost inrush. Reserve another 55 ms after the final pulse. */
  if(pulse<220u*(s->haptic-1u)+140u)return;
 }
 bool cue=false;unsigned envelope=256;
 pattern(s,o,&cue,&envelope);
 if(!ep_high_load(s)){memset(o->pixel,0,sizeof o->pixel);o->motor=0;return;}
 unsigned brightness=s->cfg.brightness;
 if(s->daylight_limit&&brightness>s->daylight_cap)brightness=s->daylight_cap;
 if(s->conserve){
  unsigned limit=s->conserve==1?56:24;
  if(brightness>limit)brightness=limit;
 }
 if(envelope<=255){rhythm_pixels(s,o,brightness,envelope);return;}
 if(s->edge_lights)for(unsigned i=0;i<EP_PIXELS;i++)y_apfa_mix(o->pixel[i]);
 /* Keep the whole ring below 12 fully driven channels in steady state.
    Current-limited in hardware even if software stops refreshing. */
 unsigned total=0;
 for(int i=0;i<EP_PIXELS;i++)for(int k=0;k<3;k++)total+=o->pixel[i][k];
 unsigned div=total>12*255?total:12*255,rounded=0;
 for(unsigned i=0;i<EP_PIXELS;i++){
  uint8_t *v=o->pixel[i];
  bool contact=(s->confirmed&&t-s->touched_at<5200u)||
               (!s->confirmed&&(s->armed||s->targeting)&&!s->reminding&&!s->locating);
  bool picture=s->cfg.mode==EP_TEAM&&s->message_visible&&s->msg.cmd==EP_PHOTO&&!s->reminding;
  bool marked=(s->peek_band||contact||picture)&&(v[0]|v[1]|v[2]);
  unsigned peak=v[0]>=v[1]?0:1;
  if(v[2]>v[peak])peak=2;
  for(int k=0;k<3;k++)v[k]=(uint8_t)(((uint32_t)v[k]*brightness*12u+div/2)/div);
  /* Preserve one PWM count on an cue, query, photo or touch if all channels
   * round to zero. Never lift an intentionally blank, busy or motor frame. */
  if(brightness&&(marked||(cue&&(i+1==s->cue_row||EP_PIXELS-i==s->cue_row)))&&
     !(v[0]|v[1]|v[2]))v[peak]=1;
  rounded+=v[0]+v[1]+v[2];
 }
 /* Independently rounded RGB values can overshoot 3060 by up to 15.
  * Correct only that surplus. Shave the strongest outputs together where
  * possible, never destroy a one-count row, contact or countdown marker. */
 while(rounded>12u*255u){
  unsigned high=0;
  for(unsigned i=0;i<EP_PIXELS;i++)for(unsigned k=0;k<3;k++)
   if(o->pixel[i][k]>high)high=o->pixel[i][k];
  for(unsigned i=0;i<EP_PIXELS&&rounded>12u*255u;i++){
   unsigned p=(i&1)?9-i/2:i/2;
   for(unsigned k=0;k<3;k++)if(o->pixel[p][k]==high){
    --o->pixel[p][k];--rounded;break;
   }
  }
 }
}
