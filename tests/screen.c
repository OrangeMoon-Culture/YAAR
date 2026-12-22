/* Exercise the display/slot policy against the same dual-copy NOR code as the badge. */
#include "screen.h"
#include "panel.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(v) do{if(!(v)){fprintf(stderr,"screen:%d: %s at boundary %d\n",__LINE__,#v,boundary);exit(1);}}while(0)
static int boundary=-1,left=-1;
static unsigned ops;
static uint8_t flash[EP_STORAGE_SIZE+4096],good[sizeof flash],empty[sizeof flash];
static uint8_t first[EP_PAPER_BYTES],second[EP_PAPER_BYTES],blank[EP_PAPER_BYTES];
static const uint8_t owner[16]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16};
static struct ep s;
static struct y_device d;
static bool cut(void){
 if(left==0)return true;
 if(left>0)--left;
 ops++;return false;
}
static int write_flash(void *ctx,uint32_t off,const void *p,size_t len){
 (void)ctx;
 CHECK(!(len%4)&&!(off%4)&&len+off<=EP_STORAGE_SIZE);
 for(unsigned i=0;i<len;i+=4){
  if(cut())return -1;
  for(unsigned j=0;j<4;j++){
   CHECK(flash[off+i+j]==255);
   flash[off+i+j]&=((const uint8_t *)p)[i+j];
  }
 }
 return 0;
}
static int erase_flash(void *ctx,uint32_t off,size_t n){
 (void)ctx;
 CHECK(!(off%4096)&&!(n%4096)&&off+n<=EP_STORAGE_SIZE);
 for(unsigned i=0;i<n;i+=4096){
  if(cut())return -1;
  memset(flash+off+i,255,4096);
 }
 return 0;
}
static struct ep_nvm nv={flash,NULL,write_flash,erase_flash};
static int unused(const uint8_t *key,size_t n,const uint8_t *p,size_t l,uint8_t out[32]){
 (void)key;(void)n;(void)p;(void)l;(void)out;abort();
}
static void boot(void){
 left=-1;
 ep_init(&s,owner,UINT32_MAX-30000,1,false);
 y_init(&d,&s,&nv,(struct y_port){.mac=unused},1,owner);
 CHECK(!y_restore(&d));
 CHECK(!memcmp(flash+EP_STORAGE_SIZE,owner,sizeof owner));
 CHECK(d.screen==Y_NONE);
}
static unsigned flags(void){
 uint8_t b[16];
 y_screen_info(&d,b);
 CHECK(b[0]==1&&b[1]==d.screen&&b[2]==s.page);
 CHECK(ep_get32(b+12)<=Y_REFRESH_MIN);
 return b[3];
}
static void saved(unsigned page,const uint8_t *p){
 CHECK(!y_screen_before_edit(&d,page));
 CHECK(!ep_save(&nv,(enum ep_file)page,p,EP_PAPER_BYTES));
 d.cards|=1u<<page;
}
static void paint(unsigned page,const uint8_t *p){
 CHECK(y_screen_request(&d,page)==Y_OK&&d.screen==Y_WAITING);
 const uint8_t *img=y_screen_begin(&d);
 CHECK(img&&!memcmp(img,p,EP_PAPER_BYTES)&&d.screen==Y_DRAWING);
 CHECK(y_screen_before_edit(&d,page)<0&&y_screen_request(&d,page)==Y_STATE);
 y_screen_finish(&d,Y_DONE);
 CHECK(d.screen==Y_DONE&&d.view.approved&&!d.view.restored);
 CHECK(flags()==(p==blank?11u:3u));
}
static void setup(void){
 memset(flash,255,sizeof flash);memcpy(flash+EP_STORAGE_SIZE,owner,sizeof owner);
 memset(blank,255,sizeof blank);
 for(unsigned i=0;i<EP_PAPER_BYTES;i++){first[i]=31*i+3;second[i]=43*i+7;}
 boot();
 d.s->bound=true;d.panel=1;memcpy(d.salt,owner,16);
 CHECK(!y_persist(&d));
 saved(0,second);saved(0,first);saved(1,second);
 memcpy(empty,flash,sizeof flash);
 /* A v1.3 payload and its previously zero metadata must never authorize display. */
 const uint8_t *v=ep_load(&nv,EP_SETTINGS,32);
 CHECK(v&&v[0]==1&&v[31]==0);
 for(int k=-15;k<=-5;k++)CHECK(v[k]==0);
 boot();s.now+=Y_REFRESH_DAILY*2u;
 CHECK(!flags()&&!y_screen_begin(&d));
 paint(0,first);
 memcpy(good,flash,sizeof flash);
}
static void daily(void){
 boot();CHECK(flags()==7);
 s.now+=Y_REFRESH_DAILY-1;
 CHECK(!y_screen_begin(&d)&&d.screen==Y_NONE);
 s.now++;s.battery=3610;
 CHECK(!y_screen_begin(&d)&&d.screen==Y_NEED_POWER);
 s.battery=3950;d.job=Y_FW_JOB;CHECK(!y_screen_begin(&d));
 d.job=Y_IDLE;s.locating=true;CHECK(!y_screen_begin(&d));
 s.locating=false;
 unsigned before=ops;
 CHECK(y_screen_begin(&d));
 y_screen_finish(&d,Y_DONE);
 CHECK(flags()==3&&d.screen==Y_DONE&&ops==before);
 for(unsigned retry=0;retry<32;retry++){
  CHECK(y_screen_request(&d,0)==Y_OK&&d.screen==Y_WAITING&&!y_screen_begin(&d));
  s.now+=Y_REFRESH_MIN;CHECK(y_screen_begin(&d));
  y_screen_finish(&d,Y_DONE);
  CHECK(d.screen==Y_DONE&&ops==before);
 }
 /* A different page remains independently editable. A same-page save cancels
  * even a queued refresh, and identical re-writes don't inherit permission. */
 saved(1,blank);CHECK(d.screen==Y_DONE&&flags()==3);
 CHECK(y_screen_request(&d,1)==Y_OK);
 CHECK(!y_screen_begin(&d)&&flags()==9);
 s.now+=Y_REFRESH_MIN-1;
 CHECK(!y_screen_begin(&d));
 s.now++;CHECK(y_screen_begin(&d));
 y_screen_finish(&d,Y_NEED_POWER);
 CHECK(d.screen==Y_NEED_POWER);
 s.now+=Y_REFRESH_MIN;
 CHECK(y_screen_begin(&d));
 y_screen_finish(&d,Y_DONE);CHECK(flags()==11);
 saved(1,blank);CHECK(!flags()&&d.screen==Y_NONE);
 boot();s.now+=Y_REFRESH_DAILY;CHECK(!y_screen_begin(&d)&&!flags());
 s.battery=3650;
 CHECK(y_screen_request(&d,1)==Y_OK&&!y_screen_begin(&d)&&d.screen==Y_NEED_POWER);
 saved(1,second);s.battery=4010;s.now+=Y_REFRESH_DAILY;
 CHECK(!y_screen_begin(&d)&&!flags());
 ep_press(&s,EP_DOUBLE);y_screen_keys(&d);
 CHECK(s.page==0&&d.screen==Y_WAITING);
 s.tone=false;CHECK(y_screen_begin(&d));
 y_screen_finish(&d,Y_PANEL_FAILURE);
 CHECK(!flags()&&d.screen==Y_PANEL_FAILURE&&(d.faults&YF_PANEL));
 boot();s.now+=Y_REFRESH_DAILY;CHECK(!y_screen_begin(&d));
 puts("PASS legacy settings, boot cooldown, clock wrap, physical keys, low power, no redundant daily writes, replace, abort, failed BUSY");
}
static void interruptions(void){
 unsigned revoked=0,granted=0,interrupted=0;
 for(boundary=0;boundary<2000;boundary++){
  memcpy(flash,good,sizeof flash);boot();CHECK(flags()==7);
  left=boundary;
  int rc=y_screen_before_edit(&d,0);
  if(!rc)rc=ep_save(&nv,EP_CARD0,second,EP_PAPER_BYTES);
  boot();
  const uint8_t *image=ep_load(&nv,EP_CARD0,EP_PAPER_BYTES);
  CHECK(image);
  bool old=!memcmp(image,first,EP_PAPER_BYTES);
  CHECK(old||!memcmp(image,second,EP_PAPER_BYTES));
  CHECK(old||!flags());
  s.now+=Y_REFRESH_DAILY;
  const uint8_t *show=y_screen_begin(&d);
  CHECK(!show||(old&&!memcmp(show,first,EP_PAPER_BYTES)));
  if(!rc){CHECK(!old&&!show);break;}
  ++revoked;
 }
 CHECK(revoked>1258&&revoked<2000);
 for(boundary=0;boundary<50;boundary++){
  memcpy(flash,empty,sizeof flash);boot();
  s.now+=Y_REFRESH_MIN;CHECK(y_screen_request(&d,0)==Y_OK);
  CHECK(y_screen_begin(&d));
  left=boundary;
  y_screen_finish(&d,Y_DONE);
  bool done=d.screen==Y_DONE;
  boot();
  CHECK(flags()==(done?7u:0u));
  s.now+=Y_REFRESH_DAILY;
  CHECK((y_screen_begin(&d)!=NULL)==done);
  if(done)break;
  granted++;
 }
 CHECK(granted>=16&&granted<50);
 for(boundary=0;boundary<64;boundary++){
  memcpy(flash,good,sizeof flash);boot();
  left=boundary;
  int rc=y_screen_request(&d,1);
  boot();
  CHECK(d.view.page==0||flags()==0);
  s.now+=Y_REFRESH_DAILY;
  const uint8_t *image=y_screen_begin(&d);
  CHECK(!image||!memcmp(image,first,EP_PAPER_BYTES));
  if(rc==Y_OK){CHECK(!image);break;}
  interrupted++;
 }
 CHECK(interrupted>=16&&interrupted<64);
 printf("PASS %u revocation/replacement, %u receipt and %u page-switch NOR interruptions before every erase page and programmed word\n",revoked,granted,interrupted);
 boundary=-1;
}
static void corruption(void){
 memcpy(flash,good,sizeof flash);
 const uint8_t *p=ep_load(&nv,EP_SETTINGS,32);
 const uint8_t *q=ep_load(&nv,EP_CARD0,EP_PAPER_BYTES);
 CHECK(p&&q);
 unsigned count=0;
 for(int part=0;part<2;part++){
  const uint8_t *base=(part?q:p)-32;
  for(unsigned bit=0;bit<64*8;bit++){
   memcpy(flash,good,sizeof flash);flash[base-flash+bit/8]^=1u<<(bit%8);
   boot();s.now+=Y_REFRESH_DAILY;
   CHECK(!flags()&&!y_screen_begin(&d));count++;
  }
 }
 memcpy(flash,good,sizeof flash);boot();
 CHECK(flags()==7);
 /* The current slot now fails its data CRC. Its previous valid copy must not be sent. */
 flash[q-flash+EP_PAPER_BYTES-1]^=1;
 const uint8_t *fallback=ep_load(&nv,EP_CARD0,EP_PAPER_BYTES);
 CHECK(fallback&&!memcmp(fallback,second,EP_PAPER_BYTES));
 s.now+=Y_REFRESH_DAILY;CHECK(!y_screen_begin(&d));
 CHECK(d.screen==Y_PANEL_FAILURE&&!flags()&&(d.faults&YF_STORE));
 printf("PASS %u single-bit faults in settings/card headers and payload, live card CRC fallback suppressed\n",count);
}
int main(void){
 setup();daily();interruptions();corruption();
 return 0;
}
