#include "nvm.h"
#include <string.h>
#define MAGIC_LOG  0x4c524159u
#define MAGIC_EVT  0x45524159u
#define MAGIC_FILE 0x46524159u
static bool blank(const uint8_t *b,size_t n){
 while(n--)if(*b++!=255)return false;
 return true;
}
static bool header(const uint8_t *p,uint32_t tag){
 return ep_get32(p)==tag&&ep_get32(p+28)==ep_crc(0,p,28);
}
static bool newer(uint32_t a,uint32_t b){return (int32_t)(a-b)>0;}
static int erase(struct ep_nvm *n,uint32_t off,size_t len){
 if(!len||off>=EP_STORAGE_SIZE||len>EP_STORAGE_SIZE-off||off%4096||len%4096)return -1;
 if(blank(n->base+off,len))return 0;
 return n->erase(n->ctx,off,len)||!blank(n->base+off,len)?-1:0;
}
static int write_ok(struct ep_nvm *n,uint32_t off,const void *p,size_t len){
 if(!len||off>=EP_STORAGE_SIZE||len>EP_STORAGE_SIZE-off||off%4||len%4)return -1;
 return n->write(n->ctx,off,p,len)||memcmp(n->base+off,p,len)?-1:0;
}
static int finish(struct ep_nvm *n,uint32_t off,uint8_t r[32]){
 /* Last word to become valid is the tag. A torn write can never publish
  * an incomplete payload, even if power dies while writing the CRC. */
 ep_put32(r+28,ep_crc(0,r,28));
 if(write_ok(n,off+4,r+4,28))return -1;
 return write_ok(n,off,r,4);
}
static int store_item(struct ep_log *j,uint32_t base,unsigned i,const struct ep_record *r){
 uint8_t tmp[32]={0};ep_put32(tmp,MAGIC_EVT);ep_put32(tmp+4,i);
 memcpy(tmp+8,r,20);return finish(&j->nv,base,tmp);
}
static int switch_bank(struct ep_log *j,uint32_t next,unsigned keep){
 uint32_t off=j->start^EP_BANK;
 if(keep>EP_CAP||erase(&j->nv,off,EP_BANK))return -1;
 uint32_t dst=off+EP_ITEM;
 for(unsigned i=0;i<keep;i++,dst+=EP_ITEM){
  if(store_item(j,dst,i,&j->app->records[i]))return -1;
 }
 uint8_t tmp[32]={0};ep_put32(tmp,MAGIC_LOG);ep_put32(tmp+4,j->seq+1);
 ep_put32(tmp+8,next);
 if(finish(&j->nv,off,tmp))return -1;
 j->seq++;j->start=off;j->tail=dst;return 0;
}
static int put(void *ctx,uint16_t i,const struct ep_record *r){
 struct ep_log *j=ctx;
 if(j->tail+EP_ITEM>j->start+EP_BANK&&switch_bank(j,j->app->generation,j->app->count))return -1;
 if(store_item(j,j->tail,i,r))return -1;
 j->tail+=EP_ITEM;return 0;
}
static int clear(void *ctx,uint32_t next){
 struct ep_log *j=ctx;
 if(switch_bank(j,next,0))return -1;
 /* Commit has happened. Sanitization can be retried at mount. */
 (void)erase(&j->nv,j->start^EP_BANK,EP_BANK);
 return 0;
}
int ep_purge_log(struct ep_log *j){return erase(&j->nv,j->start^EP_BANK,EP_BANK);}
int ep_mount(struct ep_log *j,struct ep_nvm n,struct ep *s){
 if(!j||!s||!n.base||!n.write||!n.erase||s->count)return -1;
 *j=(struct ep_log){.nv=n,.app=s};
 bool a=header(n.base,MAGIC_LOG),b=header(n.base+EP_BANK,MAGIC_LOG);
 if(!a&&!b){
  /* Factory blank or interrupted initial format; never silently format data. */
  if(!blank(n.base+32,EP_BANK-32)||!blank(n.base+EP_BANK+32,EP_BANK-32))return -1;
  j->start=EP_BANK;
  if(switch_bank(j,s->generation,0))return -1;
 }else{
  if(b&&(!a||newer(ep_get32(n.base+EP_BANK+4),ep_get32(n.base+4))))j->start=EP_BANK;
  j->seq=ep_get32(n.base+j->start+4);s->generation=ep_get32(n.base+j->start+8);
  j->tail=j->start+32;
  for(uint32_t off=j->start+32;off<j->start+EP_BANK;off+=32){
   const uint8_t *p=n.base+off;
   if(blank(p,32))continue;
   j->tail=off+32;
   if(ep_get32(p)!=MAGIC_EVT)continue;
   if(!header(p,MAGIC_EVT))return -1;
   struct ep_record r;
   memcpy(&r,p+8,20);
   if(!ep_restore(s,ep_get32(p+4),&r))return -1;
  }
 }
 s->store=(struct ep_store){j,put,clear};
 /* Only retire a previous generation after validating the selected bank. */
 if(s->count==0&&(ep_purge_log(j)!=0))return -1;
 return 0;
}
static uint32_t off_of(enum ep_file f){return f==EP_SETTINGS?EP_CONFIG_ADDR:EP_PAPER_ADDR+16384u*f;}
static uint32_t span(enum ep_file f){return f==EP_SETTINGS?4096:8192;}
static bool valid(const struct ep_nvm *n,enum ep_file f,uint32_t offset){
 const uint8_t *p=n->base+offset;unsigned len=ep_get32(p+8);
 return header(p,MAGIC_FILE)&&len>0&&len<=span(f)-32&&p[16]==(uint8_t)f&&
        ep_crc(0,p+32,len)==ep_get32(p+12);
}
static int active(const struct ep_nvm *n,enum ep_file f){
 uint32_t a=off_of(f),b=a+span(f);
 bool av=valid(n,f,a),bv=valid(n,f,b);
 if(bv&&(!av||newer(ep_get32(n->base+b+4),ep_get32(n->base+a+4))))return (int)b;
 return av?(int)a:-1;
}
const uint8_t *ep_load(const struct ep_nvm *n,enum ep_file f,size_t len){
 if((unsigned)f>EP_SETTINGS)return NULL;
 int off=active(n,f);
 if(off<0||ep_get32(n->base+off+8)!=len)return NULL;
 return n->base+off+32;
}
/* The settings payload stays 32 bytes. Use the old header's previously zero
 * bytes 17..27 for a receipt covered by the existing header CRC and final tag.
 * An old image reads the settings unchanged; legacy settings carry no receipt. */
