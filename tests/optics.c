#include "echo.h"
#include "optics.h"
#include <stdio.h>
#include <stdlib.h>
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d: %s\n",__LINE__,#x);exit(1);}}while(0)
int main(void){
 uint8_t start[30],pins[30],back[30];
 static const uint8_t expected[]={5,4,3,2,1,10,9,8,7,6};
 for(unsigned i=0;i<30;i++)start[i]=(uint8_t)(i+1);
 y_apfa_reverse(pins,start);y_apfa_reverse(back,pins);
 CHECK(!memcmp(start,back,sizeof back));
 for(unsigned i=0;i<10;i++)CHECK(!memcmp(start+3*i,pins+3*(expected[i]-1),3));
 uint8_t neutral[]={255,255,255};
 y_apfa_mix(neutral);
 CHECK(neutral[0]==255&&neutral[1]==57&&neutral[2]==33);
 /* Signed matrix with a negative coefficient must saturate, never wrap.
  * A chromatic input must not turn into a negative electrical load. */
 for(unsigned r=0;r<256;r++)for(unsigned g=0;g<256;g++)for(unsigned b=0;b<256;b++){
  uint8_t pixel[]={(uint8_t)r,(uint8_t)g,(uint8_t)b};
  y_apfa_mix(pixel);
  CHECK((unsigned)pixel[0]+pixel[1]+pixel[2]<=r+g+b+1);
  CHECK(pixel[1]<=57&&pixel[2]<=35);
  CHECK(r||b||!pixel[2]);
 }
 static struct ep s;
 ep_init(&s,(uint8_t[]){1,0,0,0,0,0},0,1,true);
 s.cfg.mode=EP_SYNC;
 s.edge_lights=true;
 unsigned total=0;
 for(unsigned shade=0;shade<8;shade++)for(unsigned effect=0;effect<3;effect++)
  for(unsigned level=0;level<256;level++)for(unsigned t=0;t<2000;t+=40){
   s.phase=t;s.cfg.color=shade;s.cfg.brightness=level;s.cfg.effect=effect;
   struct ep_output o;
   ep_render(&s,&o);
   unsigned sum=0;
   for(unsigned i=0;i<10;i++)for(unsigned k=0;k<3;k++){
    CHECK(o.pixel[i][k]<=level);
    sum+=o.pixel[i][k];
   }
   CHECK(sum<=12*level+15);
   total++;
  }
 printf("PASS two-sided physical mapping, 16777216 APFA RGB inputs, %u D2 frames and current caps\n",total);
 return 0;
}
