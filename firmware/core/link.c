#include "link.h"
#include "screen.h"
#include "ring.h"
#include <string.h>

static int uniform(const uint8_t *p,size_t n,uint8_t a){
 uint8_t v=0;
 while(n--)v|=*p++^a;
 return v==0;
}
static bool same(const uint8_t *p,const uint8_t *q,size_t n){
 volatile uint8_t diff=0;
 while(n--)diff|=*p++^*q++;
 return !diff;
}
static void wipe(void *p,size_t n){
 volatile uint8_t *b=p;
 while(n--)*b++=0;
}
static void encode(uint8_t b[11],const struct ep_config *c){
 b[0]=(uint8_t)((c->effect<<4)|c->mode);b[1]=c->brightness;b[2]=c->options;
 ep_put16(b+3,c->team);b[5]=c->topics;b[6]=c->color;
 ep_put16(b+7,c->timer_min);ep_put16(b+9,c->anchor);
}
static bool decode(struct ep_config *c,const uint8_t *b){
 *c=(struct ep_config){b[0]&15,b[0]>>4,b[1],b[2],ep_get16(b+3),b[5],b[6],ep_get16(b+7),ep_get16(b+9)};
 return ep_valid_config(c);
}
bool y_owner_read(const uint8_t page[28],unsigned model,uint8_t owner[16]){
 memset(owner,0,16);
 if(!page||!y_valid_model(model)||memcmp(page+16,"YAAR",4)||page[20]!=1||page[21]!=model||
    page[22]||page[23]||ep_get32(page+24)!=ep_crc(0,page,24)||
    uniform(page,16,0)||uniform(page,16,255))return false;
 memcpy(owner,page,16);return true;
}
void y_init(struct y_device *d,struct ep *s,struct ep_nvm *n,struct y_port port,
            uint8_t model,const uint8_t owner[16]){
 memset(d,0,sizeof(*d));d->port=port;d->s=s;d->n=n;d->model=model;
 s->edge_lights=y_raw_glass(model);
 d->ready=y_valid_model(model)&&owner&&port.mac&&!uniform(owner,16,0)&&!uniform(owner,16,255);
 if(d->ready)memcpy(d->owner,owner,16);
 else d->faults|=YF_KEY;
 d->last_slot=UINT32_MAX;
 y_screen_boot(d,false);
}
/* The upper bits of the panel byte are reserved on C2 and D2. E1 has
 * its own factory model, key and image TLV, with no older released reader. */
