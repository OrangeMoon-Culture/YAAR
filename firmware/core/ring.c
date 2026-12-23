/* TPS61252 and LP5030 share EN. Never request current from an unqualified rail.
 * GPIO monitoring has its own path to remove EN if the application stalls. */
#include "ring.h"
#include <string.h>

enum y_lamp_result y_ring_off(struct y_ring *r){
 r->active=r->probing=false;
 r->uncertain=!r->io.select||r->io.select(r->io.bus.ctx,Y_DISABLE);
 memset(r->last,0,sizeof r->last);
 return r->uncertain?Y_LAMP_RAIL:Y_LAMP_OK;
}
static enum y_lamp_result fault(struct y_ring *r,uint32_t t,enum y_lamp_result cause){
 /* Suppress a persistent fault without treating a normal low battery as one.
  * A failed manual probe never starts a fresh series of automatic retries. */
 if((cause==Y_LAMP_BUS||cause==Y_LAMP_RAIL)&&!y_ring_held(r)){
  if(t-r->previous_fault>=60000u)r->strikes=0;
  ++r->strikes;r->previous_fault=t;
 }
 r->failed=t;
 r->retry=true;
 return y_ring_off(r)?Y_LAMP_RAIL:cause;
}
enum y_lamp_result y_ring_loss(struct y_ring *r,uint32_t now){
 return fault(r,now,Y_LAMP_RAIL);
}
static enum y_lamp_result write(struct y_ring *r,uint8_t reg,const uint8_t *b,size_t n){
 struct y_lamp_io *io=&r->io;
 if(io->good(io->bus.ctx)!=1)return Y_LAMP_RAIL;
 int result=io->bus.write(io->bus.ctx,Y_LP,reg,b,n);
 if(io->good(io->bus.ctx)!=1)return Y_LAMP_RAIL;
 return result?Y_LAMP_BUS:Y_LAMP_OK;
}
static enum y_lamp_result start(struct y_ring *r){
 struct y_lamp_io *io=&r->io;
 void *ctx=io->bus.ctx;
 if(!io->select||!io->good||!io->millivolts||!io->wait_ms)return Y_LAMP_RAIL;
 if(!io->bus.read||!io->bus.write)return Y_LAMP_BUS;
 if(io->good(ctx)!=0)return Y_LAMP_RAIL;
 int mv=io->millivolts(ctx);
 if(mv<Y_RING_MIN_MV||mv>Y_RING_MAX_MV)return Y_LAMP_DIM;
 int result=io->select(ctx,Y_ENABLE);
 if(result)return result==Y_POWER_DEFER?Y_LAMP_DIM:Y_LAMP_RAIL;
 /* Wait for two consecutive highs. Also covers tEN_H and the blanking
  * interval used in the input-current simulation. */
 unsigned high=0;
 for(unsigned i=0;i<6&&high<2;i++){
  io->wait_ms(ctx);
  int good=io->good(ctx);
  if(good!=0&&good!=1)return Y_LAMP_RAIL;
  high=good?high+1:0;
 }
 if(high!=2||io->select(ctx,Y_MONITOR))return Y_LAMP_RAIL;
 const uint8_t enable=0x40,config=0x1c;
 enum y_lamp_result e=write(r,0,&enable,1);
 if(e)return e;
 e=write(r,1,&config,1); /* linear scale, power save, auto-increment, dithering */
 if(e)return e;
 uint8_t check=0;
 result=io->bus.read(ctx,Y_LP,1,&check,1);
 if(io->good(ctx)!=1)return Y_LAMP_RAIL;
 if(result||check!=config)return Y_LAMP_BUS;
 r->active=true;
 return Y_LAMP_OK;
}
static enum y_lamp_result apply(struct y_ring *r,uint32_t now,const uint8_t *rgb,bool probe,enum y_blank keep){
 if(r->uncertain&&y_ring_off(r))return Y_LAMP_RAIL;
 if(!rgb)return fault(r,now,Y_LAMP_BUS);
 bool lit=false;
 for(unsigned i=0;i<Y_COLOURS;i++)lit=lit||rgb[i];
 if(r->active&&r->io.good(r->io.bus.ctx)!=1)return fault(r,now,Y_LAMP_RAIL);
 if(!lit&&(!keep||!r->active||now-r->lit>(unsigned)keep))return r->active?y_ring_off(r):Y_LAMP_OK;
 if(!r->active){
  if(y_ring_held(r)&&!probe)return Y_LAMP_LOCKED;
  if(r->retry&&now-r->failed<Y_RING_RETRY_MS)return Y_LAMP_COOLDOWN;
  r->retry=false;
  enum y_lamp_result e=start(r);
  if(e)return fault(r,now,e);
  if(probe){r->probing=true;r->probe_at=now;}
 }
 if(r->probing&&lit&&now-r->probe_at>=600u){
  r->strikes=0;r->probing=false;
 }
 if(lit)r->lit=now;
 if(!memcmp(r->last,rgb,Y_COLOURS))return Y_LAMP_OK;
 enum y_lamp_result result=write(r,0x14,rgb,Y_COLOURS);
 if(result)return fault(r,now,result);
 memcpy(r->last,rgb,Y_COLOURS);
 return Y_LAMP_OK;
}
enum y_lamp_result y_ring_render(struct y_ring *r,uint32_t now,const uint8_t *rgb,enum y_blank keep){
 return apply(r,now,rgb,false,keep);
}
enum y_lamp_result y_ring_probe(struct y_ring *r,uint32_t now,const uint8_t *rgb){
 if(!y_ring_held(r)||r->active)return Y_LAMP_LOCKED;
 return apply(r,now,rgb,true,Y_GAP);
}
