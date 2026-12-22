/* Shared 100 kHz TWIM bus. The LP5030 is shut down whenever the ring is dark.
 * The LIS2DW12 only generates motion indications; it does not log a movement trace.
 */
#include "board.h"
#include <string.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/pm/device_runtime.h>
#include <zephyr/sys/atomic.h>

#define LP 0x30
#define LIS 0x19
static const struct device *const bus=DEVICE_DT_GET(DT_NODELABEL(i2c0));
static const struct gpio_dt_spec light=PIN(light_en);
static bool enabled,motion_good,light_ok;
static uint32_t lit_at,last_fail;
static atomic_t last_motion;
static uint8_t prev[30];

static int instrument_read(void *ctx,uint8_t address,uint8_t index,uint8_t *data,size_t n){
 ARG_UNUSED(ctx);
 if(!device_is_ready(bus)||!n||n>Y_RAM_SIZE)return -EIO;
 return i2c_write_read(bus,address,&index,1,data,n);
}
static int instrument_write(void *ctx,uint8_t address,uint8_t index,const uint8_t *data,size_t n){
 ARG_UNUSED(ctx);
 uint8_t payload[1+Y_RAM_SIZE]={index};
 if(!device_is_ready(bus)||!n||n>Y_RAM_SIZE)return -EIO;
 memcpy(payload+1,data,n);
 return i2c_write(bus,payload,1+n,address);
}
struct y_bus instrument_bus(void){
 return (struct y_bus){NULL,instrument_read,instrument_write};
}
static bool reg(unsigned address,uint8_t index,uint8_t value){
 return i2c_reg_write_byte(bus,address,index,value)==0;
}
bool motion_init(void){
 uint8_t id;
 if(!device_is_ready(bus)||i2c_reg_read_byte(bus,LIS,0x0f,&id)||id!=0x44)return false;
 /* 2g range, low-power mode 1 at 12.5 Hz, 4/64 FS motion threshold.
  * Pulse rather than latch INT1. Route wake-up only. */
 motion_good=reg(LIS,0x20,0x00)&&reg(LIS,0x21,0x0c)&&reg(LIS,0x22,0)&&
             reg(LIS,0x25,0)&&reg(LIS,0x34,0x04)&&reg(LIS,0x35,0)&&
             reg(LIS,0x3f,0x20)&&reg(LIS,0x23,0x20)&&reg(LIS,0x20,0x20);
 motion_trigger();
 return motion_good;
}
void motion_trigger(void){atomic_set(&last_motion,(atomic_val_t)k_uptime_get_32());}
bool io_moving(uint32_t now){
 if(!motion_good)return true;
 int32_t elapsed=(int32_t)(now-(uint32_t)atomic_get(&last_motion));
 return elapsed<120000;
}
int lights_init(void){
 if(!gpio_is_ready_dt(&light)||gpio_pin_configure_dt(&light,GPIO_OUTPUT_INACTIVE)
    ||!device_is_ready(bus))return -EIO;
 if(pm_device_runtime_is_enabled(bus)==false)(void)pm_device_runtime_enable(bus);
 light_ok=true;
 return 0;
}
void lights_off(void){
 if(light_ok)gpio_pin_set_dt(&light,0);
 memset(prev,0,sizeof prev);enabled=false;
}
int lights_render(const uint8_t *rgb){
 if(!light_ok)return -ENODEV;
 uint8_t payload[1+sizeof prev]={0x14}; /* OUT0_COLOR ... OUT29_COLOR */
 bool lit=false;
 for(unsigned i=0;i<sizeof prev;i++)lit=lit||rgb[i];
 uint32_t now=k_uptime_get_32();
 if(lit)lit_at=now;
 if(!lit&&(!enabled||now-lit_at>250)){
  if(enabled)lights_off();
  return 0;
 }
 if(!enabled){
  if(last_fail&&now-last_fail<3000)return -EAGAIN;
  if(gpio_pin_set_dt(&light,1))goto fail;
  k_msleep(3);
  /* Enable, linear scale, power save, auto increment, PWM dithering.
   * Per-pixel brightness registers default to 0xff after EN rises. */
  if(!reg(LP,0,0x40)||!reg(LP,1,0x1c))goto fail;
  uint8_t check;
  if(i2c_reg_read_byte(bus,LP,1,&check)||check!=0x1c)goto fail;
  enabled=true;
 }
 if(!memcmp(rgb,prev,sizeof prev))return 0;
 memcpy(payload+1,rgb,sizeof prev);
 if(i2c_write(bus,payload,sizeof payload,LP))goto fail;
 memcpy(prev,rgb,sizeof prev);
 return 0;
fail:
 last_fail=now;
 lights_off();
 return -EIO;
}