static void daylight_reset(struct y_device *d,uint8_t mode){
 d->day=(struct y_window){.mode=mode};
 d->s->daylight_limit=mode!=Y_MANUAL;
 d->s->daylight_cap=d->s->daylight_shade=0;
}
int y_restore(struct y_device *d){
 if(!d->ready)return -1;
 const uint8_t *v=ep_load(d->n,EP_SETTINGS,32);
 d->cards=(ep_load(d->n,EP_CARD0,EP_PAPER_BYTES)?1:0)|(ep_load(d->n,EP_CARD1,EP_PAPER_BYTES)?2:0);
 y_screen_boot(d,v||d->cards);
 if(!v)return 0;
 struct ep_config c;
 uint8_t day=v[3]>>1;
 if(v[0]!=YAAR_FORMAT||v[1]!=d->model||v[2]>1||day>Y_COVER||
    (day&&(!y_daylight(d->model)||!v[2]))||!decode(&c,v+20))return -1;
 if(ep_saved_page(v[31])>1||c.mode==EP_SOLO||
    (v[31]>1&&(c.mode!=EP_PAUSED||!v[2])))return -1;
 d->s->policy=EP_ORDERED;d->s->held=0;d->s->resume_mode=EP_BEACON;
 struct ep_rule q;
 int loaded=ep_read_rule(d->n,&q);
 if(loaded==1){
  c.mode=q.mode;
  if(!ep_valid_config(&c))loaded=-1;
 }
 if(loaded<0){
  /* A damaged extension cannot silently re-enable collection. Keep the
   * paper and logs accessible to an authenticated host for recovery. */
  c.mode=EP_PAUSED;d->s->resume_mode=EP_SOLO;d->faults|=YF_STORE;
 }else if(loaded==1){
  d->s->policy=q.policy;
  if(q.solo)d->s->resume_mode=EP_SOLO;
  else if(c.mode==EP_PAUSED&&q.policy==EP_HAND)d->s->resume_mode=EP_RADAR;
 }else{
  if(v[31]&EP_SAVED_SOLO)c.mode=EP_SOLO;
  if(v[31]&EP_SAVED_PAUSE)d->s->resume_mode=EP_SOLO;
 }
 d->s->bound=v[2];d->panel=v[3]&1;memcpy(d->salt,v+4,16);d->s->page=v[31]&1;
 if(day!=d->day.mode)daylight_reset(d,day);
 d->s->cfg=d->s->pending=c;
 if(!d->s->bound&&ep_retire_previous(d->n,EP_SETTINGS))return -1;
 if(d->s->bound&&uniform(d->salt,16,0))return -1;
 y_screen_restore(d);
 if(d->s->bound)y_agenda_restore(d);
 return 0;
}
int y_persist(struct y_device *d){
 struct ep *s=d->s;
 uint8_t r[32]={YAAR_FORMAT,d->model,s->bound,d->panel};
 if(s->bound&&y_daylight(d->model))r[3]|=(uint8_t)(d->day.mode<<1);
 struct ep_config saved=s->connected?s->pending:s->cfg;
 r[31]=d->view.page;
 struct ep_rule q={0};
 if(s->bound&&s->policy!=EP_ORDERED){
  bool solo=saved.mode==EP_PAUSED&&(s->connected?s->pending_solo:ep_solo_lock(s));
  q=(struct ep_rule){s->policy,saved.mode,solo};
  saved.mode=EP_PAUSED;r[31]|=EP_SAVED_PAUSE;
 }else if(s->bound&&saved.mode==EP_SOLO){
  saved.mode=EP_PAUSED;r[31]|=EP_SAVED_SOLO;
 }else if(s->bound&&saved.mode==EP_PAUSED&&(s->connected?s->pending_solo:ep_solo_lock(s)))r[31]|=EP_SAVED_PAUSE;
 memcpy(r+4,d->salt,16);encode(r+20,&saved);
 const struct ep_revision *proof=d->panel&&s->bound&&d->view.approved?&d->view.revision:NULL;
 if(ep_save_plan(d->n,r,proof,s->bound?&d->agenda.plan:NULL,q.policy?&q:NULL)){d->faults|=YF_STORE;return -1;}
 return 0;
}
int y_rotate(struct y_device *d){
 struct ep *s=d->s;
 if(!d->ready||!s->bound||!s->valid_time)return 0;
 uint32_t slot=ep_time(s)/YAAR_AGE;
 if(d->last_slot==slot)return 0;
 /* Give an ongoing exchange a short grace period, never freeze an identity for a crowd. */
 if(d->last_slot!=UINT32_MAX&&ep_time(s)%YAAR_AGE<30&&(s->armed||s->targeting||s->confirmed))return 0;
 uint8_t msg[20]={'S','E','E','D'},frame[7]={'E','I','D'},seed[32],m[32];
 memcpy(msg+4,d->salt,16);ep_put32(frame+3,slot);
 int rc=d->port.mac(d->owner,16,msg,sizeof msg,seed);
 if(!rc)rc=d->port.mac(seed,32,frame,sizeof frame,m);
 wipe(seed,sizeof seed);
 if(rc||uniform(m,6,0)){d->faults|=YF_KEY;return -1;}
 ep_identity(s,m);d->last_slot=slot;
 return 1;
}
void y_open(struct y_device *d,const uint8_t nonce[16],uint8_t hello[20]){
 d->seq=0;d->authenticated=false;d->attempts=0;d->send_after=0;d->group_light_pending=false;d->closed=false;d->released=false;
 if(!d->ready||!nonce||uniform(nonce,16,0)||uniform(nonce,16,255)){
  d->closed=true;memset(hello,0,20);return;
 }
 memcpy(d->nonce,nonce,16);
 hello[0]=0x79;hello[1]=YAAR_FORMAT;hello[2]=d->model;hello[3]=0;
 memcpy(hello+4,nonce,16);ep_link(d->s,true);
}
static void abort_job(struct y_device *d){
 if(d->job==Y_FW_JOB&&d->port.cancel)d->port.cancel();
 d->job=Y_IDLE;d->pos=0;d->size=0;wipe(d->paper,sizeof d->paper);
}
void y_close(struct y_device *d){
 bool photo=d->group_light_pending&&d->authenticated&&!d->closed&&d->s->connected&&
            !d->reboot&&!d->released&&!d->lamp_hold&&d->screen!=Y_DRAWING&&d->screen!=Y_WAITING;
 d->group_light_pending=false;
 d->closed=true;d->authenticated=false;d->test=0;d->probe=false;wipe(d->nonce,16);abort_job(d);
 ep_link(d->s,false);
 if(photo&&y_may_start(d->s,Y_LOAD_RING))ep_countdown(d->s,d->group_light_at);
 else if(d->send_after&&d->s->bound)ep_send(d->s,d->send_after);
 d->send_after=0;
}
/* Standard HMAC-SHA256 supplied by the platform. Different request and reply domains.
 * The sequence number is implicit on writes to leave room at ATT_MTU=23. */
