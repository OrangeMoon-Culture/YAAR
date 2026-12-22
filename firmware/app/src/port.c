#include "board.h"
#include "image.h"
#include <string.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/drivers/hwinfo.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/dfu/mcuboot.h>
#include <hal/nrf_wdt.h>
#include <psa/crypto.h>

BUILD_ASSERT(PARTITION_SIZE(storage_partition)==EP_STORAGE_SIZE);
BUILD_ASSERT(PARTITION_SIZE(slot1_partition)==Y_SLOT1);
BUILD_ASSERT(PARTITION_OFFSET(slot0_partition)==0x10000);
BUILD_ASSERT(PARTITION_OFFSET(slot1_partition)==PARTITION_OFFSET(slot0_partition)+YAAR_IMAGE_LIMIT+Y_PAGE);
BUILD_ASSERT(PARTITION_OFFSET(storage_partition)==PARTITION_OFFSET(slot1_partition)+Y_SLOT1);
BUILD_ASSERT(PARTITION_OFFSET(factory_partition)==PARTITION_OFFSET(storage_partition)+EP_STORAGE_SIZE);
BUILD_ASSERT(PARTITION_OFFSET(factory_partition)==0xff000);
BUILD_ASSERT(CONFIG_ROM_START_OFFSET==Y_HEADER);
BUILD_ASSERT(IS_ENABLED(CONFIG_CSPRNG_ENABLED)&&IS_ENABLED(CONFIG_HARDWARE_DEVICE_CS_GENERATOR));
BUILD_ASSERT(IS_ENABLED(CONFIG_MCUBOOT_BOOTLOADER_MODE_SWAP_USING_OFFSET));

struct area {uint32_t offset,size;};
static struct area storage={PARTITION_OFFSET(storage_partition),EP_STORAGE_SIZE};
static struct area staging={PARTITION_OFFSET(slot1_partition),Y_SLOT1};
static const struct device *const flash=PARTITION_DEVICE(storage_partition);
static const struct device *const wdt=DEVICE_DT_GET(DT_NODELABEL(wdt0));
static struct y_writer writer;
static int wdt_ch=-1;
static bool inherited;

int watchdog_start(void){
 uint32_t cause=0;
 (void)hwinfo_get_reset_cause(&cause);(void)hwinfo_clear_reset_cause();
 if(cause&RESET_WATCHDOG)badge.faults|=YF_WATCHDOG;
 inherited=nrf_wdt_started_check(NRF_WDT);
 if(inherited){watchdog_feed();return 0;}
 if(!device_is_ready(wdt))return -ENODEV;
 const struct wdt_timeout_cfg timeout={.window={.min=0,.max=15000},.flags=WDT_FLAG_RESET_SOC};
 wdt_ch=wdt_install_timeout(wdt,&timeout);
 return wdt_ch<0?wdt_ch:wdt_setup(wdt,0);
}
void watchdog_feed(void){
 if(inherited){
  for(unsigned i=0;i<NRF_WDT_CHANNEL_NUMBER;i++){
   nrf_wdt_reload_request_set(NRF_WDT,(nrf_wdt_rr_register_t)(NRF_WDT_RR0+i));
  }
 }else if(wdt_ch>=0)(void)wdt_feed(wdt,wdt_ch);
}

static int erase(void *ctx,uint32_t off,size_t n){
 const struct area *a=ctx;
 if(off>=a->size||!n||n>a->size-off||off%Y_PAGE||n%Y_PAGE)return -EINVAL;
 for(size_t p=0;p<n;p+=Y_PAGE){
  if(flash_erase(flash,a->offset+off+p,Y_PAGE))return -EIO;
  watchdog_feed();
 }
 return 0;
}
static int put(void *ctx,uint32_t off,const void *src,size_t n){
 const struct area *a=ctx;
 if(off>=a->size||!n||n>a->size-off||off%4||n%4)return -EINVAL;
 /* Bounded synchronous writes allow the BLE controller flash arbiter to run. */
 for(size_t p=0;p<n;p+=256){
  if(flash_write(flash,a->offset+off+p,(const uint8_t *)src+p,MIN(n-p,256)))return -EIO;
  if(n>256)watchdog_feed();
 }
 return 0;
}
static struct ep_nvm open_area(struct area *a){
 return (struct ep_nvm){(const uint8_t *)(uintptr_t)a->offset,a,put,erase};
}
static int auth(const uint8_t *key,size_t n,const uint8_t *data,size_t count,uint8_t out[32]){
 psa_key_attributes_t attrs=PSA_KEY_ATTRIBUTES_INIT;
 psa_key_id_t id=0;
 size_t size=0;
 const psa_algorithm_t alg=PSA_ALG_HMAC(PSA_ALG_SHA_256);
 psa_set_key_usage_flags(&attrs,PSA_KEY_USAGE_SIGN_MESSAGE);
 psa_set_key_algorithm(&attrs,alg);
 psa_set_key_type(&attrs,PSA_KEY_TYPE_HMAC);
 psa_set_key_bits(&attrs,n*8);
 psa_status_t status=psa_import_key(&attrs,key,n,&id);
 psa_reset_key_attributes(&attrs);
 if(status!=PSA_SUCCESS)return -EIO;
 status=psa_mac_compute(id,alg,data,count,out,32,&size);
 (void)psa_destroy_key(id);
 return status==PSA_SUCCESS&&size==32?0:-EIO;
}
static int start(uint32_t n){
 struct ep_nvm slot=open_area(&staging);
 const uint8_t *active=(const uint8_t *)PARTITION_OFFSET(slot0_partition);
 if(!boot_is_img_confirmed()||mcuboot_swap_type()!=BOOT_SWAP_TYPE_NONE||
    boot_get_image_start_offset(PARTITION_ID(slot1_partition))!=Y_PAGE)return -EAGAIN;
 return y_begin(&writer,&slot,active,YAAR_MODEL,n);
}
static int stream(const uint8_t *p,size_t n){return y_write(&writer,p,n);}
static void cancel(void){y_cancel(&writer);}
static int finish(uint32_t n,uint32_t crc){
 if(y_finish(&writer,n,crc))return -EBADMSG;
 return boot_request_upgrade(BOOT_UPGRADE_TEST);
}
int port_init(struct ep_nvm *nv,struct y_port *port,uint8_t owner[16]){
 struct flash_pages_info info;
 if(!device_is_ready(flash)||flash_get_write_block_size(flash)!=4||
    flash_get_page_info_by_offs(flash,storage.offset,&info)||info.size!=Y_PAGE)return -ENODEV;
 if(psa_crypto_init()!=PSA_SUCCESS)return -EIO;
 *nv=open_area(&storage);
 *port=(struct y_port){auth,start,stream,finish,cancel};
 (void)y_owner_read((const uint8_t *)PARTITION_OFFSET(factory_partition),YAAR_MODEL,owner);
 return 0;
}
