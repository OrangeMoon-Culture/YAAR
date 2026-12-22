/* Register transactions shared with the native bus emulator. No local time conversions.
 * RV-3032-C7 Application Manual 1.3 sections 3 and 4.5, MAX17048 rev 7 table 2.
 */
#include "instruments.h"
#include <string.h>

static unsigned days_in(unsigned y,unsigned m){
 static const uint8_t count[]={31,28,31,30,31,30,31,31,30,31,30,31};
 /* The only supported years are 2024..2099. */
 return count[m-1]+(m==2&&y%4==0);
}
static uint8_t bcd(unsigned n){return (uint8_t)((n/10)*16+n%10);}
static unsigned number(uint8_t b){
 return ((b&15)>9||(b>>4)>9)?255u:(b>>4)*10u+(b&15u);
}
bool y_calendar_encode(uint32_t epoch,uint8_t out[7]){
 if(!out||epoch<Y_EPOCH_MIN||epoch>=Y_EPOCH_LIMIT)return false;
 unsigned y=24,m=1;
 uint32_t n=(epoch-Y_EPOCH_MIN)/86400u;
 while(n>=365u+(y%4==0)){n-=365u+(y%4==0);++y;}
 while(n>=days_in(y,m)){n-=days_in(y,m);++m;}
 out[0]=bcd(epoch%60);out[1]=bcd(epoch/60%60);out[2]=bcd(epoch/3600%24);
 out[3]=(uint8_t)((epoch/86400u+4u)%7u); /* Sunday = 0 */
 out[4]=bcd(n+1);out[5]=bcd(m);out[6]=bcd(y);
 return true;
}
uint32_t y_calendar_decode(const uint8_t raw[7]){
 if(!raw)return 0;
 unsigned sec=number(raw[0]),minute=number(raw[1]),h=number(raw[2]);
 unsigned d=number(raw[4]),m=number(raw[5]),y=number(raw[6]);
 if(sec>59||minute>59||h>23||m<1||m>12||y<24||y>99||d<1||d>days_in(y,m))return 0;
 uint32_t days=d-1;
 for(unsigned i=24;i<y;i++)days+=365u+(i%4==0);
 for(unsigned j=1;j<m;j++)days+=days_in(y,j);
 if(raw[3]!=(days+1u)%7u)return 0; /* Jan 1 2024 was a Monday. */
 return Y_EPOCH_MIN+86400u*days+3600u*h+60u*minute+sec;
}