const uint8_t *ep_card(const struct ep_nvm *n,unsigned page,struct ep_revision *id){
 if(page>1||!id)return NULL;
 const uint8_t *v=ep_load(n,(enum ep_file)page,EP_PAPER_BYTES);
 if(v){id->number=ep_get32(v-28);id->crc=ep_get32(v-20);}
 return v;
}
bool ep_displayed(const struct ep_nvm *n,unsigned page,struct ep_revision *id){
 const uint8_t *v=ep_load(n,EP_SETTINGS,32);
 if(!v||page>1||v[31]!=page||v[-15]!=0xd1||v[-14]!=page||v[-13]!=1)return false;
 return ep_card(n,page,id)&&ep_get32(v-12)==id->number&&ep_get32(v-8)==id->crc;
}
static int store_file(struct ep_nvm *n,enum ep_file f,const void *data,size_t len,
                      const struct ep_revision *proof){
 if((unsigned)f>EP_SETTINGS||!data||!len||len%4||len>span(f)-32)return -1;
 uint8_t r[32]={0};
 if(proof){
  if(f!=EP_SETTINGS||len!=32)return -1;
  uint8_t page=((const uint8_t *)data)[31];struct ep_revision id;
  if(!ep_card(n,page,&id)||id.number!=proof->number||id.crc!=proof->crc)return -1;
  r[17]=0xd1;r[18]=page;r[19]=1;ep_put32(r+20,id.number);ep_put32(r+24,id.crc);
 }
 int prev=active(n,f);uint32_t dst=off_of(f),seq=1;
 if(prev>=0){
  const uint8_t *p=n->base+prev;
  if(ep_get32(p+8)==len&&!memcmp(p+32,data,len)&&!memcmp(p+17,r+17,11))return 0;
  seq=ep_get32(p+4)+1;if((uint32_t)prev==dst)dst+=span(f);
 }
 ep_put32(r,MAGIC_FILE);ep_put32(r+4,seq);
 ep_put32(r+8,(uint32_t)len);ep_put32(r+12,ep_crc(0,data,len));r[16]=(uint8_t)f;
 if(erase(n,dst,span(f))||write_ok(n,dst+32,data,len))return -1;
 return finish(n,dst,r);
}
int ep_save(struct ep_nvm *n,enum ep_file f,const void *data,size_t len){
 return store_file(n,f,data,len,NULL);
}
int ep_save_settings(struct ep_nvm *n,const uint8_t data[32],const struct ep_revision *proof){
 return store_file(n,EP_SETTINGS,data,32,proof);
}
int ep_retire_previous(struct ep_nvm *n,enum ep_file f){
 if((unsigned)f>EP_SETTINGS)return -1;
 int current=active(n,f);
 if(current<0)return -1;
 uint32_t off=off_of(f);
 return erase(n,off+((uint32_t)current==off?span(f):0),span(f));
}
int ep_forget(struct ep_nvm *n,enum ep_file f){
 if((unsigned)f>EP_SETTINGS)return -1;
 return erase(n,off_of(f),2*span(f));
}
