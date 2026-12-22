/* GPIO and I2C failure injection for the same rail driver compiled for Zephyr. */
#include "ring.h"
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
int main(void){
 boot();edges();failures();
 printf("PASS %u assertions: PG qualification (64 traces), cached frames, startup voltage, wrap, reset and injected I2C/GPIO faults\n",checks);
 return 0;
}
