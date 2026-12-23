#include "echo.h"
#include "demand.h"
#include <string.h>
_Static_assert(sizeof(struct ep_record)==20,"one record fits minimum ATT payload");
_Static_assert((EP_MAP&(EP_MAP-1))==0 && EP_MAP>EP_CAP,"open addressing");
const struct ep_profile ep_profiles[]={
 [EP_OFF]={0,0,0},[EP_PASSIVE]={640,0,0},[EP_ECO]={320,640,40},
 [EP_NORMAL]={180,428,107},[EP_BURST]={100,160,116},
 [EP_SQUAD_RX]={120,340,158},[EP_SYNC_RX]={160,643,107},[EP_CONTROL]={120,0,0},
 [EP_REST]={480,1600,32},[EP_SYNC_WAKE]={160,160,116}
};
static const uint8_t zero[6]={0};
void ep_put16(uint8_t *b,uint16_t v){b[0]=(uint8_t)v;b[1]=(uint8_t)(v>>8);}
void ep_put32(uint8_t *b,uint32_t v){ep_put16(b,(uint16_t)v);ep_put16(b+2,(uint16_t)(v>>16));}
uint16_t ep_get16(const uint8_t *b){return (uint16_t)(b[0]|b[1]<<8);}
uint32_t ep_get32(const uint8_t *b){return ep_get16(b)|((uint32_t)ep_get16(b+2)<<16);}
uint32_t ep_crc(uint32_t crc,const void *p,size_t n){
 const uint8_t *a=p;crc=~crc;
 while(n--){crc^=*a++;for(int j=0;j<8;j++)crc=(crc>>1)^(0xedb88320u & (0u-(crc&1)));}
 return ~crc;
}
uint32_t ep_digest(const struct ep *s){return ep_crc(0,s->records,s->count*sizeof(s->records[0]));}
static bool eq(const uint8_t *a,const uint8_t *b){return !memcmp(a,b,6);}
static uint16_t rank_of(const uint8_t *id){return (uint16_t)ep_crc(0,id,6);}
static bool alive(uint32_t now,uint32_t start,uint32_t ms){return now-start<ms;}
static bool due(uint32_t now,uint32_t when){return (int32_t)(now-when)>=0;}
static bool can_rx(const struct ep *s){return s->bound&&!s->connected&&!s->asleep&&!s->locating;}
static unsigned bucket(const struct ep *s,const uint8_t *peer){
 unsigned i=ep_crc(0,peer,6)&(EP_MAP-1);
 while(s->map[i]&&!eq(s->records[s->map[i]-1].peer,peer))i=(i+1)&(EP_MAP-1);
 return i;
}
/* Do not jump or rewind an active lamp phase on reception. The announced
 * phase is the target. Only the display slews, independent of packet rate. */
#define SYNC_RATE 500u    /* maximum extra phase ms per second */
#define SYNC_AIR_MS 25u   /* nominal wire convention, also used by older listeners */
#define SYNC_SLOT_MS 125u
#define SYNC_COMPAT_MS 171u
#define SYNC_ROUND_MS 683u

