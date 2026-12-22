#include "energy.h"
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
static unsigned checks;
#define CHECK(e) do{checks++;if(!(e)){fprintf(stderr,"energy:%u %s\n",__LINE__,#e);exit(1);}}while(0)
#define NOW 1798041600u
static struct fake {
 uint8_t rtc[256],fg[256];
 unsigned reads,writes,ram,cut;
 bool offline,no_rtc,no_gauge;
} f;
static struct y_energy m;
static struct ep s;
static const uint8_t salt[16]={1,2,3,4},id[6]={4,5,6,7,8,9};
static uint8_t info[Y_HEALTH_LEN];
static int read_bus(void *ctx,uint8_t a,uint8_t r,uint8_t *p,size_t n){
 CHECK(ctx==&f&&r+n<=256&&(a==Y_RTC||a==Y_GAUGE));f.reads++;
 if(f.offline||(a==Y_RTC?f.no_rtc:f.no_gauge))return -1;
 memcpy(p,(a==Y_RTC?f.rtc:f.fg)+r,n);return 0;
}
static int write_bus(void *ctx,uint8_t a,uint8_t r,const uint8_t *p,size_t n){
 CHECK(ctx==&f&&r+n<=256&&a==Y_RTC);f.writes++;
 if(f.offline||f.no_rtc)return -1;
 if(r==0x40&&n==16){
  f.ram++;
  if(f.cut<=16){memcpy(f.rtc+r,p,f.cut);return -1;}
 }
 if(r==13&&n==1)f.rtc[r]&=*p;
 else memcpy(f.rtc+r,p,n);
 return 0;
}
static const struct y_bus bus={&f,read_bus,write_bus};
static void word(uint8_t r,unsigned v){f.fg[r]=(uint8_t)(v>>8);f.fg[r+1]=(uint8_t)v;}
static void set(uint32_t epoch){CHECK(y_calendar_encode(epoch,f.rtc+1));}
static void data(unsigned soc,int rate){
 word(2,3800*64/5);word(4,soc);word(8,0x11);word(0x16,(unsigned)rate);
}
static void reset(uint32_t now){
 memset(&f,0,sizeof f);f.cut=17;set(NOW);f.rtc[17]=2;f.rtc[15]=25;
 data(80*256,-60);
 ep_init(&s,id,now,1,true);s.cfg.mode=EP_RADAR;
 y_energy_start(&m,&s,bus,salt,true);
 CHECK(ep_time(&s)==NOW&&m.meter&&m.backup&&m.count==1);
}
static void tick(unsigned ms){
 ep_tick(&s,s.now+ms);set(ep_time(&s));
 y_energy_poll(&m,&s,salt);
 y_energy_health(&m,&s,info);
}
static void sample(unsigned soc,int rate){data(soc,rate);tick(60000);}
static void reboot(unsigned delta,const uint8_t *owner){
 set(NOW+delta);ep_init(&s,id,47,1,true);y_energy_start(&m,&s,bus,owner,false);
}
static void test_goal(void){
 reset(UINT32_MAX-234567u);
 struct ep_config user=s.cfg;
 CHECK(!y_energy_goal(&m,&s,salt,0,20)&&!y_energy_goal(&m,&s,salt,NOW+299,20));
 CHECK(!y_energy_goal(&m,&s,salt,NOW+86401,20)&&!y_energy_goal(&m,&s,salt,NOW+300,51));
 CHECK(!y_energy_goal(&m,&s,salt,NOW+300,9)&&!y_energy_goal(&m,&s,salt,NOW-1,20));
 CHECK(y_energy_goal(&m,&s,salt,NOW+86400,10)&&y_energy_goal(&m,&s,salt,NOW+300,50));
 CHECK(y_energy_goal(&m,&s,salt,NOW+8*3600,20)&&m.stored&&!s.conserve);
 unsigned reads=f.reads,writes=f.writes;
 for(int i=0;i<59999;i++){ep_tick(&s,s.now+1);y_energy_poll(&m,&s,salt);}
 CHECK(f.reads==reads&&f.writes==writes);
 unsigned soc=80*256-53;
 data(soc,-60);tick(1);CHECK(m.count==2);
 for(int i=2;i<=10;i++){
  soc-=53;sample(soc,-60);
  CHECK(!s.conserve&&m.count==i+1u);
  if(i<10)CHECK(info[40]==Y_WARMING&&!(info[1]&64)&&!ep_get16(info+24));
 }
 CHECK(info[40]==Y_TREND_OK&&m.above==1&&m.reported==1248&&m.observed==1242);
 CHECK(m.lower==931&&m.upper==1560&&ep_get16(info+24)==222&&ep_get16(info+26)==374);
 CHECK((info[1]&0xdf)==0xdf&&info[3]==2&&ep_get32(info+12)==m.target&&info[10]==25);
 CHECK(ep_get16(info+32)==739&&ep_get32(info+36)==NOW+600&&ep_get16(info+42)==1248);
 soc-=53;sample(soc,-60);
 CHECK(s.conserve==Y_BALANCE&&ep_profile_id(&s)==EP_ECO&&m.stored);
 s.stationary=true;CHECK(ep_profile_id(&s)==EP_REST);
 ep_arm(&s);CHECK(ep_profile_id(&s)==EP_BURST);s.armed=false;
 CHECK(!memcmp(&user,&s.cfg,sizeof user));
 /* Lower power held for three clean windows should restore the original profile. */
 for(int i=0;i<13;i++){
  soc-=10;sample(soc,-11);
  if(m.below&&m.below<3)CHECK(s.conserve==Y_BALANCE);
 }
 CHECK(m.below==3&&!s.conserve&&ep_profile_id(&s)==EP_NORMAL);
 CHECK(y_energy_goal(&m,&s,salt,0,0)&&!m.stored&&!m.target&&!f.rtc[0x40]);
 for(unsigned i=0;i<12;i++){soc-=53;sample(soc,-60);CHECK(!s.conserve);}
 CHECK(m.reason==Y_TREND_OK);
 CHECK(y_energy_goal(&m,&s,salt,ep_time(&s)+300,50)&&!s.conserve);
 sample(49*256,-60);CHECK(s.conserve==Y_RESERVE&&m.reason==Y_JUMP);
 sample(51*256,0);CHECK(s.conserve==Y_RESERVE);
 sample(52*256,0);CHECK(!s.conserve);
 sample(49*256,0);CHECK(s.conserve==Y_RESERVE);
 sample(49*256,0);CHECK(!m.target&&!s.conserve&&!m.stored);
 puts("PASS budget boundaries, 10-minute agreement, 2/3 sample hysteresis, reserve floor, expiry, opt-out and tick wrap");
}
static void test_disturbance(void){
 reset(500);
 for(int k=0;k<10;k++)sample(20480,0);
 CHECK(m.reason==Y_TOO_SLOW&&!m.lower);
 for(int k=1;k<=10;k++)sample(20480-50*k,-4);
 CHECK(m.reason==Y_UNSTEADY&&!ep_get16(info+24));
 sample(20200,10);CHECK(m.reason==Y_JUMP&&m.count==1);
 tick(95001);CHECK(m.reason==Y_JUMP&&m.count==1);
 data(42*256,-12);word(2,4110*64/5);tick(60000);
 CHECK(m.reason==Y_MISMATCH&&!(info[1]&16)&&m.count==0);
 CHECK(y_energy_goal(&m,&s,salt,NOW+7200,50)&&!s.conserve);
 sample(42*256,-12);CHECK(s.conserve==Y_RESERVE);
 ep_supply(&s,3800,true,true);tick(1);CHECK(!s.conserve&&m.reason==Y_PLUGGED&&m.count==0);
 ep_supply(&s,3800,true,false);tick(1);CHECK(info[40]==Y_LOCKED&&!(info[1]&8));
 ep_supply(&s,3800,false,true);tick(1);CHECK(s.conserve==Y_RESERVE);
 ep_battery(&s,4020,false);tick(1);
 CHECK(!s.conserve&&m.reason==Y_MISMATCH&&m.meter&&!m.gauge.matched);
 ep_battery(&s,3800,false);tick(1);CHECK(!m.gauge.matched);
 tick(60000);CHECK(m.gauge.matched&&s.conserve==Y_RESERVE);
 ep_battery(&s,3500,false);word(2,3500*64/5);tick(60000);
 CHECK(s.low&&m.reason==Y_LOW_SUPPLY&&!(info[1]&64));
 ep_battery(&s,3800,false);data(42*256,-12);
 f.no_gauge=true;tick(60000);CHECK(m.reason==Y_NO_METER&&!s.conserve&&m.backup);
 f.no_gauge=false;data(20480,-32768);
 for(int i=0;i<=11;i++)sample(20480-24*i,-32768);
 CHECK(m.reason==Y_UNSTEADY&&m.reported==65535&&!m.lower&&!m.upper);
 for(int i=0;i<=11;i++)sample(20480-24*i,32767);
 CHECK(m.reason==Y_UNSTEADY&&!m.reported);
 puts("PASS mismatch, charging, missing meter, plugged without pack, outlier, stale, flat, and saturated rates");
}
static void test_checkpoint(void){
 reset(UINT32_MAX-77);
 CHECK(y_energy_goal(&m,&s,salt,NOW+43200,30));
 ep_timer(&s,25);tick(99);CHECK(m.stored&&m.timer_due==NOW+1500);
 unsigned writes=f.writes;tick(60000);CHECK(m.stored&&f.writes==writes);
 reboot(240,salt);CHECK(s.timer_on&&m.goal_restored&&m.timer_restored&&m.stored);
 CHECK(s.timer_ms==1500000u&&s.now-s.timer_at==240000u);
 CHECK(m.target==NOW+43200&&m.reserve==30&&f.writes==writes);
 struct fake saved=f;
 tick(1259999);CHECK(s.timer_on&&m.stored);
 tick(1);CHECK(!s.timer_on&&s.reminding&&m.stored&&s.count==1);
 CHECK(s.records[0].kind==EP_TIMER&&s.records[0].aux==25&&ep_get32(s.records[0].stamp)==NOW+1500);
 reboot(1501,salt);CHECK(!s.timer_on&&!s.reminding&&!m.timer_restored&&m.goal_restored);
 f=saved;reboot(234,(uint8_t[16]){1});CHECK(!m.stored&&!s.timer_on&&!m.target);
 f=saved;reboot(43300,salt);CHECK(!s.timer_on&&!m.target&&!s.reminding);
 f=saved;reboot(300,salt);ep_timer(&s,0);tick(1);reboot(302,salt);CHECK(!s.timer_on&&m.target);
 y_energy_forget(&m,&s);CHECK(!m.target&&!m.timer_due&&!m.stored&&!f.rtc[0x40]);
 reboot(303,salt);CHECK(!m.target&&!s.timer_on);
 for(unsigned bit=0;bit<128;bit++){
  f=saved;f.rtc[0x40+(bit>>3)]^=1u<<(bit&7u);reboot(104,salt);CHECK(!s.timer_on&&!m.target);
 }
 for(unsigned cut=0;cut<=16;cut++){
  f=saved;reboot(300,salt);f.cut=cut;
  CHECK(y_energy_goal(&m,&s,salt,NOW+3600,25)&&m.dirty&&!m.stored);
  f.cut=17;reboot(305,salt);
  CHECK((!m.target&&!s.timer_on)||(m.target==NOW+3600&&m.reserve==25&&s.timer_on));
 }
 f=saved;f.rtc[13]=3;reboot(300,salt);
 CHECK(!s.valid_time&&!s.timer_on&&!m.target&&!m.backup);
 y_energy_sync(&m,&s,salt,NOW+310);CHECK(m.backup&&!m.stored&&ep_time(&s)==NOW+310);
 reboot(312,salt);CHECK(!m.target&&!s.timer_on);
 f=saved;reboot(250,salt);set(NOW+7200);ep_tick(&s,s.now+60000);y_energy_poll(&m,&s,salt);
 CHECK(!m.backup&&m.clock_conflict&&!m.stored&&ep_time(&s)==NOW+310);
 y_energy_sync(&m,&s,salt,NOW+1000);CHECK(m.backup&&m.stored&&!m.clock_conflict);
 reboot(1001,salt);CHECK(m.timer_restored&&m.timer_due==NOW+2190);
 f.no_rtc=true;tick(60000);CHECK(!m.backup&&s.valid_time&&!m.stored&&m.meter);
 f.no_rtc=false;tick(60000);CHECK(m.backup&&m.stored);
 f.offline=true;reboot(1100,salt);CHECK(!s.valid_time&&!s.timer_on&&!m.target);
 y_energy_sync(&m,&s,salt,NOW+1101);CHECK(s.valid_time&&!m.backup&&!m.stored);
 CHECK(y_energy_goal(&m,&s,salt,NOW+3300,25)&&m.dirty&&!m.stored);
 puts("PASS warm reset countdown, expiry, cancellation, 128 single-bit flips, 17 interrupted writes, binding change and RTC loss");
}
static void test_usb(void){
 reset(UINT32_MAX-140000);
 CHECK(y_energy_goal(&m,&s,salt,NOW+3600,25));
 unsigned soc=80*256;
 ep_supply(&s,3800,true,true);tick(1);
 CHECK(m.usb_count==1&&!m.count&&m.flow==Y_OBSERVING&&info[41]==17);
 for(unsigned i=0;i<4;i++){
  soc-=8;sample(soc,-10);
  CHECK(!m.count&&m.target&&!s.conserve&&!ep_get16(info+24));
  if(i<3)CHECK(m.flow==Y_OBSERVING&&!m.usb_hold);
 }
 CHECK(m.flow==Y_DRAINING&&m.usb_hold&&info[41]==(80|8|Y_DRAINING));
 sample(soc+9,12);CHECK(m.flow==Y_DISAGREE&&m.usb_hold);
 for(int i=2;i<=5;i++)sample(soc+9*i,12);
 CHECK(m.flow==Y_RISING&&m.usb_hold);
 word(6,0x1000);sample(soc,-40);CHECK(m.flow==Y_FLOW_NONE&&m.usb_hold&&info[41]==8);
 word(6,0);sample(soc,-40);CHECK(m.usb_count==1);
 ep_supply(&s,4010,true,true);tick(1);CHECK(m.flow==Y_FLOW_NONE&&m.usb_hold&&m.reason==Y_MISMATCH);
 ep_supply(&s,3800,true,true);tick(60000);CHECK(m.usb_count==1);
 f.no_gauge=true;tick(60000);CHECK(!m.usb_count&&!m.flow&&m.usb_hold);
 f.no_gauge=false;ep_supply(&s,3800,true,false);tick(1);CHECK(m.reason==Y_LOCKED&&m.usb_hold);
 ep_supply(&s,3800,false,true);tick(1);CHECK(!m.usb_hold&&m.count==1&&m.target&&!m.usb_count&&!info[41]);
 ep_supply(&s,3800,true,true);tick(1);
 for(int i=0;i<4;i++)sample(soc,0);
 CHECK(m.flow==Y_FLAT&&!m.usb_hold&&m.usb_count==5);
 sample(soc-513,-60);CHECK(m.flow==Y_OBSERVING&&m.usb_count==1);
 sample(soc,60);CHECK(m.usb_count==1);
 for(int i=1;i<=4;i++)sample(soc-i*8,10);
 CHECK(m.flow==Y_DISAGREE&&!m.usb_hold);
 for(int i=1;i<=4;i++)sample(soc-32-i*7,-10);
 CHECK(m.flow==Y_DISAGREE&&!m.usb_hold);
 sample(soc-100,-32768);CHECK(!m.flow&&!m.usb_count);
 for(int i=1;i<=4;i++)sample(soc,-10);
 sample(soc-40,-10);CHECK(m.flow==Y_DISAGREE&&!m.usb_hold);
 tick(95001);CHECK(m.flow==Y_OBSERVING&&m.usb_count==1);
 sample(soc,0);m.measured-=60000;tick(1);
 CHECK(m.usb_count==1&&!m.usb_hold);
 puts("PASS USB five-point SOC/CRATE agreement, hold through recovery, clock wrap, stale/fast/gap, steps, hibernate, bouncing contact, disconnect and reserve plan");
}
static unsigned peak(void){
 struct ep_output out;ep_render(&s,&out);
 unsigned high=0;
 for(unsigned k=0;k<10;k++)for(unsigned j=0;j<3;j++)if(out.pixel[k][j]>high)high=out.pixel[k][j];
 return high;
}
static void test_effect(void){
 reset(200);
 s.cfg.mode=EP_SYNC;s.cfg.effect=EP_SOLID;s.cfg.brightness=255;
 CHECK(peak()>56);s.conserve=Y_BALANCE;CHECK(peak()&&peak()<=56);
 s.conserve=Y_RESERVE;CHECK(peak()&&peak()<=24);
 s.cfg.effect=EP_HEART;CHECK(ep_profile_id(&s)==EP_SYNC_RX);
 s.cfg.mode=EP_TEAM;s.cfg.team=123;s.cfg.options|=EP_RELAY;
 CHECK(ep_profile_id(&s)==EP_SQUAD_RX);
 uint8_t p[13]={0x14,4,4,4,4,4,4,123,0,0x31,3,4,80};
 CHECK(ep_receive(&s,p,13,-67)&&s.message_visible&&!s.forwarding&&s.last_cmd==EP_CALL);
 ep_tick(&s,s.now+3000);CHECK(ep_send(&s,EP_WAIT)&&s.forwarding&&ep_make(&s,p)&&p[9]==0x34);
 CHECK(s.cfg.brightness==255&&(s.cfg.options&EP_RELAY));
 puts("PASS LED caps, team and sync profiles, direct messages and deliberate calls survive relay shedding");
}
int main(void){
 test_goal();test_disturbance();test_checkpoint();test_effect();test_usb();
 printf("PASS %u checks, synthetic instruments only\n",checks);
 return 0;
}
