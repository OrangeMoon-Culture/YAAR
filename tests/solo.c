/* Solo mode is entirely local. No controller, wall clock or flash outside
 * the test fixture. With --images, emit populated NORs for the legacy reader. */
#include "link.h"
#include "screen.h"
#include "demand.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define BASE 1800000000u
static uint8_t flash[EP_STORAGE_SIZE],image[EP_PAPER_BYTES],save[8192];
static const uint8_t key[16]={1,11,23,45,56,7,8,9,10,11,12,13,14,15,16,17};
static struct ep s;
static struct y_device d;
static int limit;
static unsigned ops;
static bool cut(void){ops++;return limit>=0&&limit--==0;}
static int write_bytes(void *ctx,uint32_t off,const void *src,size_t len){
 assert(!ctx&&!(off%4)&&!(len%4)&&off+len<=sizeof flash);
 for(unsigned i=0;i<len;i++){
  if(cut())return -1;
  assert(flash[off+i]==255);flash[off+i]=((const uint8_t *)src)[i];
 }
 return 0;
}
static int erase(void *ctx,uint32_t off,size_t len){
 assert(!ctx&&!(off%4096)&&!(len%4096)&&off+len<=sizeof flash);
 for(unsigned i=0;i<len;i++){
  if(cut())return -1;
  flash[off+i]=255;
 }
 return 0;
}
static struct ep_nvm nv={flash,NULL,write_bytes,erase};
static int unused(const uint8_t *k,size_t a,const uint8_t *p,size_t b,uint8_t tag[32]){
 (void)k;(void)a;(void)p;(void)b;(void)tag;assert(0);return -1;
}
static void boot(unsigned model){
 limit=-1;
 ep_init(&s,key,UINT32_MAX-500u,1,false);
 y_init(&d,&s,&nv,(struct y_port){.mac=unused},model,key);
 assert(!y_restore(&d));
 ep_clock(&s,BASE);
}
static void mode(unsigned m){
 struct ep_config c=s.connected?s.pending:s.cfg;c.mode=m;
 assert(ep_configure(&s,&c));s.actions=0;
}
static void start(unsigned model){
 memset(flash,255,sizeof flash);boot(model);
 s.bound=true;memcpy(d.salt,key,16);
 mode(EP_SOLO);assert(!y_persist(&d));
}
static void schedule(unsigned mins,unsigned lead,bool dark){
 uint8_t bytes[11]={0};
 ep_put32(bytes,(BASE/60+mins)|(lead<<27)|((uint32_t)dark<<30));
 assert(!y_agenda_set(&d,bytes,sizeof bytes));
}
static void elapse(uint32_t dt){ep_tick(&s,s.now+dt);y_agenda_poll(&d);}
static void ask(void){
 ep_press(&s,EP_LEFT);assert(s.actions&EP_W_PEEK);
 y_agenda_poll(&d);assert(!(s.actions&EP_W_PEEK));
}
static void check_next(unsigned kind,unsigned band,unsigned row,uint32_t ms,unsigned outputs){
 uint8_t b[Y_NEXT_BYTES];
 y_next_info(&d,b);
 assert(b[0]==1&&b[1]==band&&b[2]==kind&&b[3]==row&&ep_get32(b+4)==ms&&b[8]==(outputs|4u));
}
static void battery(void){
 start(1);schedule(45,6,false);ep_timer(&s,2);
 check_next(Y_COUNTDOWN,1,0,120000,3);
 d.lamp_hold=true;check_next(Y_COUNTDOWN,1,0,120000,1);
 d.faults=YF_HAPTIC;check_next(Y_COUNTDOWN,1,0,120000,0);
 ask();assert(!s.peek_band);
 d.faults=0;d.lamp_hold=false;ep_battery(&s,3600,false);
 check_next(Y_COUNTDOWN,1,0,120000,1);
 ask();assert(s.peek_band==1&&s.tone&&s.peek_dark);
 ep_battery(&s,3450,false);assert(!s.peek_band&&!s.tone);
 ask();assert(!s.peek_band);
 ep_battery(&s,3800,false);elapse(4500);
 ep_timer(&s,0);s.cfg.options=EP_HAPTIC|EP_QUIET;
 check_next(Y_DEPARTURE,2,1,895500,1);
 ask();assert(s.peek_dark&&s.peek_lead&&s.tone);
 elapse(895500);assert(s.cue_row==1&&s.cue_dark&&s.tone&&s.cue_lead);
 elapse(8000);d.energy.clock_conflict=true;
 check_next(Y_CLOCK_LOST,4,0,0,1);
 ask();assert(s.peek_band==4&&s.peek_dark&&s.tone);
 d.energy.clock_conflict=false;d.agenda.error=true;
 check_next(Y_PLAN_LOST,4,0,0,1);
 puts("PASS disagreements, battery and driver gates, low battery abort, quiet agenda and no visible query");
}
static void bounds(void){
 start(1);check_next(Y_NO_ALERT,4,0,0,3);
 schedule(16,0,false);
 check_next(Y_OPENING,3,1,960000,3);
 elapse(59999);check_next(Y_OPENING,3,1,900001,3);
 elapse(1);check_next(Y_OPENING,2,1,900000,3);
 elapse(599999);check_next(Y_OPENING,2,1,300001,3);
 elapse(1);check_next(Y_OPENING,1,1,300000,3);
 ep_timer(&s,5);check_next(Y_COUNTDOWN,1,0,300000,3);
 ep_timer(&s,6);check_next(Y_OPENING,1,1,300000,3);
 elapse(298000);ask();assert(!s.peek_band&&!s.tone);
 elapse(2000);assert(s.cue_row==1&&!s.peek_band&&s.haptic==2);
 ask();assert(!s.peek_band);
 elapse(9000);ask();assert(s.peek_band==1&&s.peek_row==0);
 elapse(51000);assert(s.reminding&&!s.count&&!s.peek_band);
 elapse(8000);check_next(Y_NO_ALERT,4,0,0,3);
 start(2);ep_timer(&s,2);ep_clock(&s,0);
 check_next(Y_COUNTDOWN,1,0,120000,3);
 ep_press(&s,EP_BOTH_LONG);elapse(120000);assert(!s.tone&&!s.count&&!s.reminding);
 ep_press(&s,EP_BOTH_LONG);assert(s.cfg.mode==EP_SOLO);
 puts("PASS 300/900 s boundaries, monotonic vs wall clock, expiry, 2 s guard and scheduled priority");
}
static unsigned bits(const struct ep_output *o){
 unsigned mask=0;
 for(unsigned i=0;i<10;i++)if(o->pixel[i][0]|o->pixel[i][1]|o->pixel[i][2])mask|=1u<<i;
 return mask;
}
static void glyphs(void){
 unsigned frames=0;
 for(unsigned family=0;family<=1;family++){
  start(family?3:1);
  for(unsigned band=1;band<=4;band++)for(unsigned row=0;row<=5;row++){
   if(band==4&&row)continue;
   unsigned mask=row?1u<<(10-row):0x3e0u;
   for(unsigned i=0;i<band;i++)mask|=1u<<i;
   if(band==4)mask=(1u<<4)|(1u<<5);
   for(unsigned br=1;br<=255;br++)for(unsigned lead=0;lead<2;lead++){
    s.cfg.brightness=(uint8_t)br;
    ep_peek(&s,band,row,lead,false,false);
    struct ep_output o;ep_render(&s,&o);
    assert(!o.motor&&bits(&o)==mask);
    for(unsigned i=0;i<10;i++)for(unsigned j=0;j<3;j++)assert(o.pixel[i][j]<=br);
    frames++;
   }
  }
 }
 printf("PASS %u manual readouts including all brightness settings, C2 and D2, left row or timer, right band and bottom unknown\n",frames);
}
static void pulses(void){
 for(unsigned b=1;b<=4;b++){
  start(3);if(b<4)ep_timer(&s,b==1?5:b==2?15:16);
  unsigned prior=ops;ask();assert(s.peek_band==b&&s.haptic==b);
  uint32_t at=s.peek_at;
  for(unsigned t=0;t<EP_PEEK_MS;t++){
   ep_tick(&s,at+t);
   if(t==1100){ask();assert(s.peek_at==at);}
   struct ep_output o;ep_render(&s,&o);
   bool expected=b==4?t<85||(t>=550&&t<635):t/220<b&&t%220<85;
   assert(!!o.motor==expected);
   assert(!!bits(&o)==(t>=(b==4?700u:(b-1)*220u+140u)));
  }
  elapse(1);assert(!s.peek_band&&!s.count&&ops==prior);
 }
 puts("PASS 13600 one-millisecond samples across wrap, 85 ms pulses, 220 vs 550 ms spacing, debounce and no NOR writes");
}
static void privacy(void){
 unsigned combinations=0;
 for(unsigned paused=0;paused<=1;paused++){
  start(1);if(paused)ep_press(&s,EP_BOTH_LONG);
  for(unsigned i=0;i<8;i++){
   s.actions=0;ep_press(&s,i);
   assert(!!(s.actions&EP_W_LINK)==(i==EP_RIGHT_LONG));
   uint8_t p[EP_LEN]={0,0x11};
   for(unsigned mode_id=0;mode_id<16;mode_id++)for(int rssi=-100;rssi<=10;rssi++){
    p[0]=16u|mode_id;
    assert(!ep_make(&s,p)&&!ep_receive(&s,p,sizeof p,rssi)&&!s.count&&ep_solo_lock(&s));
    assert(ep_profile_id(&s)==EP_OFF);
    ++combinations;
   }
   mode(EP_SOLO);if(paused)ep_press(&s,EP_BOTH_LONG);
  }
 }
 printf("PASS %u offline button/advertisement/RSSI combinations, no encounters or generated discovery data\n",combinations);
}
static void populated(unsigned model,unsigned page,bool paused,bool plan){
 start(model);d.panel=1;
 memset(image,0x3c,sizeof image);
 assert(!ep_save(&nv,(enum ep_file)page,image,sizeof image));
 d.cards=1u<<page;
 assert(!y_screen_request(&d,page)&&y_screen_begin(&d));y_screen_finish(&d,Y_DONE);
 if(plan)schedule(22,3,false);
 if(paused)ep_press(&s,EP_BOTH_LONG);
 assert(!y_persist(&d));
 boot(model);
 assert(s.bound&&ep_solo_lock(&s)&&s.cfg.mode==(paused?EP_PAUSED:EP_SOLO));
 assert(s.page==page&&d.view.approved&&d.view.restored&&d.agenda.count==(unsigned)plan);
 const uint8_t *r=ep_load(&nv,EP_SETTINGS,32);
 assert(r&&!(r[20]&15)&&(r[31]&1)==page);
}
static void persistence(bool emit){
 unsigned trials=0;
 for(unsigned m=1;m<=4;m++)for(unsigned page=0;page<2;page++)
 for(unsigned paused=0;paused<2;paused++)for(unsigned plan=0;plan<2;plan++){
  populated(m,page,paused,plan);
  if(emit)assert(fwrite(flash,1,sizeof flash,stdout)==sizeof flash);
  trials++;
 }
 if(emit)return;
 printf("PASS %u saved solo/pause settings across all boards, both pages, receipt restore and optional itinerary\n",trials);
 populated(1,1,false,true);
 s.cfg.brightness=121;assert(!y_persist(&d));
 memcpy(save,flash+EP_CONFIG_ADDR,sizeof save);
 ops=0;ep_press(&s,EP_BOTH_LONG);assert(!y_persist(&d));unsigned n=ops;
 assert(n>4096);
 for(unsigned i=0;i<=n;i++){
  memcpy(flash+EP_CONFIG_ADDR,save,sizeof save);boot(1);
  ep_press(&s,EP_BOTH_LONG);limit=(int)i;
  int rc=y_persist(&d);
  boot(1);assert(s.bound&&ep_solo_lock(&s)&&!ep_profile_id(&s));
  assert(s.cfg.brightness==121&&d.agenda.count==1&&d.view.approved);
  if(!rc)assert(s.cfg.mode==EP_PAUSED);
 }
 printf("PASS %u byte cuts during local pause, old and new both stay undiscoverable\n",n+1);
}
static void transition(void){
 populated(3,1,false,true);
 mode(EP_BEACON);assert(!y_persist(&d));
 mode(EP_RADAR);assert(!y_persist(&d));
 memcpy(save,flash+EP_CONFIG_ADDR,sizeof save);
 ops=0;mode(EP_SOLO);assert(!y_persist(&d));unsigned n=ops;
 assert(n>8192);
 unsigned pre=0,mid=0,ok=0;
 for(unsigned i=0;i<=n;i++){
  memcpy(flash+EP_CONFIG_ADDR,save,sizeof save);boot(3);
  mode(EP_SOLO);limit=(int)i;int rc=y_persist(&d);
  boot(3);assert(s.bound&&s.page==1&&d.agenda.count==1&&d.view.approved);
  if(s.cfg.mode==EP_RADAR){assert(rc&&!ep_solo_lock(&s));pre++;}
  else if(rc&&!mid){
   assert(ep_solo_lock(&s)&&s.cfg.mode==EP_PAUSED);
   /* An interrupted first commit leaves the same pause as the request.
    * A retry must refresh the former public sector despite equality. */
   ops=0;assert(!y_persist(&d)&&ops>4096);
   size_t at=(size_t)(ep_load(&nv,EP_SETTINGS,32)-flash)-32;
   flash[at]^=1;boot(3);assert(ep_solo_lock(&s)&&s.cfg.mode==EP_PAUSED);mid++;
  }
  else {
   assert(ep_solo_lock(&s)&&!ep_profile_id(&s));
   if(rc){assert(s.cfg.mode==EP_PAUSED);mid++;}
   else {assert(s.cfg.mode==EP_SOLO);ok++;}
  }
 }
 assert(pre&&mid&&ok==1);
 printf("PASS %u public-to-solo byte cuts: %u precommit, %u private fallback, %u acknowledged\n",n+1,pre,mid,ok);
 size_t off=(size_t)(ep_load(&nv,EP_SETTINGS,32)-flash)-32;
 memcpy(save,flash+EP_CONFIG_ADDR,sizeof save);
 for(unsigned bit=0;bit<512;bit++){
  memcpy(flash+EP_CONFIG_ADDR,save,sizeof save);
  flash[off+(bit>>3)]^=1u<<(bit&7);
  boot(3);
  assert(s.bound&&ep_solo_lock(&s)&&s.cfg.mode==EP_PAUSED&&!ep_profile_id(&s));
  assert(s.page==1&&d.agenda.count==1&&d.view.approved);
  ep_press(&s,EP_BOTH_LONG);assert(s.cfg.mode==EP_SOLO&&ep_solo_lock(&s));
 }
 memcpy(flash+EP_CONFIG_ADDR,save,sizeof save);
 boot(3);assert(s.cfg.mode==EP_SOLO);
 ops=0;assert(!y_persist(&d)&&!ops);
 mode(EP_BEACON);assert(!y_persist(&d));
 ep_link(&s,true);mode(EP_SOLO);assert(!y_persist(&d));
 mode(EP_PAUSED);assert(!y_persist(&d));
 uint8_t info[Y_NEXT_BYTES];y_next_info(&d,info);assert(info[8]&4);
 ep_link(&s,false);assert(s.cfg.mode==EP_PAUSED&&ep_solo_lock(&s));
 boot(3);assert(s.cfg.mode==EP_PAUSED&&ep_solo_lock(&s));
 puts("PASS 512 latest-sector bit flips, locked resume, no duplicate erase, and pause after solo within one link");
}
int main(int argc,char **argv){
 if(argc==2&&!strcmp(argv[1],"--images")){persistence(true);return 0;}
 assert(argc==1);bounds();battery();pulses();glyphs();privacy();persistence(false);transition();return 0;
}