static int arc(int ms){
 return (ms+5000)%2000-1000;
}
static uint16_t phase_of(int ms){
 return (uint16_t)((ms+4000)%2000);
}
static uint32_t identifier(const uint8_t *id){
 return ep_crc(0,id,6)&0x7ffffu;
}
static uint32_t ref_key(const struct ep *s){
 return s->leader|((uint32_t)s->sync_tag<<16);
}
static bool lower(uint32_t a,uint32_t b){
 uint16_t x=(uint16_t)a,y=(uint16_t)b;
 return x<y||(x==y&&a<b);
}
static void free_run(struct ep *s){
 uint32_t key=identifier(s->id);
 s->leader=(uint16_t)key;s->sync_tag=(uint8_t)(key>>16);
 s->last_sync=s->now;s->sync_hops=0;s->phase_debt=0;s->slew_frac=0;
}
static void advance_phase(struct ep *s,uint32_t dt){
 int take=0;
 if(s->sync_hops||s->phase_debt){
  uint32_t since=s->sync_hops?s->last-s->last_sync:0;
  uint32_t room=since<EP_SYNC_LIFE_MS?EP_SYNC_LIFE_MS-since:0;
  unsigned credit=(dt<room?dt:room)*SYNC_RATE+s->slew_frac;
  int limit=(int)(credit/1000u);
  take=s->phase_debt;
  if(take>limit)take=limit;
  if(take< -limit)take= -limit;
  /* Preserve the 200 ms dark gap in the non-reduced heart. Slowing in it
   * would exceed the 250 ms boost hold and create a second cold start. */
  if(take<0&&s->cfg.effect==EP_HEART&&!(s->cfg.options&EP_REDUCE_FLASH)&&
      s->phase>=160&&s->phase<450)take=0;
  s->phase_debt=(int16_t)(s->phase_debt-take);
  s->slew_frac=s->phase_debt?(uint16_t)(credit%1000u):0;
  if(dt>=room)free_run(s);
 }
 s->phase=phase_of((int)s->phase+(int)(dt%EP_BEAT_MS)+take);
}
static void reset_touch(struct ep *s){
 s->targeting=s->armed=s->confirmed=s->echoed=s->fast_reply=s->boosting=false;s->touch_count=s->peer_ack=0;
 memset(s->close,0,sizeof s->close);memset(s->candidate,0,6);memset(s->partner,0,6);
}
static void reset_transient(struct ep *s){
 reset_touch(s);s->trend=0;s->guard_state=0;s->guard_armed=s->team_rx=false;
 s->forwarding=s->message_visible=false;s->alert=s->tone=s->locating=false;s->cue_row=s->peek_band=0;
 free_run(s);s->sync_wake=s->sync_met=false;s->filtered=-127;s->strong_streak=0;
 s->event_seen=0;s->alert_repeats=0;s->boost_used=false;
}
void ep_init(struct ep *s,const uint8_t id[6],uint32_t now,uint32_t gen,bool bound){
 memset(s,0,sizeof(*s));
 s->now=s->last=s->wall_ms=s->relay_start=now;
 s->generation=gen;s->bound=bound;s->battery=3800;
 s->cfg=(struct ep_config){EP_BEACON,EP_HEART,90,EP_HAPTIC|EP_REDUCE_FLASH,0,0,0,25,0};
 s->pending=s->cfg;s->return_mode=s->resume_mode=EP_BEACON;s->relay_allowance=4;
 memcpy(s->id,id,6);s->counter=rank_of(id);reset_transient(s);
}
void ep_identity(struct ep *s,const uint8_t id[6]){
 if(eq(id,s->id)||eq(id,zero))return;
 memcpy(s->id,id,6);free_run(s);
 reset_touch(s);
}
void ep_clock(struct ep *s,uint32_t unix_s){
 s->valid_time=unix_s>=1704067200u && unix_s<4102444800u;
 s->wall=unix_s;s->wall_ms=s->now;
}
uint32_t ep_time(const struct ep *s){return s->valid_time?s->wall+(s->now-s->wall_ms)/1000:0;}
bool ep_valid_config(const struct ep_config *c){
 return c && c->mode<=EP_SOLO&&c->effect<=EP_SOLID&&c->team<=9999&&
     c->timer_min>=1&&c->timer_min<=180&&c->color<8&&c->brightness>=1&&
     (c->mode!=EP_TEAM||c->team!=0)&&(c->mode!=EP_ANCHOR||c->anchor!=0);
}
static bool quick_allowed(const struct ep *s){
 return s->cfg.mode==EP_SYNC&&s->cfg.effect!=EP_SOLID&&can_rx(s)&&
        !(s->cfg.options&(EP_ECONOMY|EP_QUIET))&&!s->conserve&&y_may_start(s,Y_LOAD_RING);
}
static void acquire(struct ep *s){
 if(!s->sync_used&&quick_allowed(s)){
  s->sync_at=s->now;s->sync_wake=s->sync_used=true;
 }
}
static void apply(struct ep *s,const struct ep_config *c){
 bool carry=s->sync_wake;
 bool join=c->mode==EP_SYNC&&(s->cfg.mode!=EP_SYNC||s->cfg.effect!=c->effect);
 if(c->mode==EP_TEAM&&s->cfg.mode!=EP_TEAM)s->return_mode=s->cfg.mode==EP_SYNC?EP_SYNC:EP_BEACON;
 if(c->mode==EP_PAUSED&&s->cfg.mode!=EP_PAUSED)s->resume_mode=s->cfg.mode;
 if(c->mode==EP_PAUSED&&s->policy==EP_HAND&&s->resume_mode!=EP_SOLO)s->resume_mode=EP_RADAR;
 if(c->mode==EP_PAUSED||c->mode==EP_SOLO){
  s->actions=(s->actions&~(EP_W_LINK|EP_W_PEEK))|EP_W_CANCEL;
  s->reminding=false;
 }
 s->cfg=*c;s->pending=*c;reset_transient(s);s->actions|=EP_W_SAVE;
 if(carry&&quick_allowed(s))s->sync_wake=true;
 else if(join)acquire(s);
}
bool ep_configure(struct ep *s,const struct ep_config *c){
 if(!ep_valid_config(c))return false;
 if(s->connected){
  s->pending_solo=c->mode==EP_SOLO||(c->mode==EP_PAUSED&&(s->pending_solo||ep_solo_lock(s)));
  s->pending=*c;
 }else apply(s,c);
 return true;
}
void ep_link(struct ep *s,bool on){
 if(s->connected==on)return;
 s->connected=on;
 if(on){s->pending=s->cfg;s->pending_solo=ep_solo_lock(s);reset_transient(s);s->link_at=s->now;}
 else {
  struct ep_config c=s->pending;apply(s,&c);
  /* PAUSED may follow several edits in one session. Never resume discovery
   * by button if the owner last chose SOLO before pressing Pause. */
  if(c.mode==EP_PAUSED&&s->pending_solo)s->resume_mode=EP_SOLO;
 }
}
bool ep_restore(struct ep *s,unsigned i,const struct ep_record *r){
 if(!r||i>s->count||i>=EP_CAP||r->kind<EP_NEAR||r->kind>EP_TIMER)return false;
 if(r->kind<=EP_LIGHTHOUSE) {
   if(eq(r->peer,zero))return false;
   unsigned h=bucket(s,r->peer);
   if((s->map[h]&&s->map[h]!=i+1)||(i<s->count&&!eq(s->records[i].peer,r->peer)))return false;
   s->map[h]=(uint16_t)(i+1);
 } else if(i<s->count)return false;
 s->records[i]=*r;if(i==s->count)s->count++;
 return true;
}
/* Never replace a different encounter. Earlier tiers may use part of the
 * general space, but later tiers remain writable when that space is gone. */
