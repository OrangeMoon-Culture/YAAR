/* Independent GDEY0154D67 / 200 x 200 full refresh reference. */
#include "panel.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(v) do{if(!(v)){fprintf(stderr,"%d: %s\n",__LINE__,#v);exit(1);}}while(0)
static unsigned stage,events,interrupt_at,rx,cuts;
static int fail_busy;
static bool rail,reset_seen;
static uint8_t input[5000],out[5000],immutable[5000];
static uint32_t t,asserted,released,slept,triggered;

static int pass(void){return ++events==interrupt_at?-1:0;}
static int power(bool on){
 CHECK(on!=rail);rail=on;
 if(!on){cuts++;return 0;}
 asserted=t;return pass();
}
static int reset(unsigned low_ms){
 CHECK(rail&&!reset_seen&&t-asserted>=10&&low_ms>=10);
 reset_seen=true;
 t+=low_ms;released=t;
 return pass();
}
static int busy(void){
 CHECK(rail);
 if(fail_busy==1)return 1;
 if(fail_busy==2)return 0;
 if(fail_busy==3)return -1;
 if(fail_busy==4&&rx>=200)return 1;
 if(fail_busy==5&&stage==12)return 1;
 return stage==12&&t-triggered<2900;
}
static const uint8_t program[][6]={
 {0x12,0},{0x01,3,0xc7,0,0},{0x11,1,1},{0x44,2,0,0x18},{0x45,4,0xc7,0,0,0},
 {0x3c,1,5},{0x18,1,0x80},{0x4e,1,0},{0x4f,2,0xc7,0},{0x24,0},
 {0x22,1,0xf7},{0x20,0},{0x10,1,1}
};
static int command(uint8_t cmd,const uint8_t *p,size_t n){
 CHECK(rail&&reset_seen&&t-released>=10&&stage<13);
 const uint8_t *s=program[stage];
 CHECK(cmd==s[0]&&n==s[1]&&(!n||!memcmp(s+2,p,n)));
 CHECK(rx==(stage>=10?5000:0));
 if(cmd==0x20)triggered=t;
 if(cmd==0x10){CHECK(t-triggered>=2900);slept=t;}
 stage++;
 return pass();
}
static int send(const uint8_t *data,size_t n){
 CHECK(rail&&stage==10&&rx<5000&&n==200);
 memcpy(out+rx,data,n);
 rx+=n;
 return pass();
}
static uint32_t clock_ms(void){return t;}
static const struct y_panel_ops bus={power,reset,busy,command,send,clock_ms};
static int cycle(unsigned index,int failure,unsigned interval){
 struct y_panel h;
 t=UINT32_MAX-105;
 stage=rx=events=cuts=0;
 fail_busy=failure;interrupt_at=index;reset_seen=false;
 memcpy(immutable,input,5000);
 memset(out,0xcd,sizeof out);
 panel_init(&h,bus,t,false,Y_GDEY_D67);
 int rc=panel_start(&h,t,input);
 for(unsigned i=0;i<=12000&&!rc;i++){t+=interval;rc=panel_poll(&h,t);}
 if(!rc||cuts!=1||rail||h.image||panel_can_refresh(&h,t+179999))
  fprintf(stderr,"event=%u busy=%d rc=%d cuts=%u elapsed=%u\n",index,failure,rc,cuts,t-h.refresh);
 CHECK(rc&&cuts==1&&!rail&&!h.image&&!panel_can_refresh(&h,t+179999));
 CHECK(!memcmp(input,immutable,5000));
 if(rc>0)CHECK(stage==13&&t-slept>=100&&rx==5000);
 return rc;
}
static unsigned bit(const uint8_t *p,unsigned i){return (p[i/8]>>(7-i%8))&1;}
int main(void){
 static uint16_t ids[40000];
 for(unsigned plane=0;plane<16;plane++){
  memset(input,0,sizeof input);
  for(unsigned i=0;i<40000;i++)
   if(i&(1u<<plane))input[i/8]|=(uint8_t)(128>>(i%8));
  CHECK(cycle(0,0,1+plane)==1);
  for(unsigned wire=0;wire<40000;wire++)ids[wire]|=(uint16_t)(bit(out,wire)<<plane);
 }
 for(unsigned src=0;src<40000;src++){
  /* Slot index is determined by the physical glass coordinates, independently
   * of how the firmware assembles its 8-row tiles. */
  unsigned x=src%200,y=src/200;
  CHECK(ids[x*200+(199-y)]==src);
 }
 puts("PASS D67 40000 unique pixel IDs through 16 bit planes, CCW glass compensated, original storage unchanged.");
 for(unsigned pattern=0;pattern<3;pattern++){
  for(unsigned i=0;i<5000;i++)input[i]=pattern==0?0:pattern==1?255:(i*17+i/37)&255;
  CHECK(cycle(0,0,15)==1);
  for(unsigned i=0;i<40000;i++)CHECK(bit(out,i)==bit(input,ids[i]));
 }
 unsigned count=events;
 CHECK(count==40);
 for(unsigned i=1;i<=count;i++)CHECK(cycle(i,0,15)<0);
 for(int i=1;i<=5;i++)CHECK(cycle(0,i,15)<0);
 printf("PASS D67 exact full-update transcript, %u interruption sites, BUSY missing/stuck/read error/mid-frame/timeout, recovery cooldown and clock wrap.\n",count);
 return 0;
}