static int tag(struct y_device *d,uint8_t role,const uint8_t *b,size_t n,uint8_t out[32]){
 uint8_t msg[25+YAAR_RX]={'Y','A',YAAR_FORMAT,d->model,role};
 if(n>YAAR_RX)return -1;
 memcpy(msg+5,d->nonce,16);ep_put32(msg+21,d->seq);memcpy(msg+25,b,n);
 return d->port.mac(d->owner,16,msg,25+n,out);
}
static void status(struct y_device *d,uint8_t *b){
 struct ep *s=d->s;
 memset(b,0,YAAR_INFO);
 b[0]=YAAR_FORMAT;b[1]=d->model;b[2]=YAAR_MAJOR;b[3]=YAAR_MINOR;b[4]=YAAR_PATCH;
 b[5]=s->bound|(s->usb<<1)|(s->low<<2)|(s->valid_time<<3)|(s->io_fault<<4)|
      (d->charging<<5)|(d->usb_high<<6)|(d->reboot<<7);
 ep_put16(b+6,s->battery);ep_put16(b+8,s->count);ep_put32(b+10,s->generation);
 ep_put32(b+14,ep_digest(s));ep_put32(b+18,ep_time(s));memcpy(b+22,s->id,6);
 memcpy(b+28,d->salt,16);encode(b+44,&s->pending);
 b[55]=d->cards|(s->page<<2)|(d->panel<<3)|((!y_may_start(s,Y_LOAD_RING))<<4)|(d->lamp_hold<<5)|(y_usb_limit(d)<<6);
 ep_put16(b+56,d->faults);
 uint32_t elapsed=s->now-s->timer_at;
 if(s->timer_on&&s->timer_ms>elapsed)ep_put32(b+58,s->timer_ms-elapsed);
 ep_put32(b+62,YAAR_IMAGE_LIMIT);
 b[66]=d->job;b[67]=d->screen;ep_put32(b+68,d->pos);ep_put32(b+72,d->drops);
}
static bool supply(const struct ep *s){return ep_high_load(s)&&(s->battery>=3750||(s->usb&&s->battery>=3650));}
static int transfer(struct y_device *d,uint8_t op,const uint8_t *p,unsigned n,uint8_t *b,unsigned *len){
 struct ep *s=d->s;
 if(op==Y_ABORT){abort_job(d);return Y_OK;}
 if(op==Y_PAPER||op==Y_UPGRADE){
  if(d->job||d->screen==Y_DRAWING)return Y_BUSY;
  if(op==Y_PAPER){
   if(n!=5||p[0]>1)return Y_ARGUMENT;
   d->job_page=p[0];d->desired=ep_get32(p+1);d->size=EP_PAPER_BYTES;d->job=Y_PAPER_JOB;
  }else{
   if(n!=9||p[0]!=d->model||!d->port.begin||!d->port.write||!d->port.finish)return Y_ARGUMENT;
   if(!supply(s))return Y_POWER;
   uint32_t size=ep_get32(p+1);
   if(size<512||size>YAAR_IMAGE_LIMIT)return Y_IMAGE;
   if(d->port.begin(size))return Y_IO;
   d->size=size;d->desired=ep_get32(p+5);d->job=Y_FW_JOB;
  }
  d->pos=0;d->crc=0;return Y_OK;
 }
 if(op==Y_PUT||op==Y_SEND){
  if(d->job!=(op==Y_PUT?Y_PAPER_JOB:Y_FW_JOB))return Y_STATE;
  if(!n||n>d->size-d->pos)return Y_ARGUMENT;
  if(op==Y_PUT)memcpy(d->paper+d->pos,p,n);
  else{
   if(!supply(s)){abort_job(d);return Y_POWER;}
   if(d->port.write(p,n)){d->faults|=YF_OTA;abort_job(d);return Y_IO;}
  }
  d->crc=ep_crc(d->crc,p,n);d->pos+=n;ep_put32(b,d->pos);*len=4;
  return Y_OK;
 }
 if(op==Y_SAVE||op==Y_APPLY){
  if(d->job!=(op==Y_SAVE?Y_PAPER_JOB:Y_FW_JOB)||d->pos!=d->size||n)return Y_STATE;
  if(d->crc!=d->desired){abort_job(d);return Y_CRC;}
  if(op==Y_APPLY){
   if(!supply(s)){abort_job(d);return Y_POWER;}
   if(d->port.finish(d->size,d->crc)){d->faults|=YF_OTA;abort_job(d);return Y_IMAGE;}
   d->job=Y_IDLE;d->reboot=true;
  }else{
   if(y_screen_before_edit(d,d->job_page)||
      ep_save(d->n,(enum ep_file)d->job_page,d->paper,EP_PAPER_BYTES)){
    abort_job(d);d->faults|=YF_STORE;return Y_IO;
   }
   d->cards|=1u<<d->job_page;
  }
  abort_job(d);return Y_OK;
 }
 return Y_UNKNOWN;
}