unsigned ep_slots(unsigned policy,unsigned section,unsigned count){
 if(policy>EP_HAND||section>EP_PERSONAL)return 0;
 unsigned limit=EP_CAP;
 if(section!=EP_PERSONAL){
  if(policy==EP_HAND||(policy==EP_TOPICS&&section==EP_WALK))return 0;
  if(policy!=EP_ORDERED)limit-=section==EP_WALK?EP_KEEP_WALK:
                              section==EP_MATCHED?EP_KEEP_TOPIC:EP_KEEP_SHARED;
 }
 return count<limit?limit-count:0;
}
bool ep_automatic(const struct ep *s){
 return (s->cfg.options&EP_AUTO)&&ep_slots(s->policy,EP_SHARED,s->count)>0;
}
static unsigned section_of(const struct ep *s,uint8_t kind,uint8_t topic){
 if(kind==EP_NEAR)return topic?EP_MATCHED:EP_WALK;
 if(kind==EP_MARK||kind==EP_TIMER||(kind==EP_TOUCH&&s->armed))return EP_PERSONAL;
 return EP_SHARED;
}
static bool admit(struct ep *s,uint8_t kind,uint8_t topic){
 unsigned section=section_of(s,kind,topic);
 /* While inviting a touch the free row must survive the initial EP_NEAR.
  * A manual invitation holds it for 15 s, including across a timer expiry.
  * Automatic mode still lets the owner make a local mark or timer entry. */
 unsigned count=s->count;
 bool busy=kind!=EP_TOUCH&&count==EP_CAP-1&&
           (s->armed||(section!=EP_PERSONAL&&s->cfg.mode==EP_RADAR&&ep_automatic(s)));
 if(!busy&&ep_slots(s->policy,section,count))return true;
 s->held|=(uint8_t)(1u<<section);
 return false;
}
static bool record(struct ep *s,const uint8_t *peer,int db,uint8_t kind,uint8_t topic,uint8_t aux){
 if(s->io_fault||s->count>=EP_CAP)return false;
 if(kind!=EP_TOUCH&&!admit(s,kind,topic))return false;
 unsigned i=s->count;
 if(kind<=EP_LIGHTHOUSE) {
  unsigned h=bucket(s,peer);
  if(s->map[h]) {
   i=s->map[h]-1;
   if(kind!=EP_TOUCH||s->records[i].kind==EP_TOUCH)return false;
  }
 }
 if(kind==EP_TOUCH&&!admit(s,kind,topic))return false;
 struct ep_record r={.rssi=(int8_t)db,.kind=kind,.topic=topic,.aux=aux};
 memcpy(r.mine,s->id,6);memcpy(r.peer,peer,6);ep_put32(r.stamp,ep_time(s));
 if(s->store.put&&s->store.put(s->store.ctx,(uint16_t)i,&r)){
  s->io_fault=true;return false;
 }
 if(!ep_restore(s,i,&r))return false;
 /* An anchor, mark or timer can consume the final automatic slot while
  * targeting is in progress. Retract the offer and the target together. */
 if(kind!=EP_TOUCH&&!s->armed&&!s->confirmed&&(s->targeting||s->boosting)&&!ep_automatic(s))
  reset_touch(s);
 return true;
}
bool ep_commit(struct ep *s,uint32_t gen,unsigned count,uint32_t digest){
 if(!s->connected||gen!=s->generation||count!=s->count||digest!=ep_digest(s))return false;
 if(s->store.clear&&s->store.clear(s->store.ctx,gen+1))return false;
 s->generation++;s->count=0;s->held=0;memset(s->records,0,sizeof s->records);
 memset(s->map,0,sizeof s->map);s->io_fault=false;reset_touch(s);return true;
}
bool ep_solo_lock(const struct ep *s){
 return s->cfg.mode==EP_SOLO||(s->cfg.mode==EP_PAUSED&&s->resume_mode==EP_SOLO);
}
bool ep_hand_lock(const struct ep *s){
 return s->bound&&s->policy==EP_HAND&&(s->cfg.mode==EP_RADAR||
        (s->cfg.mode==EP_PAUSED&&s->resume_mode!=EP_SOLO));
}
static bool finishing(const struct ep *s){
 return s->confirmed&&alive(s->now,s->touched_at,EP_RECEIPT_MS);
}
unsigned ep_profile_id(const struct ep *s){
 if(s->asleep||s->connected||!s->bound||s->cfg.mode==EP_PAUSED||s->cfg.mode==EP_SOLO)return EP_OFF;
 switch(s->cfg.mode){
 case EP_RADAR:
  if(s->policy==EP_HAND&&(s->io_fault||(!s->armed&&!finishing(s))))return EP_OFF;
  if((s->count==EP_CAP&&!finishing(s))||s->io_fault)return EP_PASSIVE;
  if(s->boosting||s->armed)return EP_BURST;
  if(!s->conserve&&!(s->cfg.options&EP_ECONOMY))return EP_NORMAL;
  return s->stationary?EP_REST:EP_ECO;
 case EP_TEAM:return EP_SQUAD_RX;
 case EP_SYNC:
  if(s->cfg.effect==EP_SOLID)return EP_PASSIVE;
  return s->sync_wake&&quick_allowed(s)&&alive(s->now,s->sync_at,EP_SYNC_WAKE_MS)?EP_SYNC_WAKE:EP_SYNC_RX;
 default:return EP_PASSIVE;
 }
}
unsigned ep_advert_ms(const struct ep *s,unsigned role){
 /* A receipt keeps the existing PDU and expiry. The listener has already
  * returned to the ordinary duty cycle. Never prolong an armed window. */
 if((role==EP_NORMAL||role==EP_ECO||role==EP_REST)&&s->confirmed&&s->fast_reply&&
    s->cfg.mode==EP_RADAR&&ep_high_load(s)&&s->conserve<2&&
    alive(s->now,s->touched_at,EP_RECEIPT_MS))return ep_profiles[EP_BURST].adv;
 return role<=EP_SYNC_WAKE?ep_profiles[role].adv:0;
}
uint8_t ep_match(uint8_t a,uint8_t b){
 uint8_t common=(uint8_t)((a&(b>>4))|(b&(a>>4)));
 return (uint8_t)(common & (0u-common)); /* consistent choice on both peers */
}
static void buzz(struct ep *s,uint8_t pattern){
 if(!(s->cfg.options&EP_HAPTIC)||s->low||s->asleep)return;
 if(s->tone_used&&alive(s->now,s->last_tone,1000))return;
 s->tone=true;s->tone_at=s->last_tone=s->now;s->haptic=pattern;s->tone_used=true;
}
void ep_peek(struct ep *s,uint8_t band,uint8_t row,bool lead,bool dark,bool pulse){
 if(!band||band>EP_SPLIT||row>5||s->cfg.mode!=EP_SOLO||!can_rx(s)||!ep_high_load(s))return;
 s->peek_band=band;s->peek_row=row;s->peek_lead=lead;s->peek_dark=dark;s->peek_at=s->now;
 if(pulse)buzz(s,band);
}
void ep_cue(struct ep *s,uint8_t row,bool lead,bool dark,bool pulse){
 if(!row||row>5||!can_rx(s)||!ep_high_load(s)||s->cfg.mode==EP_PAUSED)return;
 s->peek_band=0;s->cue_at=s->now;s->cue_row=row;s->cue_lead=lead;s->cue_dark=dark;
 if(pulse)buzz(s,lead?1:2);
 s->cue_pulse=pulse&&s->tone&&s->tone_at==s->now;
}
static void ack(struct ep *s){s->feedback=true;s->feedback_at=s->now;}
void ep_arm(struct ep *s){
 if(!can_rx(s)||s->cfg.mode!=EP_RADAR||s->count>=EP_CAP||s->io_fault)return;
 reset_touch(s);s->armed=true;s->armed_at=s->now;ack(s);
}
void ep_locate(struct ep *s){
 if(s->bound&&!s->asleep){s->locating=true;s->locate_at=s->now;buzz(s,3);}
}
void ep_timer(struct ep *s,unsigned minutes){
 if(minutes>180)return;
 if(s->peek_band){s->peek_band=0;s->tone=false;}
 s->timer_ms=minutes*60000u;s->timer_at=s->now;s->timer_on=minutes>0;
 s->reminding=false;ack(s);
}
static void change_mode(struct ep *s,uint8_t m){
 struct ep_config c=s->cfg;c.mode=m;apply(s,&c);ack(s);
}
void ep_press(struct ep *s,unsigned b){
 if(s->asleep||s->connected)return;
 /* In solo and its paused state, only a deliberate long right press may
  * open a maintenance window. Long left can never turn the radio back on. */
 bool hand=ep_hand_lock(s);
 if(b==((ep_solo_lock(s)||hand)?EP_RIGHT_LONG:EP_RIGHT)){
  if(hand)reset_touch(s);
  s->actions=(s->actions&~EP_W_CANCEL)|EP_W_LINK;return;
 }
 if(!s->bound)return;
 uint8_t m=s->cfg.mode;
 if(b==EP_BOTH_LONG){
  change_mode(s,m==EP_PAUSED?s->resume_mode:EP_PAUSED);return;
 }
 if(hand&&b==EP_RIGHT){
  reset_touch(s);s->actions=(s->actions&~EP_W_LINK)|EP_W_CANCEL;ack(s);return;
 }
 if(m==EP_PAUSED){
  if(b==EP_LEFT_LONG)change_mode(s,EP_SOLO);
  return;
 }
 if(m==EP_SOLO){
  if(b==EP_LEFT)s->actions|=EP_W_PEEK|EP_W_CANCEL;
  else if(b==EP_DOUBLE){s->page^=1;s->actions|=EP_W_PAGE;}
  else if(b==EP_RIGHT_DOUBLE)ep_timer(s,s->timer_on?0:s->cfg.timer_min);
  return;
 }
 if(hand){
  /* One explicit invitation. Another tap cancels instead of extending it.
   * A long hold cannot silently return to a continuously visible mode. */
  if(b==EP_LEFT){
   s->actions=(s->actions&~EP_W_LINK)|EP_W_CANCEL;
   if(s->armed||s->confirmed){reset_touch(s);ack(s);}
   else ep_arm(s);
   return;
  }
  if(b==EP_LEFT_LONG)return;
 }
 if(b==EP_LEFT_LONG||b==EP_RIGHT_LONG){
  if(m==EP_TEAM)change_mode(s,s->return_mode);
  else if(b==EP_LEFT_LONG)change_mode(s,m==EP_SYNC?EP_BEACON:EP_SYNC);
  else change_mode(s,m==EP_RADAR?EP_BEACON:EP_RADAR);
 }else if(b==EP_LEFT){
  if(m==EP_SYNC){
   struct ep_config next=s->cfg;next.effect=(next.effect+1)%3;
   s->phase=0;apply(s,&next);ack(s);
  }
  else if(m==EP_RADAR)ep_arm(s);
  else if(m==EP_TEAM)ep_send(s,EP_CALL);
  else{s->page^=1;s->actions|=EP_W_PAGE;ack(s);}
 }else if(b==EP_BOTH){
  if(m==EP_TEAM)ep_send(s,EP_PHOTO);
  else if(!s->book&&record(s,zero,0,EP_MARK,0,s->page)){s->book=true;s->book_at=s->now;buzz(s,1);ack(s);}
 }else if(b==EP_DOUBLE){
  if(m==EP_TEAM)ep_send(s,EP_READY);
  else{s->page^=1;s->actions|=EP_W_PAGE;ack(s);}
 }else if(b==EP_RIGHT_DOUBLE){
  if(m==EP_TEAM)ep_send(s,EP_WAIT);else ep_timer(s,s->timer_on?0:s->cfg.timer_min);
 }
}
bool ep_high_load(const struct ep *s){
 return !s->restricted&&!s->asleep&&!s->low&&s->battery>3520&&s->battery<=4280;
}
void ep_battery(struct ep *s,unsigned mv,bool usb){
 /* A simple voltage/plug reading cannot establish an attached pack. */
 ep_supply(s,mv,usb,!usb);
}
void ep_supply(struct ep *s,unsigned mv,bool usb,bool pack_qualified){
 s->usb=usb;
 if(mv>4600)mv=0;
 s->battery=(uint16_t)mv;
 s->restricted=(usb&&!pack_qualified)||mv>4280||mv<2400;
 if(mv<=3520||s->restricted)s->low=true;else if(mv>=3650)s->low=false;
 if(s->sync_wake&&!quick_allowed(s))s->sync_wake=false;
 if(s->low){s->tone=false;s->forwarding=s->fast_reply=false;s->cue_row=s->peek_band=0;}
 if(usb){s->asleep=false;s->low_count=0;return;}
 if(mv<=3380){if(s->low_count<3)++s->low_count;}else s->low_count=0;
 if(s->low_count>=3||mv<3160){s->asleep=true;reset_transient(s);}
}

