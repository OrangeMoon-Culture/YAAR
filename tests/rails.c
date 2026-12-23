/* Run power, guard, drivers, io and display as separate production translation
 * units against a deterministic HAL. Time is simulated, not measured. */
#include "board.h"
#include "panel.h"
#include "screen.h"
#include <stdio.h>
#include <string.h>

struct device devices[DEVICES];
struct k_sem y_wake;
struct ep pass;
struct y_device badge;
static struct gpio_callback *callback[PINS];
static unsigned edge_mode[PINS],config[PINS],rises[PINS],lock_depth,gets;
static int pins[PINS],sample[5];
static uint32_t ms,sampled,cycle_skew,extra_cycles;
static int fail_set=-1;
static unsigned delay_adc,delay_lock,preempt,adc_count;
static bool pg_bounce,thermal_loss,pg_loss;
static uint8_t lp[64];
#if YAAR_E1
static uint16_t ambient[8]={[0]=0x1300,[3]=7,[7]=Y_ALS_ID};
static unsigned window_calls;
#endif
static unsigned spi_refs;
static bool pm[DEVICES];
NRF_TIMER_Type timer3,timer4;
static nrfx_gpiote_t gpiote;
static NRF_TIMER_Type *const timers[]={NRF_TIMER3,NRF_TIMER4};

