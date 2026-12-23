/* Host connector. The Python harness supplies the standard HMAC implementation. */
#include "link.h"
#include <string.h>
static struct ep state;
static struct ep_log logbook;
static struct y_device dev;
static uint8_t flashdata[EP_STORAGE_SIZE],slot[YAAR_IMAGE_LIMIT];
static uint32_t at,limit;
static unsigned fail;
static struct y_port port;
static const uint8_t unit[16]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16};
static int put(void *ctx,uint32_t off,const void *p,size_t n){
 (void)ctx;
 if(fail||off+n>sizeof flashdata)return -1;
 const uint8_t *src=p;
 for(size_t i=0;i<n;i++)flashdata[off+i]&=src[i];
 return 0;
}
static int erase(void *ctx,uint32_t off,size_t n){
 (void)ctx;
 if(fail||off+n>sizeof flashdata)return -1;
 memset(flashdata+off,255,n);return 0;
}
static int begin(uint32_t size){
 if(fail)return -1;
 at=0;limit=size;memset(slot,255,sizeof slot);return 0;
}
static int write_fw(const uint8_t *p,size_t n){
 if(fail||at+n>limit)return -1;
 memcpy(slot+at,p,n);at+=n;return 0;
}
static int finish(uint32_t size,uint32_t crc){
 return fail||at!=size||crc!=ep_crc(0,slot,size)||ep_get32(slot)!=0x96f3b83d;
}
static void cancel(void){at=limit=0;}
static struct ep_nvm nv={flashdata,NULL,put,erase};
int fixture_owner(const uint8_t *page,unsigned model){
 uint8_t out[16];
 return y_owner_read(page,model,out)&&!memcmp(out,page,16);
}
void fixture_init(int (*mac)(const uint8_t *,size_t,const uint8_t *,size_t,uint8_t *)){
 memset(flashdata,255,sizeof flashdata);fail=0;
 port=(struct y_port){mac,begin,write_fw,finish,cancel};
}
int fixture_boot(int board){
 uint8_t id[]={1,1,1,1,1,1};
 ep_init(&state,id,0,1,false);
 y_init(&dev,&state,&nv,port,(uint8_t)board,unit);
 return ep_mount(&logbook,nv,&state)||y_restore(&dev);
}
void fixture_open(const uint8_t *nonce,uint8_t *hello){y_open(&dev,nonce,hello);}
void fixture_close(void){y_close(&dev);}
int fixture_send(const uint8_t *p,int n,uint8_t *q){return (int)y_handle(&dev,p,(size_t)n,q);}
void fixture_fail(int v){fail=(unsigned)v;}
void fixture_battery(int v){ep_battery(&state,(unsigned)v,false);}
void fixture_plug(int mv,int good){ep_supply(&state,(unsigned)mv,true,good!=0);}
/* An independently synchronized, running clock for agenda-only cases.
 * Default login without this helper models an absent RTC. */
void fixture_epoch(unsigned epoch){
 dev.energy.clock_conflict=false;dev.energy.backup=true;ep_clock(&state,epoch);
 y_agenda_poll(&dev);
}
void fixture_event(unsigned when){ep_tick(&state,when);ep_press(&state,EP_BOTH);}
void fixture_tick(uint32_t ms){ep_tick(&state,ms);}
void fixture_lamp(int hold){dev.lamp_hold=hold!=0;}
int fixture_photo(void){
 return state.message_visible&&state.msg.cmd==EP_PHOTO?(int32_t)(state.msg.due-state.now):-1;
}
int fixture_mode(void){return state.cfg.mode;}
int fixture_rotate(void){return y_rotate(&dev);}
int fixture_closed(void){return dev.closed;}
