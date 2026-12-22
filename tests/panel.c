#include "panel.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(v) do{if(!(v)){fprintf(stderr,"%d: %s\n",__LINE__,#v);exit(1);}}while(0)

static uint8_t image[EP_PAPER_BYTES],seen[EP_PAPER_BYTES];
static unsigned mode,op,fail_at,rx,refreshes,turns;
static bool on,slept;
static int hw_power(bool high){
 CHECK(on!=high);on=high;turns++;
 if(high&&++op==fail_at)return -1;
 return 0;
}
static int hw_reset(void){CHECK(on);return ++op==fail_at?-1:0;}
static int hw_busy(void){
 CHECK(on);
 if(mode==1)return 1;
 if(mode==2)return 0;
 if(mode==3)return -1;
 return refreshes==2&&op++<66;
}
static int hw_command(uint8_t cmd,const uint8_t *data,size_t n){
 CHECK(on&&!slept);
 if(cmd==0x20)refreshes++;
 if(cmd==0x10){CHECK(n==1&&data[0]==1&&rx==5000);slept=true;}
 return ++op==fail_at?-1:0;
}
static int hw_send(const uint8_t *data,size_t n){
 CHECK(on&&!slept&&rx+n<=5000&&refreshes==1);
 memcpy(seen+rx,data,n);rx+=(unsigned)n;
 return ++op==fail_at?-1:0;
}
static const struct y_panel_ops hw={hw_power,hw_reset,hw_busy,hw_command,hw_send};
static int trial(unsigned problem,unsigned at){
 struct y_panel p;
 uint32_t now=UINT32_MAX-250;
 mode=problem;fail_at=at;
 rx=op=refreshes=turns=0;on=slept=false;
 memset(seen,0,sizeof seen);
 panel_init(&p,hw,now,true);
 CHECK(!panel_can_refresh(&p,now));
 CHECK(!panel_can_refresh(&p,now+Y_REFRESH_MIN-1));
 now+=Y_REFRESH_MIN;
 CHECK(panel_can_refresh(&p,now));
 CHECK(panel_start(&p,now,NULL)<0);
 int result=panel_start(&p,now,image);
 if(result==0)CHECK(panel_start(&p,now,image)<0);
 for(int i=0;i<1000&&!result;i++)result=panel_poll(&p,now+=15);
 CHECK(result!=0&&!on&&p.stage==Y_PANEL_OFF&&!p.image&&turns==2);
 CHECK(!panel_can_refresh(&p,now+Y_REFRESH_MIN-1));
 CHECK(panel_can_refresh(&p,now+Y_REFRESH_MIN));
 if(result==1)CHECK(slept&&refreshes==2&&rx==5000&&!memcmp(seen,image,5000));
 return result;
}
int main(void){
 for(unsigned i=0;i<sizeof image;i++)image[i]=(uint8_t)(i*37u+11u);
 CHECK(trial(0,0)==1);
 CHECK(trial(1,0)<0&&trial(2,0)<0&&trial(3,0)<0);
 for(unsigned i=1;i<=41;i++)CHECK(trial(0,i)<0);
 printf("PASS 5000-byte full refresh, 180s cooldown, 41 I/O interruptions, BUSY high/low/error, rail off\n");
 return 0;
}