static void advance(uint32_t dt){
 ms+=dt;
 for(unsigned i=0;i<2;++i){
  NRF_TIMER_Type *t=timers[i];
  if(t->started&&t->connected&&ms-t->began>=t->ticks/125u){
   pins[t->pin]=0;t->expiries++;
   t->began=ms-(ms-t->began)%(t->ticks/125u);
  }
 }
}
static void change(unsigned p,int v){
 assert(!lock_depth);
 if(pins[p]==v)return;
 pins[p]=v;
 if(edge_mode[p]&(v?GPIO_INT_EDGE_TO_ACTIVE:GPIO_INT_EDGE_TO_INACTIVE)){
  struct gpio_callback *cb=callback[p];
  assert(cb);
  cb->fn(&devices[TEST_gpio0],cb,BIT(p));
 }
}
uint32_t k_uptime_get_32(void){return ms;}
uint32_t k_cycle_get_32(void){
 return (uint32_t)(((uint64_t)ms*32768)/1000u)+cycle_skew;
}
void k_msleep(unsigned n){assert(!lock_depth);advance(n);}
unsigned irq_lock(void){
 assert(!lock_depth);
 if(preempt){advance(preempt);preempt=0;}
 cycle_skew+=extra_cycles;extra_cycles=0;
 if(pg_bounce){pg_bounce=false;change(P(pg),!pins[P(pg)]);change(P(pg),!pins[P(pg)]);}
 if(pg_loss){pg_loss=false;change(P(pg),0);}
 if(thermal_loss){thermal_loss=false;change(P(pack_ok),0);}
 return lock_depth++;
}
void irq_unlock(unsigned key){assert(lock_depth==1&&!key);lock_depth--;}
bool radio_control_active(void){return false;}
static bool stopping;
bool radio_stopping(void){return stopping;}
int gpio_add_callback(const struct device *d,struct gpio_callback *cb){
 assert(device_is_ready(d)&&cb->mask);
 unsigned p=__builtin_ctz(cb->mask);
 assert(p<PINS&&!callback[p]);callback[p]=cb;
 return 0;
}
int gpio_pin_interrupt_configure_dt(const struct gpio_dt_spec *p,unsigned mode){
 edge_mode[p->pin]=mode;return 0;
}
int gpio_pin_configure_dt(const struct gpio_dt_spec *p,unsigned mode){
 assert(!lock_depth);
 config[p->pin]=mode;
 if(mode==GPIO_OUTPUT_INACTIVE)pins[p->pin]=0;
 return 0;
}
static void drive(unsigned p,int value){
 if(value&&!pins[p]){
  if(p==P(motor)||p==P(light_en)||p==P(paper_en)){
   assert(lock_depth&&ms-sampled<=4);
   assert(!pins[P(motor)]&&!pins[P(light_en)]&&!pins[P(paper_en)]);
  }
  rises[p]++;
 }
 pins[p]=value;
 if(p==P(light_en)){
  pins[P(led_pg)]=value;
  if(!value)memset(lp,0,sizeof lp);
 }
}
int gpio_pin_set_dt(const struct gpio_dt_spec *p,int value){
 unsigned n=p->pin;
 assert(config[n]==GPIO_OUTPUT_INACTIVE);
 if((int)n==fail_set)return -EIO;
 if(n==P(paper_en)&&!value){
  assert(!spi_refs);
  for(unsigned i=P(paper_cs);i<=P(paper_mosi);i++)assert(config[i]==GPIO_DISCONNECTED);
 }
 drive(n,value);return 0;
}
int gpio_pin_get_dt(const struct gpio_dt_spec *p){gets++;return pins[p->pin];}
int adc_channel_setup(const struct device *d,const struct adc_channel_cfg *c){
 assert(d==&devices[TEST_adc]&&c->gain==ADC_GAIN_1_6&&c->reference==ADC_REF_INTERNAL);
 assert(c->channel_id+1==c->input_positive&&c->acquisition_time==40&&!c->differential);
 return 0;
}
int adc_read(const struct device *d,const struct adc_sequence *q){
 assert(!lock_depth&&d==&devices[TEST_adc]);
 assert(q->resolution==12&&q->oversampling==2&&q->buffer_size==2&&q->calibrate==!adc_count);
 unsigned n=__builtin_ctz(q->channels);
 assert((n==0||n==1||n==4)&&q->channels==BIT(n));
 if(!n)sampled=ms;
 advance(delay_adc);adc_count++;
 if(delay_lock){preempt=delay_lock;delay_lock=0;}
 if(sample[n]==-999)return -EIO;
 *(int16_t *)q->buffer=(int16_t)sample[n];return 0;
}
bool pm_device_runtime_is_enabled(const struct device *d){return pm[d-devices];}
int pm_device_runtime_enable(const struct device *d){pm[d-devices]=true;return 0;}
int pm_device_runtime_get(const struct device *d){
 assert(!lock_depth&&pm_device_runtime_is_enabled(d)&&!spi_refs&&pins[P(paper_en)]);
 spi_refs++;return 0;
}
int pm_device_runtime_put(const struct device *d){
 assert(!lock_depth&&pm_device_runtime_is_enabled(d)&&spi_refs==1);
 spi_refs--;return 0;
}
int spi_write(const struct device *d,const struct spi_config *b,const struct spi_buf_set *tx){
 assert(!lock_depth&&d==&devices[TEST_spi2]&&pins[P(paper_en)]&&spi_refs&&pins[P(paper_cs)]);
 assert(b->frequency==2000000&&tx->count==1&&tx->buffers->len<=200);return 0;
}
int i2c_reg_write_byte(const struct device *d,unsigned a,unsigned r,unsigned v){
 assert(!lock_depth&&d==&devices[TEST_i2c0]&&a==0x19&&r<64&&v<256);return 0;
}
int i2c_reg_read_byte(const struct device *d,unsigned a,unsigned r,uint8_t *v){
 assert(!lock_depth&&d==&devices[TEST_i2c0]&&a==0x19&&r==15);*v=0x44;return 0;
}
int i2c_write_read(const struct device *d,unsigned a,const uint8_t *r,size_t n,uint8_t *v,size_t count){
#if YAAR_E1
 if(a==Y_ALS){
  assert(!lock_depth&&d==&devices[TEST_i2c0]&&n==1&&count==2&&*r<8);
  window_calls++;
  ep_put16(v,ambient[*r]);return 0;
 }
#endif
 assert(!lock_depth&&d==&devices[TEST_i2c0]&&a==Y_LP&&pins[P(light_en)]&&n==1);
 assert(*r+count<=sizeof lp);memcpy(v,lp+*r,count);return 0;
}
int i2c_write(const struct device *d,const uint8_t *b,size_t n,unsigned a){
#if YAAR_E1
 if(a==Y_ALS){
  assert(!lock_depth&&d==&devices[TEST_i2c0]&&n==3&&(!*b||*b==3));
  window_calls++;
  if(!*b&&!(ambient[0]&1)&&(b[1]&1))ambient[4]=ambient[0]==0x1000?1024:256;
  ambient[*b]=ep_get16(b+1);return 0;
 }
#endif
 assert(!lock_depth&&d==&devices[TEST_i2c0]&&a==Y_LP&&pins[P(light_en)]&&n>=2);
 assert(b[0]+n-1<=sizeof lp);memcpy(lp+b[0],b+1,n-1);return 0;
}

