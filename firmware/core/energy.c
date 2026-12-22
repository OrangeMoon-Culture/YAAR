/* Optional, reversible fair-day power policy. Time and power safety never depend on
 * the estimate. All deadlines in the 16-byte RV-3032 RAM are absolute UTC seconds. */
#include "energy.h"
#include <string.h>
#define MINUTE 60000u
static uint16_t cap(uint32_t n){return n>65535u?65535u:(uint16_t)n;}
static bool valid_target(uint32_t at,uint32_t target,unsigned reserve){
 return at>=Y_EPOCH_MIN&&target<Y_EPOCH_LIMIT&&target>at&&target-at<=86400u&&
        reserve>=10&&reserve<=50;
}
static void normal(struct y_energy *m,struct ep *s){
 m->above=m->below=s->conserve=0;
}
static void clear_goal(struct y_energy *m,struct ep *s){
 m->target=m->reserve=0;m->goal_restored=false;normal(m,s);
}
static uint32_t seal(const uint8_t *p,const uint8_t *salt){
 return ep_crc(ep_crc(0,salt,16),p,12);
}
static int invalidate(struct y_energy *m){
 uint8_t zero=0;
 m->stored=false;
 return !m->bus.write||m->bus.write(m->bus.ctx,Y_RTC,0x40,&zero,1)?-1:0;
}
static void restore(struct y_energy *m,struct ep *s,const uint8_t *salt){
 uint8_t b[Y_RAM_SIZE];
 if(y_clock_load(&m->bus,b)||b[0]!='Y'||b[1]!=1||ep_get32(b+12)!=seal(b,salt))return;
 uint32_t now=ep_time(s),target=ep_get32(b+4),due=ep_get32(b+8);
 if(valid_target(now,target,b[2])){
  m->target=target;m->reserve=b[2];m->goal_restored=true;
 }
 if(b[3]&&b[3]<=180&&due>now&&due<Y_EPOCH_LIMIT&&due-now<=b[3]*60u){
  m->timer_due=due;s->timer_on=m->timer_restored=true;
  m->timer_ms=s->timer_ms=b[3]*MINUTE;
  m->timer_at=s->timer_at=s->now-(s->timer_ms-(due-now)*1000u);
 }
 m->stored=m->timer_restored||m->goal_restored;
 if((target&&!m->goal_restored)||(due&&!m->timer_restored))m->dirty=true;
}
static void checkpoint(struct y_energy *m,struct ep *s,const uint8_t *salt,bool force){
 uint32_t now=ep_time(s);
 if(m->target&&(!s->bound||!valid_target(now,m->target,m->reserve))){
  clear_goal(m,s);force=true;
 }
 if(s->timer_on&&(s->timer_at!=m->timer_at||s->timer_ms!=m->timer_ms||
                  (!m->timer_due&&now)||force)){
  if(m->timer_at!=s->timer_at||m->timer_ms!=s->timer_ms)m->timer_restored=false;
  m->timer_at=s->timer_at;m->timer_ms=s->timer_ms;
  uint32_t elapsed=s->now-s->timer_at;
  m->timer_due=now&&elapsed<s->timer_ms?now+(s->timer_ms-elapsed+999u)/1000u:0;
  force=true;
 }else if(!s->timer_on&&m->timer_ms){
  m->timer_due=m->timer_ms=0;m->timer_restored=false;force=true;
 }
 if(force){m->dirty=true;m->stored=false;}
 if(!m->dirty||!m->backup||!s->bound||(!force&&s->now-m->attempt<MINUTE))return;
 m->attempt=s->now;
 /* An interruption after invalidation leaves either a full CRC-checked version
  * or no usable version. No battery, log or session data is written here. */
 if(invalidate(m))return;
 if(m->target||m->timer_due){
  uint8_t b[Y_RAM_SIZE]={'Y',1,m->reserve,(uint8_t)(m->timer_ms/MINUTE)};
  ep_put32(b+4,m->target);ep_put32(b+8,m->timer_due);ep_put32(b+12,seal(b,salt));
  uint8_t check[Y_RAM_SIZE];
  b[0]=0;
  if(y_clock_store(&m->bus,b))return;
  /* Commit the magic last. A prefix including only the old magic and version
   * must never re-enable the previous plan after a torn burst. */
  b[0]='Y';
  if(m->bus.write(m->bus.ctx,Y_RTC,0x40,b,1)||y_clock_load(&m->bus,check)||memcmp(b,check,sizeof b))return;
  m->stored=true;
 }
 m->dirty=false;
}
static void inspect(struct y_energy *m,struct ep *s,bool boot){
 m->inspected=s->now;
 bool was=m->backup;
 int code=y_clock_read(&m->bus,&m->clock);
 m->rtc=code>=0;
 m->backup=code==0;
 if(m->backup){
  uint32_t a=ep_time(s),b=m->clock.epoch;
  unsigned delta=a>b?a-b:b-a;
  if(!boot&&(!a||delta>3))m->clock_conflict=true;
  if(m->clock_conflict)m->backup=false;
  else if(boot||delta>1)ep_clock(s,b);
 }
 if(!m->backup){
  m->stored=false;
  if(was){
   m->dirty=true;
   if(m->rtc)(void)invalidate(m);
  }
 }
}
static void clear_history(struct y_energy *m,unsigned why){
 m->reason=(uint8_t)why;m->lower=m->upper=m->observed=m->reported=0;
 m->count=m->above=m->below=0;
 if(why!=Y_PLUGGED){m->usb_count=0;m->flow=Y_FLOW_NONE;}
}
/* Never infer battery current from CHG_N or CC. The fuel gauge is model-based,
 * and CRATE and SOC are correlated. Look for sustained, consistent movement. */
