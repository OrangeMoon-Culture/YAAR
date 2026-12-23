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
static atomic_t monitoring,rail_lost;
static bool moving;
static uint32_t last_motion;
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
#if YAAR_E1
#if defined(CONFIG_VEML7700)
#error "U15 must have exactly one driver"
#endif
BUILD_ASSERT(DT_REG_ADDR(DT_NODELABEL(window))==Y_ALS);
static uint32_t sensor_time(void *ctx){ARG_UNUSED(ctx);return k_uptime_get_32();}
static const struct y_window_io window_io={{NULL,instrument_read,instrument_write},sensor_time};
void window_poll(void){
 y_window_poll(&badge,&window_io,ring.active||ring.uncertain);
}
void window_off(void){y_window_off(&badge,&window_io);}
#endif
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
void motion_trigger(void){
 unsigned irq=irq_lock();
 last_motion=k_uptime_get_32();moving=true;
 irq_unlock(irq);
}
bool io_moving(void){
 if(!motion_good)return true;
 /* Latch expiration so the 32-bit wrap cannot synthesize movement. Resample
  * time after locking: an IRQ may have arrived since the key poll. */
 unsigned irq=irq_lock();
 if(moving&&k_uptime_get_32()-last_motion>=120000u)moving=false;
 bool recent=moving;
 irq_unlock(irq);
 return recent;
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
static int boost_enable(void *ctx){
 ARG_UNUSED(ctx);
 atomic_set(&rail_lost,0);
 return gpio_pin_set_dt(&light,1)?-EIO:0;
}
static int select_rail(void *ctx,enum y_switch mode){
 ARG_UNUSED(ctx);
 if(mode==Y_MONITOR){atomic_set(&monitoring,1);return 0;}
 atomic_set(&monitoring,0);
 if(mode==Y_ENABLE)return power_start(Y_LOAD_RING,boost_enable,NULL);
 return gpio_pin_set_dt(&light,0);
}
static int rail_state(void *ctx){
 ARG_UNUSED(ctx);
 return atomic_get(&rail_lost)?-EIO:gpio_pin_get_dt(&pg);
}
/* Preliminary gate only. Y_ENABLE samples again immediately before EN. */
static int sample(void *ctx){ARG_UNUSED(ctx);return y_may_start(&pass,Y_LOAD_RING)?pass.battery:0;}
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
bool lights_off(void){
 if(!light_ok)return true;
 enum y_lamp_result result=y_ring_off(&ring);
 if(atomic_set(&rail_lost,0)){
  /* An interrupt immediately before a commanded blank is still a real fault. */
  result=y_ring_loss(&ring,k_uptime_get_32());
 }
 y_lamp_status(&badge,&ring,result);
 return !ring.uncertain;
}
void lights_render(const uint8_t *rgb){
 if(!light_ok)return;
 (void)y_lamp_update(&badge,&ring,&pass,k_uptime_get_32(),rgb);
 if(!ring.active)atomic_set(&rail_lost,0);
}
