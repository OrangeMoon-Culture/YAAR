/* Test adapter for the stock MCUboot C bootutil. Uses the simulator port
 * headers from Zephyr's pinned MCUboot revision, the real YAAR partitions,
 * production upgrade flags and public keys exported by the local build.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>
#include <bootutil/bootutil.h>
#include <bootutil/bootutil_public.h>
#include <bootutil/sign_key.h>
#include <storage/flash_map.h>
#include <sysflash/sysflash.h>

#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d, step %u: %s\n",__LINE__,op,#x);exit(1);}}while(0)
#define SECTOR 4096U
#define PRIMARY 0x10000U
#define SECONDARY 0x72000U
#define END 0xd5000U
#define LIMIT 0x61000U
static const struct flash_area regions[2]={
 {.fa_id=1,.fa_off=PRIMARY,.fa_size=SECONDARY-PRIMARY},
 {.fa_id=2,.fa_off=SECONDARY,.fa_size=END-SECONDARY},
};
static uint8_t nor[0x100000],saved[0x100000];
static unsigned op,cancel;
static jmp_buf power;
static uint8_t public_der[91];
static unsigned int der_len=sizeof public_der;
const struct bootutil_key bootutil_keys[]={{.key=public_der,.len=&der_len}};
const int bootutil_key_cnt=1;

void sim_assert(int v,const char *test,const char *file,unsigned line,const char *fn){
 if(!v){fprintf(stderr,"%s:%u %s failed: %s\n",file,line,fn,test);exit(1);}
}
int sim_log_enabled(int level){return getenv("YAAR_BOOT_TRACE")&&level<=3;}
int flash_device_base(uint8_t id,uintptr_t *out){(void)id;*out=(uintptr_t)nor;return 0;}
int flash_area_open(uint8_t id,const struct flash_area **out){
 if(id<1||id>2)return -1;
 *out=&regions[id-1];return 0;
}
void flash_area_close(const struct flash_area *a){(void)a;}
uint32_t flash_area_align(const struct flash_area *a){(void)a;return 4;}
uint8_t flash_area_erased_val(const struct flash_area *a){(void)a;return 255;}
int flash_area_id_from_image_slot(int slot){return slot+1;}
int flash_area_id_from_multi_image_slot(int index,int slot){return index?-1:slot+1;}
int flash_area_id_to_multi_image_slot(int index,int area){return index?-1:area-1;}
int flash_area_get_sectors(int id,uint32_t *count,struct flash_sector *sectors){
 const struct flash_area *a;
 if(flash_area_open(id,&a)||*count<a->fa_size/SECTOR)return -1;
 *count=a->fa_size/SECTOR;
 for(unsigned i=0;i<*count;i++)sectors[i]=(struct flash_sector){i*SECTOR,SECTOR};
 return 0;
}
int flash_area_sector_from_off(uint32_t off,struct flash_sector *sector){
 *sector=(struct flash_sector){off-off%SECTOR,SECTOR};return 0;
}
int flash_area_get_sector(const struct flash_area *a,uint32_t off,struct flash_sector *s){
 CHECK(off<a->fa_size);return flash_area_sector_from_off(off,s);
}
static uint8_t *ptr(const struct flash_area *a,uint32_t off,uint32_t len){
 CHECK(a&&(a->fa_id==1||a->fa_id==2)&&off<=a->fa_size&&len<=a->fa_size-off);
 return nor+a->fa_off+off;
}
static void step(void){if(++op==cancel)longjmp(power,1);}
int flash_area_read(const struct flash_area *a,uint32_t off,void *dst,uint32_t len){
 memcpy(dst,ptr(a,off,len),len);return 0;
}
int flash_area_write(const struct flash_area *a,uint32_t off,const void *src,uint32_t len){
 CHECK(off%4==0&&len%4==0);
 uint8_t *p=ptr(a,off,len);const uint8_t *q=src;
 for(unsigned i=0;i<len;i++){CHECK((p[i]&q[i])==q[i]);p[i]&=q[i];}
 step();return 0;
}
int flash_area_erase(const struct flash_area *a,uint32_t off,uint32_t len){
 CHECK(off%SECTOR==0&&len%SECTOR==0);
 memset(ptr(a,off,len),255,len);step();return 0;
}
static unsigned load(const char *path,uint8_t *p,size_t max){
 FILE *f=fopen(path,"rb");CHECK(f);
 unsigned n=(unsigned)fread(p,1,max,f);
 CHECK(fgetc(f)==EOF&&n>0);fclose(f);return n;
}
static void boot(const uint8_t *expected,unsigned bytes){
 struct boot_rsp rsp={0};
 FIH_DECLARE(rc,FIH_FAILURE);
 FIH_CALL(boot_go,rc,&rsp);
 CHECK(FIH_EQ(rc,FIH_SUCCESS));
 CHECK(rsp.br_image_off==PRIMARY);
 CHECK(!memcmp(nor+PRIMARY,expected,bytes));
 CHECK(!memcmp(nor+END,saved+END,sizeof nor-END));
 CHECK(!memcmp(nor,saved,PRIMARY));
}
static void prepare(const uint8_t *old,unsigned n,const uint8_t *next,unsigned m){
 memset(nor,255,sizeof nor);
 memset(nor,0xa5,PRIMARY);memset(nor+END,0x5a,sizeof nor-END);
 memcpy(nor+PRIMARY,old,n);
 memcpy(nor+SECONDARY+SECTOR,next,m);
 memcpy(saved,nor,sizeof nor);
 boot(old,n);
 CHECK(boot_swap_type()==BOOT_SWAP_TYPE_NONE);
 CHECK(boot_set_pending(0)==0);
 CHECK(boot_swap_type()==BOOT_SWAP_TYPE_TEST);
 memcpy(saved,nor,sizeof nor);op=0;
}
static uint8_t older[LIMIT],newer[LIMIT],other[LIMIT];
static unsigned old_size,new_size;
static void cut_after(unsigned step_no){
 memcpy(nor,saved,sizeof nor);
 op=0;cancel=step_no;
 if(!setjmp(power)){
  boot(newer,new_size);
  CHECK(false);
 }
 CHECK(op==step_no);
 cancel=0;
 /* If the cut lands after the final commit, the first unconfirmed trial
  * has already been consumed, so the next boot is the old image. */
 if(boot_swap_type()==BOOT_SWAP_TYPE_REVERT){
  boot(older,old_size);
 }else{
  boot(newer,new_size);
  CHECK(boot_set_confirmed()==0);
  boot(newer,new_size);
 }
}
int main(int argc,char **argv){
 CHECK(argc==5);
 CHECK(load(argv[1],public_der,sizeof public_der)==der_len);
 old_size=load(argv[2],older,LIMIT);
 new_size=load(argv[3],newer,LIMIT);
 unsigned bad_size=load(argv[4],other,LIMIT);
 prepare(older,old_size,newer,new_size);
 boot(newer,new_size);unsigned steps=op;
 CHECK(boot_swap_type()==BOOT_SWAP_TYPE_REVERT);
 boot(older,old_size);
 CHECK(boot_swap_type()==BOOT_SWAP_TYPE_NONE);
 prepare(older,old_size,newer,new_size);
 boot(newer,new_size);CHECK(boot_set_confirmed()==0);
 boot(newer,new_size);CHECK(boot_swap_type()==BOOT_SWAP_TYPE_NONE);
 prepare(newer,new_size,older,old_size);boot(newer,new_size);
 prepare(older,old_size,other,bad_size);boot(older,old_size);
 memcpy(other,newer,new_size);
 other[0x1200]^=1;
 prepare(older,old_size,other,new_size);boot(older,old_size);
 printf("PASS MCUboot signature verification, test boot, revert, confirm, lower-version, wrong-board and damaged-image rejection\n");
 fflush(stdout);
 prepare(older,old_size,newer,new_size);
 unsigned stride=getenv("YAAR_BOOT_QUICK")?37:1,n=0;
 for(unsigned i=1;i<=steps;i+=stride){cut_after(i);n++;}
 printf("PASS %u/%u swap interruption points, journal and owner outside boot writes\n",n,steps);
 return 0;
}
