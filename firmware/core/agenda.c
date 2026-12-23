/* Five appointments, no titles, venue, owner identifiers or on-air fields.
 * One authenticated 11-byte write fits ATT_MTU=23. All arithmetic is UTC. */
#include "link.h"
#include "demand.h"
#include <string.h>
static const uint8_t minutes[8]={0,3,5,10,15,20,30,45};
_Static_assert(EP_STAMPS==Y_AGENDA_ROWS*2,"one start and one optional lead per row");
_Static_assert(EP_AGENDA_BYTES+1+8==20,"one ATT write");

static bool epoch(uint32_t t){return t>=Y_EPOCH_MIN&&t<Y_EPOCH_LIMIT;}
static bool clock_ok(const struct y_device *d){
 return !d->energy.clock_conflict&&epoch(ep_time(d->s));
}
static bool parse(struct y_agenda *a){
 const struct ep_plan *p=&a->plan;
 const uint8_t *b=p->data;
 uint32_t first=ep_get32(b),minute=first&0x7ffffffu;
 if(!epoch(p->issued)||first>>31||minute>=Y_EPOCH_LIMIT/60)return false;
 uint32_t high=(uint32_t)b[8]|(uint32_t)b[9]<<8|(uint32_t)b[10]<<16;
 a->dark=(first&(1u<<30))!=0;
 unsigned mask=0,prev=0;
 bool ended=false;
 for(unsigned i=0;i<Y_AGENDA_ROWS;i++){
  unsigned diff=0,lead=minutes[(first>>27)&7];
  if(i){
   unsigned packed=b[3+i]|((high&63)<<8);high>>=6;
   if(!packed){ended=true;continue;}
   diff=packed&2047;lead=minutes[packed>>11];
   if(ended||diff<=prev||diff>1440)return false;
  }
  prev=diff;
  uint32_t t=(minute+diff)*60;
  if(!epoch(t)||t<p->issued+Y_AGENDA_MARGIN+lead*60||
     t-p->issued>48u*3600u)return false;
  a->due[i]=t;a->lead[i]=(uint8_t)lead;a->count++;
  mask|=1u<<i;if(lead)mask|=1u<<(i+Y_AGENDA_ROWS);
 }
 return !((p->dispatched|p->skipped)&~mask)&&!(p->dispatched&p->skipped);
}
static void load(struct y_device *d){
 struct y_agenda next={0};
 int r=ep_read_plan(d->n,&next.plan);
 if(r<0||(r>0&&!parse(&next)))next=(struct y_agenda){.error=true};
 d->agenda=next;
}
static int cleanup(struct y_device *d){
 int result=ep_retire_plan(d->n,ep_high_load(d->s));
 d->agenda.cleanup=result!=0;
 d->agenda.deferred=result>0;
 if(result>0)return Y_POWER;
 if(result<0){d->faults|=YF_STORE;return Y_IO;}
 return Y_OK;
}
void y_agenda_restore(struct y_device *d){
 load(d);
 /* A previous write may have lost power after the commit tag, before erasing
  * the obsolete itinerary. Only discard a different or revoked extension. */
 if(!d->agenda.error)(void)cleanup(d);
}
static bool motor(const struct y_device *d){
 const struct ep *s=d->s;
 const struct ep_config *c=s->connected?&s->pending:&s->cfg;
 return (c->options&EP_HAPTIC)&&!(d->faults&(YF_GUARD|YF_HAPTIC|YF_ADC))&&y_may_start(s,Y_LOAD_MOTOR);
}
static bool ring(const struct y_device *d){
 const struct ep *s=d->s;
 const struct ep_config *c=s->connected?&s->pending:&s->cfg;
 if(c->mode==EP_SOLO&&(c->options&EP_QUIET))return false;
 return !d->lamp_missing&&!d->lamp_hold&&!(d->faults&(YF_GUARD|YF_ADC))&&y_may_start(d->s,Y_LOAD_RING);
}
void y_agenda_info(const struct y_device *d,uint8_t b[Y_AGENDA_INFO_BYTES]){
 const struct ep *s=d->s;
 const struct y_agenda *a=&d->agenda;
 const struct ep_plan *p=&a->plan;
 bool paused=(s->connected?s->pending.mode:s->cfg.mode)==EP_PAUSED;
 b[0]=1;
 b[1]=clock_ok(d)|((d->energy.backup&&clock_ok(d))<<1)|(a->error<<2)|(paused<<3)|(motor(d)<<4)|
     (ring(d)<<5)|(d->energy.clock_conflict<<6)|(a->cleanup<<7);
 memcpy(b+2,p->data,EP_AGENDA_BYTES);
 ep_put32(b+13,p->issued);ep_put16(b+17,p->dispatched);ep_put16(b+19,p->skipped);
 ep_put32(b+21,ep_time(s));
}
int y_agenda_set(struct y_device *d,const uint8_t *b,unsigned n){
 struct ep *s=d->s;
 if(!b||n!=EP_AGENDA_BYTES)return Y_ARGUMENT;
 if(!s->bound)return Y_STATE;
 if(d->screen==Y_DRAWING||d->job||d->reboot||d->released||d->test)return Y_BUSY;
 bool clear=!memcmp(b,(uint8_t[EP_AGENDA_BYTES]){0},n);
 if(!clear&&d->agenda.error)return Y_IO;
 if(!d->agenda.error&&!memcmp(b,d->agenda.plan.data,n)){
  /* An exact retry never resets the progress bits, even past the event. */
  if(!d->agenda.cleanup)return Y_OK;
  return ep_high_load(s)?cleanup(d):Y_POWER;
 }
 if(!ep_high_load(s))return Y_POWER;
 struct y_agenda next={0};
 if(!clear){
  if(!clock_ok(d))return Y_STATE;
  memcpy(next.plan.data,b,n);next.plan.issued=ep_time(s);
  if(!parse(&next))return Y_ARGUMENT;
  if(next.dark&&(!((s->connected?s->pending.options:s->cfg.options)&EP_HAPTIC)||
                (d->faults&YF_HAPTIC)))return Y_STATE;
 }
 d->agenda=next;
 if(y_persist(d)){
  /* A driver can fail after programming the commit word. Follow the same
   * selection as the next boot, including any interrupted cleanup. */
  load(d);d->agenda.cleanup=true;return Y_IO;
 }
 s->cue_row=0;
 return cleanup(d);
}
static bool busy(const struct y_device *d){
 const struct ep *s=d->s;
 uint32_t timer_age=s->now-s->timer_at;
 bool timer_due=s->timer_on&&timer_age<s->timer_ms&&s->timer_ms-timer_age<1100u;
 return timer_due||s->connected||s->cfg.mode==EP_PAUSED||d->test||s->cue_row||s->locating||
    s->armed||s->targeting||s->confirmed||s->reminding||s->message_visible||
    (s->cfg.mode==EP_TEAM&&s->guard_state==2)||s->tone||
    (s->tone_used&&s->now-s->last_tone<1000u);
}
static bool stamp(struct y_device *d,unsigned i,bool send){
 struct ep_plan *p=&d->agenda.plan;
 if(ep_stamp(d->n,p,i,send)){
  load(d);d->agenda.error=true;d->faults|=YF_STORE;return false;
 }
 if(send)p->dispatched|=(uint16_t)(1u<<i);
 else p->skipped|=(uint16_t)(1u<<i);
 return true;
}
static void reminders(struct y_device *d){
 struct y_agenda *a=&d->agenda;
 struct ep *s=d->s;
 if((!a->count&&!a->deferred)||a->error||!s->bound||d->reboot||d->released||d->job||
    d->screen==Y_DRAWING||!ep_high_load(s))return;
 if(a->deferred)(void)cleanup(d);
 if(!a->count||!clock_ok(d))return;
 uint32_t now=ep_time(s);
 if(now<a->plan.issued)return;
 /* Retire every expired item before committing the first launch. An immediate
  * status read must not report stale reminders while a cue is in progress. */
 unsigned chosen=EP_STAMPS;
 uint32_t earliest=UINT32_MAX;
 for(unsigned i=0;i<EP_STAMPS;i++){
  unsigned j=i%Y_AGENDA_ROWS,bit=1u<<i;
  bool lead=i>=Y_AGENDA_ROWS;
  if(j>=a->count||(lead&&!a->lead[j])||((a->plan.dispatched|a->plan.skipped)&bit))continue;
  uint32_t due=a->due[j]-(lead?60u*a->lead[j]:0u);
  if(now<due)continue;
  if(now-due>=Y_AGENDA_GRACE){
   if(!stamp(d,i,false))return;
  }else if(due<earliest){ /* Equal times favour starts, then the printed row. */
   earliest=due;chosen=i;
  }
 }
 if(chosen==EP_STAMPS||busy(d))return;
 bool pulse=motor(d),light=!a->dark&&ring(d);
 if(!(pulse||light)||!stamp(d,chosen,true))return;
 ep_cue(s,(uint8_t)(chosen%Y_AGENDA_ROWS+1),chosen>=Y_AGENDA_ROWS,!light,pulse);
}

