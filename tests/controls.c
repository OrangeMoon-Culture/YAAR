#include "controls.h"
#include <stdio.h>
#include <stdlib.h>
static uint64_t checked;
#define CHECK(cond) do{if(!(cond)){fprintf(stderr,"line %d: %s\n",__LINE__,#cond);exit(1);}checked++;}while(0)

static struct y_buttons buttons;
static uint32_t t;
static int events[32];
static unsigned count;
static void repeat(unsigned key,unsigned ms){
 for(unsigned i=0;i<ms;i++){
  int event=y_keys_step(&buttons,(uint8_t)key,t++);
  if(event>=0){CHECK(count<32);events[count++]=event;}
 }
}
static void reset(unsigned key){
 count=0;t=UINT32_MAX-1997;y_keys_init(&buttons,(uint8_t)key,t);
}
static void one(int event){
 repeat(0,370);CHECK(count==1&&events[0]==event&&!y_keys_active(&buttons));
}
static void gestures(void){
 for(int k=1;k<=3;k++){
  reset(k);repeat(k,4500);repeat(0,500);CHECK(!count);
  repeat(k,2);repeat(0,10);repeat(k,5);repeat(0,400);CHECK(!count);
  repeat(k,50);repeat(0,12);repeat(k,3);one(k==1?EP_LEFT:k==2?EP_RIGHT:EP_BOTH);
  reset(0);repeat(k,1999);one(k==1?EP_LEFT:k==2?EP_RIGHT:EP_BOTH);
  for(int d=2000;d<5500;d+=71){
   reset(0);repeat(k,d);one(k==1?EP_LEFT_LONG:k==2?EP_RIGHT_LONG:EP_BOTH_LONG);
  }
 }
 for(unsigned k=1;k<3;k++){
  for(unsigned gap=30;gap<=Y_KEY_DOUBLE_MS;gap++){
   reset(0);repeat(k,90);repeat(0,gap);repeat(k,70);one(k==1?EP_DOUBLE:EP_RIGHT_DOUBLE);
  }
  for(unsigned gap=Y_KEY_DOUBLE_MS+1;gap<=405;gap++){
   reset(0);repeat(k,90);repeat(0,gap);repeat(k,80);repeat(0,350);
   CHECK(count==2&&events[0]==events[1]&&events[0]==(k==1?EP_LEFT:EP_RIGHT));
  }
  reset(0);repeat(k,90);repeat(0,70);repeat(3-k,70);repeat(0,500);
  CHECK(count==2&&events[0]!=events[1]);
  for(unsigned offset=26;offset<=300;offset++){
   reset(0);repeat(k,offset);repeat(3,90);repeat(k,40);repeat(0,400);
   if(offset<=Y_KEY_CHORD_MS)CHECK(count==1&&events[0]==EP_BOTH);
   else CHECK(!count);
  }
  reset(0);repeat(k,60);repeat(3,2050);repeat(3-k,3000);one(EP_BOTH_LONG);
  reset(0);repeat(k,60);repeat(3,90);repeat(3-k,3000);one(EP_BOTH);
 }
 printf("PASS debounce, boot-held keys, all chord/double-press boundaries, release at 1999/2000ms, timer wrap\n");
}
static void power(void){
 for(int a=-1;a<=3600;a++)for(int b=-1;b<=3600;b++){
  bool valid_a=(a-720u)<=1400u&&(unsigned)b<150u;
  bool valid_b=(b-720u)<=1400u&&(unsigned)a<150u;
  CHECK(y_cc_side(a,b)==(valid_a?1:valid_b?2:0));
 }
 unsigned last=0;
 for(unsigned i=0;i<4095;i++){
  unsigned mv=y_adc_mv(i,true);double exact=i*(3600.0*147)/(4096*47);
  CHECK(mv>=last&&mv-exact<=.501&&exact-mv<=.501);last=mv;
  CHECK(y_adc_mv(i,false)==(i*3600+2048)/4096);
 }
 CHECK(y_adc_mv(4095,false)==UINT16_MAX);
 printf("PASS all 12974404 ordered CC pairs from -1 to 3600mV and 4096 ADC codes\n");
 struct y_cc c={0};t=UINT32_MAX-30;
 for(int k=0;k<1000;k++){
  for(int i=0;i<6;i++){
   CHECK(!y_cc_step(&c,t,true,720,149));t+=10;
  }
  CHECK(y_cc_step(&c,t,true,2120,0));t+=10;
  CHECK(!y_cc_step(&c,t,true,0,1000));t+=10;
  for(int i=0;i<6;i++){y_cc_step(&c,t,true,0,1200);t+=10;}
  CHECK(c.on);
  switch(k%6){
   case 0:CHECK(!y_cc_step(&c,t,false,0,1200));break;
   case 1:CHECK(!y_cc_step(&c,t,true,0,719));break;
   case 2:CHECK(!y_cc_step(&c,t,true,150,720));break;
   case 3:CHECK(!y_cc_step(&c,t,true,0,2121));break;
   case 4:t+=Y_CC_LEASE_MS;CHECK(!y_cc_step(&c,t,true,0,1200));break;
   case 5:CHECK(!y_cc_step(&c,t,true,-1,1200));break;
  }
  t+=10;
 }
 /* A valid sample must be acted on within 4ms. Budget includes 10% timing
    margin and one millisecond of scheduling quantization at each end. */
 CHECK((Y_CC_LEASE_MS*11+9)/10+4+2<60);
 printf("PASS 1000 qualify/downgrade cycles, role swap, missing PGOOD, late/invalid sample\n");
}
static void pack(void){
 struct y_pack p={0};
 for(unsigned i=0;i<2000;i++){
  uint32_t t=UINT32_MAX-1200+i;
  CHECK(!y_pack_step(&p,t,false,true,3900,true));
  CHECK(!y_pack_step(&p,t,true,true,3900,true));
  CHECK(!y_pack_step(&p,t+250,true,true,3900,false));
  CHECK(!y_pack_step(&p,t+500,true,true,3900,true));
  CHECK(!y_pack_step(&p,t+800,true,true,3900,false));
  CHECK(y_pack_step(&p,t+900,true,true,3900,true));
  CHECK(y_pack_step(&p,t+1600,true,true,3900,false));
  switch(i%5){
   case 0:CHECK(!y_pack_step(&p,t+1601,true,false,3900,false));break;
   case 1:CHECK(!y_pack_step(&p,t+1601,false,true,3900,false));break;
   case 2:CHECK(!y_pack_step(&p,t+1601,true,true,2399,true));break;
   case 3:CHECK(!y_pack_step(&p,t+1601,true,true,4281,true));break;
   case 4:CHECK(!y_pack_step(&p,t+2401,true,true,3900,false));break;
  }
  CHECK(!p.good&&!p.on);
  CHECK(!y_pack_step(&p,t+2402,true,true,4200,false));
 }
 for(unsigned i=0;i<500;i++){
  bool high=(i&1u)!=0;
  CHECK(!y_pack_step(&p,i*10,true,high,4100,true));
 }
 CHECK(!y_pack_step(&p,8000,true,true,4100,true));
 CHECK(p.good==1);
 CHECK(!y_pack_step(&p,8500,true,true,4100,true));
 CHECK(!y_pack_step(&p,8799,true,true,4100,true));
 CHECK(y_pack_step(&p,8800,true,true,4100,false));
 printf("PASS pack interlock, 2000 loss cases, 500 bouncing edges, stale readings, clock wrap\n");
}
int main(void){
 gestures();power();pack();
 printf("TOTAL %llu assertions\n",(unsigned long long)checked);
 return 0;
}
