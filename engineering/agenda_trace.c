/* Interval integration on an otherwise dark beacon. Synthetic register adapter,
 * same colour mapping, current limiter, cached frames and turn-off policy as ARM.
 * Nominal wake delays. Ignores asynchronous events and all execution time. */
#include "mock_ring.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct ep pass;
static bool solo;
static void scenario(unsigned model,unsigned brightness,int lights,int pulse){
 struct lamp_model m;
 struct y_device d={.s=&pass,.model=model};
 ep_init(&pass,(uint8_t[]){1,2,3,4,5,6},0,1,true);
 pass.edge_lights=y_raw_glass(model);
 pass.cfg.brightness=brightness;
 if(solo)pass.cfg.mode=EP_SOLO;
 if(!pulse)pass.cfg.options&=~EP_HAPTIC;
 lamp_init(&m,&pass);
 unsigned steps=0,ring_ms=0,motor_ms=0,starts=0,led_ms=0,code_ms=0,peak=0;
 for(unsigned i=0;i<(solo?100u:10u);i++){
  bool on=false;
  uint32_t origin=(i+1)*360000u;
  ep_tick(&pass,origin);
  /* 25 of each distance band, alternating departures/openings with
   * standalone timers. Cycle all rows so the D2 mixer sees every cue. */
  if(solo)ep_peek(&pass,i%4+1,i%4==3||(i/4)%3==2?0:i/4%5+1,(i/4)%3==0,!lights,pulse);
  else ep_cue(&pass,i/2+1,i%2==0,!lights,pulse);
  for(unsigned t=0;t<9000;){
   struct ep_output o;
   ep_tick(&pass,origin+t);ep_render(&pass,&o);lamp_poll(&m,&d);
   assert(!m.reason&&!(o.motor&&m.enabled));
   assert(ep_profile_id(&pass)==(solo?EP_OFF:EP_PASSIVE));
   if(!pass.cue_row&&!pass.peek_band&&!m.enabled)break;
   unsigned dt=pass.tone?15:(pass.cue_row||pass.peek_band)?40:1000;
   steps++;
   if(o.motor){
    motor_ms+=dt;
    if(!on)starts++;
   }
   on=o.motor;
   if(m.enabled)ring_ms+=dt;
   unsigned sum=0;
   for(unsigned k=0;k<30;k++)sum+=m.regs[0x14+k];
   assert(!sum||m.enabled);
   if(sum>peak)peak=sum;
   if(sum)led_ms+=dt;
   code_ms+=sum*dt;
   t+=dt;
  }
  assert(!m.enabled&&!pass.cue_row&&!pass.peek_band&&!pass.tone);
 }
 assert(m.starts==(lights?(solo?100:10):0)&&starts==(pulse?(solo?200:15):0));
 assert(lights==(code_ms>0)&&lights==(ring_ms>0));
 assert(pulse==(motor_ms>0));
 printf("%u,%u,%d,%d,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",model,brightness,lights,pulse,steps,
        m.starts,m.frames,ring_ms,led_ms,starts,motor_ms,code_ms,peak);
}
int main(int argc,char **argv){
 solo=argc==2&&!strcmp(argv[1],"solo");
 assert(argc==1||solo);
 for(unsigned model=1;model<=4;model++){
  for(unsigned i=0;i<4;i++)for(unsigned pulse=0;pulse<=1;pulse++)
   scenario(model,((unsigned[]){1,24,90,255})[i],1,pulse);
  scenario(model,90,0,1);
 }
 return 0;
}
