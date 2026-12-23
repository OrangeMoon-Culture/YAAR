#include "image.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d: %s\n",__LINE__,#x);exit(1);}}while(0)
static uint8_t slot[Y_SLOT1],primary[YAAR_IMAGE_LIMIT],candidate[YAAR_IMAGE_LIMIT];
static struct y_writer w;
static unsigned op,fail;
static int erase(void *ctx,uint32_t off,size_t len){
 (void)ctx;
 CHECK(len==Y_PAGE&&off%Y_PAGE==0&&off+len<=Y_SLOT1);
 if(++op==fail)return -1;
 memset(slot+off,255,len);
 return 0;
}
static int put(void *ctx,uint32_t off,const void *src,size_t len){
 (void)ctx;
 CHECK(len==Y_PAGE&&off%Y_PAGE==0&&off>=Y_PAGE&&off+len<=Y_SLOT1-Y_PAGE);
 if(++op==fail)return -1;
 for(size_t i=0;i<len;i++)CHECK(slot[off+i]==255);
 memcpy(slot+off,src,len);return 0;
}
static struct ep_nvm staging={slot,NULL,put,erase};
static int send(unsigned n,unsigned model,unsigned step,unsigned error){
 op=0;fail=error;
 if(y_begin(&w,&staging,primary,model,n))return -1;
 for(unsigned i=0;i<n;i+=step)if(y_write(&w,candidate+i,i+step>n?n-i:step))return -1;
 if(y_finish(&w,n,ep_crc(0,candidate,n)))return -1;
 CHECK(!w.active&&!memcmp(slot+Y_PAGE,candidate,n));
 for(unsigned i=0;i<Y_PAGE;i++)CHECK(slot[i]==255&&slot[Y_SLOT1-Y_PAGE+i]==255);
 return 0;
}
/* A synthetic compatibility envelope, never a bootable or signed image. */
static void fake(uint8_t *p,unsigned n,unsigned revision){
 memset(p,0,n);
 ep_put32(p,0x96f3b83d);ep_put16(p+8,Y_HEADER);ep_put16(p+10,16);
 ep_put32(p+12,n-Y_HEADER-16-150);p[20]=1;ep_put16(p+22,revision);
 ep_put32(p+Y_HEADER,0x20020000u);ep_put32(p+Y_HEADER+4,0x10241);
 uint8_t *q=p+n-166;
 ep_put16(q,0x6908);ep_put16(q+2,16);ep_put16(q+4,0xa0);
 ep_put16(q+6,8);memcpy(q+8,"AK50REVC",8);
 q+=16;
 ep_put16(q,0x6907);ep_put16(q+2,150);
 ep_put16(q+4,0x10);ep_put16(q+6,32);
 ep_put16(q+40,1);ep_put16(q+42,32);
 ep_put16(q+76,0x22);ep_put16(q+78,70);
}
static unsigned load(const char *path,uint8_t *p){
 FILE *file=fopen(path,"rb");CHECK(file);
 unsigned len=(unsigned)fread(p,1,YAAR_IMAGE_LIMIT,file);
 CHECK(feof(file)&&len>Y_HEADER);fclose(file);return len;
}
int main(int argc,char **argv){
 if(argc==4){
  unsigned model=(unsigned)atoi(argv[1]);
  uint32_t v;const uint8_t *id;
  CHECK(y_image_profile(primary,load(argv[2],primary),model,&v,&id));
  unsigned size=load(argv[3],candidate);
  CHECK(y_image_profile(candidate,size,model,&v,&id));
  for(unsigned other=0;other<=5;other++)if(other!=model)
   CHECK(!y_image_profile(candidate,size,other,&v,&id));
  CHECK(!send(size,model,235,0));
  CHECK(!send(size,model,11,0));
  printf("PASS model %u signed image transport, %u bytes, ATT MTU 23/247, wrong-board rejection\n",model,size);
  return 0;
 }
 unsigned size=14569;
 fake(primary,size,2);
 fake(candidate,size,3);
 CHECK(!send(size,1,11,0));unsigned ops=op;
 for(unsigned i=1;i<=ops;i++){CHECK(send(size,1,235,i)!=0);CHECK(!send(size,1,235,0));}
 CHECK(send(size,2,235,0)!=0);
 for(unsigned rev=1;rev<=2;rev++){fake(candidate,size,rev);CHECK(send(size,1,17,0)!=0);}
 fake(candidate,size,3);
 candidate[size-151]='B';CHECK(send(size,1,235,0)!=0);
 fake(candidate,size,3);
 ep_put16(candidate+10,12);CHECK(send(size,1,235,0)!=0);
 fake(candidate,size,3);
 candidate[size-106]=0x15;CHECK(send(size,1,5,0)!=0);
 fake(candidate,size,3);
 for(unsigned i=0;i<size;i++){
  uint32_t v;const uint8_t *id;
  CHECK(!y_image_profile(candidate,i,1,&v,&id));
 }
 for(unsigned i=0;i<9000;i++){
  CHECK(!y_begin(&w,&staging,primary,1,size));
  CHECK(!y_write(&w,candidate,i+1));
  CHECK(y_finish(&w,size,0)<0);
  y_cancel(&w);CHECK(!w.active);
 }
 for(unsigned size2=4095;size2<=4097;size2++){
  fake(candidate,size2,5);
  CHECK(!send(size2,1,211,0));
 }
 fake(candidate,YAAR_IMAGE_LIMIT,6);
 CHECK(!send(YAAR_IMAGE_LIMIT,1,235,0));
 CHECK(y_begin(&w,&staging,primary,1,YAAR_IMAGE_LIMIT+1)<0);
 printf("PASS update slot boundaries, spare/trailer isolation, %u Flash faults, 9000 cuts, %u truncated headers, board/hardware/version/key profile\n",ops,size);
 return 0;
}
