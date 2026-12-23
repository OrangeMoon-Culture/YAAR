/* Protocol transcript checked independently against SLOS854D. */
#include "haptics.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

struct jig {
 uint32_t ms,us;
 unsigned ops,fail,stale,corrupt,drives,arms,cuts,first_drive,resets,op_us;
 uint8_t reg[256],status;
 bool powered,stuck_reset;
 int grant;
};
static uint32_t time_ms(void *arg){return ((struct jig*)arg)->ms;}
static void delay(void *arg,unsigned ms){((struct jig*)arg)->ms+=ms;}
static int enable(void *arg){
 struct jig *j=arg;
 assert(!j->powered);
 j->arms++;
 if(j->grant==1)j->powered=true;
 return j->grant;
}
static void cut(void *arg){
 struct jig *j=arg;
 j->powered=false;j->cuts++;
}
static int transaction(struct jig *j,uint8_t addr,size_t n){
 assert(j->powered&&addr==0x5a&&n==1);
 unsigned k=++j->ops;
 j->us+=j->op_us?j->op_us:440;
 j->ms+=j->us/1000;
 j->us%=1000;
 if(k==j->stale)j->ms+=120;
 return k==j->fail?-1:0;
}
static int read1(void *arg,uint8_t addr,uint8_t r,uint8_t *v,size_t n){
 struct jig *j=arg;
 if(transaction(j,addr,n))return -1;
 *v=(r==0?j->status:j->reg[r])^(j->corrupt==j->ops?1:0);
 return 0;
}
static int write1(void *arg,uint8_t addr,uint8_t r,const uint8_t *v,size_t n){
 struct jig *j=arg;
 if(transaction(j,addr,n))return -1;
 /* Reject register addresses outside the small approved set, including OTP. */
 switch(r){
  case 1:
   assert(*v==0x80||*v==0x40||*v==0||*v==5);
   if(*v==0x80){
    j->resets++;
    if(!j->stuck_reset){memset(j->reg,0,sizeof j->reg);j->reg[1]=0x40;return 0;}
   }
   if(*v==5)assert(!j->reg[2]);
   break;
  case 2:
   if(*v!=0){
    assert(j->resets==1&&(j->status&0xeb)==0xe0&&j->reg[1]==5&&*v==127);
    assert(j->reg[0x17]==41&&j->reg[0x1a]==0xb6&&j->reg[0x1b]==0x10&&
           j->reg[0x1c]==0xf5&&j->reg[0x1d]==0xa1&&j->reg[0x20]==43);
    ++j->drives;j->first_drive=j->ops;
   }
   break;
  case 0x17:case 0x1a:case 0x1b:case 0x1c:case 0x1d:case 0x20:
   assert(j->reg[1]==0);break;
  default:assert(0);
 }
 j->reg[r]=*v;
 return 0;
}
static struct y_haptic_port attach(struct jig *j){
 return (struct y_haptic_port){{j,read1,write1},enable,cut,time_ms,delay};
}
static struct jig init(void){
 struct jig j={.ms=0xfffffff8u,.grant=1,.status=0xe0};
 memset(j.reg,0xff,sizeof j.reg); /* retained REG must not leak through */
 return j;
}
static int tick(struct y_lra *h,struct jig *j,bool request,unsigned dt){
 j->ms+=dt;
 struct y_haptic_port port=attach(j);
 return y_haptic(h,&port,request);
}
static void play(struct y_lra *h,struct jig *j){
 (void)tick(h,j,true,0);
 (void)tick(h,j,true,12);
 (void)tick(h,j,false,13);
}
static void locked(struct y_lra *h,struct jig *j){
 unsigned n=j->ops;
 assert(!j->powered&&!h->running&&h->fault&&j->cuts==1);
 assert(tick(h,j,false,100)&&tick(h,j,true,50)&&j->arms==1&&j->ops==n);
}
static void stop_timing(void){
 unsigned trials=0;
 for(unsigned dt=70;dt<115;dt++)for(unsigned phase=0;phase<1000;phase+=10){
  for(unsigned latency=0;latency<3;latency++){
   struct jig j=init();j.us=phase;
   struct y_lra h={0};assert(!tick(&h,&j,true,0));
   uint32_t was=j.ms-h.start;
   j.op_us=((unsigned[]){440,1100,2200})[latency];
   assert(!tick(&h,&j,false,dt-was));
   assert(!j.powered&&!h.running&&j.cuts==1&&!h.fault);
   assert(dt>=Y_LRA_CUTOFF_MS||j.ms-h.start<Y_LRA_CUTOFF_MS);
   trials++;
  }
 }
 printf("PASS %u stop times/phases at 440/1100/2200 us per transaction, no spurious late lockout.\n",trials);
}
int main(void){
 stop_timing();
 struct jig j=init();
 struct y_lra h={0};
 play(&h,&j);
 assert(j.drives==1&&j.arms==1&&j.cuts==1&&!j.powered&&j.reg[2]==0&&j.reg[1]==0x40);
 assert(h.fault==Y_LRA_OK&&h.cooling&&!h.running&&!h.held);
 unsigned drive=j.first_drive,count=j.ops;
 assert(drive>20&&count>drive+7);
 assert(!tick(&h,&j,true,31)&&!j.powered); /* too soon drops this edge */
 assert(!tick(&h,&j,true,250)&&!j.powered);
 j.resets=0;
 assert(!tick(&h,&j,false,20)&&!tick(&h,&j,true,20)&&j.powered);
 assert(!tick(&h,&j,true,150)&&!j.powered&&j.arms==2&&j.cuts==2);
 assert(!tick(&h,&j,true,250)&&j.arms==2);
 for(unsigned f=1;f<=count;f++){
  j=init();h=(struct y_lra){0};j.fail=f;
  play(&h,&j);
  assert(h.fault==Y_LRA_BUS&&j.ops==f&&j.drives==(unsigned)(f>drive));locked(&h,&j);
 }
 printf("PASS all %u transaction failures from identity through standby, no I/O after fault.\n",count);
 for(unsigned f=1;f<=count;f++){
  j=init();h=(struct y_lra){0};j.stale=f;
  play(&h,&j);
  assert(h.fault==Y_LRA_TIME&&j.ops==f&&j.drives==(unsigned)(f>=drive));locked(&h,&j);
 }
 printf("PASS all %u delayed replies, tick wrap, cooldown, lease expiry, no held-trigger rearm.\n",count);
 for(unsigned b=0;b<=255;b++){
  j=init();h=(struct y_lra){0};j.status=(uint8_t)b;
  int rc=tick(&h,&j,true,0);
  if((b&0xeb)!=0xe0){assert(rc&&j.ops==1&&!j.drives);locked(&h,&j);}
  else{
   /* Bits 4 and 2 are reserved. */
   assert(!rc&&j.drives==1);
  }
 }
 unsigned bad=0;
 for(unsigned f=1;f<=count;f++){
  j=init();h=(struct y_lra){0};j.corrupt=f;play(&h,&j);
  if(!h.fault)continue; /* write-side command, no simulated read corruption */
  ++bad; assert(j.ops==f&&j.drives==(unsigned)(f>drive));locked(&h,&j);
 }
 assert(bad>=15);
 printf("PASS 256 status codes and %u corrupted readbacks, current/temperature fault lockout.\n",bad);
 for(unsigned i=0;i<3;i++){
  j=init();h=(struct y_lra){0};
  assert(!tick(&h,&j,true,0));
  j.status=(uint8_t)(0xe0|(i==2?8u:1u<<i));
  assert(tick(&h,&j,true,10)==Y_LRA_DRIVER);locked(&h,&j);
 }
 j=init();h=(struct y_lra){0};j.stuck_reset=true;
 assert(tick(&h,&j,true,0)==Y_LRA_CONFIG&&!j.drives);locked(&h,&j);
 j=init();h=(struct y_lra){0};j.grant=-1;
 assert(tick(&h,&j,true,0)==Y_LRA_LINES&&!j.ops);locked(&h,&j);
 j=init();h=(struct y_lra){0};j.grant=0;
 assert(!tick(&h,&j,true,0)&&!j.powered&&!j.ops);
 j.grant=1;
 assert(!tick(&h,&j,true,120)&&!j.powered&&j.arms==1);
 printf("PASS nonzero RTP only after checked limits. No calibration, GO, ROM or OTP writes. Mock bus only.\n");
 return 0;
}
