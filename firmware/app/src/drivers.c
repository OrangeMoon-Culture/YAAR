/* Shared 100 kHz TWIM bus. The LP5030 is shut down whenever the ring is dark.
 * The LIS2DW12 only generates motion indications; it does not log a movement trace.
 */
#include "board.h"
#include <string.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/pm/device_runtime.h>
#include <zephyr/sys/atomic.h>

#define LIS 0x19
static const struct device *const bus=DEVICE_DT_GET(DT_NODELABEL(i2c0));
static const struct gpio_dt_spec light=PIN(light_en),pg=PIN(led_pg);
static bool motion_good,light_ok;
static atomic_t last_motion,monitoring,rail_lost;
static struct gpio_callback pg_irq;
static struct y_ring ring;
BUILD_ASSERT(Y_COLOURS==EP_PIXELS*3);

static int instrument_read(void *ctx,uint8_t address,uint8_t index,uint8_t *data,size_t n){
 ARG_UNUSED(ctx);
 if(!device_is_ready(bus)||!n||n>Y_RAM_SIZE)return -EIO;
 return i2c_write_read(bus,address,&index,1,data,n);
}
static int instrument_write(void *ctx,uint8_t address,uint8_t index,const uint8_t *data,size_t n){
 ARG_UNUSED(ctx);
 uint8_t payload[1+Y_COLOURS]={index};
 if(!device_is_ready(bus)||!n||n>(address==Y_LP?Y_COLOURS:Y_RAM_SIZE))return -EIO;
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
static void power_lost(const struct device *dev,struct gpio_callback *cb,uint32_t flags){
 ARG_UNUSED(dev);ARG_UNUSED(cb);ARG_UNUSED(flags);
 /* A commanded shutdown disarms the callback first. For an unexpected drop,
  * remove EN in interrupt context and leave diagnostics/I2C to the main loop. */
 if(atomic_cas(&monitoring,1,0)){
  atomic_set(&rail_lost,1);
  (void)gpio_pin_set_dt(&light,0);
  k_sem_give(&y_wake);
 }
}
static int select_rail(void *ctx,enum y_switch mode){
 ARG_UNUSED(ctx);
 if(mode==Y_MONITOR){atomic_set(&monitoring,1);return 0;}
 atomic_set(&monitoring,0);
 if(mode==Y_ENABLE)atomic_set(&rail_lost,0);
 return gpio_pin_set_dt(&light,mode==Y_ENABLE);
}
static int rail_state(void *ctx){
 ARG_UNUSED(ctx);
 return atomic_get(&rail_lost)?-EIO:gpio_pin_get_dt(&pg);
}
static int sample(void *ctx){ARG_UNUSED(ctx);return power_ring_mv();}
static void pause_ms(void *ctx){ARG_UNUSED(ctx);k_msleep(1);}
int lights_init(void){
 if(!gpio_is_ready_dt(&light)||gpio_pin_configure_dt(&light,GPIO_OUTPUT_INACTIVE)
    ||!device_is_ready(bus))return -EIO;
 if(!gpio_is_ready_dt(&pg)||gpio_pin_configure_dt(&pg,GPIO_INPUT))goto bad;
 gpio_init_callback(&pg_irq,power_lost,BIT(pg.pin));
 if(gpio_add_callback(pg.port,&pg_irq)||
    gpio_pin_interrupt_configure_dt(&pg,GPIO_INT_EDGE_TO_INACTIVE))goto bad;
 if(!pm_device_runtime_is_enabled(bus))(void)pm_device_runtime_enable(bus);
 ring.io=(struct y_lamp_io){instrument_bus(),select_rail,rail_state,sample,pause_ms};
 light_ok=true;
 return 0;
bad:
 badge.faults|=YF_LED_RAIL;
 return -EIO;
}
static void report_rail(void){
 if(atomic_get(&rail_lost)){
  badge.faults|=YF_LED_RAIL;
  /* A forced blank, including by a haptic pulse, must retain retry backoff. */
  ring.failed=k_uptime_get_32();
  ring.retry=true;
 }
}
bool lights_off(void){
 if(!light_ok)return true;
 bool ok=y_ring_off(&ring)==Y_LAMP_OK;
 if(!ok)badge.faults|=YF_LED_RAIL;
 report_rail();
 if(ok)atomic_set(&rail_lost,0);
 return ok;
}
void lights_render(const uint8_t *rgb){
 if(!light_ok)return;
 enum y_lamp_result result=y_ring_render(&ring,k_uptime_get_32(),rgb);
 if(result==Y_LAMP_RAIL)badge.faults|=YF_LED_RAIL;
 if(result==Y_LAMP_BUS)badge.faults|=YF_LED;
 if(!ring.active&&!ring.uncertain){
  report_rail();
  atomic_set(&rail_lost,0);
 }
}
