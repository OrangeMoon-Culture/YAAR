#include "board.h"
#include <zephyr/drivers/adc.h>
#include <zephyr/dt-bindings/adc/nrf-saadc.h>
#include <zephyr/pm/device_runtime.h>
#include <zephyr/sys/atomic.h>

static const struct device *const saadc=DEVICE_DT_GET(DT_NODELABEL(adc));
static const struct gpio_dt_spec pg=PIN(pg),charging=PIN(charging),pack_ok=PIN(pack_ok);
static struct y_cc cable;
static struct y_pack pack;
static struct y_path path;
static atomic_t edge;
void power_changed(void){atomic_set(&edge,1);}
static uint32_t bat_at,cc_at;
static bool calibrated,adc_ready,measured;

static int channel(uint8_t slot,uint8_t physical){
 const struct adc_channel_cfg c={
  .gain=ADC_GAIN_1_6,.reference=ADC_REF_INTERNAL,.input_positive=physical,
  .acquisition_time=ADC_ACQ_TIME(ADC_ACQ_TIME_MICROSECONDS,40),
  .channel_id=slot,.differential=false,
 };
 return adc_channel_setup(saadc,&c);
}
static int read_mv(unsigned slot){
 if(!adc_ready)return -1;
 int16_t data=0;
 struct adc_sequence q={
  .channels=BIT(slot),.buffer=&data,.buffer_size=sizeof data,
  .resolution=12,.oversampling=2,.calibrate=!calibrated,
 };
 if(adc_read(saadc,&q))return -1;
 calibrated=true;
 if(data< -16||data>=4095)return -1;
 return y_adc_mv(data>0?(unsigned)data:0,slot==0);
}
/* The regular sample may predate a long idle interval or a USB transition.
 * Never upgrade pack qualification from this supplementary measurement. */
int power_request_mv(enum y_load type){
 if(!y_may_start(&pass,type)||path.waiting||atomic_get(&edge))return 0;
 uint32_t at=k_uptime_get_32();
 int mv=read_mv(0);
 int cable_now=gpio_pin_get_dt(&pg),contact=gpio_pin_get_dt(&pack_ok);
 if(mv<0||mv>4500){badge.faults|=YF_ADC;return 0;}
 if(cable_now<0||contact<0){badge.faults|=YF_GUARD;return 0;}
 if(!y_fresh_start(&pass,type,&path,mv,cable_now,contact,k_uptime_get_32()-at))return 0;
 return atomic_get(&edge)?0:mv;
}
int power_init(void){
 if(!gpio_is_ready_dt(&pack_ok)||gpio_pin_configure_dt(&pack_ok,GPIO_INPUT|GPIO_PULL_UP)
    ||!gpio_is_ready_dt(&pg)||!gpio_is_ready_dt(&charging)||gpio_pin_configure_dt(&pg,GPIO_INPUT)
    ||gpio_pin_configure_dt(&charging,GPIO_INPUT)||!device_is_ready(saadc))return -ENODEV;
 if(channel(0,NRF_SAADC_AIN0)||channel(1,NRF_SAADC_AIN1)||channel(4,NRF_SAADC_AIN4))return -EIO;
 adc_ready=true;
 /* Over six RC time constants at the 1M/470k/100n divider. */
 k_msleep(270);
 power_poll();
 return measured?0:-EIO;
}
void power_poll(void){
 uint32_t now=k_uptime_get_32();
 bool transition=atomic_set(&edge,0)!=0;
 int pg_read=gpio_pin_get_dt(&pg),contact=gpio_pin_get_dt(&pack_ok);
 bool usb=pg_read>0;
 if(transition){
  /* A quick disconnect and reinsert can leave PG at its original level. */
  path.waiting=true;path.changed=now;
  pack=(struct y_pack){0};
  cable=(struct y_cc){0};
  badge.usb_high=guard_charge(false,0);
 }
 bool settling=path.waiting;
 y_path_read(&path,usb,now);
 if(pg_read<0||contact<0)badge.faults|=YF_GUARD;
 bool heavy=pass.alert||pass.cue_row||pass.tone||pass.locating||pass.cfg.mode==EP_SYNC||pass.cfg.mode==EP_TEAM;
 uint32_t period=usb||pass.connected||pass.low||heavy?1000:15000;
 if(pass.asleep&&!usb)period=30000;
 if(usb&&!pack.on)period=250;
 bool fresh=transition||(settling&&!path.waiting)||!measured||usb!=pass.usb||now-bat_at>=period;
 int mv=pass.battery;
 if(fresh){
  mv=read_mv(0);
  measured=mv>=0&&mv<=4500;
  if(!measured){badge.faults|=YF_ADC;mv=0;}
  bat_at=now;
 }
 bool old=pack.on;
 bool ready=y_pack_step(&pack,now,usb,contact>0,(unsigned)mv,fresh&&measured);
 if(fresh||old!=ready||pg_read<0||!measured)
  ep_supply(&pass,pg_read>=0?(unsigned)mv:0,usb,ready);
 badge.charging=usb&&gpio_pin_get_dt(&charging)>0;
 if(!ready||atomic_get(&edge)){
  y_cc_step(&cable,now,false,0,0);
  badge.usb_high=guard_charge(false,0);return;
 }
 if(now-cc_at<Y_CC_PERIOD_MS)return;
 cc_at=now;
 int a=read_mv(1),b=read_mv(4);
 if(a<0||b<0)badge.faults|=YF_ADC;
 bool ok=y_cc_step(&cable,now,gpio_pin_get_dt(&pg)>0&&k_uptime_get_32()-now<=4,a,b);
 badge.usb_high=guard_charge(ok,now);
}
