/* Compile the shipping TWIM1 driver with the smallest needed register model.
 * No special-case paths in the firmware. Catches pull-ups, pin mux and DMA errors.
 */
#include "haptics.h"
#include <assert.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#define YAAR_BOARD_H
#define BUILD_ASSERT(x) _Static_assert(x,#x)
#define DT_NODE_HAS_STATUS(n,s) 0
#define DT_NODELABEL(n) 1
#define DT_SAME_NODE(n,m) ((n)==(m))
#define hap_scl_gpios 7
#define hap_sda_gpios 41
#define DT_GPIO_PIN(n,p) ((p)&31)
#define DT_GPIO_CTLR(n,p) ((p)>>5)
#define DT_GPIO_FLAGS(n,p) 6
#define GPIO_OPEN_DRAIN 6
#define ARG_UNUSED(x) ((void)(x))
enum {NRF_TWIM_FREQ_100K=100000,NRF_TWIM_EVENT_STOPPED,NRF_TWIM_EVENT_ERROR,
 NRF_TWIM_TASK_STARTTX,NRF_TWIM_TASK_STOP};
enum {NRF_TWIM_SHORT_LASTTX_STOP_MASK=1,NRF_TWIM_SHORT_LASTRX_STOP_MASK=2,
 NRF_TWIM_SHORT_LASTTX_STARTRX_MASK=4};
enum damage {OK,NAK,FAULT_AT_STOP,SHORT_TX,SHORT_RX,STALL,STUCK_STOP,LOST_DATA};
typedef struct {
 bool enabled,error,source,stopped;
 unsigned shortcuts,address,hz,started,stops,tx_done,rx_done,sda,scl;
 uint8_t *receive;
 const uint8_t *send;
 size_t n;
} NRF_TWIM_Type;
static NRF_TWIM_Type dev;
#define NRF_TWIM1 (&dev)
static unsigned drives[48],levels[48],hits;
static enum damage fault;
static uint32_t instant;
static unsigned raw_read,reg_address;
static uint8_t store[256];
static uint32_t k_cycle_get_32(void){return instant;}
static uint32_t k_us_to_cyc_ceil32(uint32_t x){return x;}
static void k_busy_wait(uint32_t u){instant+=u;}
static void barrier(void){}
#define __DMB() barrier()
static void nrf_gpio_cfg(unsigned p,int dir,int connect,int pull,int mode,int sense){
 assert((p==7||p==41)&&!dir&&!connect&&!pull&&mode==7&&!sense);
 drives[p]=(unsigned)mode;
}
static void nrf_gpio_cfg_input(unsigned p,unsigned bias){
 assert(!bias&&!dev.enabled&&(p==7||p==41));drives[p]=1;
}
static int nrf_gpio_pin_read(unsigned p){
 assert(drives[p]&&(p==7||p==41));return levels[p];
}
static void nrf_gpio_cfg_default(unsigned p){assert(!dev.enabled);drives[p]=0;}
static void nrf_twim_enable(NRF_TWIM_Type *q){
 assert(q->scl==7&&q->sda==41&&q->hz==100000&&q->address==0x5a);
 assert(drives[7]==7&&drives[41]==7);
 q->enabled=true;
}
static void nrf_twim_disable(NRF_TWIM_Type *q){q->enabled=false;}
static void nrf_twim_frequency_set(NRF_TWIM_Type *q,unsigned hz){q->hz=hz;}
static void nrf_twim_address_set(NRF_TWIM_Type *q,unsigned addr){q->address=addr;}
static void nrf_twim_pins_set(NRF_TWIM_Type *q,unsigned c,unsigned a){
 assert(!q->enabled);q->scl=c;q->sda=a;
}
static void nrf_twim_shorts_set(NRF_TWIM_Type *q,unsigned x){q->shortcuts=x;}
static void nrf_twim_int_disable(NRF_TWIM_Type *q,unsigned x){assert(q==&dev&&x==UINT32_MAX);}
static bool nrf_twim_event_check(NRF_TWIM_Type *q,unsigned n){
 return n==NRF_TWIM_EVENT_ERROR?q->error:q->stopped;
}
static void nrf_twim_event_clear(NRF_TWIM_Type *q,unsigned n){
 if(n==NRF_TWIM_EVENT_ERROR)q->error=false;else q->stopped=false;
}
static bool nrf_twim_errorsrc_get_and_clear(NRF_TWIM_Type *q){
 bool v=q->source;q->source=false;return v;
}
static void nrf_twim_tx_buffer_set(NRF_TWIM_Type *q,const uint8_t *v,size_t n){
 assert(n==1||n==2);q->send=v;q->n=n;
}
static void nrf_twim_rx_buffer_set(NRF_TWIM_Type *q,uint8_t *v,size_t n){
 assert(n==1);q->receive=v;
}
static size_t nrf_twim_txd_amount_get(NRF_TWIM_Type *q){return q->tx_done;}
static size_t nrf_twim_rxd_amount_get(NRF_TWIM_Type *q){return q->rx_done;}
static void nrf_twim_task_trigger(NRF_TWIM_Type *q,unsigned k){
 assert(q->enabled);
 if(k==NRF_TWIM_TASK_STOP){
  assert(!q->shortcuts);q->stops++;
  q->stopped=fault!=STUCK_STOP;return;
 }
 assert(k==NRF_TWIM_TASK_STARTTX&&!q->stopped&&!q->error&&!q->source);
 assert(levels[7]&&levels[41]);
 ++q->started;
 raw_read=q->n==1;
 reg_address=q->send[0];
 assert(q->shortcuts==(raw_read?6u:1u));
 if(fault==STALL||fault==STUCK_STOP)return;
 if(fault==NAK){q->error=true;return;}
 q->stopped=true;
 if(fault==FAULT_AT_STOP)q->error=true;
 if(fault==LOST_DATA)q->source=true;
 q->tx_done=fault==SHORT_TX?0:q->n;
 q->rx_done=fault==SHORT_RX?0:1;
 if(raw_read){*q->receive=store[reg_address];}
 else{store[reg_address]=q->send[1];}
}
#include "../firmware/app/src/haptic_bus.c"

