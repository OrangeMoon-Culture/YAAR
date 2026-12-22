/* GPIO and I2C failure injection for the same rail driver compiled for Zephyr. */
#include "lamp_policy.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned checks;
#define CHECK(e) do{++checks;if(!(e)){fprintf(stderr,"line %u: %s\n",__LINE__,#e);exit(1);}}while(0)
static uint8_t red[Y_COLOURS]={50},green[Y_COLOURS]={0,50},blank[Y_COLOURS];
struct probe {
 unsigned ms,attempts,enabled,readback,transfers,drop_on,bad_on;
 unsigned good_mask,good_checks,read_fail,fail_select;
 int mv;
 bool on,monitored,missing,stuck,bad_echo;
 uint8_t regs[256];
};
static int select_rail(void *ctx,enum y_switch mode){
 struct probe *p=ctx;
 if(p->fail_select==(unsigned)mode+1)return -1;
 if(mode==Y_DISABLE){
  p->on=p->monitored=false;
  memset(p->regs,0,sizeof p->regs);
 }else if(mode==Y_ENABLE){
  CHECK(!p->on&&!p->monitored);
  p->ms=0;p->enabled++;p->on=true;
 }else{
  CHECK(p->on&&!p->monitored&&p->ms>=2&&p->ms<=6);
  p->monitored=true;
 }
 return 0;
}
static int good(void *ctx){
 struct probe *p=ctx;
 if(++p->good_checks==p->read_fail)return -1;
 if(p->stuck)return 1;
 if(!p->on||p->missing)return 0;
 return !!(p->good_mask&(1u<<p->ms));
}
static int measure(void *ctx){
 struct probe *p=ctx;
 CHECK(!p->on);p->attempts++;
 return p->mv;
}
static void wait_ms(void *ctx){
 struct probe *p=ctx;
 CHECK(p->on&&!p->monitored&&p->ms<6);
 p->ms++;
}
static int transfer(struct probe *p,unsigned addr){
 CHECK(p->on&&p->monitored&&addr==Y_LP);
 if(++p->transfers==p->drop_on)p->on=false;
 return p->bad_on==p->transfers?-1:0;
}
static int reg_write(void *ctx,uint8_t addr,uint8_t reg,const uint8_t *data,size_t n){
 struct probe *p=ctx;
 if(transfer(p,addr))return -1;
 if(reg==0)CHECK(n==1&&*data==0x40&&p->regs[0]==0);
 else if(reg==1)CHECK(n==1&&*data==0x1c&&p->regs[0]==0x40);
 else {
  CHECK(reg==0x14&&n==30&&p->regs[1]==0x1c&&p->readback);
  if(!p->on)return -1;
 }
 memcpy(p->regs+reg,data,n);
 return 0;
}
static int reg_read(void *ctx,uint8_t addr,uint8_t reg,uint8_t *data,size_t n){
 struct probe *p=ctx;
 if(transfer(p,addr))return -1;
 CHECK(reg==1&&n==1);
 *data=p->bad_echo?0:p->regs[reg];
 ++p->readback;
 return 0;
}
static struct y_ring mock(struct probe *p){
 *p=(struct probe){.mv=3650,.good_mask=0xfe};
 return (struct y_ring){.io={{p,reg_read,reg_write},select_rail,good,measure,wait_ms}};
}
static void boot(void){
 struct probe p;
 struct y_ring r=mock(&p);
 CHECK(!y_ring_render(&r,109,blank)&&!p.attempts&&!p.enabled);
 CHECK(!y_ring_render(&r,110,red)&&p.ms==2&&p.transfers==4&&p.on);
 CHECK(!memcmp(p.regs+0x14,red,Y_COLOURS));
 CHECK(!y_ring_render(&r,115,red)&&p.transfers==4);
 CHECK(!y_ring_render(&r,125,green)&&p.transfers==5);
 CHECK(!memcmp(p.regs+0x14,green,Y_COLOURS));
 CHECK(!y_ring_render(&r,126,blank)&&p.transfers==6&&p.on);
 CHECK(!memcmp(p.regs+0x14,blank,Y_COLOURS));
 CHECK(!y_ring_render(&r,375,blank)&&p.on);
 CHECK(!y_ring_render(&r,376,blank)&&!p.on&&!r.active);
 CHECK(!y_ring_off(&r));
 CHECK(!y_ring_render(&r,377,red)&&p.transfers==10);
 /* A falling edge invalidates even a frame matching the entire last buffer. */
 p.missing=true;
 CHECK(y_ring_render(&r,378,red)==Y_LAMP_RAIL&&!p.on&&!r.active);
 p.missing=false;
 CHECK(y_ring_render(&r,3377,red)==Y_LAMP_COOLDOWN&&!p.on);
 CHECK(!y_ring_render(&r,3378,red)&&p.on&&p.transfers==14);
 CHECK(!y_ring_off(&r));
 CHECK(y_ring_render(&r,3379,NULL)==Y_LAMP_BUS&&!p.on);
}
static void edges(void){
 struct probe p;
 for(unsigned mask=0;mask<64;mask++){
  struct y_ring r=mock(&p);p.good_mask=mask<<1;
  unsigned consecutive=mask&(mask>>1);
  enum y_lamp_result result=y_ring_render(&r,32,red);
  if(consecutive){
   unsigned i=2;
   while(!(consecutive&1)){i++;consecutive>>=1;}
   CHECK(!result&&p.ms==i&&p.transfers==4&&p.on);
  }else CHECK(result==Y_LAMP_RAIL&&p.ms==6&&!p.transfers&&!p.on);
 }
 for(int mv=-1;mv<=4501;mv++){
  struct y_ring r=mock(&p);p.mv=mv;
  enum y_lamp_result e=y_ring_render(&r,0,red);
  if(mv<3650||mv>4280)CHECK(e==Y_LAMP_DIM&&!p.enabled&&!p.transfers);
  else CHECK(!e&&p.on&&p.transfers==4);
 }
 struct y_ring r=mock(&p);
 p.mv=3649;
 uint32_t when=UINT32_MAX-125;
 CHECK(y_ring_render(&r,when,red)==Y_LAMP_DIM);
 p.mv=3651;
 CHECK(y_ring_render(&r,when+2999,green)==Y_LAMP_COOLDOWN&&p.attempts==1);
 CHECK(!y_ring_render(&r,when+3000,green)&&p.attempts==2);
 p.mv=3550;
 CHECK(!y_ring_render(&r,when+3001,red)&&p.attempts==2);
 CHECK(!y_ring_off(&r)&&y_ring_render(&r,when+3002,red)==Y_LAMP_DIM);
}
static void failures(void){
 struct probe p;
 struct y_ring r=mock(&p);
 p.stuck=true;
 CHECK(y_ring_render(&r,0,red)==Y_LAMP_RAIL&&!p.enabled);
 p.stuck=false;
 CHECK(y_ring_render(&r,2999,red)==Y_LAMP_COOLDOWN&&!p.enabled);
 CHECK(!y_ring_render(&r,3000,red));
 p.fail_select=1;
 CHECK(y_ring_off(&r)==Y_LAMP_RAIL&&r.uncertain);
 CHECK(y_ring_render(&r,3001,green)==Y_LAMP_RAIL&&p.transfers==4);
 p.fail_select=0;
 CHECK(!y_ring_render(&r,3002,blank)&&!p.on&&!r.uncertain);
 for(unsigned stage=2;stage<=3;stage++){
  r=mock(&p);p.fail_select=stage;
  CHECK(y_ring_render(&r,0,red)==Y_LAMP_RAIL&&!p.on&&!p.transfers);
 }
 r=mock(&p);p.bad_echo=true;
 CHECK(y_ring_render(&r,0,red)==Y_LAMP_BUS&&!p.on&&p.transfers==3);
 for(unsigned n=1;n<=4;n++){
  r=mock(&p);p.bad_on=n;
  CHECK(y_ring_render(&r,0,red)==Y_LAMP_BUS&&!p.on&&!r.active&&p.transfers==n);
  r=mock(&p);p.drop_on=n;
  CHECK(y_ring_render(&r,0,red)==Y_LAMP_RAIL&&!p.on&&!r.active&&p.transfers==n);
 }
 r=mock(&p);CHECK(!y_ring_render(&r,0,red));
 unsigned calls=p.good_checks;
 for(unsigned i=1;i<=calls;i++){
  r=mock(&p);p.read_fail=i;
  CHECK(y_ring_render(&r,0,red)==Y_LAMP_RAIL&&!p.on&&!r.active);
 }
 r=mock(&p);r.io.bus.write=NULL;
 CHECK(y_ring_render(&r,0,green)==Y_LAMP_BUS&&!p.enabled);
 r=mock(&p);r.io.wait_ms=NULL;
 CHECK(y_ring_render(&r,0,green)==Y_LAMP_RAIL&&!p.enabled);
}
static void repeated_faults(void){
 struct probe p;
 struct y_ring r=mock(&p);
 static struct ep s;
 struct y_device d={.s=&s};
 struct ep_output o={0};
 s.battery=3800;s.connected=true;
 const uint32_t base=UINT32_MAX-1000;
 p.missing=true;
 for(unsigned j=0;j<3;j++){
  CHECK(y_lamp_update(&d,&r,base+j*3000u,red)==Y_LAMP_RAIL);
  CHECK(r.strikes==j+1&&d.lamp_hold==(j==2));
 }
 CHECK(d.faults==YF_LED_RAIL);
 p.missing=false;
 for(unsigned t=9000;t<=86400000u;t+=1000){
  CHECK(y_lamp_update(&d,&r,base+t,red)==Y_LAMP_LOCKED);
 }
 CHECK(p.enabled==3&&d.lamp_hold&&!p.on);
 d.test=5;d.probe=true;d.test_at=s.now=base+86401000u;
 y_test_pattern(&d,&o);
 CHECK(!o.motor&&o.pixel[9][1]==24&&o.pixel[9][0]==0);
 CHECK(!y_lamp_update(&d,&r,s.now,&o.pixel[0][0])&&r.probing&&p.enabled==4);
 s.now+=599;
 CHECK(!y_lamp_update(&d,&r,s.now,green)&&r.probing&&d.lamp_hold);
 /* A disconnect midway through the check must leave the latch set. */
 s.connected=false;
 y_test_pattern(&d,&o);
 CHECK(!d.test);
 CHECK(y_lamp_update(&d,&r,++s.now,red)==Y_LAMP_LOCKED&&!p.on);
 s.connected=true;
 d.test=5;d.probe=true;d.test_at=s.now+=4000;
 CHECK(!y_lamp_update(&d,&r,s.now,green)&&p.on);
 CHECK(y_ring_loss(&r,s.now+200)==Y_LAMP_RAIL);
 CHECK(y_lamp_update(&d,&r,s.now+700,green)==Y_LAMP_LOCKED&&!p.on);
 CHECK(d.lamp_hold);
 p.mv=3580;
 d.test=5;d.probe=true;d.test_at=s.now+=4000;
 CHECK(y_lamp_update(&d,&r,s.now,green)==Y_LAMP_DIM&&!p.on&&d.lamp_hold);
 p.mv=3750;
 d.test=5;d.probe=true;d.test_at=s.now+=4000;
 CHECK(y_lamp_update(&d,&r,s.now,green)==Y_LAMP_OK&&r.probing);
 CHECK(y_lamp_update(&d,&r,s.now+600,green)==Y_LAMP_OK&&!r.probing);
 CHECK(!d.lamp_hold&&!r.strikes&&d.faults==YF_LED_RAIL);
 s.now+=1501;
 y_test_pattern(&d,&o);CHECK(!d.test&&!d.probe);
 CHECK(!y_ring_off(&r));
 p.mv=3580;
 for(unsigned i=1;i<=5;i++)CHECK(y_ring_render(&r,s.now+3000*i,red)==Y_LAMP_DIM&&!r.strikes);
 p.mv=3750;p.stuck=true;
 CHECK(y_ring_render(&r,s.now+20000,red)==Y_LAMP_RAIL&&r.strikes==1);
 CHECK(y_ring_render(&r,s.now+79999,red)==Y_LAMP_RAIL&&r.strikes==2);
 CHECK(y_ring_render(&r,s.now+139999,red)==Y_LAMP_RAIL&&r.strikes==1);
}
static void limit(void){
 static struct ep s;
 struct y_device d={.s=&s};
 struct ep_output o={0};
 s.usb=true;s.connected=true;s.battery=3800;
 CHECK(y_usb_limit(&d));
 d.usb_high=1;CHECK(!y_usb_limit(&d));
 d.energy.usb_hold=true;CHECK(y_usb_limit(&d));
 s.usb=false;CHECK(!y_usb_limit(&d));
 d.test=3;y_test_pattern(&d,&o);CHECK(o.pixel[0][2]==72);
 y_light_budget(&o,true);
 CHECK(o.pixel[5][2]==30&&o.pixel[1][1]==0);
 d.test=5;y_test_pattern(&d,&o);y_light_budget(&o,true);
 CHECK(o.pixel[0][1]==24&&o.pixel[3][2]==0);
 /* Every possible sum, including all channels lit, in packed and spread frames. */
 for(unsigned sum=0;sum<=255*Y_COLOURS;sum++)for(unsigned spread=0;spread<2;spread++){
  unsigned left=sum;
  for(unsigned i=0;i<Y_COLOURS;i++){
   unsigned v=spread?left/(Y_COLOURS-i):left>255?255:left;
   o.pixel[i/3][i%3]=(uint8_t)v;left-=v;
  }
  o.motor=1;o.indicator=EP_BLUE;
  struct ep_output old=o;
  y_light_budget(&o,false);
  CHECK(!memcmp(o.pixel,old.pixel,sizeof o.pixel));
  y_light_budget(&o,true);
  unsigned got=0;
  for(unsigned i=0;i<Y_COLOURS;i++){
   unsigned v=o.pixel[i/3][i%3];got+=v;
   CHECK(v<=old.pixel[i/3][i%3]);
  }
  CHECK(o.indicator==EP_BLUE&&o.motor==1&&got<=Y_USB_PWM);
  CHECK(sum<=Y_USB_PWM?sum==got:got>Y_USB_PWM-Y_COLOURS);
 }
 puts("PASS weak USB light cap, sticky hold, diagnostic patterns and all 7651 duty sums in two distributions");
}
int main(void){
 boot();edges();failures();repeated_faults();limit();
 printf("PASS persistent failure lockout for 24 h, authenticated trial pattern, disconnect, brownout, recovery and 60 s reset\n");
 printf("PASS %u assertions: PG qualification (64 traces), cached frames, startup voltage, wrap, reset and injected I2C/GPIO faults\n",checks);
 return 0;
}
