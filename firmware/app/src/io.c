#include "board.h"
#include <string.h>
static const struct gpio_dt_spec left=PIN(key_l),right=PIN(key_r),movement=PIN(motion),cable=PIN(pg);
static const struct gpio_dt_spec indicator[]={PIN(led_blue),PIN(led_green),PIN(led_amber)};
static struct gpio_callback callbacks[4];
static struct y_buttons buttons;
static bool tx_power,io_ready;
static unsigned shown;

static uint8_t keys(void){
 return (gpio_pin_get_dt(&left)>0)|((gpio_pin_get_dt(&right)>0)<<1);
}
static void wake(const struct device *dev,struct gpio_callback *cb,uint32_t flags){
 ARG_UNUSED(dev);ARG_UNUSED(flags);
 if(cb==&callbacks[2])power_changed();
 if(cb==&callbacks[3])motion_trigger();
 k_sem_give(&y_wake);
}
static int irq(unsigned i,const struct gpio_dt_spec *pin,gpio_flags_t mode){
 if(!gpio_is_ready_dt(pin)||gpio_pin_configure_dt(pin,GPIO_INPUT))return -ENODEV;
 gpio_init_callback(&callbacks[i],wake,BIT(pin->pin));
 if(gpio_add_callback(pin->port,&callbacks[i]))return -EIO;
 return gpio_pin_interrupt_configure_dt(pin,mode);
}
int io_init(void){
 for(unsigned i=0;i<ARRAY_SIZE(indicator);i++){
  if(!gpio_is_ready_dt(&indicator[i])||gpio_pin_configure_dt(&indicator[i],GPIO_OUTPUT_INACTIVE))
   return -EIO;
 }
 if(irq(0,&left,GPIO_INT_EDGE_BOTH)||irq(1,&right,GPIO_INT_EDGE_BOTH)
    ||irq(2,&cable,GPIO_INT_EDGE_BOTH))return -EIO;
 if(guards_init())badge.faults|=YF_GUARD;
 if(lights_init()){badge.faults|=YF_LED;badge.lamp_missing=true;}
 if(!motion_init()||irq(3,&movement,GPIO_INT_EDGE_TO_ACTIVE))badge.faults|=YF_SENSOR;
#if YAAR_E1
 window_off(); /* Reset can leave U15 running on the unswitched supply. */
#endif
 y_keys_init(&buttons,keys(),k_uptime_get_32());
 io_ready=true;
 return 0;
}
void io_keys(uint32_t now){
 int event=y_keys_step(&buttons,keys(),now);
 if(event>=0){
  motion_trigger();
  ep_press(&pass,(unsigned)event);
 }
 pass.stationary=!(badge.faults&YF_SENSOR)&&!io_moving();
}
static void show(unsigned value){
 if(shown==value)return;
 for(unsigned i=0;i<ARRAY_SIZE(indicator);i++)gpio_pin_set_dt(&indicator[i],value==i+1);
 shown=value;
}
void io_render(struct ep_output *o){
 /* Flash activity may outlast the high-current lease between polls. */
 if(badge.usb_high&&!guard_charge_live())badge.usb_high=guard_charge(false,0);
 y_test_pattern(&badge,o);
 y_light_budget(o,y_usb_limit(&badge));
 if(badge.faults&(YF_KEY|YF_GUARD|YF_ADC|YF_STORE|YF_RADIO))o->indicator=EP_AMBER;
 if(radio_control_active()&&!pass.connected)o->indicator=pass.now%500<250?EP_BLUE:EP_DARK;
 if(pass.asleep)o->indicator=EP_DARK;
 show(o->indicator);
 /* Reserve the supply for the display, battery recovery, OTA, or motor in that order.
  * The brief dark interval also prevents a cold boost start alongside motor inrush. */
 tx_power=!ep_high_load(&pass)||paper_busy()||badge.job==Y_FW_JOB;
 if(tx_power)o->motor=0;
 if(badge.faults&YF_HAPTIC)o->motor=0;
 if(o->motor||tx_power){
  bool off=lights_off();
  guard_haptic(off&&o->motor!=0);
 }else{
  guard_haptic(false);
  lights_render(&o->pixel[0][0]);
 }
}
static uint32_t base_wait(void){
 if(pass.usb)return 5;
 if(radio_stopping())return 15;
 if(pass.asleep)return 5000;
 if(y_keys_active(&buttons))return 6;
 if(pass.tone||pass.connected||badge.test||pass.confirmed||paper_busy())return 15;
 if(pass.alert||pass.armed||pass.targeting||pass.locating||pass.cfg.mode==EP_SYNC
    ||pass.cfg.mode==EP_TEAM||pass.cfg.mode==EP_ANCHOR||pass.reminding||pass.feedback||pass.cue_row||pass.peek_band)return 40;
 if(pass.low||!pass.bound||radio_control_active()||(pass.cfg.mode==EP_RADAR&&!ep_hand_lock(&pass)))return 70;
 if(pass.timer_on)return 220;
 return 1000;
}
uint32_t io_next_wait(void){
#if YAAR_E1
 return y_window_wait(&badge,k_uptime_get_32(),base_wait());
#else
 return base_wait();
#endif
}
void io_off(void){
 guard_shutdown();
 lights_off();
 paper_shutdown();
#if YAAR_E1
 if(io_ready)window_off();
#endif
 if(io_ready)show(EP_DARK);
}
