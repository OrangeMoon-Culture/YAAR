#include "mock_ring.h"
#include <string.h>

static int select_rail(void *ctx,enum y_switch mode){
 struct lamp_model *m=ctx;
 if(mode==Y_MONITOR){m->watch=true;return 0;}
 m->enabled=mode==Y_ENABLE;
 m->watch=false;
 m->wait=0;
 if(m->enabled)m->starts++;
 else memset(m->regs,0,sizeof m->regs);
 return 0;
}
static int read_good(void *ctx){
 struct lamp_model *m=ctx;
 return m->fault==2||(m->enabled&&m->wait>=1&&m->fault!=1);
}
static int measure(void *ctx){
 return ((struct lamp_model *)ctx)->pass->battery;
}
static void tick(void *ctx){((struct lamp_model *)ctx)->wait++;}
static int reg_write(void *ctx,uint8_t address,uint8_t reg,const uint8_t *data,size_t n){
 struct lamp_model *m=ctx;
 if(!m->enabled||!m->watch||m->fault==3||address!=Y_LP||reg+n>sizeof m->regs)return -1;
 if(n>1){
  if(reg!=0x14||n!=Y_COLOURS||!(m->regs[0]&64)||!(m->regs[1]&8))return -1;
  m->frames++;
 }
 memcpy(m->regs+reg,data,n);
 return 0;
}
static int reg_read(void *ctx,uint8_t address,uint8_t reg,uint8_t *data,size_t n){
 struct lamp_model *m=ctx;
 if(!m->enabled||!m->watch||m->fault==3||address!=Y_LP||reg+n>sizeof m->regs)return -1;
 memcpy(data,m->regs+reg,n);
 return 0;
}
void lamp_init(struct lamp_model *m,struct ep *s){
 memset(m,0,sizeof *m);
 m->pass=s;
 m->ring.io=(struct y_lamp_io){{m,reg_read,reg_write},select_rail,read_good,measure,tick};
}
void lamp_poll(struct lamp_model *m,struct y_device *d){
 struct ep *s=m->pass;
 struct ep_output frame;
 ep_render(s,&frame);
 if(d&&d->test){
  if(s->now-d->test_at>3000||s->asleep||s->low)d->test=0;
  else{
   memset(frame.pixel,0,sizeof frame.pixel);
   frame.motor=d->test==4&&s->now-d->test_at<85;
   if(d->test<=3)for(unsigned i=0;i<EP_PIXELS;i++)frame.pixel[i][d->test-1]=72;
  }
 }
 if(!ep_high_load(s)||frame.motor||(d&&(d->job==Y_FW_JOB||d->screen==Y_DRAWING))){
  y_ring_off(&m->ring);
  return;
 }
 enum y_lamp_result result=y_ring_render(&m->ring,s->now,&frame.pixel[0][0]);
 if(result==Y_LAMP_BUS&&d)d->faults|=YF_LED;
 if(result==Y_LAMP_RAIL&&d)d->faults|=YF_LED_RAIL;
 if(result!=Y_LAMP_COOLDOWN&&(result||m->ring.active))m->reason=(uint8_t)result;
}