static int rd(const struct y_bus *b,uint8_t reg,uint8_t *v,size_t n){
 return b->read(b->ctx,Y_RTC,reg,v,n);
}
static int byte(const struct y_bus *b,uint8_t reg,uint8_t v){
 return b->write(b->ctx,Y_RTC,reg,&v,1);
}
static int date(const struct y_bus *b,uint32_t *epoch){
 uint8_t raw[7];
 /* Start with seconds, one contiguous transfer to year. Time counters are blocked
  * for the duration of this sub-millisecond access. No hundredths register. */
 if(rd(b,1,raw,7))return -1;
 *epoch=y_calendar_decode(raw);
 return *epoch?0:1;
}
int y_clock_read(const struct y_bus *b,struct y_instant *time){
 if(!time)return -1;
 memset(time,0,sizeof(*time));
 if(!b||!b->read||!b->write)return -1;
 uint8_t status[5],after,pmu;
 if(rd(b,0x0d,status,sizeof status))return -1;
 time->flags=status[0]&3;
 /* Board temperature, never the battery thermistor. Read the signed high byte only.
  * Do not use the 12-bit pair across a temperature update. */
 int temp=status[2]<128?status[2]:(int)status[2]-256;
 time->temperature=temp>=-40&&temp<=105&&!(status[1]&4);
 if(time->temperature)time->board_c=(int8_t)temp;
 /* Set the PMU's volatile mirror only. No EEPROM store, no backup switchover,
  * no trickle charging and CLKOUT off. Mirror can refresh at midnight. */
 if(!(status[1]&4)){
  if(rd(b,0xc0,&pmu,1))return -1;
  if((pmu&0x7f)!=0x40&&byte(b,0xc0,0x40))return -1;
 }
 if(time->flags||(status[4]&3)!=Y_RTC_MARK)return 1;
 uint32_t stamp;
 int result=date(b,&stamp);
 if(result)return result;
 if(rd(b,0x0d,&after,1))return -1;
 if(after&3){time->flags=after&3;return 1;}
 time->epoch=stamp;return 0;
}
int y_clock_set(const struct y_bus *b,uint32_t epoch){
 uint8_t raw[7],control;
 if(!b||!b->read||!b->write||!y_calendar_encode(epoch,raw))return -1;
 /* GP1 commits a complete write. STOP=0 always, even after a failed update.
  * A 1 in an unrelated status flag leaves it unchanged. */
 if(byte(b,0x11,0)||rd(b,0x11,&control,1)||(control&3))return -1;
 if(byte(b,0x0d,0xfc)||b->write(b->ctx,Y_RTC,1,raw,7))return -1;
 uint32_t check;
 if(date(b,&check)||check<epoch||check-epoch>1)return -1;
 uint8_t status;
 if(rd(b,0x0d,&status,1)||(status&3)||byte(b,0x11,Y_RTC_MARK))return -1;
 struct y_instant verified;
 if(y_clock_read(b,&verified)||verified.epoch<epoch||verified.epoch-epoch>1)return -1;
 return 0;
}
int y_clock_load(const struct y_bus *b,uint8_t payload[Y_RAM_SIZE]){
 if(!b||!b->read||!payload)return -1;
 return rd(b,0x40,payload,Y_RAM_SIZE)?-1:0;
}
int y_clock_store(const struct y_bus *b,const uint8_t payload[Y_RAM_SIZE]){
 uint8_t check[Y_RAM_SIZE];
 if(!b||!b->write||!payload)return -1;
 if(b->write(b->ctx,Y_RTC,0x40,payload,Y_RAM_SIZE)||y_clock_load(b,check))return -1;
 return memcmp(payload,check,Y_RAM_SIZE)?-1:0;
}

static int word(const struct y_bus *b,uint8_t reg,uint16_t *v){
 uint8_t raw[2];
 if(b->read(b->ctx,Y_GAUGE,reg,raw,2))return -1;
 *v=(uint16_t)(raw[0]*256u+raw[1]);
 return 0;
}
int y_gauge_read(const struct y_bus *b,unsigned adc_mv,struct y_gauge *g){
 if(!g)return -1;
 memset(g,0,sizeof(*g));
 if(!b||!b->read)return -1;
 uint16_t id,mv,soc,rate,mode;
 if(word(b,8,&id)||(id&0xfff0)!=0x0010||word(b,2,&mv)||word(b,4,&soc)||
    word(b,0x16,&rate)||word(b,6,&mode))return -1;
 /* 78.125 uV per code. Keep native /256 percent and signed rate precision.
  * Avoid QuickStart, reset and temperature compensation based on board temperature. */
 unsigned voltage=(mv*5u+32u)/64u;
 if(voltage<2500||voltage>4450||soc>110u*256u)return -1;
 g->mv=(uint16_t)voltage;
 g->percent_256=soc>25600?25600:soc;
 g->rate_208=(int16_t)(rate<32768?(int32_t)rate:(int32_t)rate-65536);
 g->hibernate=(mode&0x1000)!=0;
 /* Independent battery divider. A stale hibernate sample or a load step can
  * cause disagreement. Hide the prediction until readings converge. */
 g->matched=adc_mv>=2400&&adc_mv<=4350&&voltage+160>=adc_mv&&adc_mv+160>=voltage;
 return 0;
}
