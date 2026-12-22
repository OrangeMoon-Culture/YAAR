#include "nvm.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#define MUST(c) do{if(!(c)){fprintf(stderr,"nvm:%d: %s\n",__LINE__,#c);exit(2);}}while(0)
static uint8_t flash[EP_STORAGE_SIZE+4096],snapshot[sizeof flash];
static int left=-1;
static int writes;
static int wr(void *ctx,uint32_t at,const void *p,size_t n){
 (void)ctx;MUST(at+n<=EP_STORAGE_SIZE&&n%4==0&&at%4==0);
 for(unsigned i=0;i<n;i+=4){
  if(left==0)return -1;
  if(left>0)left--;
  writes++;
  for(int k=0;k<4;k++){
   uint8_t v=((const uint8_t *)p)[i+k];
   MUST(flash[at+i+k]==255);flash[at+i+k]&=v;
  }
 }
 return 0;
}
static int er(void *ctx,uint32_t at,size_t n){
 (void)ctx;MUST(at+n<=EP_STORAGE_SIZE&&at%4096==0&&n%4096==0);
 for(unsigned i=0;i<n;i+=4096){
  if(left==0)return -1;
  if(left>0)left--;
  memset(flash+at+i,255,4096);
 }
 return 0;
}
static struct ep a,b;
static struct ep_log log1;
static struct ep_nvm nv={flash,NULL,wr,er};
static const uint8_t id[6]={0x12,0x45,3,6,7,8};
static void boot(void){
 ep_init(&a,id,0,45,true);MUST(!ep_mount(&log1,nv,&a));a.cfg.mode=EP_RADAR;
}
static void add(unsigned i){
 uint8_t peer[6]={0x71,0x25};ep_put32(peer+2,i);
 ep_init(&b,peer,0,0,true);uint8_t buf[13];MUST(ep_make(&b,buf));ep_receive(&a,buf,13,-56);
}
int main(void){
 memset(flash,255,sizeof flash);memset(flash+EP_STORAGE_SIZE,0xc3,4096);
 for(int cut=0;cut<8;cut++){
  left=cut;ep_init(&a,id,0,45,true);ep_mount(&log1,nv,&a);
  left=-1;boot();MUST(a.count==0);memset(flash,255,EP_STORAGE_SIZE);
 }
 boot();add(1);MUST(a.count==1);memcpy(snapshot,flash,sizeof flash);
 for(int cut=0;cut<=8;cut++){
  memcpy(flash,snapshot,sizeof flash);boot();left=cut;add(2);left=-1;
  boot();MUST(a.count==(cut<8?1:2));add(2);MUST(a.count==2);
 }
 printf("PASS cuts before and during initial format and every event word\n");
 for(unsigned i=3;i<=EP_CAP;i++)add(i);
 MUST(a.count==EP_CAP);
 for(unsigned i=0;i<511;i++){
  struct ep_record r=a.records[i];r.kind=EP_TOUCH;
  MUST(!a.store.put(&log1,i,&r));MUST(ep_restore(&a,i,&r));
 }
 MUST(log1.tail==EP_BANK);memcpy(snapshot,flash,sizeof flash);
 int at[]={0,1,7,8,100,5500,12287,12288,12289,12295,12296,12297,12303,12304};
 for(unsigned k=0;k<sizeof(at)/sizeof(at[0]);k++){
  memcpy(flash,snapshot,sizeof flash);boot();left=at[k];
  struct ep_record r=a.records[511];r.kind=EP_TOUCH;
  int result=a.store.put(&log1,511,&r);
  left=-1;boot();MUST(a.count==EP_CAP&&a.records[510].kind==EP_TOUCH);
  MUST(a.records[511].kind==(result?EP_NEAR:EP_TOUCH));
 }
 printf("PASS full-bank compaction and reboot at 14 vulnerable offsets\n");
 memcpy(snapshot,flash,sizeof flash);
 for(int cut=0;cut<=45;cut++){
  memcpy(flash,snapshot,sizeof flash);boot();left=cut;ep_link(&a,true);
  bool ack=ep_commit(&a,45,EP_CAP,ep_digest(&a));left=-1;boot();
  MUST(a.generation==(ack?46:45)&&a.count==(ack?0:EP_CAP));
  if(ack)MUST(ep_purge_log(&log1)==0);
 }
 printf("PASS 46 ACK/erase interruptions, old or new generation only\n");
 uint8_t frame[EP_PAPER_BYTES],frame2[EP_PAPER_BYTES];
 memset(frame,0x33,sizeof frame);memset(frame2,0xaa,sizeof frame2);
 MUST(ep_save(&nv,EP_CARD0,frame,sizeof frame)==0);int n=writes;
 MUST(ep_save(&nv,EP_CARD0,frame,sizeof frame)==0&&n==writes);
 memcpy(snapshot,flash,sizeof flash);
 for(int cut=0;cut<=1258;cut++){
  memcpy(flash,snapshot,sizeof flash);left=cut;
  int result=ep_save(&nv,EP_CARD0,frame2,sizeof frame2);left=-1;
  const uint8_t *p=ep_load(&nv,EP_CARD0,sizeof frame);
  MUST(p&&!memcmp(p,result?frame:frame2,sizeof frame));
 }
 MUST(!ep_save(&nv,EP_CARD1,frame2,sizeof frame2));
 MUST(!ep_forget(&nv,EP_CARD0)&&ep_load(&nv,EP_CARD0,sizeof frame)==NULL);
 MUST(ep_load(&nv,EP_CARD1,sizeof frame)!=NULL);
 MUST(!ep_save(&nv,EP_SETTINGS,frame,32));MUST(!ep_save(&nv,EP_SETTINGS,frame2,32));
 flash[EP_CONFIG_ADDR+4096+32]^=1;
 MUST(!memcmp(ep_load(&nv,EP_SETTINGS,32),frame,32));
 for(unsigned i=EP_STORAGE_SIZE;i<sizeof flash;i++)MUST(flash[i]==0xc3);
 printf("PASS 1259 paper writes interrupted at word boundaries, CRC fallback, factory page untouched\n");
 return 0;
}
