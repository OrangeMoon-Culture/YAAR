#ifndef YAAR_CADENCE_H
#define YAAR_CADENCE_H
#include <stdint.h>

#define EP_SYNC_REFRESH_MS 38u
#define EP_SYNC_SPANS 32u
/* Estimate the equivalent refresh period seen at a random point in time.
 * A 70 ms interval is more likely to be sampled than a 40 ms one. Retain
 * only local periods, no remote timing or identities. Zero asks for
 * nominal compensation, including the first frame after a long stall. */
struct ep_cadence { uint8_t slot[EP_SYNC_SPANS],next; };
static inline unsigned ep_period(struct ep_cadence *h,uint32_t span){
 if(span<EP_SYNC_REFRESH_MS||span>200u){
  for(unsigned i=0;i<EP_SYNC_SPANS;i++)h->slot[i]=0;
  h->next=0;return 0;
 }
 h->slot[h->next]=(uint8_t)span;
 h->next=(uint8_t)((h->next+1u)%EP_SYNC_SPANS);
 if(span>96u)return 0;
 unsigned total=0,squares=0;
 for(unsigned i=0;i<EP_SYNC_SPANS;i++){
  unsigned v=h->slot[i];total+=v;squares+=v*v;
 }
 unsigned estimate=(squares+total/2u)/total;
 return estimate<96u?estimate:96u;
}
#endif
