#include "board.h"
#include "panel.h"
#include <zephyr/drivers/spi.h>
#include <zephyr/pm/device_runtime.h>
#include <string.h>
static const struct device *const spi=DEVICE_DT_GET(DT_NODELABEL(spi2));
static const struct spi_config bus_mode={
 .frequency=2000000,.operation=SPI_OP_MODE_MASTER|SPI_WORD_SET(8)|SPI_TRANSFER_MSB,
};
static const struct gpio_dt_spec supply=PIN(paper_en),dc=PIN(paper_dc),rst=PIN(paper_rst),
                                 cs=PIN(paper_cs),busy=PIN(paper_busy);
static struct y_panel panel;
static bool initialized,acquired;
static uint8_t selected;
static int shutdown_bus(void){
 int rc=0;
 if(acquired){rc=pm_device_runtime_put(spi);acquired=false;}
 (void)gpio_pin_configure_dt(&cs,GPIO_DISCONNECTED);
 (void)gpio_pin_configure_dt(&dc,GPIO_DISCONNECTED);
 (void)gpio_pin_configure_dt(&rst,GPIO_DISCONNECTED);
 (void)gpio_pin_configure_dt(&busy,GPIO_DISCONNECTED);
 /* Pinctrl sleep disconnects both SPI outputs before the rail falls. */
 (void)gpio_pin_set_dt(&supply,0);
 return rc;
}
static int power(bool on){
 if(!on)return shutdown_bus();
 if(gpio_pin_set_dt(&supply,1))return -EIO;
 k_msleep(3);
 if(gpio_pin_configure_dt(&cs,GPIO_OUTPUT_INACTIVE)||
    gpio_pin_configure_dt(&dc,GPIO_OUTPUT_INACTIVE)||
    gpio_pin_configure_dt(&rst,GPIO_OUTPUT_INACTIVE)||
    gpio_pin_configure_dt(&busy,GPIO_INPUT)||pm_device_runtime_get(spi))return -EIO;
 acquired=true;return 0;
}
static int reset(void){
 if(gpio_pin_set_dt(&rst,1))return -EIO;
 k_msleep(2);
 return gpio_pin_set_dt(&rst,0);
}
static int read_busy(void){return gpio_pin_get_dt(&busy);}
static int send_bytes(const uint8_t *data,size_t n,bool payload){
 if(!n)return 0;
 /* nRF EasyDMA cannot read from memory-mapped NOR. */
 uint8_t ram[200];
 if(n>sizeof ram)return -EMSGSIZE;
 memcpy(ram,data,n);
 const struct spi_buf tx={.buf=ram,.len=n};
 const struct spi_buf_set buffers={.buffers=&tx,.count=1};
 if(gpio_pin_set_dt(&dc,payload)||gpio_pin_set_dt(&cs,1))return -EIO;
 int rc=spi_write(spi,&bus_mode,&buffers);
 int release=gpio_pin_set_dt(&cs,0);
 return rc?rc:release;
}
static int send_data(const uint8_t *p,size_t n){return send_bytes(p,n,true);}
static int command(uint8_t opcode,const uint8_t *p,size_t n){
 if(send_bytes(&opcode,1,false))return -EIO;
 return send_data(p,n);
}
int paper_init(void){
 if(!device_is_ready(spi)||!gpio_is_ready_dt(&supply)||!gpio_is_ready_dt(&dc)||
    !gpio_is_ready_dt(&busy)||!gpio_is_ready_dt(&cs)||!gpio_is_ready_dt(&rst)||
    gpio_pin_configure_dt(&supply,GPIO_OUTPUT_INACTIVE))return -ENODEV;
 if(!pm_device_runtime_is_enabled(spi)&&pm_device_runtime_enable(spi))return -EIO;
 if(shutdown_bus())return -EIO;
 const struct y_panel_ops ops={power,reset,read_busy,command,send_data};
 panel_init(&panel,ops,k_uptime_get_32(),badge.cards!=0);
 selected=pass.page;initialized=true;return 0;
}
bool paper_busy(void){return panel.stage!=Y_PANEL_OFF;}
void paper_shutdown(void){panel_stop(&panel);}
static void fail(void){
 badge.screen=Y_PANEL_FAILURE;badge.faults|=YF_PANEL;
}
void paper_poll(void){
 uint32_t now=k_uptime_get_32();
 if(pass.actions&EP_W_PAGE){
  pass.actions&=~EP_W_PAGE;
  if(!badge.panel||!(badge.cards&BIT(pass.page))||paper_busy()){
   pass.page=selected;
  }else{
   selected=pass.page;badge.screen=Y_WAITING;
   if(!pass.connected)pass.actions|=EP_W_SAVE;
  }
 }
 if(paper_busy()){
  if(pass.asleep||pass.restricted||pass.battery<3500){
   paper_shutdown();badge.screen=Y_NEED_POWER;return;
  }
  int result=panel_poll(&panel,now);
  if(result<0)fail();
  else if(result>0)badge.screen=Y_DONE;
  return;
 }
 if(!badge.panel||!pass.bound||!(badge.cards&BIT(selected))){
  badge.screen=Y_NONE;return;
 }
 if(!initialized){fail();return;}
 if(badge.screen!=Y_PANEL_FAILURE&&now-panel.refresh>=Y_REFRESH_DAILY)badge.screen=Y_WAITING;
 if(badge.screen!=Y_WAITING&&badge.screen!=Y_NEED_POWER)return;
 if(!panel_can_refresh(&panel,now)||badge.job||pass.tone||pass.armed||pass.confirmed||pass.locating)return;
 if(!ep_high_load(&pass)||pass.battery<3750){badge.screen=Y_NEED_POWER;return;}
 const uint8_t *page=ep_load(badge.n,(enum ep_file)selected,EP_PAPER_BYTES);
 guard_haptic(false);
 if(!lights_off()){badge.screen=Y_NEED_POWER;return;}
 if(!page||panel_start(&panel,now,page)){fail();return;}
 badge.screen=Y_DRAWING;
}
