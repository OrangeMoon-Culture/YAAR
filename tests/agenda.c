/* Itinerary tests with simulated byte-prefix writes/erases. Cuts are stricter
 * than the word boundaries promised by the selected NOR adapter. */
#include "link.h"
#include "screen.h"
#include "demand.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BASE 1800000000u
#define N EP_AGENDA_BYTES
#define CHECK(v) do{tests++;if(!(v)){fprintf(stderr,"agenda:%d (cut %d) %s\n",__LINE__,boundary,#v);exit(1);}}while(0)
static unsigned tests,ops,writes,erases;
static int left=-1,boundary=-1;
static bool late;
static uint8_t flash[EP_STORAGE_SIZE+4096],good[8192],before[N],second[N],revoked[N];
static uint8_t owner[16]={1,7,8,11,13};
static struct ep s;
static struct y_device d;
static bool cut(void){
 if(left==0)return true;
 if(left>0)left--;
 ops++;return false;
}
static int put(void *ctx,uint32_t at,const void *p,size_t len){
 (void)ctx;
 CHECK(!(len%4)&&!(at%4)&&at+len<=EP_STORAGE_SIZE);
 writes++;
 for(unsigned i=0;i<len;i++){
  if(cut())return -1;
  CHECK(flash[at+i]==0xff);
  flash[at+i]=((const uint8_t *)p)[i];
 }
 return late&&!left?-1:0;
}
static int erase(void *ctx,uint32_t at,size_t n){
 (void)ctx;
 CHECK(!(n%4096)&&!(at%4096)&&at+n<=EP_STORAGE_SIZE);erases++;
 for(unsigned i=0;i<n;i++){
  if(cut())return -1;
  flash[at+i]=255;
 }
 return late&&!left?-1:0;
}
static struct ep_nvm nv={flash,NULL,put,erase};
static int unused(const uint8_t *key,size_t n,const uint8_t *p,size_t l,uint8_t out[32]){
 (void)key;(void)n;(void)p;(void)l;(void)out;abort();
}
static void resume_power(unsigned mv){
 left=-1;
 ep_init(&s,owner,UINT32_MAX-30000,1,false);
 ep_supply(&s,mv,false,true);
 y_init(&d,&s,&nv,(struct y_port){.mac=unused},1,owner);
 CHECK(!y_restore(&d));
 CHECK(!memcmp(flash+EP_STORAGE_SIZE,owner,sizeof owner));
 ep_clock(&s,BASE);
}
static void boot(void){resume_power(3800);}
static void setup(void){
 memset(flash,255,sizeof flash);memcpy(flash+EP_STORAGE_SIZE,owner,sizeof owner);
 boot();
 d.s->bound=true;memcpy(d.salt,owner,16);
 CHECK(!y_persist(&d));
}
static void row(uint8_t *v,unsigned i,unsigned minute,unsigned code){
 CHECK(code<8&&i<5);
 if(!i){
  memset(v,0,N);ep_put32(v,minute|(code<<27));return;
 }
 unsigned packed=minute|(code<<11);
 v[i+3]=(uint8_t)packed;
 for(unsigned k=0;k<6;k++){
  unsigned j=(i-1)*6+k;
  if(packed&(1u<<(8+k)))v[8+j/8]|=1u<<(j%8);
  else v[8+j/8]&=~(1u<<(j%8));
 }
}
static void move(uint32_t t){ep_tick(&s,s.now+t);y_agenda_poll(&d);}
static void when(uint32_t t){ep_clock(&s,t);y_agenda_poll(&d);}
static unsigned flags(void){
 uint8_t b[25];
 y_agenda_info(&d,b);CHECK(b[0]==1&&ep_get32(b+13)==d.agenda.plan.issued);
 CHECK(!memcmp(b+2,d.agenda.plan.data,N)&&ep_get32(b+21)==ep_time(&s));
 CHECK(ep_get16(b+17)==d.agenda.plan.dispatched&&ep_get16(b+19)==d.agenda.plan.skipped);
 return b[1];
}
static void parser(void){
 uint8_t v[N];
 setup();
 CHECK(flags()==49);
 CHECK(y_agenda_set(&d,v,N-1)==Y_ARGUMENT&&y_agenda_set(&d,NULL,N)==Y_ARGUMENT);
 row(v,0,BASE/60+5,2);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,0,BASE/60+6,2);row(v,2,3,0);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,1,3,1);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,1,0,2);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,1,4,1);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,0,BASE/60+6,2);row(v,1,1441,7);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,1,1440,7);v[3]|=128;CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,0,Y_EPOCH_LIMIT/60,0);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,0,0x7ffffff,7);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,0,BASE/60+2881,2);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 row(v,0,BASE/60+2880,2);CHECK(!y_agenda_set(&d,v,N));
 row(v,0,BASE/60+1,0);ep_clock(&s,BASE+46);CHECK(y_agenda_set(&d,v,N)==Y_ARGUMENT);
 ep_clock(&s,BASE+45);CHECK(!y_agenda_set(&d,v,N));
 ep_clock(&s,0);CHECK(!(flags()&1)&&y_agenda_set(&d,before,N)==Y_STATE);
 CHECK(!y_agenda_set(&d,revoked,N));
 ep_clock(&s,BASE);d.energy.clock_conflict=true;
 CHECK((flags()&65)==64&&y_agenda_set(&d,before,N)==Y_STATE);
 d.energy.clock_conflict=false;ep_battery(&s,3500,false);
 CHECK(y_agenda_set(&d,before,N)==Y_POWER);
 ep_battery(&s,3800,false);d.test=1;CHECK(y_agenda_set(&d,before,N)==Y_BUSY);
 d.test=0;d.job=Y_PAPER_JOB;CHECK(y_agenda_set(&d,before,N)==Y_BUSY);d.job=0;
 row(v,0,BASE/60+46,7);v[3]|=64;s.cfg.options=0;
 CHECK(y_agenda_set(&d,v,N)==Y_STATE);
 s.cfg.options=EP_HAPTIC;d.faults=YF_HAPTIC;CHECK(y_agenda_set(&d,v,N)==Y_STATE);
 d.faults=0;
 const unsigned mins[]={0,3,5,10,15,20,30,45};
 for(unsigned i=0;i<8;i++){
  row(v,0,BASE/60+46,i);row(v,1,1,(i+1)%8);row(v,2,255,(i+2)%8);
  row(v,3,256,(i+3)%8);row(v,4,1440,(i+4)%8);
  CHECK(!y_agenda_set(&d,v,N));
  boot();CHECK(d.agenda.count==5&&!d.agenda.error&&d.agenda.due[4]==BASE+(46+1440)*60);
  for(unsigned j=0;j<5;j++)CHECK(d.agenda.lead[j]==mins[(i+j)%8]);
 }
 puts("PASS 8 lead codes, 5 rows, packed boundaries, strict order, margin, epoch, 24/48 hours, clock, power, job, haptic-only checks");
}
static void snapshot(void){memcpy(good,flash+EP_CONFIG_ADDR,sizeof good);}
static void resume(void){memcpy(flash+EP_CONFIG_ADDR,good,sizeof good);boot();}
static void blank_tail(void){
 const uint8_t *p=flash+EP_CONFIG_ADDR;
 for(unsigned i=64;i<128;i++)CHECK(p[i]==255&&p[4096+i]==255);
}
static void cuts(void){
 setup();CHECK(!y_agenda_set(&d,before,N));
 when(BASE+60);
 CHECK(s.cue_row==1&&s.cue_lead&&d.agenda.plan.dispatched==32);
 s.cfg.brightness=190;CHECK(!y_persist(&d));
 snapshot();
 unsigned total=0;
 for(unsigned clear=0;clear<2;clear++){
  const uint8_t *next=clear?revoked:second;
  resume();ops=0;CHECK(!y_agenda_set(&d,next,N));unsigned limit=ops;
  CHECK(limit>8192);
  for(unsigned i=0;i<=limit;i++){
   resume();
   CHECK(d.agenda.count==5&&d.agenda.plan.dispatched==32&&s.cfg.brightness==190);
   boundary=left=(int)i;late=(i%4)==0;
   int result=y_agenda_set(&d,next,N);
   CHECK(!result||result==Y_IO);
   boot();
   CHECK(s.bound&&!d.agenda.error&&!d.agenda.cleanup&&s.cfg.brightness==190);
   const struct ep_plan *p=&d.agenda.plan;
   bool updated=!memcmp(p->data,next,N);
   CHECK(updated||!memcmp(p->data,before,N));
   CHECK(updated||result);
   CHECK(p->dispatched==(updated?0:32)&&!p->skipped);
   if(clear&&updated)blank_tail();
   if(!updated){when(BASE+60);CHECK(!s.cue_row);}
   total++;
  }
 }
 printf("PASS %u byte-boundary cuts across replacing and clearing two populated banks, including cleanup and late errors\n",total);
 boundary=-1;
 /* Lose supply after the new tag, before sanitizing the old page. */
 resume();left=4096+64;late=true;
 CHECK(y_agenda_set(&d,revoked,N)==Y_IO);
 unsigned old=erases;
 resume_power(3500);CHECK(d.agenda.deferred&&d.agenda.cleanup&&!d.agenda.count);
 y_agenda_poll(&d);CHECK(erases==old);
 ep_battery(&s,3800,false);y_agenda_poll(&d);
 CHECK(!d.agenda.deferred&&!d.agenda.cleanup&&erases==old+1);blank_tail();
 for(int i=0;i<=4;i++)for(int j=0;j<2;j++){
  resume();
  CHECK(d.agenda.count==5);
  boundary=left=i;late=true;
  when(BASE+60*6+(j?48:0));
  CHECK(!s.cue_row&&d.agenda.error&&(flags()&4));
  boot();
  CHECK(!d.agenda.error);
  unsigned issued=d.agenda.plan.dispatched,missed=d.agenda.plan.skipped;
  CHECK(issued==(32u+(i==4&&!j)));
  CHECK(missed==(unsigned)(i>0&&(i<4||j)));
  when(BASE+60*6);
  CHECK(s.cue_row==(i?0:1));
  boot();when(BASE+60*6);CHECK(!s.cue_row);
 }
 resume();struct ep_plan stale=d.agenda.plan;
 CHECK(ep_stamp(&nv,&stale,5,true)&&ep_stamp(&nv,&stale,10,true));
 CHECK(!y_agenda_set(&d,second,N)&&ep_stamp(&nv,&stale,0,true));
 printf("PASS every byte of start and skip words, late write errors, clock replay, stale and duplicate progress\n");
 for(unsigned bit=0;bit<24*8;bit++){
  resume();
  const uint8_t *r=ep_load(&nv,EP_SETTINGS,32);
  CHECK(r);flash[(r-flash)+32+bit/8]^=1u<<(bit%8);
  boot();CHECK(d.agenda.error&&s.bound&&s.cfg.brightness==190&&!d.agenda.count);
  when(BASE+360);CHECK(!s.cue_row);
  CHECK(y_agenda_set(&d,before,N)==Y_IO&&y_agenda_set(&d,revoked,N)==Y_OK);
  boot();blank_tail();CHECK(!d.agenda.error&&!d.agenda.count);
 }
 resume();CHECK(!y_agenda_set(&d,second,N));
 CHECK(!ep_stamp(&nv,&d.agenda.plan,8,true));boot();CHECK(d.agenda.error);
 puts("PASS 192 extension bit errors and invalid progress fail closed, settings preserved, both tails cleared");
}
static unsigned brightness(struct ep_output *o,unsigned at){
 return o->pixel[at][0]+o->pixel[at][1]+o->pixel[at][2];
}
static void display(void){
 setup();s.cfg.mode=EP_SYNC;
 uint8_t v[N];row(v,0,BASE/60+4,1);row(v,1,3,1);
 CHECK(!y_agenda_set(&d,v,N));
 struct ep_output o;unsigned clean=erases;
 move(59999);CHECK(!s.cue_row);move(1);
 CHECK(s.cue_row==1&&s.cue_lead&&s.haptic==1);
 ep_render(&s,&o);CHECK(o.motor&&!brightness(&o,0));
 move(400);ep_render(&s,&o);CHECK(!o.motor&&brightness(&o,0)&&!brightness(&o,1));
 CHECK(brightness(&o,0)==brightness(&o,9));
 move(6100);CHECK(!s.cue_row);
 move(173500);CHECK(ep_time(&s)==BASE+240);
 CHECK(s.cue_row==1&&!s.cue_lead&&s.haptic==2);
 ep_render(&s,&o);CHECK(o.motor&&!brightness(&o,0));
 move(150);ep_render(&s,&o);CHECK(!o.motor&&!brightness(&o,0));
 move(70);ep_render(&s,&o);CHECK(o.motor&&!brightness(&o,1));
 move(160);ep_render(&s,&o);CHECK(!o.motor&&brightness(&o,0)>brightness(&o,1)&&brightness(&o,1));
 move(6120);CHECK(s.cue_row==2&&s.cue_lead);
 move(6500);CHECK(!s.cue_row);
 unsigned count=writes;
 CHECK(!y_agenda_set(&d,v,N)&&writes==count&&erases==clean);
 boot();when(BASE+240);CHECK(!s.cue_row&&d.agenda.plan.dispatched==97);
 when(BASE-60);when(BASE+240);CHECK(!s.cue_row);
 s.cfg.options=EP_REDUCE_FLASH|EP_QUIET;when(BASE+420);
 CHECK(s.cue_row==2&&!s.tone&&s.count==0);ep_render(&s,&o);
 CHECK(brightness(&o,1)>brightness(&o,0)&&brightness(&o,1)==brightness(&o,8));
 CHECK(!y_persist(&d));boot();CHECK(d.agenda.plan.dispatched==99);
 setup();s.cfg.mode=EP_SYNC;v[3]|=64;CHECK(!y_agenda_set(&d,v,N));
 when(BASE+60);ep_render(&s,&o);CHECK(o.motor&&s.cue_dark&&s.cue_row==1);
 move(680);ep_render(&s,&o);CHECK(!o.motor&&!brightness(&o,0)&&!brightness(&o,5));
 ep_supply(&s,3460,false,true);CHECK(!s.cue_row);
 setup();CHECK(!y_agenda_set(&d,before,N));
 uint8_t frame[EP_LEN],next[EP_LEN];CHECK(ep_make(&s,frame));
 for(unsigned k=0;k<5;k++){
  when(d.agenda.due[k]-d.agenda.lead[k]*60u);CHECK(s.cue_row==k+1);
  move(1200);ep_render(&s,&o);
  CHECK(brightness(&o,k)==brightness(&o,9-k)&&brightness(&o,k)>0);
  for(unsigned h=0;h<5;h++)if(h!=k)CHECK(!brightness(&o,h));
  move(6500);when(d.agenda.due[k]);CHECK(!s.cue_lead&&s.cue_row==k+1);move(7000);
 }
 CHECK(d.agenda.plan.dispatched==1023&&!d.agenda.plan.skipped);
 CHECK(ep_make(&s,next)&&!memcmp(frame,next,EP_LEN)&&!s.count);
 puts("PASS 10 cues, priority at equal timestamps, flash-free retries, wrap, mirrored pixels, pulse timing, motor-only and quiet, no air/log changes");
}
static void dim(void){
 boundary=-1;
 unsigned trials=0;
 setup();
 for(unsigned model=0;model<2;model++)for(unsigned level=1;level<256;level++){
  s.edge_lights=model;s.cfg.brightness=(uint8_t)level;
  s.cfg.options=EP_REDUCE_FLASH;
  for(unsigned advance=0;advance<2;advance++){
   unsigned pos=level%5;
   ep_cue(&s,(uint8_t)(pos+1),advance,false,false);
   for(unsigned t=0;t<2400;t+=10){
    struct ep_output out;
    ep_tick(&s,s.cue_at+t);ep_render(&s,&out);
    CHECK(brightness(&out,pos)>0);
    CHECK(brightness(&out,pos)==brightness(&out,9-pos));
    for(unsigned j=0;j<5;j++)if(j!=pos)CHECK(brightness(&out,j)<brightness(&out,pos));
    for(unsigned j=0;j<EP_PIXELS;j++)for(unsigned k=0;k<3;k++)CHECK(out.pixel[j][k]<=level);
    trials++;
   }
  }
 }
 printf("PASS %u frames across all 255 brightness settings, both lamp types, departure and start, pair never quantized to black\n",trials);
}
static void simultaneous(void){
 setup();
 uint8_t v[N];row(v,0,BASE/60+1,0);row(v,1,3,1);row(v,2,5,2);row(v,3,10,3);row(v,4,45,7);
 CHECK(!y_agenda_set(&d,v,N));
 move(60000);
 for(unsigned i=0;i<5;i++){
  CHECK(s.cue_row==i+1&&s.cue_lead==(i!=0));
  move(EP_CUE_MS);
 }
 CHECK(!s.cue_row&&d.agenda.plan.dispatched==961&&!d.agenda.plan.skipped);
 setup();CHECK(!y_agenda_set(&d,v,N));move(400);ep_timer(&s,1);move(59600);
 CHECK(!s.cue_row&&s.timer_on);
 move(400);CHECK(!s.cue_row&&s.reminding&&s.haptic==3);
 move(8000);CHECK(!s.reminding&&s.cue_row==1);
 puts("PASS five simultaneous alerts serialized, countdown wins near coincidence, interrupted cleanup waits for healthy power");
}
static void arbitration(void){
 setup();CHECK(!y_agenda_set(&d,before,N));
 ep_link(&s,true);when(BASE+60);CHECK(!s.cue_row);
 move(42000);CHECK(!s.cue_row);
 ep_link(&s,false);y_agenda_poll(&d);CHECK(s.cue_row==1&&s.cue_lead);
 move(6500);s.armed=true;when(BASE+360);CHECK(!s.cue_row);s.armed=false;
 s.confirmed=true;y_agenda_poll(&d);CHECK(!s.cue_row);s.confirmed=false;
 s.message_visible=true;y_agenda_poll(&d);CHECK(!s.cue_row);s.message_visible=false;
 s.reminding=true;y_agenda_poll(&d);CHECK(!s.cue_row);s.reminding=false;
 s.cfg.mode=EP_PAUSED;when(BASE+405);CHECK(!s.cue_row&&d.agenda.plan.skipped==1);
 s.cfg.mode=EP_BEACON;when(BASE+360);CHECK(!s.cue_row);
 d.energy.clock_conflict=true;when(BASE+660);CHECK(!s.cue_row);
 d.energy.clock_conflict=false;d.screen=Y_DRAWING;when(BASE+663);CHECK(!s.cue_row);
 d.screen=Y_NONE;d.job=Y_FW_JOB;when(BASE+664);CHECK(!s.cue_row);
 d.job=0;s.cfg.options=0;d.lamp_hold=true;when(BASE+665);CHECK(!s.cue_row);
 s.cfg.options=EP_HAPTIC;when(BASE+668);CHECK(s.cue_row==2&&s.cue_dark&&s.tone);
 move(6600);d.lamp_hold=false;d.faults=YF_HAPTIC;when(BASE+960);
 CHECK(s.cue_row==2&&!s.cue_dark&&!s.tone);
 move(6600);ep_battery(&s,3300,false);
 unsigned prev=writes;when(BASE+9999);CHECK(writes==prev);
 ep_battery(&s,3900,false);when(BASE+9999);
 CHECK(!s.cue_row&&(d.agenda.plan.dispatched|d.agenda.plan.skipped)==1023);
 when(BASE+1260);CHECK(!s.cue_row);
 setup();CHECK(!y_agenda_set(&d,before,N));
 d.energy.backup=true;s.cfg.mode=EP_TEAM;s.cfg.team=805;
 s.guard_state=2;when(BASE+60);CHECK(!s.cue_row);
 s.guard_state=0;when(BASE+104);CHECK(s.cue_row==1);
 ep_link(&s,true);CHECK(!s.cue_row);ep_link(&s,false);
 setup();CHECK(!y_agenda_set(&d,before,N));when(BASE+60);
 CHECK(s.cue_row==1);
 s.bound=false;memset(d.salt,0,16);CHECK(!y_persist(&d));boot();
 CHECK(!s.bound&&!d.agenda.count);blank_tail();
 puts("PASS delayed link, manual/timer/team, mute, e-paper, OTA, loss guard, supply, RTC conflict, 44/45 second boundary, stale backlog and release");
}
int main(void){
 row(before,0,BASE/60+6,2);
 for(unsigned i=1;i<5;i++)row(before,i,i*10,2);
 row(second,0,BASE/60+15,3);
 parser();cuts();display();simultaneous();arbitration();dim();
 printf("TOTAL %u assertions\n",tests);
}
