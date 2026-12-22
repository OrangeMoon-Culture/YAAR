#include "echo.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
static struct ep a,b,c,d,e;
static struct ep_output out;
static uint8_t buf[EP_LEN];
static unsigned checks;
#define CHECK(c) do { ++checks; if (!(c)) { fprintf(stderr,"%s:%d failed %s\n",__FILE__,__LINE__,#c); exit(2);} }while(0)
static void start(struct ep *s,unsigned n,unsigned m){
 uint8_t id[]={n,0x53,0x59,0x4e,0x43,n};
 ep_init(s,id,0,71,true);struct ep_config cfg=s->cfg;
 cfg.mode=m;cfg.team=1234;cfg.anchor=123;
 CHECK(ep_configure(s,&cfg));ep_clock(s,1800000000u);
}
static int tx(struct ep *x,struct ep *y,int db){
 if(!ep_make(x,buf))return false;
 return ep_receive(y,buf,sizeof(buf),db);
}
static void modes(void){
 start(&a,1,EP_BEACON);start(&b,2,EP_BEACON);
 CHECK(!tx(&a,&b,-50)&&!b.count);
 ep_press(&a,EP_RIGHT_LONG);CHECK(a.cfg.mode==EP_RADAR);
 ep_press(&a,EP_LEFT_LONG);CHECK(a.cfg.mode==EP_SYNC);
 ep_press(&a,EP_LEFT);CHECK(a.cfg.effect==EP_BREATHE);
 ep_press(&a,EP_LEFT);CHECK(ep_profile_id(&a)==EP_PASSIVE);
 ep_press(&a,EP_RIGHT_LONG);CHECK(a.cfg.mode==EP_RADAR);
 for(int i=0;i<8;i++)CHECK(tx(&b,&a,-75));
 CHECK(a.count==1&&a.alert&&ep_get32(a.records[0].stamp)==1800000000u);
 ep_tick(&a,29999);CHECK(a.alert);ep_tick(&a,30000);CHECK(!a.alert);
 ep_link(&a,true);struct ep_config temp=a.cfg;temp.mode=EP_TEAM;
 CHECK(ep_configure(&a,&temp));CHECK(a.cfg.mode==EP_RADAR);
 ep_press(&a,EP_LEFT_LONG);CHECK(a.cfg.mode==EP_RADAR&&!ep_make(&a,buf));
 ep_render(&a,&out);CHECK(out.indicator==EP_BLUE);
 ep_link(&a,false);CHECK(a.cfg.mode==EP_TEAM);
 CHECK(!tx(&b,&a,-30));ep_press(&a,EP_LEFT_LONG);CHECK(a.cfg.mode==EP_BEACON);
 ep_press(&a,EP_BOTH_LONG);CHECK(a.cfg.mode==EP_PAUSED&&!ep_make(&a,buf));
 ep_press(&a,EP_BOTH_LONG);CHECK(a.cfg.mode==EP_BEACON);
 ep_battery(&a,3450,0);CHECK(a.low&&!a.asleep);
 ep_battery(&a,3320,0);ep_battery(&a,3321,0);CHECK(!a.asleep);ep_battery(&a,3300,0);
 CHECK(a.asleep&&!ep_make(&a,buf));ep_battery(&a,3400,1);CHECK(!a.asleep);
 CHECK(a.restricted&&a.low&&!ep_high_load(&a));
 ep_supply(&a,4200,true,false);CHECK(a.restricted&&!ep_high_load(&a));
 ep_supply(&a,4200,true,true);CHECK(!a.restricted&&ep_high_load(&a));
 ep_supply(&a,3519,true,true);CHECK(a.low&&!ep_high_load(&a));
 ep_supply(&a,3649,true,true);CHECK(!ep_high_load(&a));
 ep_supply(&a,3650,true,true);CHECK(ep_high_load(&a));
 ep_supply(&a,4500,false,true);CHECK(!ep_high_load(&a));
 ep_supply(&a,3700,false,true);CHECK(ep_high_load(&a));
 ep_press(&a,EP_BOTH);ep_press(&a,EP_BOTH);CHECK(a.count==2);
 ep_timer(&a,1);ep_tick(&a,89999);CHECK(a.timer_on);
 ep_tick(&a,90000);CHECK(a.reminding&&a.count==3&&a.records[2].kind==EP_TIMER);
 ep_tick(&a,98000);CHECK(!a.reminding);
 ep_press(&a,EP_DOUBLE);CHECK((a.actions&EP_W_PAGE)&&a.page==1);
 a.bound=false;ep_press(&a,EP_RIGHT_LONG);CHECK(a.cfg.mode==EP_BEACON);
 ep_press(&a,EP_RIGHT);CHECK(a.actions&EP_W_LINK);
 printf("PASS modes, delayed configuration, power, timer, privacy and keys\n");
}
static void matching(void){
 for(int x=0;x<256;x++)for(int y=0;y<256;y++){
  int bits=ep_match(x,y);
  CHECK(bits==ep_match(y,x));
  int intersection=(x&(y>>4))|(y&(x>>4));
  CHECK((bits==0)==(intersection==0));
  CHECK(!bits||((bits&intersection)&&!(bits&(bits-1))));
 }
 start(&a,1,EP_RADAR);start(&b,2,EP_BEACON);a.cfg.topics=0x21;b.cfg.topics=0x32;
 CHECK(tx(&b,&a,-70)&&a.topic==1);
 start(&a,1,EP_RADAR);a.cfg.topics=0x21;b.cfg.options|=EP_PRIVATE;
 CHECK(tx(&b,&a,-70)&&!a.topic);
 printf("PASS all 65536 topic pairs, mutual exchange, private mode\n");
}
static void touch(void){
 for(int scenario=0;scenario<9;scenario++){
  start(&a,1,EP_RADAR);start(&b,2,EP_RADAR);start(&c,3,EP_RADAR);
  if(scenario==0){a.cfg.options|=EP_AUTO;b.cfg.options|=EP_AUTO;}
  else {ep_arm(&a);if(scenario!=1)ep_arm(&b);ep_arm(&c);}
  for(unsigned t=0;t<10000;t+=150){
   ep_tick(&a,t);ep_tick(&b,t);ep_tick(&c,t);
   if(scenario==5&&t>=3000&&t<6200)continue;
   tx(&a,&b,scenario==3?-68:-34);
   if(scenario!=4)tx(&b,&a,scenario==3?-68:-36);
   if(scenario==2||scenario==6)tx(&c,&a,scenario==2?-38:-52);
   if(scenario==7&&t==4650)ep_link(&a,true);
   if(t<5000)CHECK(!a.confirmed&&!b.confirmed);
  }
  bool mutual=scenario==0||scenario==6||scenario==8;
  CHECK(a.confirmed==mutual && b.confirmed==mutual);
  if(mutual){
   CHECK(a.count==(scenario==6?2:1)&&b.count==1);
   CHECK(a.records[0].kind==EP_TOUCH&&b.records[0].kind==EP_TOUCH);
   ep_tick(&a,16000);CHECK(!a.confirmed&&!a.targeting);
  }
 }
 printf("PASS two-way consent, ambiguity veto, asymmetric links, interruption and dropout\n");
}
static void group(void){
 struct ep *nodes[]={&a,&b,&c,&d,&e};
 for(int i=0;i<5;i++){start(nodes[i],i+1,EP_TEAM);nodes[i]->cfg.options|=EP_RELAY|EP_GUARD;}
 d.cfg.team=346;CHECK(!tx(&a,&d,-42));CHECK(!d.count);
 CHECK(ep_send(&a,EP_PHOTO));CHECK(!ep_send(&a,EP_WAIT));
 for(uint32_t t=0;t<8000;t+=200){
  for(int i=0;i<5;i++)ep_tick(nodes[i],t);
  tx(&a,&b,-55);tx(&b,&a,-50);tx(&b,&c,-61);tx(&c,&b,-70);tx(&c,&e,-70);tx(&c,&d,-60);
  tx(&e,&c,-71);
 }
 CHECK(c.msg.cmd==EP_PHOTO&&c.msg.ttl==1);
 CHECK(e.msg.cmd==EP_PHOTO&&!e.forwarding);
 CHECK(a.msg.due==8000&&a.msg.due-c.msg.due<=300);
 CHECK(a.count==1&&b.count==2&&c.count==2&&e.count==1&&d.count==0);
 CHECK(!memcmp(c.records[0].peer,b.id,6));
 CHECK(a.relay_allowance==4&&b.relay_allowance==3&&c.relay_allowance==3);
 ep_tick(&a,8100);ep_render(&a,&out);CHECK(out.pixel[0][0]>0&&!a.forwarding);
 ep_tick(&c,12000);CHECK(!c.trend&&!c.message_visible);
 ep_tick(&c,53000);CHECK(c.guard_state==2&&c.tone);
 start(&a,1,EP_TEAM);start(&b,2,EP_TEAM);b.cfg.options|=EP_RELAY;
 ep_battery(&b,3450,0);CHECK(ep_send(&a,EP_READY));tx(&a,&b,-45);
 CHECK(!b.forwarding&&b.message_visible&&b.trend==4);
 printf("PASS limited relay, chain partition, TTL, no phantom encounters, guard and relay budget\n");
}
static int refuse(void *ctx,uint16_t at,const struct ep_record *r){(void)ctx;(void)r;(void)at;return -1;}
static int busy(void *ctx,uint32_t gen){(void)ctx;(void)gen;return -1;}
static void journal(void){
 start(&a,1,EP_RADAR);start(&b,2,EP_BEACON);
 a.store.put=refuse;tx(&b,&a,-61);CHECK(a.io_fault&&a.count==0);
 start(&a,1,EP_RADAR);
 for(unsigned i=0;i<EP_CAP;i++){
  uint8_t id[]={0xfe,0,0,0,0,1};ep_put32(id+1,i);
  ep_identity(&b,id);ep_tick(&a,i*1000);
  CHECK(tx(&b,&a,-60));CHECK(a.count==i+1);
  tx(&b,&a,-63);CHECK(a.count==i+1);
 }
 CHECK(ep_profile_id(&a)==EP_PASSIVE);ep_render(&a,&out);CHECK(out.indicator==EP_AMBER);
 CHECK(ep_make(&a,buf)&&(buf[0]&15)==EP_BEACON);
 CHECK(!ep_commit(&a,71,EP_CAP,ep_digest(&a)));
 uint32_t crc=ep_digest(&a);
 ep_link(&a,true);CHECK(!ep_commit(&a,71,EP_CAP,crc+1));CHECK(!ep_commit(&a,70,EP_CAP,crc));
 CHECK(!ep_commit(&a,71,EP_CAP-1,crc));a.store.clear=busy;CHECK(!ep_commit(&a,71,EP_CAP,crc));
 CHECK(a.count==EP_CAP);a.store.clear=NULL;CHECK(ep_commit(&a,71,EP_CAP,crc));
 CHECK(!ep_commit(&a,71,EP_CAP,crc));ep_link(&a,false);CHECK(a.count==0);
 CHECK(tx(&b,&a,-69)&&a.count==1);
 CHECK(ep_crc(0,"123456789",9)==0xcbf43926);
 printf("PASS %u unique tokens, duplicate rejection, full, write fault, failed erase, ACK and retry\n",EP_CAP);
}
static void sync_clock(void){
 start(&a,1,EP_SYNC);start(&b,2,EP_SYNC);b.phase=800;
 for(int i=0;i<42;i++){ep_tick(&a,200*i);ep_tick(&b,200*i);tx(&a,&b,-65);tx(&b,&a,-67);}
 int delta=abs(a.phase-b.phase);CHECK(delta<60||delta>1940);
 CHECK(a.leader==b.leader&&!a.count&&!b.count);
 ep_tick(&a,16000);ep_tick(&b,16000);CHECK(a.leader!=b.leader);
 uint8_t id[]={1,2,3,4,5,6};ep_init(&c,id,UINT32_MAX-499,40,true);
 ep_clock(&c,1800000010);ep_timer(&c,1);ep_tick(&c,500);CHECK(ep_time(&c)==1800000011);
 ep_tick(&c,59500);CHECK(c.reminding&&!c.timer_on);
 ep_clock(&c,0);CHECK(!ep_time(&c));
 printf("PASS distributed phase, leader expiry, invalid clock and millisecond wrap\n");
}
static void fuzz(void){
 start(&a,1,EP_RADAR);srand(8236);
 for(unsigned i=0;i<60000;i++){
  for(unsigned j=0;j<EP_LEN;j++)buf[j]=(uint8_t)rand();
  ep_tick(&a,i*13607u);
  if(i%1001==0)ep_press(&a,rand()%8);
  ep_receive(&a,buf,rand()%19,rand()%320-160);
  ep_render(&a,&out);unsigned sum=0;
  for(unsigned j=0;j<10;j++)for(unsigned k=0;k<3;k++)sum+=out.pixel[j][k];
  CHECK(sum<=12u*a.cfg.brightness+15&&a.count<=EP_CAP);
 }
 printf("PASS 60000 random frames, timer transitions and light current limit\n");
}
int main(void){
 modes();matching();touch();group();journal();sync_clock();fuzz();
 printf("TOTAL %u assertions, state %zu bytes\n",checks,sizeof(a));return 0;
}
