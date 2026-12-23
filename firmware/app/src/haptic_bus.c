/* D2 exclusive TWIM1. Do not call nrfx's timeout recovery on HAP_V:
 * its internal pull-ups come from VDD and can outlive the hardware lease.
 * All master pins are either floating or open drain, including fault exits.
 * Only used from the foreground loop. No IRQ, logging or DMA to stack.
 */
#include "board.h"
#include <hal/nrf_twim.h>
#include <hal/nrf_gpio.h>

BUILD_ASSERT(!DT_NODE_HAS_STATUS(DT_NODELABEL(i2c1),okay));
BUILD_ASSERT(!DT_NODE_HAS_STATUS(DT_NODELABEL(spi1),okay));
#define ABS_PIN(p) (DT_GPIO_PIN(HW_NODE,p)+ \
 (DT_SAME_NODE(DT_GPIO_CTLR(HW_NODE,p),DT_NODELABEL(gpio1))?32:0))
#define SDA ABS_PIN(hap_sda_gpios)
#define SCL ABS_PIN(hap_scl_gpios)
BUILD_ASSERT(SCL==7&&SDA==41);
BUILD_ASSERT(DT_GPIO_FLAGS(HW_NODE,hap_scl_gpios)==GPIO_OPEN_DRAIN);
BUILD_ASSERT(DT_GPIO_FLAGS(HW_NODE,hap_sda_gpios)==GPIO_OPEN_DRAIN);
static NRF_TWIM_Type *const tw=NRF_TWIM1;
static uint8_t tx[2],rx;
static bool enabled;

void hbus_off(void){
 nrf_twim_disable(tw);
 nrf_twim_shorts_set(tw,0);
 nrf_twim_pins_set(tw,UINT32_MAX,UINT32_MAX);
 nrf_gpio_cfg_default(SDA);
 nrf_gpio_cfg_default(SCL);
 enabled=false;
}

bool hbus_discharged(void){
 if(enabled)return false;
 nrf_gpio_cfg_input(SDA,NRF_GPIO_PIN_NOPULL);
 nrf_gpio_cfg_input(SCL,NRF_GPIO_PIN_NOPULL);
 k_busy_wait(10);
 bool low=!nrf_gpio_pin_read(SDA)&&!nrf_gpio_pin_read(SCL);
 hbus_off();
 return low;
}

static void claim(unsigned pin){
 nrf_gpio_cfg(pin,NRF_GPIO_PIN_DIR_INPUT,NRF_GPIO_PIN_INPUT_CONNECT,
              NRF_GPIO_PIN_NOPULL,NRF_GPIO_PIN_H0D1,NRF_GPIO_PIN_NOSENSE);
}
static bool online(void){
 if(!enabled){
  claim(SDA);claim(SCL);
  k_busy_wait(10);
  if(!nrf_gpio_pin_read(SDA)||!nrf_gpio_pin_read(SCL))return false;
  nrf_twim_pins_set(tw,SCL,SDA);
  nrf_twim_int_disable(tw,UINT32_MAX);
  nrf_twim_frequency_set(tw,NRF_TWIM_FREQ_100K);
  nrf_twim_address_set(tw,Y_DRV);
  nrf_twim_enable(tw);enabled=true;
 }
 return true;
}
static bool wait_stop(uint32_t limit,bool accept_error){
 uint32_t start=k_cycle_get_32();
 do{
  if(nrf_twim_event_check(tw,NRF_TWIM_EVENT_STOPPED))return true;
  if(!accept_error&&nrf_twim_event_check(tw,NRF_TWIM_EVENT_ERROR))return false;
  k_busy_wait(2);
 }while(k_cycle_get_32()-start<limit);
 return false;
}
static int transfer(uint8_t reg,uint8_t value,uint8_t *out){
 if(!online()){hbus_off();return -EIO;}
 /* SCL low / SDA low after previous STOP is a fault, never drive it high. */
 k_busy_wait(6);
 if(!nrf_gpio_pin_read(SDA)||!nrf_gpio_pin_read(SCL)){hbus_off();return -EIO;}
 size_t len=out?1:2;
 tx[0]=reg;tx[1]=value;rx=0;
 nrf_twim_event_clear(tw,NRF_TWIM_EVENT_ERROR);
 nrf_twim_event_clear(tw,NRF_TWIM_EVENT_STOPPED);
 (void)nrf_twim_errorsrc_get_and_clear(tw);
 nrf_twim_tx_buffer_set(tw,tx,len);
 if(out)nrf_twim_rx_buffer_set(tw,&rx,1);
 nrf_twim_shorts_set(tw,out?(NRF_TWIM_SHORT_LASTTX_STARTRX_MASK|NRF_TWIM_SHORT_LASTRX_STOP_MASK)
                           :NRF_TWIM_SHORT_LASTTX_STOP_MASK);
 __DMB();
 nrf_twim_task_trigger(tw,NRF_TWIM_TASK_STARTTX);
 if(!wait_stop(k_us_to_cyc_ceil32(2200),false)){
  nrf_twim_shorts_set(tw,0);
  nrf_twim_task_trigger(tw,NRF_TWIM_TASK_STOP);
  (void)wait_stop(k_us_to_cyc_ceil32(500),true);
  hbus_off();
  return -EIO;
 }
 __DMB();
 if(nrf_twim_event_check(tw,NRF_TWIM_EVENT_ERROR)||nrf_twim_errorsrc_get_and_clear(tw)||
    nrf_twim_txd_amount_get(tw)!=len||(out&&nrf_twim_rxd_amount_get(tw)!=1)){
  hbus_off();return -EIO;
 }
 if(out)*out=rx;
 return 0;
}
int hbus_read(void *ctx,uint8_t addr,uint8_t reg,uint8_t *v,size_t n){
 ARG_UNUSED(ctx);
 if(addr!=Y_DRV||n!=1||!v)return -EINVAL;
 return transfer(reg,0,v);
}
int hbus_write(void *ctx,uint8_t addr,uint8_t reg,const uint8_t *v,size_t n){
 ARG_UNUSED(ctx);
 if(addr!=Y_DRV||n!=1||!v)return -EINVAL;
 switch(reg){
 case 1:case 2:case 0x17:case 0x1a:case 0x1b:case 0x1c:case 0x1d:case 0x20:
  return transfer(reg,*v,NULL);
 default:return -EINVAL;
 }
}