static bool intent(const struct ep *s){
 return ep_automatic(s)||s->armed||s->confirmed;
}
static bool repeated(struct ep *s,unsigned cmd,unsigned id){
 for(size_t i=0;i<sizeof s->recent/sizeof s->recent[0];++i) {
  const struct ep_recent *r=&s->recent[i];
  if(r->cmd==cmd&&r->id==id&&alive(s->now,r->when,30000))return true;
 }
 s->recent[s->relay_pos]=(struct ep_recent){s->now,(uint16_t)id,(uint8_t)cmd};
 s->relay_pos=(s->relay_pos+1)%12;return false;
}
static void show_signal(struct ep *s,unsigned cmd,uint16_t id,uint8_t ttl,unsigned delay,bool origin){
 const uint32_t now=s->now;
 if(!origin){
  if(!s->relay_allowance|| (s->message_visible&&alive(now,s->signal_at,2000)))return;
  if(s->message_visible&&s->msg.cmd==EP_PHOTO)return;
  s->relay_allowance--;
 }
 s->last_cmd=(uint8_t)cmd;s->message_visible=true;s->signal_at=now;
 /* Never propagate the display correction on air. A relay still consumes
  * a slot every hop. Only the local photo cue adds back the slots spent. */
 unsigned correction=cmd==EP_PHOTO?(3u-ttl)*100u:0;
 s->msg=(struct ep_msg){now+delay+correction,now+delay,id,(uint8_t)cmd,ttl};
 s->forwarding=origin||((s->cfg.options&EP_RELAY)&&s->conserve<2&&!s->low&&ttl>0);
 s->msg_at=now;
 buzz(s,cmd==EP_READY?1:2);
}
static bool send_for(struct ep *s,unsigned cmd,unsigned delay){
 if(!can_rx(s)||s->cfg.mode!=EP_TEAM||cmd<EP_CALL||cmd>EP_WAIT)return false;
 if(s->message_visible&&alive(s->now,s->signal_at,2000))return false;
 uint16_t id=(uint16_t)(++s->counter+rank_of(s->id)+(uint16_t)s->now);
 (void)repeated(s,cmd,id);
 show_signal(s,cmd,id,3,delay,true);return true;
}
bool ep_send(struct ep *s,unsigned cmd){
 return send_for(s,cmd,EP_COUNTDOWN_MS);
}
bool ep_countdown(struct ep *s,uint32_t request_ms){
 unsigned elapsed=s->now-request_ms;
 if(elapsed>EP_DISCONNECT_MS||!ep_high_load(s))return false;
 return send_for(s,EP_PHOTO,EP_COUNTDOWN_MS-elapsed);
}
static void emit_beat(const struct ep *s,uint8_t p[EP_LEN],uint32_t elapsed){
 /* At a regular foreground cadence, a random on-air instant sees a payload
  * about half a refresh old. Use the estimated period plus a small host
  * allowance. Never extrapolate through a pause, stall or first packet. */
 int trim=0;
 if(elapsed>=EP_SYNC_REFRESH_MS&&elapsed<=96u)
  trim=(int)((elapsed+2u)/2u)-(int)SYNC_AIR_MS;
 uint16_t plan=s->cfg.effect==EP_SOLID?0:phase_of(s->phase+s->phase_debt+trim);
 p[8]=s->cfg.effect;ep_put16(p+9,plan);ep_put16(p+11,s->leader);
 if(!s->sync_hops||s->cfg.effect>EP_BREATHE)return;
 /* Keep origin packets readable by 1.9. A relay advertises the age of its
  * last origin sample, rounded UP with one controller hold allowance.
  * Occasionally send a legacy relay for older listeners. New receivers
  * never renew a reference from a legacy relay. */
 uint32_t ticks=(s->now-s->last_sync+80u+SYNC_SLOT_MS-1u)/SYNC_SLOT_MS;
 if(s->sync_hops>4||ticks*SYNC_SLOT_MS>=EP_SYNC_LIFE_MS||
    s->now%SYNC_ROUND_MS<SYNC_COMPAT_MS)return;
 p[8]=(uint8_t)(0x80u|(ticks<<1)|s->cfg.effect);
 ep_put16(p+9,(uint16_t)(plan|((s->sync_hops-1u)<<11)|(s->sync_tag<<13)));
}
bool ep_make(const struct ep *s,uint8_t p[EP_LEN]){
 return ep_make_after(s,p,0);
}
bool ep_make_after(const struct ep *s,uint8_t p[EP_LEN],uint32_t elapsed){
 if(ep_profile_id(s)==EP_OFF||eq(s->id,zero))return false;
 uint8_t m=s->cfg.mode;
 if(m==EP_RADAR&&ep_profile_id(s)==EP_PASSIVE)m=EP_BEACON;
 memset(p,0,EP_LEN);p[0]=(uint8_t)(EP_VERSION<<4|m);memcpy(p+1,s->id,6);
 if(!(s->cfg.options&EP_PRIVATE)&&m!=EP_TEAM)p[7]=s->cfg.topics;
 switch(m){
 case EP_RADAR:
  if(!intent(s))break;
  p[8]=(uint8_t)(1u|(s->targeting<<1)|(s->confirmed<<2));
  if(s->targeting)ep_put32(p+9,ep_crc(0,s->candidate,6));
  break;
 case EP_SYNC:
  emit_beat(s,p,elapsed);break;
 case EP_TEAM:
  ep_put16(p+7,s->cfg.team);
  if(s->forwarding&&!due(s->now,s->msg.until)&&s->msg.ttl){
   p[9]=(uint8_t)((s->msg.ttl<<4)|s->msg.cmd);ep_put16(p+10,s->msg.id);
   p[12]=(uint8_t)((s->msg.until-s->now)/100);
   if(!p[12])p[9]=0;
  }
  break;
 case EP_ANCHOR:
  p[7]=0;ep_put16(p+8,s->cfg.anchor);break;
 default:break;
 }
 return true;
}
static void align(struct ep *s,const uint8_t *p,uint32_t queue){
 if(s->cfg.effect>EP_BREATHE)return;
 uint32_t sender=identifier(p+1),root=ep_get16(p+11),age=queue;
 uint16_t phase=ep_get16(p+9);
 unsigned distance=1;
 if(p[8]&0x80u){
  unsigned slots=(p[8]>>1)&63u,from=1u+((phase>>11)&3u);
  if((p[8]&1u)!=s->cfg.effect||slots<from)return;
  age+=slots*SYNC_SLOT_MS;
  root|=(uint32_t)(phase>>13)<<16;
  if(age>=EP_SYNC_LIFE_MS||!lower(root,sender))return;
  phase&=0x7ffu;distance=1u+from;
 }else{
  if(p[8]!=s->cfg.effect||phase>=EP_BEAT_MS||root>(uint16_t)sender)return;
  if(root!=(uint16_t)sender){
   /* Older relay without age: phase-only steering, no adoption or extension. */
   if(root<s->leader&&!s->sync_hops)
    s->phase_debt=(int16_t)arc((int)phase+(int)queue+(int)SYNC_AIR_MS-s->phase);
   return;
  }
  root=sender;
 }
 uint32_t current=ref_key(s);
 bool same=root==current;
 if(phase>=EP_BEAT_MS)return;
 if(!same&&!lower(root,current)){
  /* On first contact while joining, borrow the existing phase even if we
   * will lead. Do this at most once. Borrow no rank or lifetime. This also
   * helps when the first usable link is in the opposite direction. */
  if(s->sync_wake&&!s->sync_met&&!s->sync_hops){
   s->phase_debt=(int16_t)arc((int)phase+(int)queue+(int)SYNC_AIR_MS-s->phase);
   s->sync_met=true;
  }
  return;
 }
 s->sync_met=true;
 if(same){
  uint32_t previous=s->now-s->last_sync;
  if(!s->sync_hops||previous<=age||(distance>s->sync_hops&&previous<1500u))return;
 }
 /* A phase is stamped when the sender prepares *this* PDU, even on a relay.
  * Only the freshness proof accumulates age. Never add it to the phase. */
 int diff=arc((int)phase+(int)queue+(int)SYNC_AIR_MS-s->phase);
 int innovation=arc(diff-s->phase_debt);
 if(same&&innovation>=-180&&innovation<=180)diff=arc(s->phase_debt+innovation/4);
 s->phase_debt=(int16_t)diff;
 s->leader=(uint16_t)root;s->sync_tag=(uint8_t)(root>>16);
 s->sync_hops=(uint8_t)distance;s->last_sync=s->now-age;
}
static void team_rx(struct ep *s,const uint8_t *p,int db,uint32_t age){
 if(ep_get16(p+7)!=s->cfg.team)return;
 if(!s->team_rx||!alive(s->now,s->team_seen,3500))s->filtered=(int8_t)db;
 else s->filtered=(int8_t)((s->filtered*3+db)/4);
 s->trend=s->filtered>=-49?4:s->filtered>=-63?3:s->filtered>=-76?2:1;
 s->team_seen=s->now-age;s->team_rx=true;s->guard_armed=true;s->guard_state=1;
 if(record(s,p+1,db,EP_SQUAD,0,0))buzz(s,1);
 unsigned cmd=p[9]&15,ttl=p[9]>>4;
 unsigned id=ep_get16(p+10);
 unsigned lifetime=p[12]*100u;
 /* A received command cannot outlive its maximum original eight seconds.
  * Debit foreground queue delay before spending a 100 ms relay slot. */
 if(cmd>=EP_CALL&&cmd<=EP_WAIT&&ttl>=1&&ttl<=3&&p[12]<=77u+ttl&&
    lifetime>age+100u&&!repeated(s,cmd,id))
  show_signal(s,cmd,(uint16_t)id,(uint8_t)(ttl-1),lifetime-age-100u,false);
}
static void contest(struct ep *s,const uint8_t *p,int db){
 const uint8_t *id=p+1;
 if(!intent(s)||s->confirmed||s->count>=EP_CAP||s->io_fault||db< -56)return;
 if((p[8]&1)==0)return;
 unsigned old=s->map[bucket(s,id)];
 if(old&&s->records[old-1].kind==EP_TOUCH)return;
 if(!s->armed&&!s->boosting&&(!s->boost_used||!alive(s->now,s->last_boost,45000))){
  s->boosting=s->boost_used=true;s->boost_at=s->last_boost=s->now;
 }
 struct ep_slot *slot=NULL,*oldest=&s->close[0];
 for(unsigned i=0;i<8;i++){
  struct ep_slot *x=&s->close[i];
  if(!x->hits||!alive(s->now,x->last,1800))x->hits=0;
  if(!x->hits||s->now-x->last>s->now-oldest->last)oldest=x;
  if(x->hits&&eq(x->id,id))slot=x;
 }
 if(!slot){slot=oldest;slot->hits=0;memcpy(slot->id,id,6);}
 if(slot->hits&&alive(s->now,slot->last,55))return;
 slot->db=(int8_t)(slot->hits?(slot->db*2+db)/3:db);
 slot->last=s->now;if(slot->hits<255)slot->hits++;
 struct ep_slot *best=NULL;int second=-128;
 for(unsigned i=0;i<8;i++){
  struct ep_slot *x=&s->close[i];if(!x->hits)continue;
  if(!best||x->db>best->db){if(best)second=best->db;best=x;}
  else if(x->db>second)second=x->db;
 }
 if(!best||best->db< -48||best->db-second<8){
   s->targeting=false;s->touch_count=0;s->peer_ack=0;return;
 }
 if(best!=slot||slot->hits<2)return;
 if(!s->targeting||!eq(s->candidate,id)||!alive(s->now,s->target_at,1800)){
   memcpy(s->candidate,id,6);s->targeting=true;s->near_at=s->now;
   s->peer_ack=0;s->touch_count=0;
 }
 s->target_at=s->now;
 if(s->touch_count<255)s->touch_count++;
 if((p[8]&2)&&ep_get32(p+9)==ep_crc(0,s->id,6)){
  if(s->peer_ack<255)s->peer_ack++;
 }else s->peer_ack=0;
 if(s->peer_ack>=2&&s->touch_count>=5&&s->now-s->near_at>=5000){
  uint8_t t=(s->cfg.options&EP_PRIVATE)?0:ep_match(s->cfg.topics,p[7]);
  if(record(s,id,db,EP_TOUCH,t,0)){
   s->confirmed=true;s->touched_at=s->now;s->fast_reply=ep_high_load(s)&&s->conserve<2;
   s->boosting=s->armed=s->alert=false;memcpy(s->partner,id,6);buzz(s,3);
  }
 }
}
bool ep_receive(struct ep *s,const uint8_t *p,size_t n,int db){
 return ep_receive_at(s,p,n,db,s->now);
}
bool ep_receive_at(struct ep *s,const uint8_t *p,size_t n,int db,uint32_t captured_ms){
 uint32_t age=s->now-captured_ms;
 if(age>EP_QUEUE_MS)return false;
 if(s->cfg.mode==EP_SOLO||s->cfg.mode==EP_PAUSED||!can_rx(s)||!p||n!=EP_LEN||p[0]>>4!=EP_VERSION||db< -100||db>10)return false;
 unsigned m=p[0]&15;
 if(m==0||m>EP_ANCHOR||eq(p+1,zero)||eq(p+1,s->id))return false;
 if(m==EP_TEAM||s->cfg.mode==EP_TEAM){
  if(m!=EP_TEAM||s->cfg.mode!=EP_TEAM||ep_get16(p+7)!=s->cfg.team)return false;
  team_rx(s,p,db,age);return true;
 }
 if(s->cfg.mode==EP_SYNC&&m==EP_SYNC){align(s,p,age);return true;}
 if(s->cfg.mode!=EP_RADAR||s->io_fault)return false;
 if(s->policy==EP_HAND){
  if(m!=EP_RADAR||(!s->armed&&!finishing(s))||s->now-s->armed_at<age)return false;
  if(s->confirmed&&!eq(p+1,s->partner))return false;
 }
 /* A full ledger cannot accept a new visitor. Let the last partner finish. */
 if(s->count==EP_CAP&&(!finishing(s)||m!=EP_RADAR||!eq(p+1,s->partner)))return false;
 if(m==EP_ANCHOR){
  if(!ep_get16(p+8))return false;
  if(record(s,p+1,db,EP_LIGHTHOUSE,p[8],p[9])){ack(s);buzz(s,2);}
  return true;
 }
 uint8_t t=(s->cfg.options&EP_PRIVATE)?0:ep_match(s->cfg.topics,p[7]);
 if(record(s,p+1,db,EP_NEAR,t,0)){
  if(!s->event_seen||!alive(s->now,s->last_alert,45000)){
   s->alert=true;s->alert_at=s->last_alert=s->now;s->event_seen=1;s->topic=t;
   s->alert_repeats=0;buzz(s,t?2:1);
  }else{
   if(s->alert_repeats<255)s->alert_repeats++;
   if(t&&!s->topic){s->topic=t;buzz(s,2);}
  }
 }
 if(m==EP_RADAR){
  contest(s,p,db);
  /* Visual evidence only. An RF echo cannot grant a local touch or a
   * friendship, replace server reconciliation, or extend any timeout. */
  if(s->confirmed&&!s->echoed&&db>=-56&&p[8]==7&&eq(p+1,s->partner)&&
     ep_get32(p+9)==ep_crc(0,s->id,6))s->echoed=true;
 }
 return true;
}
void ep_tick(struct ep *s,uint32_t now){
 uint32_t dt=now-s->now;s->last=s->now;s->now=now;
 advance_phase(s,dt);
 if(s->sync_wake&&(!quick_allowed(s)||!alive(now,s->sync_at,EP_SYNC_WAKE_MS)))s->sync_wake=false;
 if(s->sync_used&&!alive(now,s->sync_at,EP_SYNC_COOL_MS))s->sync_used=false;
 if(now-s->wall_ms>=3600000u){
  if(s->valid_time)s->wall+=(now-s->wall_ms)/1000;
  s->wall_ms=now-(now-s->wall_ms)%1000;
 }
 if(s->confirmed&&!alive(now,s->touched_at,EP_RECEIPT_MS))reset_touch(s);
 if(s->fast_reply&&(!ep_high_load(s)||s->conserve>=2))s->fast_reply=false;
 if(!s->confirmed&&s->targeting&&!alive(now,s->target_at,1800))s->targeting=false;
 if(s->armed&&!s->confirmed&&!alive(now,s->armed_at,15000))reset_touch(s);
 if(s->boosting&&!alive(now,s->boost_at,15000))s->boosting=false;
 if(s->alert&&!alive(now,s->alert_at,30000))s->alert=false;
 if(s->cue_row&&!alive(now,s->cue_at,EP_CUE_MS))s->cue_row=0;
 if(s->tone&&!alive(now,s->tone_at,700))s->tone=false;
 if(s->tone_used&&!alive(now,s->last_tone,1000))s->tone_used=false;
 if(s->peek_band&&!alive(now,s->peek_at,EP_PEEK_MS))s->peek_band=0;
 if(s->feedback&&!alive(now,s->feedback_at,300))s->feedback=false;
 if(s->book&&!alive(now,s->book_at,2000))s->book=false;
 if(s->locating&&!alive(now,s->locate_at,10000))s->locating=false;
 if(s->timer_on&&!alive(now,s->timer_at,s->timer_ms)){
  s->timer_on=false;s->peek_band=0;s->feature_at=now;
  s->reminding=s->cfg.mode!=EP_PAUSED;
  if(s->reminding)buzz(s,3);
  if(s->reminding&&s->cfg.mode!=EP_SOLO&&!s->connected&&s->bound&&!s->asleep)record(s,zero,0,EP_TIMER,0,(uint8_t)(s->timer_ms/60000u));
 }
 if(s->reminding&&!alive(now,s->feature_at,8000))s->reminding=false;
 if(s->team_rx&&!alive(now,s->team_seen,4000))s->trend=0;
 if(s->cfg.mode==EP_TEAM&&s->guard_armed&&(s->cfg.options&EP_GUARD)&&
    !alive(now,s->team_seen,45000)){
  s->guard_armed=false;s->guard_state=2;buzz(s,3);
 }
 if(s->forwarding&&due(now,s->msg.until))s->forwarding=false;
 if(s->message_visible&&due(now,s->msg.due+EP_PICTURE_MS))s->message_visible=false;
 if(!alive(now,s->relay_start,60000)){s->relay_allowance=4;s->relay_start=now;}
}
