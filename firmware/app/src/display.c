#include "board.h"
#include "panel.h"
#include "screen.h"
#include <zephyr/drivers/spi.h>
#include <zephyr/pm/device_runtime.h>
#include <string.h>
static const struct device *const spi=DEVICE_DT_GET(DT_NODELABEL(spi2));
static const struct spi_config bus_mode={
 .frequency=2000000,.operation=SPI_OP_MODE_MASTER|SPI_WORD_SET(8)|SPI_TRANSFER_MSB,
};
static const struct gpio_dt_spec supply=PIN(paper_en),dc=PIN(paper_dc),rst=PIN(paper_rst),
                                 cs=PIN(paper_cs),busy=PIN(paper_busy),
                                 clk=PIN(paper_sck),mosi=PIN(paper_mosi);
static struct y_panel panel;
static bool initialized,acquired;
static bool isolating,preparing,defer;
static uint32_t quiet_at,deferred_at;
static uint32_t retry_time;
static int suspend_spi(void){return pm_device_runtime_put(spi);}
static int disconnect_pin(unsigned index){
 static const struct gpio_dt_spec *const pins[]={&clk,&mosi,&cs,&dc,&rst,&busy};
 BUILD_ASSERT(ARRAY_SIZE(pins)==Y_PANEL_SIGNALS);
 return gpio_pin_configure_dt(pins[index],GPIO_DISCONNECTED);
}
static int disable_rail(void){return gpio_pin_set_dt(&supply,0);}
static int shutdown_bus(void){
 static const struct y_panel_isolation ops={suspend_spi,disconnect_pin,disable_rail};
 int rc=panel_isolate(&ops,&acquired);
 isolating=rc!=0;
 if(isolating){badge.faults|=YF_PANEL;retry_time=k_uptime_get_32();}
 return rc;
}
static int panel_enable(void *ctx){
 ARG_UNUSED(ctx);
 return gpio_pin_set_dt(&supply,1)?-EIO:0;
}
static int power(bool on){
 if(!on)return shutdown_bus();
 int rc=power_start(Y_LOAD_PAPER,panel_enable,NULL);
 if(rc)return rc;
 k_msleep(3);
 if(gpio_pin_configure_dt(&cs,GPIO_OUTPUT_INACTIVE)||
    gpio_pin_configure_dt(&dc,GPIO_OUTPUT_INACTIVE)||
    gpio_pin_configure_dt(&rst,GPIO_OUTPUT_INACTIVE)||
    gpio_pin_configure_dt(&busy,GPIO_INPUT)||pm_device_runtime_get(spi))return -EIO;
 acquired=true;return 0;
}
static int reset(unsigned low_ms){
 if(gpio_pin_set_dt(&rst,1))return -EIO;
 k_msleep(low_ms);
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
    !gpio_is_ready_dt(&clk)||!gpio_is_ready_dt(&mosi)||
    !gpio_is_ready_dt(&busy)||!gpio_is_ready_dt(&cs)||!gpio_is_ready_dt(&rst)||
    gpio_pin_configure_dt(&supply,GPIO_OUTPUT_INACTIVE))return -ENODEV;
 if(!pm_device_runtime_is_enabled(spi)&&pm_device_runtime_enable(spi))return -EIO;
 if(shutdown_bus())return -EIO;
 const struct y_panel_ops ops={power,reset,read_busy,command,send_data,k_uptime_get_32};
 panel_init(&panel,ops,k_uptime_get_32(),!badge.cooled,YAAR_INTEGRATED?Y_GDEY_D67:Y_WS_V2);
 initialized=true;return 0;
}
bool paper_busy(void){return panel.stage!=Y_PANEL_OFF||isolating||preparing;}
void paper_shutdown(void){
 preparing=false;
 int err=panel_stop(&panel);
 if(isolating&&shutdown_bus())err=-EIO;
 y_screen_finish(&badge,err?Y_PANEL_FAILURE:Y_NEED_POWER);
}
void paper_poll(void){
 uint32_t now=k_uptime_get_32();
 y_screen_keys(&badge);
 if(isolating){
  /* No next refresh or motor/boost inrush before a clean shutdown. */
  if(now-retry_time>=500)(void)shutdown_bus();
  return;
 }
 if(panel.stage!=Y_PANEL_OFF){
  if(pass.asleep||pass.restricted||pass.battery<3500){paper_shutdown();return;}
  int result=panel_poll(&panel,now);
  if(result)y_screen_finish(&badge,result<0?Y_PANEL_FAILURE:Y_DONE);
  return;
 }
 if(!y_screen_due(&badge)){preparing=false;return;}
 if(!initialized){
  if(y_screen_begin(&badge))y_screen_finish(&badge,Y_PANEL_FAILURE);
  return;
 }
 if(!panel_can_refresh(&panel,now)){preparing=false;return;}
 if(defer&&now-deferred_at<1000u){badge.screen=Y_NEED_POWER;return;}
 defer=false;
 if(!preparing){
  guard_haptic(false);
  if(!lights_off()){
   badge.screen=Y_NEED_POWER;defer=true;deferred_at=now;return;
  }
  preparing=true;quiet_at=k_uptime_get_32();
  return;
 }
 /* Hold both competing loads off, then re-read BAT and PG at the point of use. */
 if(now-quiet_at<15u)return;
 preparing=false;
 /* Finish both NOR revision checks before sampling. A rejected start has
  * touched neither EN nor the SPI pins. Only then restore the old cooldown. */
 uint32_t previous=badge.refreshed;
 const uint8_t *page=y_screen_begin(&badge);
 if(!page)return;
 int rc=panel_start(&panel,k_uptime_get_32(),page);
 if(rc==Y_POWER_DEFER){
  badge.screen=Y_NEED_POWER;badge.refreshed=previous;badge.cooled=true;
  defer=true;deferred_at=k_uptime_get_32();
 }else if(rc)y_screen_finish(&badge,Y_PANEL_FAILURE);
}
