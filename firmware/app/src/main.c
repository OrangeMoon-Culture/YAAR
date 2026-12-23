#include "board.h"
#include <string.h>
#include <zephyr/dfu/mcuboot.h>
#include <zephyr/random/random.h>
#include <zephyr/sys/reboot.h>

K_SEM_DEFINE(y_wake,0,1);
struct ep pass;
struct y_device badge;
static struct ep_nvm nv;
static struct ep_log journal;
static uint32_t random_at;

static bool self_test(struct y_port *port){
 /* RFC 4231 test case 1. A missing PSA backend must not produce writable sessions. */
 static const uint8_t want[32]={
  0xb0,0x34,0x4c,0x61,0xd8,0xdb,0x38,0x53,0x5c,0xa8,0xaf,0xce,0xaf,0x0b,0xf1,0x2b,
  0x88,0x1d,0xc2,0x00,0xc9,0x83,0x3d,0xa7,0x26,0xe9,0x37,0x6c,0x2e,0x32,0xcf,0xf7};
 uint8_t key[20],result[32];
 memset(key,0x0b,sizeof key);
 return port->mac(key,sizeof key,(const uint8_t *)"Hi There",8,result)==0&&!memcmp(result,want,32);
}
static int rotate_unclocked(uint32_t now){
 uint8_t random[6];
 if(sys_csrand_get(random,sizeof random)||!memcmp(random,(uint8_t[6]){0},6))return -EIO;
 ep_identity(&pass,random);random_at=now;return 0;
}
static void faults(void){
 /* A failed trial should reboot before it can be marked permanent. A blank
  * factory page on an initial load remains inert until SWD commissioning. */
 io_off();
 if(!boot_is_img_confirmed()){k_msleep(250);sys_reboot(SYS_REBOOT_COLD);}
 const struct gpio_dt_spec amber=PIN(led_amber);
 if(gpio_is_ready_dt(&amber))gpio_pin_configure_dt(&amber,GPIO_OUTPUT_INACTIVE);
 for(;;){
  watchdog_feed();
  gpio_pin_set_dt(&amber,1);k_msleep(110);
  gpio_pin_set_dt(&amber,0);k_msleep(2900);
 }
}
int main(void){
 uint8_t owner[16]={0};
 struct y_port port;
 ep_init(&pass,(uint8_t[]){1,0,0,0,0,0},k_uptime_get_32(),1,false);
 if(port_init(&nv,&port,owner))faults();
 y_init(&badge,&pass,&nv,port,YAAR_MODEL,owner);
 memset(owner,0,sizeof owner);
 if(watchdog_start())faults();
 if(power_init()||io_init())faults();
 while(pass.asleep){
  watchdog_feed();(void)k_sem_take(&y_wake,K_SECONDS(3));power_poll();
 }
 if(!badge.ready||!self_test(&port)||rotate_unclocked(k_uptime_get_32()))faults();
 if(ep_mount(&journal,nv,&pass)||y_restore(&badge))faults();
 ep_tick(&pass,k_uptime_get_32());
 y_energy_start(&badge.energy,&pass,instrument_bus(),badge.salt,false);
 if(y_rotate(&badge)<0)faults();
 if(paper_init())badge.faults|=YF_PANEL;
 if(radio_init())faults();
 watchdog_feed();
 uint32_t started=k_uptime_get_32();
 bool confirmed=boot_is_img_confirmed();
 for(;;){
  watchdog_feed();
  ep_tick(&pass,k_uptime_get_32());
  power_poll();
  io_keys(k_uptime_get_32());
  y_energy_poll(&badge.energy,&pass,badge.salt);
  if(pass.actions&EP_W_LINK){
   pass.actions&=~EP_W_LINK;
   radio_control();
  }
  if(!pass.asleep&&pass.bound){
   if(pass.valid_time){
    if(y_rotate(&badge)<0)faults();
   }else if(pass.now-random_at>=YAAR_AGE*1000u&&
            (pass.now-random_at>=(YAAR_AGE+30u)*1000u||
             !(pass.armed||pass.targeting||pass.confirmed))){
    if(rotate_unclocked(pass.now))faults();
   }
  }
  radio_poll();
  if(radio_reboot()){guard_shutdown();io_off();radio_off();sys_reboot(SYS_REBOOT_COLD);}
  y_agenda_poll(&badge);
  paper_poll();
  if((pass.actions&EP_W_SAVE)&&!pass.connected&&!pass.asleep&&!badge.reboot){
   pass.actions&=~EP_W_SAVE;
   if(y_persist(&badge))badge.faults|=YF_STORE;
  }
  struct ep_output output;
  ep_tick(&pass,k_uptime_get_32());
#if YAAR_E1
  window_poll();
  ep_tick(&pass,k_uptime_get_32());
#endif
  ep_render(&pass,&output);
  io_render(&output);
  if(!confirmed&&pass.now-started>=12000&&ep_high_load(&pass)){
   if(pass.io_fault||badge.faults&(YF_GUARD|YF_ADC|YF_STORE|YF_RADIO|YF_KEY|YF_OTA)
      ||boot_write_img_confirmed())faults();
   confirmed=true;
  }
  (void)k_sem_take(&y_wake,K_MSEC(io_next_wait()));
 }
}