/* An on-demand snapshot, not a fourth state for alarm delivery. Compare the
 * next unconsumed appointment edge with the independent monotonic timer. */
struct upcoming {uint32_t ms;uint8_t kind,row;};
static struct upcoming nearest(const struct y_device *d){
 const struct ep *s=d->s;
 const struct y_agenda *a=&d->agenda;
 const struct ep_plan *p=&a->plan;
 struct upcoming next={.ms=UINT32_MAX};
 if(a->error)return (struct upcoming){.kind=Y_PLAN_LOST};
 uint32_t now=ep_time(s);
 for(unsigned i=0;i<EP_STAMPS;i++){
  unsigned j=i%Y_AGENDA_ROWS;
  bool lead=i>=Y_AGENDA_ROWS;
  if(j>=a->count||(lead&&!a->lead[j])||((p->dispatched|p->skipped)&(1u<<i)))continue;
  if(!clock_ok(d)||now<p->issued)return (struct upcoming){.kind=Y_CLOCK_LOST};
  uint32_t due=a->due[j]-(lead?60u*a->lead[j]:0u);
  if(now>=due&&now-due>=Y_AGENDA_GRACE)continue;
  /* Issued-to-last is bounded by 48 h. Subtract the same subsecond
   * remainder used by ep_time so a boundary can't overstate a time band. */
  uint32_t left=now>=due?0:(due-now)*1000u-(s->now-s->wall_ms)%1000u;
  if(left<next.ms)next=(struct upcoming){left,lead?Y_DEPARTURE:Y_OPENING,(uint8_t)(j+1)};
 }
 if(s->timer_on&&s->now-s->timer_at<s->timer_ms){
  uint32_t left=s->timer_ms-(s->now-s->timer_at);
  if(left<=next.ms)next=(struct upcoming){left,Y_COUNTDOWN,0};
 }
 if(next.kind==Y_NO_ALERT)next.ms=0;
 return next;
}
void y_next_info(const struct y_device *d,uint8_t b[Y_NEXT_BYTES]){
 struct upcoming next=nearest(d);
 bool plan=next.kind==Y_OPENING||next.kind==Y_DEPARTURE;
 b[0]=1;
 b[1]=!plan&&next.kind!=Y_COUNTDOWN?EP_SPLIT:
      next.ms<=300000u?1:next.ms<=900000u?2:3;
 b[2]=next.kind;b[3]=next.row;
 ep_put32(b+4,next.ms);
 const struct ep *s=d->s;
 unsigned mode=s->connected?s->pending.mode:s->cfg.mode;
 bool lock=mode==EP_SOLO||(mode==EP_PAUSED&&(s->connected?s->pending_solo:ep_solo_lock(s)));
 if(s->policy==EP_HAND&&(mode==EP_RADAR||mode==EP_PAUSED))lock=true;
 b[8]=motor(d)|((ring(d)&&(!d->agenda.dark||next.kind==Y_COUNTDOWN))<<1)|(lock<<2);
}
void y_agenda_poll(struct y_device *d){
 struct ep *s=d->s;
 bool ask=(s->actions&EP_W_PEEK)!=0;
 s->actions&=~EP_W_PEEK;
 reminders(d);
 if(!ask||s->cfg.mode!=EP_SOLO||!s->bound||s->asleep||d->reboot||d->released||
    d->job||d->screen==Y_DRAWING||!ep_high_load(s)||busy(d))return;
 if(s->peek_band&&s->now-s->peek_at<1200u)return;
 uint8_t b[Y_NEXT_BYTES];y_next_info(d,b);
 /* A scheduled cue always takes precedence over a manual check. */
 if(!(b[8]&3)||(b[1]!=EP_SPLIT&&ep_get32(b+4)<=2000u))return;
 ep_peek(s,b[1],b[3],b[2]==Y_DEPARTURE,!(b[8]&2),b[8]&1);
}
