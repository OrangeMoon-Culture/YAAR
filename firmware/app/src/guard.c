/* nRF52840 hardware-enforced active-high leases. Dedicated TIMER3/4, the SoC
 * PPI allocator (includes BLE exclusions) and Zephyr's shared GPIOTE allocator.
 * A wedged main thread cannot leave a high-current request or haptic on forever.
 */
#include "board.h"
#include <zephyr/drivers/gpio/gpio_nrf.h>
#include <nrfx_gpiote.h>
#include <hal/nrf_timer.h>
#include <helpers/nrfx_gppi.h>

BUILD_ASSERT(!DT_NODE_HAS_STATUS(DT_NODELABEL(timer3),okay));
BUILD_ASSERT(!DT_NODE_HAS_STATUS(DT_NODELABEL(timer4),okay));
BUILD_ASSERT(Y_CC_LEASE_MS*11/10+6<60);
BUILD_ASSERT(Y_MOTOR_LEASE_MS<500);

struct lease {
 const struct gpio_dt_spec gpio;
 NRF_TIMER_Type *timer;
 nrfx_gpiote_t *gpiote;
 nrfx_gppi_handle_t path;
 unsigned abs_pin;
 bool ready,running;
};
static struct lease charge={.gpio=PIN(usb_high),.timer=NRF_TIMER3};
static struct lease motor={.gpio=PIN(motor),.timer=NRF_TIMER4};

static int build(struct lease *l,unsigned duration){
 if(!gpio_is_ready_dt(&l->gpio)||gpio_pin_configure_dt(&l->gpio,GPIO_OUTPUT_INACTIVE))return -EIO;
 l->abs_pin=l->gpio.pin+(l->gpio.port==DEVICE_DT_GET(DT_NODELABEL(gpio1))?32u:0u);
 l->gpiote=gpio_nrf_gpiote_by_port_get(l->gpio.port);
 if(!l->gpiote)return -ENODEV;
 uint8_t channel;
 if(nrfx_gpiote_channel_alloc(l->gpiote,&channel))return -ENOMEM;
 const nrfx_gpiote_output_config_t output={.drive=NRF_GPIO_PIN_S0S1,
     .input_connect=NRF_GPIO_PIN_INPUT_DISCONNECT,.pull=NRF_GPIO_PIN_NOPULL};
 const nrfx_gpiote_task_config_t task={.task_ch=channel,.polarity=NRF_GPIOTE_POLARITY_LOTOHI,
     .init_val=NRF_GPIOTE_INITIAL_VALUE_LOW};
 if(nrfx_gpiote_output_configure(l->gpiote,l->abs_pin,&output,&task))return -EIO;
 nrfx_gpiote_out_task_enable(l->gpiote,l->abs_pin);
 nrfx_gpiote_clr_task_trigger(l->gpiote,l->abs_pin);
 nrf_timer_task_trigger(l->timer,NRF_TIMER_TASK_STOP);
 nrf_timer_mode_set(l->timer,NRF_TIMER_MODE_TIMER);
 nrf_timer_bit_width_set(l->timer,NRF_TIMER_BIT_WIDTH_16);
 nrf_timer_prescaler_set(l->timer,7); /* 16MHz / 128 = 125 ticks/ms */
 nrf_timer_shorts_set(l->timer,NRF_TIMER_SHORT_COMPARE0_CLEAR_MASK);
 nrf_timer_cc_set(l->timer,NRF_TIMER_CC_CHANNEL0,125u*duration);
 uint32_t event=nrf_timer_event_address_get(l->timer,NRF_TIMER_EVENT_COMPARE0);
 uint32_t clear=nrfx_gpiote_clr_task_address_get(l->gpiote,l->abs_pin);
 if(nrfx_gppi_conn_alloc(event,clear,&l->path))return -ENOMEM;
 nrfx_gppi_conn_enable(l->path);
 l->ready=true;
 return 0;
}
/* Invoke with interrupts locked. The TIMER continues clearing a stuck request
 * until stopped. A pulse is never extended by a second motor render. */
static int activate(void *ctx){
 struct lease *l=ctx;
 nrf_timer_task_trigger(l->timer,NRF_TIMER_TASK_CLEAR);
 nrf_timer_task_trigger(l->timer,NRF_TIMER_TASK_START);
 nrfx_gpiote_set_task_trigger(l->gpiote,l->abs_pin);
 l->running=true;
 return 0;
}
static void deactivate(struct lease *l){
 if(!l->running)return;
 nrfx_gpiote_clr_task_trigger(l->gpiote,l->abs_pin);
 nrf_timer_task_trigger(l->timer,NRF_TIMER_TASK_STOP);
 l->running=false;
}
static void stop_motor(void){
 unsigned irq=irq_lock();
 deactivate(&motor);
 irq_unlock(irq);
}
int guards_init(void){
 int a=build(&charge,Y_CC_LEASE_MS);
 int b=build(&motor,Y_MOTOR_LEASE_MS);
#if YAAR_INTEGRATED
 hbus_off();
#endif
 return a?a:b;
}
static uint32_t grant_at;
bool guard_charge_live(void){
 return charge.running&&power_charge_valid(grant_at,Y_CC_MAX_GAP_MS);
}
bool guard_charge(bool ok,uint32_t sample_cycles){
 if(!charge.ready)return false;
 unsigned irq=irq_lock();
 if(ok&&power_charge_valid(sample_cycles,Y_SAMPLE_LIMIT_MS)){
  grant_at=sample_cycles;
  activate(&charge);
 }else deactivate(&charge);
 irq_unlock(irq);
 return charge.running;
}
#if YAAR_INTEGRATED
static struct y_lra driver;
static int haptic_enable(void *ctx){
 ARG_UNUSED(ctx);
 if(!motor.ready||motor.running||!hbus_discharged())return -1;
 int rc=power_start(Y_LOAD_MOTOR,activate,&motor);
 return rc==Y_POWER_DEFER?0:rc?-1:1;
}
static void haptic_cut(void *ctx){
 ARG_UNUSED(ctx);hbus_off();
 stop_motor();
}
static uint32_t uptime(void *ctx){ARG_UNUSED(ctx);return k_uptime_get_32();}
static void settle(void *ctx,unsigned ms){ARG_UNUSED(ctx);k_msleep(ms);}
static const struct y_haptic_port lra_port={
 .bus={NULL,hbus_read,hbus_write},.arm=haptic_enable,
 .cut=haptic_cut,.now=uptime,.delay=settle,
};
void guard_haptic(bool active){
 if(y_haptic(&driver,&lra_port,active))badge.faults|=YF_HAPTIC;
}
#else
void guard_haptic(bool active){
 /* A request is a rising edge. Repeated renders cannot extend the hardware pulse. */
 if(!active){stop_motor();return;}
 if(motor.ready&&!motor.running&&power_start(Y_LOAD_MOTOR,activate,&motor)<0)
  badge.faults|=YF_HAPTIC;
}
#endif
void guard_shutdown(void){guard_charge(false,0);guard_haptic(false);}
