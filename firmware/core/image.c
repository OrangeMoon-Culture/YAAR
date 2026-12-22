#include "image.h"
#include <string.h>

_Static_assert(Y_SLOT1==YAAR_IMAGE_LIMIT+2*Y_PAGE,"one spare sector and one trailer");
static bool profile(const uint8_t *p,size_t n,unsigned model,uint32_t *version,
                    const uint8_t **keyid,bool exact){
 if(!p||!keyid||!version||(model!=1&&model!=2)||n<Y_HEADER+8||n>YAAR_IMAGE_LIMIT)return false;
 /* Fixed ARM image with unencrypted payload, one protected model and revision TLV. */
 if(ep_get32(p)!=0x96f3b83du||ep_get32(p+4)!=0||ep_get16(p+8)!=Y_HEADER||
    ep_get16(p+10)!=16||ep_get32(p+16)!=0||ep_get32(p+24)!=0)return false;
 uint32_t bytes=ep_get32(p+12);
 if(bytes<8||bytes>n-Y_HEADER||n-Y_HEADER-bytes<20)return false;
 uint32_t sp=ep_get32(p+Y_HEADER),entry=ep_get32(p+Y_HEADER+4);
 if((sp&7)||sp<=0x20000000u||sp>0x20040000u||!(entry&1)||
    entry<0x10201u||entry>=0x10200u+bytes)return false;
 const uint8_t *q=p+Y_HEADER+bytes;
 if(ep_get16(q)!=0x6908||ep_get16(q+2)!=16||ep_get16(q+4)!=0xa0||
    ep_get16(q+6)!=8||memcmp(q+8,model==1?"AK50REVC":"EF47REVC",8))return false;
 q+=16;
 unsigned tail=ep_get16(q+2);
 if(ep_get16(q)!=0x6907||tail<4||tail>n-(size_t)(q-p)||
    (exact&&tail!=n-(size_t)(q-p)))return false;
 const uint8_t *end=q+tail;
 q+=4;
 unsigned seen=0;*keyid=NULL;
 while(q<end){
  if(end-q<4)return false;
  unsigned type=ep_get16(q),len=ep_get16(q+2);
  q+=4;
  if(len>(size_t)(end-q))return false;
  if(type==0x01&&len==32&&!(seen&1)){seen|=1;*keyid=q;}
  else if(type==0x10&&len==32&&!(seen&2))seen|=2;
  else if(type==0x22&&len>=64&&len<=72&&!(seen&4))seen|=4;
  else return false;
  q+=len;
 }
 *version=((uint32_t)p[20]<<24)|((uint32_t)p[21]<<16)|ep_get16(p+22);
 return seen==7;
}
bool y_image_profile(const uint8_t *p,size_t n,unsigned model,uint32_t *version,const uint8_t **keyid){
 return profile(p,n,model,version,keyid,true);
}
void y_cancel(struct y_writer *w){
 w->active=false;
 memset(w->page,0,Y_PAGE);
}
int y_begin(struct y_writer *w,const struct ep_nvm *slot,const uint8_t *primary,
            unsigned model,uint32_t size){
 if(!w||!slot||!slot->base||!slot->write||!slot->erase||!primary||size<Y_HEADER+8||
    size>YAAR_IMAGE_LIMIT||model<1||model>2)return -1;
 *w=(struct y_writer){.slot=*slot,.current=primary,.expected=size,.model=(uint8_t)model,
                      .next=Y_PAGE};
 /* The swap-using-offset algorithm starts in sector 1, not sector 0.
  * Erase the old request and leading spare before receiving any new bytes. */
 if(slot->erase(slot->ctx,Y_SLOT1-Y_PAGE,Y_PAGE)||slot->erase(slot->ctx,0,Y_PAGE))return -1;
 w->active=true;return 0;
}
static int flush(struct y_writer *w){
 if(!w->used)return 0;
 if(w->next>Y_SLOT1-2*Y_PAGE)return -1;
 memset(w->page+w->used,255,Y_PAGE-w->used);
 if(w->slot.erase(w->slot.ctx,w->next,Y_PAGE)||
    w->slot.write(w->slot.ctx,w->next,w->page,Y_PAGE)||
    memcmp(w->slot.base+w->next,w->page,Y_PAGE))return -1;
 w->next+=Y_PAGE;w->used=0;return 0;
}
int y_write(struct y_writer *w,const uint8_t *p,size_t n){
 if(!w->active||!p||!n||n>w->expected-w->received)return -1;
 while(n){
  size_t room=Y_PAGE-w->used,k=room<n?room:n;
  memcpy(w->page+w->used,p,k);
  w->received+=k;w->used+=k;p+=k;n-=k;
  if(w->used==Y_PAGE&&flush(w)){y_cancel(w);return -1;}
 }
 return 0;
}
int y_finish(struct y_writer *w,uint32_t size,uint32_t crc){
 if(!w->active||size!=w->expected||size!=w->received)return -1;
 bool ok=flush(w)==0;
 y_cancel(w);
 const uint8_t *p=w->slot.base+Y_PAGE,*key1,*key0;
 uint32_t old,next;
 if(!ok||ep_crc(0,p,size)!=crc||
   !profile(w->current,YAAR_IMAGE_LIMIT,w->model,&old,&key0,false)||
   !profile(p,size,w->model,&next,&key1,true)||next<=old||memcmp(key0,key1,32))return -1;
 return 0;
}