nrfx_gpiote_t *gpio_nrf_gpiote_by_port_get(const struct device *d){
 assert(device_is_ready(d));return &gpiote;
}
int nrfx_gpiote_channel_alloc(nrfx_gpiote_t *g,uint8_t *id){*id=g->next++;return 0;}
int nrfx_gpiote_output_configure(nrfx_gpiote_t *g,unsigned p,const nrfx_gpiote_output_config_t *o,
                              const nrfx_gpiote_task_config_t *t){
 assert(g==&gpiote&&p<PINS&&o->drive==NRF_GPIO_PIN_S0S1&&o->pull==NRF_GPIO_PIN_NOPULL);
 assert(t->task_ch<2&&t->init_val==NRF_GPIOTE_INITIAL_VALUE_LOW);return 0;
}
void nrfx_gpiote_out_task_enable(nrfx_gpiote_t *g,unsigned p){assert(g==&gpiote&&!pins[p]);}
void nrfx_gpiote_clr_task_trigger(nrfx_gpiote_t *g,unsigned p){assert(g==&gpiote);drive(p,0);}
void nrfx_gpiote_set_task_trigger(nrfx_gpiote_t *g,unsigned p){
 NRF_TIMER_Type *t=p==P(usb_high)?&timer3:&timer4;
 assert(lock_depth&&g==&gpiote&&t->pin==p&&t->started&&t->began==ms);
 drive(p,1);
}
uint32_t nrfx_gpiote_clr_task_address_get(nrfx_gpiote_t *g,unsigned p){assert(g==&gpiote);return p;}
void nrf_timer_task_trigger(NRF_TIMER_Type *t,unsigned v){
 if(v==NRF_TIMER_TASK_STOP){t->started=false;return;}
 assert(lock_depth);
 if(v==NRF_TIMER_TASK_CLEAR){t->began=ms;t->clears++;return;}
 assert(v==NRF_TIMER_TASK_START&&t->connected&&t->clears>t->starts);
 t->started=true;t->starts++;
}
void nrf_timer_cc_set(NRF_TIMER_Type *t,unsigned c,unsigned ticks){
 assert(c==NRF_TIMER_CC_CHANNEL0&&ticks<65536);t->ticks=ticks;
}
uint32_t nrf_timer_event_address_get(NRF_TIMER_Type *t,unsigned ev){
 assert(ev==NRF_TIMER_EVENT_COMPARE0);return t==&timer3?0:1;
}
int nrfx_gppi_conn_alloc(uint32_t i,uint32_t p,nrfx_gppi_handle_t *id){
 assert(i<2&&p<PINS);timers[i]->pin=p;*id=i;return 0;
}
void nrfx_gppi_conn_enable(nrfx_gppi_handle_t i){timers[i]->connected=true;}

#if YAAR_INTEGRATED
static uint8_t reg[256];
void hbus_off(void){assert(!lock_depth);}
bool hbus_discharged(void){return !pins[P(motor)];}
int hbus_read(void *ctx,uint8_t a,uint8_t r,uint8_t *v,size_t n){
 assert(!lock_depth&&!ctx&&pins[P(motor)]&&a==Y_DRV&&n==1);
 *v=r?reg[r]:0xe0;return 0;
}
int hbus_write(void *ctx,uint8_t a,uint8_t r,const uint8_t *v,size_t n){
 assert(!lock_depth&&!ctx&&pins[P(motor)]&&a==Y_DRV&&n==1);
 reg[r]=(r==1&&*v==0x80)?0x40:*v;return 0;
}
#endif

