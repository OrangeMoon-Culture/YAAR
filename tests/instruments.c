#define _POSIX_C_SOURCE 200809L
#include "instruments.h"
#include <stdlib.h>
#include <time.h>
#include <stdio.h>
#include <string.h>
static unsigned checks;
#define CHECK(e) do{checks++;if(!(e)){fprintf(stderr,"instruments:%u %s\n",__LINE__,#e);exit(1);}}while(0)
struct fake {
 uint8_t rtc[256],fg[256];
 unsigned calls,limit,partial,trip;
};
static uint8_t *map(struct fake *f,uint8_t addr){
 CHECK(addr==Y_RTC||addr==Y_GAUGE);
 return addr==Y_RTC?f->rtc:f->fg;
}
static int read_bus(void *c,uint8_t addr,uint8_t reg,uint8_t *v,size_t n){
 struct fake *f=c;
 CHECK(reg+n<=256);
 if(++f->calls==f->limit)return -1;
 if(f->trip&&f->calls==f->trip)f->rtc[13]|=1;
 memcpy(v,map(f,addr)+reg,n);
 return 0;
}
static int write_bus(void *c,uint8_t addr,uint8_t reg,const uint8_t *v,size_t n){
 struct fake *f=c;uint8_t *p=map(f,addr)+reg;
 CHECK(addr==Y_RTC&&reg+n<=256);
 CHECK(reg==1||reg==13||reg==17||reg==0xc0||reg==0x40);
 bool fail=++f->calls==f->limit;
 if(fail&&n>f->partial)n=f->partial;
 if(reg==13&&n)*p&=*v;
 else memcpy(p,v,n);
 return fail?-1:0;
}
static void word(struct fake *f,uint8_t reg,unsigned v){
 f->fg[reg]=v>>8;f->fg[reg+1]=(uint8_t)v;
}
static unsigned octet(unsigned i){return i/10*16+i%10;}
static void calendar(void){
 const unsigned offsets[]={0,1,3601,43200,86398,86399};
 unsigned days=0;
 for(uint32_t a=Y_EPOCH_MIN;a<Y_EPOCH_LIMIT;a+=86400){
  ++days;
  for(unsigned j=0;j<6;j++){
   uint32_t epoch=a+offsets[j];
   time_t sec=epoch;struct tm utc;
   CHECK(gmtime_r(&sec,&utc));
   uint8_t raw[7];
   CHECK(y_calendar_encode(epoch,raw)&&y_calendar_decode(raw)==epoch);
   CHECK(raw[0]==octet(utc.tm_sec)&&raw[1]==octet(utc.tm_min)&&raw[2]==octet(utc.tm_hour));
   CHECK(raw[3]==utc.tm_wday&&raw[4]==octet(utc.tm_mday)&&raw[5]==octet(utc.tm_mon+1));
   CHECK(raw[6]==octet(utc.tm_year-100));
   raw[3]^=1;CHECK(!y_calendar_decode(raw));
  }
 }
 uint8_t raw[7];
 CHECK(!y_calendar_encode(Y_EPOCH_MIN-1,raw)&&!y_calendar_encode(Y_EPOCH_LIMIT,raw));
 for(int i=0;i<7;i++){
  CHECK(y_calendar_encode(Y_EPOCH_MIN,raw));
  raw[i]=0xAA;CHECK(!y_calendar_decode(raw));
 }
 CHECK(!y_calendar_decode((uint8_t[]){0,0,0,1,0x29,2,0x25}));
 CHECK(!y_calendar_decode((uint8_t[]){0,0,0,1,0x31,4,0x24}));
 printf("PASS %u UTC days x 6 instants vs gmtime, midnight, leap days, BCD and weekday corruption\n",days);
}
static void clock_faults(void){
 const uint32_t old=Y_EPOCH_MIN+123,new_stamp=Y_EPOCH_LIMIT-18;
 struct fake f={0};
 struct y_bus bus={&f,read_bus,write_bus};
 struct y_instant now;
 f.rtc[13]=0x86;f.rtc[15]=0xf9;
 CHECK(y_clock_read(&bus,&now)==1&&now.epoch==0&&now.board_c==-7);
 CHECK(f.rtc[0xc0]==0x40);
 CHECK(!y_clock_set(&bus,old));
 CHECK(f.rtc[13]==0x84&&f.rtc[17]==2);
 CHECK(!y_clock_read(&bus,&now)&&now.epoch==old);
 for(int k=0;k<2;k++){
  f.rtc[13]|=(1u<<k);
  CHECK(y_clock_read(&bus,&now)==1&&now.epoch==0);
  CHECK(!y_clock_set(&bus,old));
 }
 f.rtc[17]|=1;CHECK(y_clock_read(&bus,&now)==1);
 CHECK(!y_clock_set(&bus,old));
 f.calls=0;f.trip=4;CHECK(y_clock_read(&bus,&now)==1&&!now.epoch);
 f.trip=0;CHECK(!y_clock_set(&bus,old));
 f.calls=0;struct fake base=f;
 CHECK(!y_clock_set(&bus,new_stamp));
 unsigned writes=f.calls;
 for(unsigned i=1;i<=writes;i++)for(unsigned n=0;n<=7;n++){
  f=base;f.limit=i;f.partial=n;
  CHECK(y_clock_set(&bus,new_stamp)!=0);
  f.limit=0;
  int rc=y_clock_read(&bus,&now);
  CHECK(rc==1||(!rc&&(now.epoch==old||now.epoch==new_stamp)));
 }
 uint8_t a[16],b[16];
 for(int i=0;i<16;i++)a[i]=(uint8_t)(i*15);
 CHECK(!y_clock_store(&bus,a)&&!y_clock_load(&bus,b)&&!memcmp(a,b,16));
 CHECK(y_clock_set(&bus,Y_EPOCH_LIMIT)<0);
 printf("PASS %u clock transaction cuts including partial writes, POR, low voltage, stopped clock and user RAM\n",writes*8);
}
static void gauge(void){
 struct fake f={0};struct y_bus bus={&f,read_bus,write_bus};
 struct y_gauge g;
 CHECK(y_gauge_read(&bus,3800,&g)<0);
 word(&f,8,0x0012);word(&f,2,0xbe00);word(&f,4,80*256+128);
 word(&f,6,0x1000);word(&f,0x16,65536-17);
 CHECK(!y_gauge_read(&bus,3800,&g)&&g.mv==3800&&g.percent_256==80*256+128&&g.matched);
 CHECK(g.rate_208==-17&&g.hibernate);
 CHECK(!y_gauge_read(&bus,3960,&g)&&g.matched);
 CHECK(!y_gauge_read(&bus,3961,&g)&&!g.matched);
 CHECK(!y_gauge_read(&bus,3639,&g)&&!g.matched);
 for(unsigned r=0;r<65536;r++){
  word(&f,0x16,r);
  CHECK(!y_gauge_read(&bus,3800,&g));
  CHECK(g.rate_208==(r<32768?(int)r:(int)r-65536));
 }
 for(unsigned i=1;i<=5;i++){
  f.limit=i;f.calls=0;
  CHECK(y_gauge_read(&bus,3800,&g)<0&&!g.matched&&!g.mv);
 }
 f.limit=0;word(&f,4,110*256);
 CHECK(!y_gauge_read(&bus,3800,&g)&&g.percent_256==25600);
 word(&f,4,65535);CHECK(y_gauge_read(&bus,3800,&g)<0);
 word(&f,4,0);word(&f,2,0);CHECK(y_gauge_read(&bus,3800,&g)<0);
 printf("PASS 65536 signed gauge rates, scale, plausibility, read errors and ADC disagreement\n");
}
int main(void){
 calendar();clock_faults();gauge();
 printf("TOTAL %u assertions\n",checks);
 return 0;
}
