/* Waveshare B/W V2 and GDEY0154D67, 200 x 200. OTP full update. Treat an absent BUSY high pulse
 * as a fault: a disconnected daughter board reads low through R13, not "done".
 */
#include "panel.h"
/* Even one output left driven above a switched-off module can feed it through
 * an input. A failed suspend retains the bus reference for a later retry. */
int panel_isolate(const struct y_panel_isolation *ops,bool *acquired){
 if(*acquired){
  if(ops->suspend())return -1;
  *acquired=false;
 }
 bool failed=false;
 for(unsigned i=0;i<Y_PANEL_SIGNALS;i++)if(ops->disconnect(i))failed=true;
 return failed?-1:ops->cut();
}
void panel_init(struct y_panel *p,struct y_panel_ops ops,uint32_t now,bool previously_used,enum y_panel_type type){
 *p=(struct y_panel){.ops=ops,.type=type,.refresh=now,.waited=!previously_used};
}
bool panel_can_refresh(struct y_panel *p,uint32_t now){
 if(now-p->refresh>=Y_REFRESH_MIN)p->waited=true;
 return p->stage==Y_PANEL_OFF&&p->waited;
}
static void go(struct y_panel *p,enum panel_stage stage,uint32_t now){
 p->stage=stage;p->t=now;
}
int panel_stop(struct y_panel *p){
 bool active=p->stage!=Y_PANEL_OFF;
 int rc=active?p->ops.power(false):0;
 if(active&&p->ops.clock_ms)p->refresh=p->ops.clock_ms();
 p->stage=Y_PANEL_OFF;p->image=NULL;
 return rc;
}
int panel_start(struct y_panel *p,uint32_t now,const uint8_t *page){
 if((p->type!=Y_WS_V2&&p->type!=Y_GDEY_D67)||!page||!panel_can_refresh(p,now))return -1;
 int enabled=p->ops.power(true);
 if(enabled==Y_POWER_DEFER)return Y_POWER_DEFER;
 if(p->ops.clock_ms)now=p->ops.clock_ms();
 p->image=page;p->refresh=now;p->waited=false;p->seen_busy=false;p->used=0;
 go(p,Y_RAIL,now);
 if(enabled){panel_stop(p);return -1;}
 return 0;
}
static int init_waveform(struct y_panel *p){
 bool raw=p->type==Y_GDEY_D67;
 /* Sequential x+, y-. On D67 use the supplier's full-update OTP
  * sequence. The C2 module loads the temperature/LUT separately. */
 const uint8_t settings[][6]={
  {0x01,3,199,0,raw?0:1},{0x11,1,1},
  {0x44,2,0,24},{0x45,4,199,0,0,0},
  {0x3c,1,raw?5:1},{0x18,1,0x80},
 };
 for(size_t i=0;i<sizeof settings/sizeof settings[0];i++){
  const uint8_t *s=settings[i];
  if(p->ops.command(s[0],s+2,s[1]))return -1;
 }
 if(!raw&&(p->ops.command(0x22,(uint8_t[]){0xb1},1)||p->ops.command(0x20,NULL,0)))return -1;
 return 0;
}
_Static_assert(EP_PAPER_BYTES==25u*200u,"one bit per pixel");
/* The F-face glass is mounted 90 degrees counterclockwise, flex to the
 * right. Correct on the wire: source (x,y) -> (199-y,x), byte MSB first.
 * Each transfer holds exactly eight rows. No writes to the canonical NOR
 * bitmap, no second 5 kB copy, and no rotation in readback or receipts. */
static const uint8_t *frame_tile(struct y_panel *p){
 if(p->type==Y_WS_V2)return p->image+p->used;
 const unsigned column=p->used/200u;
 for(unsigned row=0;row<8;row++){
  for(unsigned x=0;x<25;x++){
   unsigned value=0;
   for(unsigned k=0;k<8;k++){
    unsigned y=199-(8*x+k);
    value=(value<<1)|((p->image[25*y+column]>>(7-row))&1);
   }
   p->tile[row*25+x]=(uint8_t)value;
  }
 }
 return p->tile;
}
static int op(struct y_panel *p,uint8_t cmd,uint8_t value){
 return p->ops.command(cmd,&value,1);
}
int panel_poll(struct y_panel *p,uint32_t now){
 if(p->stage==Y_PANEL_OFF)return 0;
 uint32_t dt=now-p->t;
 int busy=p->ops.busy();
 if(busy<0||dt>10000u)goto fail;
 switch(p->stage){
 case Y_RAIL:
  if(dt<25)return 0;
  if(p->ops.reset(p->type==Y_GDEY_D67?10:2))goto fail;
  go(p,Y_RESET_HIGH,now);break;
 case Y_RESET_HIGH:
  /* Measure released time after the blocking low pulse, even if preempted. */
  go(p,Y_RESET,now);break;
 case Y_RESET:
  if(dt<25||busy)return 0;
  if(p->ops.command(0x12,NULL,0))goto fail;
  go(p,Y_SOFT,now);break;
 case Y_SOFT:
  if(dt<15||busy)return 0;
  if(init_waveform(p))goto fail;
  go(p,Y_WAVE,now);break;
 case Y_WAVE:
  if(dt<15||busy)return 0;
  if(op(p,0x4e,0)||p->ops.command(0x4f,(uint8_t[]){199,0},2)||p->ops.command(0x24,NULL,0))goto fail;
  go(p,Y_SEND_DATA,now);break;
 case Y_SEND_DATA:
  if(busy||p->used>EP_PAPER_BYTES-sizeof p->tile||p->used%sizeof p->tile)goto fail;
  if(p->ops.send(frame_tile(p),sizeof p->tile))goto fail;
  p->used+=sizeof p->tile;
  if(p->used==EP_PAPER_BYTES){
   if(op(p,0x22,p->type==Y_GDEY_D67?0xf7:0xc7)||p->ops.command(0x20,NULL,0))goto fail;
   go(p,Y_DISPLAY,now);
  }
  break;
 case Y_DISPLAY:
  if(busy){p->seen_busy=true;return 0;}
  if(!p->seen_busy){if(dt>500)goto fail;return 0;}
  if(op(p,0x10,1))goto fail;
  go(p,Y_SLEEP,now);break;
 case Y_SLEEP:
  if(dt<110)return 0;
  p->refresh=now;
  return panel_stop(p)?-1:1;
 default:goto fail;
 }
 return 0;
fail:
 p->refresh=now;
 panel_stop(p);
 return -1;
}