/* Scenarios */
static const uint8_t unit[16]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16};
static void poll(unsigned dt){advance(dt);ep_tick(&pass,ms);power_poll();}
static void render(void){
 struct ep_output o;
 ep_tick(&pass,ms);
#if YAAR_E1
 window_poll();
#endif
 ep_render(&pass,&o);io_render(&o);
}
static int witness(void *ctx){
 assert(lock_depth&&ms-sampled<=4);
 unsigned *count=ctx;(*count)++;return 0;
}
static int fault(void *ctx){assert(lock_depth&&!ctx);return -EIO;}
static void qualify(bool usb){
 change(P(pg),usb);change(P(pack_ok),usb);
 poll(1);
 for(unsigned i=0;i<250;i++)poll(5);
 assert(ep_high_load(&pass)&&pass.usb==usb&&!!pins[P(usb_high)]==usb);
}
static void matrix(void){
 unsigned cases=0,starts=0;
 for(unsigned usb=0;usb<2;++usb){
  qualify(usb);
  for(unsigned type=0;type<3;++type){
   for(unsigned i=0;i<8;++i)for(unsigned j=0;j<8;++j){
    unsigned count=0;delay_adc=i;delay_lock=j;
    int rc=power_start(type,witness,&count);
    assert(rc==(i+j>=4?Y_POWER_DEFER:0)&&count==(unsigned)(i+j<4));
    cases++;starts+=count;
   }
   delay_adc=delay_lock=0;
   for(unsigned cycles=0;cycles<192;cycles++){
    unsigned count=0;
    cycle_skew=UINT32_MAX-32u-k_cycle_get_32()+cycle_skew;
    extra_cycles=cycles;
    int rc=power_start(type,witness,&count);
    assert(rc==(cycles>130?Y_POWER_DEFER:0)&&count==(unsigned)(cycles<=130));
    cases++;starts+=count;
   }
   for(int raw=-17;raw<=4095;raw++){
    sample[0]=raw;
    unsigned count=0;
    int rc=power_start(type,witness,&count);
    unsigned mv=raw<0?0:y_adc_mv((unsigned)raw,true);
    unsigned min=((unsigned[]){3650,3750,3550})[type]+150*usb;
    bool allow=mv>=min&&mv<=4280;
    assert(rc==(allow?0:Y_POWER_DEFER)&&count==(unsigned)allow);
    starts+=count;cases++;
   }
   sample[0]=-999;unsigned count=0;
   assert(power_start(type,witness,&count)==Y_POWER_DEFER&&(badge.faults&YF_ADC));
   badge.faults=0;
   sample[0]=1455;
   assert(power_start(type,fault,NULL)==-EIO);
   for(int pg=-1;pg<=1;pg++)for(int contact=-1;contact<=1;contact++){
    pins[P(pg)]=pg;pins[P(pack_ok)]=contact;
    int rc=power_start(type,witness,&count);
    bool allow=pg==(int)usb&&contact>=0&&(!usb||contact);
    assert(rc==(allow?0:Y_POWER_DEFER)&&count==(unsigned)allow);
    assert(!!(badge.faults&YF_GUARD)==(contact<0||pg<0));
    cases++;starts+=count;count=0;badge.faults=0;
   }
   pins[P(pg)]=pins[P(pack_ok)]=usb;
   pg_bounce=true;
   assert(power_start(type,witness,&count)==Y_POWER_DEFER&&!count);
   unsigned before=adc_count;
   assert(power_start(type,witness,&count)==Y_POWER_DEFER&&before==adc_count);
   poll(0);
   assert(!pins[P(usb_high)]&&power_start(type,witness,&count)==Y_POWER_DEFER);
   poll(299);
   assert(power_start(type,witness,&count)==Y_POWER_DEFER&&!count);
   poll(1);
   assert(power_start(type,witness,&count)==(usb?Y_POWER_DEFER:0)&&count==!usb);
   qualify(usb);
  }
 }
 assert(power_start(Y_LOAD_MOTOR,NULL,NULL)==-EINVAL);
 printf("PASS %u supply/delay/contact cases, %u accepted; no pre-charge qualification via secondary samples\n",cases,starts);
}
static void charge_test(void){
 assert(timer3.pin==P(usb_high)&&timer3.ticks==4250&&pins[P(usb_high)]);
 unsigned times=timer3.starts;
 advance(33);assert(pins[P(usb_high)]);
 advance(1);assert(!pins[P(usb_high)]);
 poll(0);assert(timer3.starts==times&&!badge.usb_high);
 poll(60);assert(!badge.usb_high);
 for(unsigned i=0;i<6;i++)poll(10);
 assert(badge.usb_high);
 advance(25);
 assert(pins[P(usb_high)]&&!guard_charge_live());
 render();
 assert(!pins[P(usb_high)]&&!badge.usb_high&&y_usb_limit(&badge));
 qualify(true);
 delay_lock=5;poll(10);
 assert(!pins[P(usb_high)]&&!badge.usb_high);
 poll(10);assert(badge.usb_high);
 pg_bounce=true;poll(10);
 assert(!pins[P(usb_high)]&&!badge.usb_high);
 qualify(true);
 thermal_loss=true;poll(10);
 assert(!pins[P(usb_high)]&&!badge.usb_high);
 poll(1);assert(pass.restricted);
 qualify(true);
 pg_loss=true;poll(10);
 assert(!pins[P(usb_high)]&&!badge.usb_high);
 qualify(false);
 puts("PASS CC renewal veto on a stale sample, contact loss, PG bounce or removal; 24 ms stale-render veto, 34 ms simulated cutoff");
}
static void motor_test(void){
 assert(timer4.pin==P(motor)&&timer4.ticks==13750);
 delay_lock=5;guard_haptic(true);assert(!pins[P(motor)]);guard_haptic(false);
 unsigned n=timer4.starts;
 guard_haptic(true);assert(pins[P(motor)]);
 advance(8);guard_haptic(true);
 uint32_t dt=ms-timer4.began;assert(dt<109&&timer4.starts==n+1);
 advance(109-dt);assert(pins[P(motor)]);
 advance(1);assert(!pins[P(motor)]);
 guard_haptic(true);assert(timer4.starts==n+1&&!pins[P(motor)]);
 guard_haptic(false);advance(80);
 assert(!(badge.faults&YF_HAPTIC));
 puts("PASS non-renewable 110 ms simulated motor timer, stale arm blocked, held level cannot rearm");
}
static void lamp_test(void){
 struct ep_output o={.pixel={{1,2,3}}};
 delay_lock=5;io_render(&o);
 assert(!pins[P(light_en)]&&!badge.faults);
 advance(3000);io_render(&o);
 assert(pins[P(light_en)]&&lp[0]==0x40&&lp[1]==0x1c);
 change(P(led_pg),0);
 assert(!pins[P(light_en)]);
 assert(lights_off()&&(badge.faults&YF_LED_RAIL));
 badge.faults=0;
 advance(3000);io_render(&o);
 assert(pins[P(light_en)]);
 fail_set=P(light_en);o.motor=1;io_render(&o);
 assert(pins[P(light_en)]&&!pins[P(motor)]&&(badge.faults&YF_LED_RAIL));
 fail_set=-1;assert(lights_off());badge.faults=0;
 ep_tick(&pass,ms);
 pass.cfg.mode=EP_SYNC;pass.cfg.effect=EP_HEART;pass.cfg.options=EP_HAPTIC;
 pass.phase=0;unsigned n=rises[P(light_en)];
 for(unsigned i=0;i<250;i++){render();advance(20);}
 assert(rises[P(light_en)]==n+1);
 pass.cfg.mode=EP_BEACON;render();
 assert(!pins[P(light_en)]&&io_next_wait()==1000);
 stopping=true;assert(io_next_wait()==15);stopping=false;
 pass.cfg.mode=EP_RADAR;assert(io_next_wait()==70);
 pass.policy=EP_HAND;render();assert(!pins[P(light_en)]&&io_next_wait()==1000);
 ep_press(&pass,EP_LEFT);render();assert(pass.armed&&io_next_wait()==40);
 advance(15001);render();assert(!pass.armed&&io_next_wait()==1000&&!pins[P(light_en)]);
 pass.policy=EP_ORDERED;pass.cfg.mode=EP_BEACON;
 for(unsigned pulses=1;pulses<=EP_SPLIT;pulses++){
  for(unsigned step=1;step<=24;step++){
   advance(1500);
   pass.locating=pass.tone=true;pass.haptic=pulses;
   uint32_t start=pass.locate_at=pass.tone_at=ms;
   unsigned boosts=rises[P(light_en)],motors=rises[P(motor)];
   while(ms-start<900){
    uint32_t t=ms-start;render();
    if(t<(pulses==EP_SPLIT?700u:(pulses-1)*220u+140u))assert(!pins[P(light_en)]);
    advance(step);
   }
   assert(!badge.faults&&rises[P(light_en)]==boosts+1&&rises[P(motor)]==motors+(pulses==EP_SPLIT?2u:pulses));
   pass.locating=false;render();assert(!pins[P(light_en)]);
  }
 }
 puts("PASS PG interrupt, disable failure, 200 ms heartbeat gaps, 96 one/two/three-pulse and split patterns, one boost start each");
}
static uint8_t flash[EP_STORAGE_SIZE],image[EP_PAPER_BYTES];
static int write_nv(void *ctx,uint32_t off,const void *p,size_t n){
 assert(!lock_depth&&!ctx&&n+off<=sizeof flash);memcpy(flash+off,p,n);return 0;
}
static int erase_nv(void *ctx,uint32_t off,size_t n){
 assert(!lock_depth&&!ctx&&n+off<=sizeof flash);memset(flash+off,255,n);return 0;
}
static struct ep_nvm nv={flash,NULL,write_nv,erase_nv};
static void panel_test(void){
 memset(flash,255,sizeof flash);
 badge.n=&nv;badge.cards=badge.panel=1;badge.cooled=true;
 assert(!ep_save(&nv,EP_CARD0,image,sizeof image));
 assert(ep_card(&nv,0,&badge.view.revision));
 badge.view.target=true;badge.screen=Y_WAITING;
 assert(!paper_init());
 unsigned n=rises[P(paper_en)];
 uint32_t old=badge.refreshed;
 paper_poll();assert(paper_busy());
 advance(14);paper_poll();assert(!pins[P(paper_en)]&&paper_busy());
 advance(1);delay_lock=5;paper_poll();
 assert(!pins[P(paper_en)]&&!paper_busy()&&badge.screen==Y_NEED_POWER&&!badge.faults);
 assert(badge.cooled&&badge.refreshed==old&&!spi_refs&&n==rises[P(paper_en)]);
 advance(999);paper_poll();assert(!paper_busy());
 advance(1);paper_poll();assert(paper_busy());
 advance(15);paper_poll();assert(pins[P(paper_en)]&&spi_refs&&badge.screen==Y_DRAWING);
 struct ep_output o={.motor=1,.pixel={{7}}};
 io_render(&o);assert(!pins[P(motor)]&&!pins[P(light_en)]&&pins[P(paper_en)]);
 ep_tick(&pass,ms);
 paper_shutdown();assert(!spi_refs&&!pins[P(paper_en)]&&!paper_busy()&&!badge.cooled);
 poll(179999);paper_poll();assert(!paper_busy());
 poll(1);paper_poll();assert(paper_busy());
 fail_set=P(paper_en);
 advance(15);paper_poll();assert(badge.screen==Y_PANEL_FAILURE&&(badge.faults&YF_PANEL));
 fail_set=-1;assert(paper_busy());
 advance(500);paper_poll();assert(!paper_busy()&&!pins[P(paper_en)]);
 puts("PASS 15 ms blanking, delayed ADC deferral, 1 s retry, SPI isolation, display priority, real start holds 180 s, failed cut stays blocked");
}
static void motion_test(void){
 motion_trigger();assert(io_moving());
 advance(119999);assert(io_moving());
 advance(1);assert(!io_moving());
 advance(UINT32_MAX/2);assert(!io_moving());
 advance(UINT32_MAX/2-120000+2);assert(!io_moving());
 change(P(motion),1);assert(io_moving());
 puts("PASS stationary latch past 2^31 ms and tick wrap; real motion edge wakes");
}
int main(void){
 printf("Board policy %s, synthetic GPIO/ADC/TIMER/PM and bus, production adapters\n",YAAR_LABEL);
 for(unsigned i=0;i<DEVICES;i++)devices[i].ready=true;
 ms=UINT32_MAX-8000;
 ep_init(&pass,unit,ms,1,true);
 badge.s=&pass;badge.model=YAAR_MODEL;
 pass.edge_lights=y_raw_glass(YAAR_MODEL);
 sample[0]=1455;sample[1]=1120;sample[4]=0;
 assert(!power_init()&&!io_init()&&!badge.faults);
 matrix();charge_test();motor_test();lamp_test();
#if YAAR_E1
 assert(ambient[0]==1&&!ambient[3]&&window_calls==5);
 pass.cfg.mode=EP_SYNC;pass.cfg.effect=EP_SOLID;pass.cfg.brightness=150;
 pass.cfg.options=0;pass.daylight_limit=true;badge.day.mode=Y_ADAPT;
 qualify(false);
 unsigned n=rises[P(light_en)];
 for(unsigned i=0;i<135;i++){poll(10);render();assert(io_next_wait()<=40);}
 assert(badge.day.seq>=2&&pass.daylight_cap>=150&&rises[P(light_en)]==n+1);
 badge.job=Y_FW_JOB;render();
 assert(!pins[P(light_en)]&&(ambient[0]&1)&&!pass.daylight_cap&&!badge.day.running);
 badge.job=Y_IDLE;badge.day.mode=0;pass.daylight_limit=false;pass.cfg.mode=EP_RADAR;
 puts("PASS warm reset, VEML7700 address, two exposures, regulated boost start and upgrade veto");
#endif
 panel_test();motion_test();
 assert(!lock_depth&&!spi_refs&&adc_count>24000&&gets>40000);
 return 0;
}