static void floating(void){
 assert(!dev.enabled&&!dev.shortcuts&&dev.sda==UINT32_MAX&&dev.scl==UINT32_MAX);
 for(unsigned i=0;i<48;i++)assert(!drives[i]);
}
int main(void){
 hbus_off();floating();
 for(unsigned i=0;i<4;i++){
  levels[7]=i&1;levels[41]=i>>1;
  assert(hbus_discharged()==(i==0));floating();
  uint8_t z=1;
  if(i!=3){assert(hbus_read(NULL,0x5a,0,&z,1)<0&&z==1);floating();}
 }
 for(unsigned i=0;i<256;i++){
  uint8_t x=0x5e,v=0;
  unsigned start=dev.started;
  int rc=hbus_write(NULL,0x5a,i,&x,1);
  bool allowed=i==1||i==2||i==23||i==26||i==27||i==28||i==29||i==32;
  assert(allowed==(rc==0));
  if(!allowed){assert(start==dev.started);continue;}
  ++hits;
  assert(!raw_read&&reg_address==i);
  assert(!hbus_read(NULL,0x5a,i,&v,1)&&v==x&&raw_read&&reg_address==i);
 }
 assert(hits==8);
 uint8_t x=1;
 assert(hbus_write(NULL,0x5a,1,NULL,1)&&hbus_write(NULL,0x5a,1,&x,2));
 assert(hbus_write(NULL,0x5b,1,&x,1)&&hbus_read(NULL,1,1,&x,1));
 levels[7]=0;
 assert(hbus_read(NULL,0x5a,0,&x,1));floating();
 levels[7]=1;
 unsigned injected=0;
 for(unsigned read=0;read<=1;read++)for(unsigned i=1;i<=LOST_DATA;i++){
  if(!read&&i==SHORT_RX)continue;
  fault=(enum damage)i;
  instant=UINT32_MAX-20;
  uint32_t t=instant;
  x=0xef;
  int rc=read?hbus_read(NULL,0x5a,0,&x,1):hbus_write(NULL,0x5a,1,&x,1);
  assert(rc<0&&x==0xef&&instant-t<2800);
  if(i==STUCK_STOP)assert(instant-t>=2700);
  if(i==STALL)assert(instant-t>=2200);
  floating();
  fault=OK;
  assert(!hbus_read(NULL,0x5a,0,&x,1));
  hbus_off();floating();++injected;
 }
 printf("PASS production TWIM1 adapter against register mock: %u DMA/STOP faults, 4 off-state pin combinations, open-drain only, wrap-safe deadlines.\n",injected);
 printf("PASS 256 addresses, only %u writable registers, no generic internal pulls or recovery path.\n",hits);
 return 0;
}