static void cable_flow(struct y_energy *m,uint32_t now){
 const struct y_gauge *g=&m->gauge;
 clear_history(m,Y_PLUGGED);
 if(g->hibernate||g->rate_208>500||g->rate_208< -500){
  m->usb_count=0;m->flow=Y_FLOW_NONE;return;
 }
 if(m->usb_count){
  const struct y_sample *last=&m->history[m->usb_count-1];
  uint32_t dt=now-last->when;
  int delta=(int)g->percent_256-last->soc;
  if(dt<50000u||dt>95000u||delta>512||delta< -512)m->usb_count=0;
 }
 if(m->usb_count==5){
  for(unsigned i=1;i<5;i++)m->history[i-1]=m->history[i];
  m->usb_count--;
 }
 m->history[m->usb_count++]=(struct y_sample){now,g->percent_256,g->rate_208};
 m->flow=Y_OBSERVING;
 if(m->usb_count<5)return;
 int net=(int)g->percent_256-m->history[0].soc;
 unsigned up=0,down=0,flat=0;
 for(unsigned i=1;i<5;i++){
  int step=(int)m->history[i].soc-m->history[i-1].soc,rate=m->history[i].rate;
  up+=step>0&&rate>=3;
  down+=step<0&&rate<=-3;
  flat+=step> -8&&step<8&&rate> -3&&rate<3;
 }
 m->flow=Y_DISAGREE;
 if(net<=-32&&down>=3&&g->rate_208<=-3&&g->percent_256<=m->history[3].soc){
  m->flow=Y_DRAINING;
  m->usb_hold=true; /* Don't hunt between brightness levels after recovery. */
 }else if(net>=32&&up>=3&&g->rate_208>=3&&g->percent_256>=m->history[3].soc)m->flow=Y_RISING;
 else if(net> -32&&net<32&&flat==4)m->flow=Y_FLAT;
}
static void history(struct y_energy *m,uint32_t now){
 const struct y_gauge *g=&m->gauge;
 unsigned why=Y_WARMING;
 if(m->count){
  const struct y_sample *last=&m->history[m->count-1];
  /* Reset on a gap, a >2 point step per sample, or an unsolicited rise >1/4 pt. */
  if(now-last->when>95000u||g->percent_256>last->soc+64u||last->soc>g->percent_256+512u){
   why=Y_JUMP;clear_history(m,why);
  }
 }
 if(m->count==Y_HISTORY){
  for(unsigned i=1;i<Y_HISTORY;i++)m->history[i-1]=m->history[i];
  m->count--;
 }
 m->history[m->count++]=(struct y_sample){now,g->percent_256,g->rate_208};
 m->reason=(uint8_t)why;
 if(m->count<Y_HISTORY)return;
 unsigned elapsed=now-m->history[0].when,soc=m->history[0].soc;
 int32_t reported=0;
 for(unsigned i=1;i<Y_HISTORY;i++)reported-=m->history[i].rate;
 m->observed=soc>g->percent_256?
   cap((uint32_t)((uint64_t)(soc-g->percent_256)*360000000u/(256u*elapsed))):0;
 m->reported=reported>0?cap((uint32_t)reported*208u/((Y_HISTORY-1u)*10u)):0;
 m->lower=m->upper=0;
 unsigned lo=m->observed<m->reported?m->observed:m->reported;
 unsigned hi=m->observed+m->reported-lo;
 /* Both estimates share a gauge and are correlated. This is a scenario range,
  * not a confidence interval or a runtime guarantee. */
 if(hi<30)m->reason=Y_TOO_SLOW;
 else if(lo<30||hi>2u*lo||hi>10000||g->rate_208>0)m->reason=Y_UNSTEADY;
 else{
  m->reason=Y_TREND_OK;m->lower=(uint16_t)(lo*3/4);m->upper=(uint16_t)((hi*5+3)/4);
 }
}
static uint32_t usable(const struct y_energy *m){
 unsigned soc=m->gauge.percent_256*100u/256u,floor=m->reserve*100u;
 return soc>floor?soc-floor:0;
}
static uint16_t budget(const struct y_energy *m,const struct ep *s){
 uint32_t now=ep_time(s);
 if(!m->meter||!m->gauge.matched||!valid_target(now,m->target,m->reserve))return 0;
 return cap(usable(m)*3600u/(m->target-now));
}
static void decide(struct y_energy *m,struct ep *s,bool sample){
 if(!m->target||!m->meter||!m->gauge.matched||s->usb||s->restricted||s->asleep){
  normal(m,s);return;
 }
 if(!usable(m)||(s->conserve==Y_RESERVE&&usable(m)<200)){
  normal(m,s);s->conserve=Y_RESERVE;return;
 }
 if(s->conserve==Y_RESERVE)normal(m,s);
 if(!sample)return;
 if(m->reason!=Y_TREND_OK){normal(m,s);return;}
 unsigned allowance=budget(m,s);
 if(m->upper>allowance){
  m->below=0;
  if(m->above<2)m->above++;
  if(m->above>=2)s->conserve=Y_BALANCE;
 }else if(m->upper*4u<allowance*3u){
  m->above=0;
  if(m->below<3)m->below++;
  if(m->below>=3)s->conserve=Y_UNCHANGED;
 }else m->above=m->below=0;
}
void y_energy_poll(struct y_energy *m,struct ep *s,const uint8_t salt[16]){
 bool pause=s->asleep||s->restricted;
 if(!s->usb)m->usb_hold=false;
 if(pause!=m->paused||m->on_usb!=s->usb){
  m->paused=pause;m->on_usb=s->usb;
  m->measured=s->now-MINUTE;
  clear_history(m,Y_WARMING);
 }
 if(!s->asleep){
  if(s->now-m->inspected>=MINUTE)inspect(m,s,false);
  checkpoint(m,s,salt,false);
 }
 if(pause){
  m->meter=false;clear_history(m,Y_LOCKED);normal(m,s);return;
 }
 if(s->now-m->measured<MINUTE){
  /* A faster ADC or low voltage event can veto an earlier plausible gauge
   * sample immediately. Only a new simultaneous sample may restore trust. */
  if(m->meter&&m->gauge.matched&&(m->gauge.mv+160u<s->battery||s->battery+160u<m->gauge.mv)){
   m->gauge.matched=false;clear_history(m,Y_MISMATCH);normal(m,s);
  }else if(m->meter&&!s->usb&&s->low&&m->reason!=Y_LOW_SUPPLY){
   clear_history(m,Y_LOW_SUPPLY);decide(m,s,true);
  }
  return;
 }
 m->measured=s->now;
 m->meter=y_gauge_read(&m->bus,s->battery,&m->gauge)==0;
 if(!m->meter)clear_history(m,Y_NO_METER);
 else if(!m->gauge.matched)clear_history(m,Y_MISMATCH);
 else if(s->usb)cable_flow(m,s->now);
 else if(s->low)clear_history(m,Y_LOW_SUPPLY);
 else history(m,s->now);
 decide(m,s,true);
}
void y_energy_start(struct y_energy *m,struct ep *s,struct y_bus bus,const uint8_t salt[16],bool simulated){
 memset(m,0,sizeof *m);m->bus=bus;m->simulated=simulated;s->conserve=0;
 inspect(m,s,true);
 if(s->bound&&m->backup)restore(m,s,salt);
 m->attempt=m->measured=s->now-MINUTE;
 y_energy_poll(m,s,salt);
}
void y_energy_sync(struct y_energy *m,struct ep *s,const uint8_t salt[16],uint32_t epoch){
 if(epoch<Y_EPOCH_MIN||epoch>=Y_EPOCH_LIMIT)return;
 ep_clock(s,epoch);
 /* Never let a newly set clock revive RAM belonging to an earlier clock. */
 struct y_instant check;
 int result=y_clock_read(&m->bus,&check);
 unsigned delta=epoch>check.epoch?epoch-check.epoch:check.epoch-epoch;
 bool set=result||delta>1||m->clock_conflict;
 if(set){
  if(invalidate(m)||y_clock_set(&m->bus,epoch)){
   m->backup=false;m->clock_conflict=true;m->rtc=result>=0;m->clock=check;
  }else{
   m->clock_conflict=false;inspect(m,s,false);
  }
 }else{
  m->clock=check;m->rtc=m->backup=true;m->inspected=s->now;
 }
 checkpoint(m,s,salt,set||s->timer_on||(!m->stored&&m->target));
 decide(m,s,false);
}
bool y_energy_goal(struct y_energy *m,struct ep *s,const uint8_t salt[16],uint32_t target,unsigned reserve){
 uint32_t now=ep_time(s);
 if(!s->bound||((target||reserve)&&(!valid_target(now,target,reserve)||target-now<300u)))return false;
 clear_goal(m,s);
 m->target=target;m->reserve=(uint8_t)reserve;
 checkpoint(m,s,salt,true);
 decide(m,s,true);
 return true;
}
void y_energy_forget(struct y_energy *m,struct ep *s){
 clear_goal(m,s);ep_timer(s,0);(void)invalidate(m);
 m->timer_ms=m->timer_due=0;m->timer_restored=m->dirty=false;
}
void y_energy_health(const struct y_energy *m,const struct ep *s,uint8_t b[Y_HEALTH_LEN]){
 const struct y_gauge *g=&m->gauge;
 memset(b,0,Y_HEALTH_LEN);b[0]=1;
 b[1]=m->rtc|(m->backup<<1)|((m->rtc&&m->clock.temperature)<<2)|(m->meter<<3)|
      ((m->meter&&g->matched)<<4)|((m->meter&&g->hibernate)<<5)|
      ((m->meter&&m->reason==Y_TREND_OK)<<6)|(m->stored<<7);
 b[2]=s->conserve;
 b[3]=s->restricted|(m->simulated<<1)|(m->goal_restored<<2)|(m->timer_restored<<3)|
      (m->clock_conflict<<4)|(s->usb<<5)|(m->dirty<<6);
 if(m->meter){
  ep_put16(b+4,g->mv);ep_put16(b+6,g->percent_256);ep_put16(b+8,(uint16_t)g->rate_208);
 }
 b[10]=(uint8_t)m->clock.board_c;b[11]=m->clock.flags;
 ep_put32(b+12,m->target);ep_put16(b+16,m->lower);ep_put16(b+18,m->upper);
 ep_put16(b+20,cap((s->now-m->measured)/1000u));b[22]=m->reserve;b[23]=m->count;
 if(m->lower&&m->upper){
  ep_put16(b+24,cap(usable(m)*60u/m->upper));ep_put16(b+26,cap((usable(m)*60u+m->lower-1)/m->lower));
 }
 if(m->backup)ep_put32(b+28,m->clock.epoch);
 ep_put16(b+32,budget(m,s));ep_put16(b+34,m->observed);ep_put32(b+36,ep_time(s));
 b[40]=m->meter?m->reason:(s->restricted||s->asleep?Y_LOCKED:Y_NO_METER);
 if(s->usb)b[41]=(uint8_t)(m->flow|(m->usb_hold<<3)|(m->usb_count<<4));
 ep_put16(b+42,m->reported);
}
