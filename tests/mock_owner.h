/* Single-device NOR with interruptible byte-writes and erases. */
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
