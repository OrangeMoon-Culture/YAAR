#include "demand.h"
#include <stdio.h>
#include <stdlib.h>
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d: %s\n",__LINE__,#x);exit(1);}}while(0)

int main(void){
 static struct ep s;
 ep_init(&s,(uint8_t[]){1,0,0,0,0,0},0,1,true);
 const unsigned min_mv[]={3650,3750,3550},cell[]={3520,3620,3400};
 unsigned cases=0;
 for(unsigned usb=0;usb<=1;++usb)for(unsigned type=0;type<3;type++){
  struct y_path p={.usb=usb};
  unsigned min=min_mv[type]+150*usb;
  CHECK(y_minimum(type,usb)==min);
  /* 3.5% indicated overread and 223 mA through 590 mOhm when charging. */
  CHECK((double)min/1.035-usb*.223*590>=cell[type]);
  CHECK((double)min_mv[type]/1.035-.223*590<cell[type]);
  s.usb=usb;
  for(int mv=-1;mv<=5000;mv++){
   s.battery=3950;
   bool expected=mv>=(int)min&&mv<=4280;
   CHECK(y_fresh_start(&s,type,&p,mv,usb,usb,4)==expected);
   for(int b=-1;b<=1;b++){
    CHECK(y_fresh_start(&s,type,&p,mv,b,1,0)==(expected&&b==(int)usb));
    CHECK(y_fresh_start(&s,type,&p,mv,usb,b,0)==(expected&&b>=0&&(!usb||b==1)));
   }
   CHECK(!y_fresh_start(&s,type,&p,mv,usb,usb,5));
   s.battery=mv<0?0:(uint16_t)mv;
   CHECK(y_fresh_start(&s,type,&p,3950,usb,usb,0)==expected);
   CHECK(y_may_start(&s,type)==expected);
   ++cases;
  }
  s.battery=4000;
  s.low=true;CHECK(!y_may_start(&s,type));s.low=false;
  s.restricted=true;CHECK(!y_may_start(&s,type));s.restricted=false;
  s.asleep=true;CHECK(!y_may_start(&s,type));s.asleep=false;
  uint32_t t=UINT32_MAX-105u;
  y_path_read(&p,!usb,t);
  y_path_read(&p,usb,t+8);
  y_path_read(&p,usb,t+307);
  CHECK(!y_fresh_start(&s,type,&p,4000,usb,1,0));
  y_path_read(&p,usb,t+308);
  CHECK(y_fresh_start(&s,type,&p,4000,usb,1,0));
  y_path_read(&p,usb,t+10);
  CHECK(y_fresh_start(&s,type,&p,4000,usb,1,0));
 }
 CHECK(!y_may_start(&s,(enum y_load)3));
 printf("PASS %u load/USB/ADC points, fresh and stale paths, PG bounce, time wrap, 223 mA charging bias\n",cases);
 return 0;
}