static int journal_control(struct y_device *d,const uint8_t *p,unsigned n,uint8_t *b,unsigned *len){
 struct ep *s=d->s;
 if(n){
  if(n>2||p[0]>EP_HAND||(n==2&&p[1]!=EP_RADAR))return Y_ARGUMENT;
  if(d->test||d->screen==Y_DRAWING||d->screen==Y_WAITING||d->send_after)return Y_BUSY;
  if(!supply(s))return Y_POWER;
  uint8_t previous=s->policy;
  s->policy=p[0];
  if(n==2){
   struct ep_config c=s->pending;c.mode=EP_RADAR;
   if(!ep_configure(s,&c)){s->policy=previous;return Y_ARGUMENT;}
  }
  if(y_persist(d)){
   s->policy=previous;s->pending.mode=EP_PAUSED;s->pending_solo=true;
   return Y_IO;
  }
  if(previous!=s->policy)s->held=0;
 }
 unsigned mode=s->pending.mode;
 bool automatic=mode==EP_RADAR&&!s->io_fault&&(s->pending.options&EP_AUTO)&&
                ep_slots(s->policy,EP_SHARED,s->count);
 bool hand=s->policy==EP_HAND&&(mode==EP_RADAR||mode==EP_PAUSED);
 b[0]=s->policy;b[1]=s->held;
 for(unsigned i=0;i<4;i++)
  ep_put16(b+2+2*i,(uint16_t)ep_slots(s->policy,i,s->count));
 b[10]=(uint8_t)(automatic|(hand<<1)|((s->count==EP_CAP)<<2)|(s->io_fault<<3));
 *len=11;return Y_OK;
}
void y_window_info(const struct y_device *d,uint8_t b[Y_DAY_BYTES]){
 const struct y_window *w=&d->day;
 uint32_t age=d->s->now-w->stamp;
 bool valid=w->fresh&&age<=Y_DAY_STALE;
 b[0]=w->mode;
 b[1]=(uint8_t)(valid|((valid&&w->dirty)<<1)|(w->folded<<2)|
                 ((valid&&w->saturated)<<3)|(((d->faults&YF_WINDOW)!=0)<<4)|
                 ((valid&&w->unstable)<<5)|(w->running<<6));
 b[2]=w->mode?w->cap:255;
 b[3]=w->mode?w->target:255;
 ep_put16(b+4,valid?w->wide:0);ep_put16(b+6,valid?w->detail:0);
 ep_put16(b+8,valid?(uint16_t)age:UINT16_MAX);
 b[10]=w->errors;b[11]=w->seq;
}
static int daylight_control(struct y_device *d,const uint8_t *p,unsigned n,uint8_t *b,unsigned *len){
 if(!y_daylight(d->model))return Y_UNKNOWN;
 if(n){
  if(n!=1||p[0]>Y_COVER)return Y_ARGUMENT;
  if(d->test||d->screen==Y_DRAWING||d->screen==Y_WAITING||d->send_after)return Y_BUSY;
  if(d->day.mode!=p[0]){
   if(!supply(d->s))return Y_POWER;
   uint8_t previous=d->day.mode;
   d->day.mode=p[0];
   if(y_persist(d)){d->day.mode=previous;return Y_IO;}
   daylight_reset(d,p[0]);
  }
 }
 y_window_info(d,b);*len=Y_DAY_BYTES;return Y_OK;
}
static int dispatch(struct y_device *d,unsigned op,const uint8_t *p,unsigned n,uint8_t *b,unsigned *len){
 struct ep *s=d->s;
 if((op==Y_INFO||op==Y_HEALTH||op==Y_LOCATE||op==Y_ABORT)&&n)return Y_ARGUMENT;
 if(op==Y_INFO){status(d,b);*len=YAAR_INFO;return Y_OK;}
 if(d->reboot||d->released)return Y_BUSY;
 if(d->group_light_pending){
  if(op==Y_ABORT||s->now-d->group_light_at>EP_DISCONNECT_MS)d->group_light_pending=false;
  else return Y_BUSY;
 }
 if(op==Y_HEALTH){
  y_energy_poll(&d->energy,s,d->salt);
  y_energy_health(&d->energy,s,b);*len=Y_HEALTH_LEN;return Y_OK;
 }
 if(op==Y_CLOCK){
  if(n!=4||ep_get32(p)<1704067200u||ep_get32(p)>=4102444800u)return Y_ARGUMENT;
  y_energy_sync(&d->energy,s,d->salt,ep_get32(p));return y_rotate(d)<0?Y_IO:Y_OK;
 }
 if(op==Y_LAMP_CHECK){
  if(n)return Y_ARGUMENT;
  if(!d->lamp_hold)return Y_STATE;
  if(!y_may_start(s,Y_LOAD_RING))return Y_POWER;
  if(d->test||d->job||d->screen==Y_DRAWING||s->now-d->lamp_failed<Y_RING_RETRY_MS)return Y_BUSY;
  d->test=5;d->probe=true;d->test_at=s->now;return Y_OK;
 }
 if(op==Y_TEST){
  if(n!=1||p[0]>4)return Y_ARGUMENT;
  if(p[0]&&!y_may_start(s,p[0]==4?Y_LOAD_MOTOR:Y_LOAD_RING))return Y_POWER;
  if(p[0]>=1&&p[0]<=3&&d->lamp_hold)return Y_STATE;
  if(p[0]==4&&(d->faults&YF_HAPTIC))return Y_STATE;
  d->probe=false;d->test=p[0];d->test_at=s->now;return Y_OK;
 }
 if(op==Y_BIND){
  if(s->bound||s->count||n||s->io_fault)return Y_STATE;
  memcpy(d->salt,d->nonce,16);s->bound=true;d->last_slot=UINT32_MAX;
  if(y_persist(d)){s->bound=false;wipe(d->salt,16);return Y_IO;}
  return y_rotate(d)<0?Y_IO:Y_OK;
 }
 if(!s->bound)return Y_STATE;
 if(op==Y_ABORT||op==Y_PAPER||op==Y_PUT||op==Y_SAVE||op==Y_UPGRADE||op==Y_SEND||op==Y_APPLY)
  return transfer(d,(uint8_t)op,p,n,b,len);
 if(d->job!=Y_IDLE)return Y_BUSY;
 switch(op){
 case Y_DAYLIGHT:return daylight_control(d,p,n,b,len);
 case Y_JOURNAL:return journal_control(d,p,n,b,len);
 case Y_GROUP_LIGHT:
  /* Foreground app explicitly requests group LIGHTS. It must handle any
   * camera locally and close GATT promptly. No physical shutter command. */
  if(n!=2||!ep_get16(p)||ep_get16(p)>9999)return Y_ARGUMENT;
  if(s->pending.mode!=EP_TEAM||s->pending.team!=ep_get16(p))return Y_CONFLICT;
  if(d->send_after||d->test||s->locating||d->screen==Y_DRAWING||d->screen==Y_WAITING)return Y_BUSY;
  if(s->reminding||(s->timer_on&&s->timer_ms-(s->now-s->timer_at)<=EP_COUNTDOWN_MS+EP_PICTURE_MS))return Y_BUSY;
  if(d->lamp_hold)return Y_STATE;
  if(!y_may_start(s,Y_LOAD_RING))return Y_POWER;
  d->group_light_at=s->now;d->group_light_pending=true;
  ep_put16(b,EP_COUNTDOWN_MS);ep_put16(b+2,EP_DISCONNECT_MS);ep_put16(b+4,EP_PICTURE_MS);
  *len=6;return Y_OK;
 case Y_NEXT:
  if(n)return Y_ARGUMENT;
  y_next_info(d,b);*len=Y_NEXT_BYTES;return Y_OK;
 case Y_AGENDA:return y_agenda_set(d,p,n);
 case Y_AGENDA_INFO:
  if(n)return Y_ARGUMENT;
  y_agenda_info(d,b);*len=Y_AGENDA_INFO_BYTES;return Y_OK;
 case Y_CONFIG:{
  struct ep_config old=s->pending,next;bool old_lock=s->pending_solo;
  if(n!=11||!decode(&next,p)||!ep_configure(s,&next))return Y_ARGUMENT;
  if(y_persist(d)){
   /* Report the failed write, but do not put the radio back on when the
    * owner requested privacy. Applying on disconnect also retries flash. */
   if(next.mode!=EP_SOLO&&!(s->policy==EP_HAND&&next.mode==EP_RADAR)){
    s->pending=old;s->pending_solo=old_lock;
   }
   return Y_IO;
  }
  return Y_OK;
 }
 case Y_LOCATE:ep_locate(s);return Y_OK;
 case Y_TIMER:
  if(n!=1||p[0]>180)return Y_ARGUMENT;
  ep_timer(s,p[0]);y_energy_poll(&d->energy,s,d->salt);return Y_OK;
 case Y_GOAL:
  if(n!=5||!y_energy_goal(&d->energy,s,d->salt,ep_get32(p),p[4]))return Y_ARGUMENT;
  return Y_OK;
 case Y_CALL:
  if(n!=1||p[0]<EP_CALL||p[0]>EP_WAIT||s->pending.mode!=EP_TEAM||!s->pending.team)return Y_ARGUMENT;
  d->send_after=p[0];return Y_OK;
 case Y_READ:{
  if(n!=3||!p[2]||p[2]>10)return Y_ARGUMENT;
  unsigned i=ep_get16(p);
  if(i>=s->count)return Y_ARGUMENT;
  unsigned total=p[2]<s->count-i?p[2]:s->count-i;
  *len=total*20;memcpy(b,s->records+i,*len);return Y_OK;
 }
 case Y_ACK:
  if(n!=10||!s->count)return Y_ARGUMENT;
  if(ep_get32(p)!=s->generation||ep_get16(p+4)!=s->count||ep_get32(p+6)!=ep_digest(s))
    return Y_CONFLICT;
  if(!ep_commit(s,s->generation,s->count,ep_get32(p+6)))return Y_IO;
  return Y_OK;
 case Y_RELEASE:{
  if(n!=4||memcmp(p,"DROP",4)||s->count||s->io_fault||d->screen==Y_DRAWING)return Y_CONFLICT;
  if(y_screen_before_edit(d,d->view.page)||ep_forget(d->n,EP_CARD0)||ep_forget(d->n,EP_CARD1)){
   d->faults|=YF_STORE;return Y_IO;
  }
  d->cards=d->panel=d->send_after=0;s->page=0;y_screen_clear(d);
  struct ep_config old=s->pending;uint8_t salt[16];memcpy(salt,d->salt,16);
  s->bound=false;wipe(d->salt,16);
  s->pending=(struct ep_config){EP_BEACON,EP_HEART,90,EP_HAPTIC|EP_REDUCE_FLASH,0,0,0,25,0};
  if(y_persist(d)){s->bound=true;s->pending=old;memcpy(d->salt,salt,16);return Y_IO;}
  s->policy=EP_ORDERED;s->held=0;
  daylight_reset(d,Y_MANUAL);
  wipe(&d->agenda,sizeof d->agenda);s->cue_row=0;
  y_energy_forget(&d->energy,s);d->last_slot=UINT32_MAX;d->released=true;
  if(ep_retire_previous(d->n,EP_SETTINGS)){d->faults|=YF_STORE;return Y_IO;}
  return Y_OK;
 }
 case Y_SCREEN_INFO:
  if(n)return Y_ARGUMENT;
  y_screen_info(d,b);*len=Y_SCREEN_INFO_BYTES;return Y_OK;
 case Y_SHOW:
  return n==1?y_screen_request(d,p[0]):Y_ARGUMENT;
 case Y_PANEL:{
  if(n!=1||p[0]>1||d->screen==Y_DRAWING)return Y_ARGUMENT;
  uint8_t prev=d->panel;d->panel=p[0];
  if(y_persist(d)){d->panel=prev;return Y_IO;}
  if(!d->panel)y_screen_clear(d);
  return Y_OK;
 }
 case Y_ERASE:
  if(n!=1||p[0]>1||d->screen==Y_DRAWING)return Y_ARGUMENT;
  if(y_screen_before_edit(d,p[0])||ep_forget(d->n,(enum ep_file)p[0])){
   d->faults|=YF_STORE;return Y_IO;
  }
  d->cards&=~(1<<p[0]);return Y_OK;
 case Y_PAGE_READ:{
  if(n!=3||p[0]>1)return Y_ARGUMENT;
  unsigned offset=ep_get16(p+1);
  if(offset>=EP_PAPER_BYTES)return Y_ARGUMENT;
  const uint8_t *img=ep_load(d->n,(enum ep_file)p[0],EP_PAPER_BYTES);
  if(!img)return Y_STATE;
  *len=EP_PAPER_BYTES-offset>200?200:EP_PAPER_BYTES-offset;
  memcpy(b,img+offset,*len);return Y_OK;
 }
 default:return Y_UNKNOWN;
 }
}
size_t y_handle(struct y_device *d,const uint8_t *data,size_t n,uint8_t out[YAAR_TX]){
 out[0]=0xe0;out[1]=Y_ACCESS;
 if(!d->ready||d->closed||!d->s->connected||d->seq==UINT32_MAX)return 2;
 uint8_t digest[32];
 const size_t tail=d->authenticated?8u:16u;
 if(n>YAAR_RX||n<=tail||(!d->authenticated&&(n!=17||data[0]!=Y_AUTH))||
    tag(d,1,data,n-tail,digest)||!same(digest,data+n-tail,tail)){
  if(++d->attempts>=3)d->closed=true;
  wipe(digest,sizeof digest);return 2;
 }
 unsigned len=0;
 out[0]=data[0];ep_put32(out+2,d->seq);
 if(!d->authenticated){d->authenticated=true;out[1]=Y_OK;}
 else out[1]=(uint8_t)dispatch(d,data[0],data+1,(unsigned)(n-tail-1),out+6,&len);
 if(len>YAAR_TX-22||tag(d,2,out,len+6,digest)){
  d->closed=true;out[0]=0xe0;out[1]=Y_IO;wipe(digest,sizeof digest);return 2;
 }
 memcpy(out+len+6,digest,16);wipe(digest,sizeof digest);
 d->seq++;
 return len+22;
}
