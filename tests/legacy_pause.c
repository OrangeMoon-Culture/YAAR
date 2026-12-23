/* Compile with 1.6.1 headers and sources, never the current settings reader. */
#include "link.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
_Static_assert(YAAR_MAJOR==1&&YAAR_MINOR==6&&YAAR_PATCH==1,"wrong baseline");
static uint8_t flash[EP_STORAGE_SIZE];
static const uint8_t key[16]={1,11,23,45,56,7,8,9,10,11,12,13,14,15,16,17};
static struct ep s;
static struct y_device d;
static int unused(const uint8_t *k,size_t a,const uint8_t *p,size_t b,uint8_t tag[32]){
 (void)k;(void)a;(void)p;(void)b;(void)tag;assert(0);return -1;
}
static unsigned writes;
static int write_nv(void *ctx,uint32_t off,const void *src,size_t len){
 assert(!ctx&&len==4&&off+len<=sizeof flash);
 assert(off>=EP_CONFIG_ADDR&&off%4096>=88&&off%4096<128);
 for(unsigned i=0;i<len;i++)assert(flash[off+i]==255);
 memcpy(flash+off,src,len);writes++;return 0;
}
static int erase(void *ctx,uint32_t off,size_t len){
 assert(!ctx&&off+len<=sizeof flash);memset(flash+off,255,len);return 0;
}
int main(void){
 unsigned count=0;
 struct ep_nvm nv={flash,NULL,write_nv,erase};
 for(unsigned m=1;m<=4;m++)for(unsigned page=0;page<2;page++)
 for(unsigned paused=0;paused<2;paused++)for(unsigned plan=0;plan<2;plan++){
  assert(fread(flash,1,sizeof flash,stdin)==sizeof flash);
  ep_init(&s,key,0,1,false);
  y_init(&d,&s,&nv,(struct y_port){.mac=unused},m,key);
  assert(!y_restore(&d)&&s.bound&&s.page==page&&s.cfg.mode==EP_PAUSED);
  /* The old page receipt comparison rejects byte 31's high flags.
   * This loses automatic maintenance, never triggers an unintended draw. */
  assert(!d.view.approved&&!d.view.target&&d.agenda.count==plan&&!d.agenda.error);
  ep_clock(&s,1800000000u);
  uint8_t frame[EP_LEN];
  for(unsigned t=0;t<=1400000;t+=500){
   ep_tick(&s,t);y_agenda_poll(&d);
   assert(ep_profile_id(&s)==EP_OFF&&!ep_make(&s,frame)&&!s.cue_row&&!s.tone&&!s.count);
  }
  assert(!plan||d.agenda.plan.skipped==33);
  count++;
 }
 assert(getchar()==EOF&&writes==32);
 printf("PASS %u current settings images read by 8ebd38b (1.6.1), page + itinerary intact, old receipt withheld, stays paused through 23 min\n",count);
 return 0;
}
