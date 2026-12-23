/* A stored card and the last completed physical refresh are separate facts.
 * No output when a slot is only uploaded, erased, replaced or recovered without
 * a matching receipt. A completion confirms BUSY and SPI, never visible ink. */
#include "screen.h"
#include "panel.h"
#include "demand.h"

static bool all_white(const uint8_t *image){
 for(unsigned i=0;i<EP_PAPER_BYTES;i++)if(image[i]!=255)return false;
 return true;
}
static const uint8_t *matching(struct y_device *d){
 const struct y_view *v=&d->view;
 if(!v->target||v->page!=d->s->page||!d->s->bound||!d->panel||
    !(d->cards&(1u<<v->page)))return NULL;
 struct ep_revision id;
 const uint8_t *p=ep_card(d->n,v->page,&id);
 return p&&id.number==v->revision.number&&id.crc==v->revision.crc?p:NULL;
}
void y_screen_boot(struct y_device *d,bool guard){
 d->refreshed=d->s->now;
 d->cooled=!guard;
}
void y_screen_clear(struct y_device *d){
 d->view=(struct y_view){.page=d->s->page};
 d->screen=Y_NONE;
 d->s->actions&=~EP_W_PAGE;
}
void y_screen_restore(struct y_device *d){
 y_screen_clear(d);
 unsigned page=d->view.page;
 if(!d->s->bound||!d->panel||!(d->cards&(1u<<page)))return;
 struct ep_revision id;
 if(!ep_displayed(d->n,page,&id))return;
 /* Maintenance can resume after a full day. Do not claim success this boot. */
 d->view=(struct y_view){.page=page,.target=true,.revision=id,.approved=true,.restored=true};
 const uint8_t *p=matching(d);
 if(!p)y_screen_clear(d);else d->view.white=all_white(p);
}
int y_screen_before_edit(struct y_device *d,unsigned page){
 if(page>1||d->screen==Y_DRAWING)return -1;
 if(page!=d->view.page)return 0;
 /* Publish the revocation BEFORE touching either NOR copy, even for identical pixels.
  * Idempotent settings writes skip physical flash if no grant exists. */
 y_screen_clear(d);
 return y_persist(d);
}
int y_screen_request(struct y_device *d,unsigned page){
 struct ep *s=d->s;
 if(page>1)return Y_ARGUMENT;
 if(!s->bound||!d->panel||!(d->cards&(1u<<page))||d->screen==Y_DRAWING||d->job)return Y_STATE;
 struct ep_revision id;
 const uint8_t *p=ep_card(d->n,page,&id);
 if(!p){d->faults|=YF_STORE;return Y_IO;}
 if(page==d->view.page&&d->view.target&&d->view.revision.number==id.number&&d->view.revision.crc==id.crc){
  /* The very same immutable revision can be retried without erasing settings. */
  s->page=page;d->screen=Y_WAITING;return Y_OK;
 }
 uint8_t before=d->view.page;
 s->page=page;
 y_screen_clear(d);
 if(y_persist(d)){s->page=before;y_screen_clear(d);return Y_IO;}
 d->view=(struct y_view){.page=page,.target=true,.revision=id,.white=all_white(p)};
 d->screen=Y_WAITING;
 return Y_OK;
}
void y_screen_keys(struct y_device *d){
 struct ep *s=d->s;
 if(!(s->actions&EP_W_PAGE))return;
 s->actions&=~EP_W_PAGE;
 unsigned requested=s->page;
 s->page=d->view.page;
 if(!s->connected)(void)y_screen_request(d,requested);
}
static uint32_t remaining(struct y_device *d){
 uint32_t dt=d->s->now-d->refreshed;
 if(dt>=Y_REFRESH_MIN)d->cooled=true;
 return d->cooled?0:Y_REFRESH_MIN-dt;
}
bool y_screen_due(struct y_device *d){
 struct ep *s=d->s;
 if(!d->view.target||!d->panel||!s->bound||d->reboot||d->released||d->screen==Y_DRAWING)return false;
 if(d->view.approved&&s->now-d->refreshed>=Y_REFRESH_DAILY&&
    (d->screen==Y_DONE||d->screen==Y_NONE))d->screen=Y_WAITING;
 if(d->screen!=Y_WAITING&&d->screen!=Y_NEED_POWER)return false;
 if(d->job||d->test||s->tone||s->cue_row||s->peek_band||s->armed||s->confirmed||s->locating)return false;
 if(!y_may_start(s,Y_LOAD_PAPER)){d->screen=Y_NEED_POWER;return false;}
 d->screen=Y_WAITING;
 return remaining(d)==0;
}
const uint8_t *y_screen_begin(struct y_device *d){
 if(!y_screen_due(d))return NULL;
 const uint8_t *image=matching(d);
 if(!image){
  y_screen_clear(d);d->faults|=YF_STORE;d->screen=Y_PANEL_FAILURE;
  (void)y_persist(d);
  return NULL;
 }
 d->screen=Y_DRAWING;
 d->refreshed=d->s->now;
 d->cooled=false;
 return image;
}
void y_screen_finish(struct y_device *d,enum y_screen state){
 if(d->screen!=Y_DRAWING)return;
 d->refreshed=d->s->now;d->cooled=false;
 if(state==Y_NEED_POWER){d->screen=Y_NEED_POWER;return;}
 if(state==Y_DONE&&matching(d)){
  d->screen=Y_DONE;
  d->view.approved=true;d->view.restored=false;
  if(!y_persist(d))return;
 }else d->faults|=(state==Y_DONE?YF_STORE:YF_PANEL);
 y_screen_clear(d);d->screen=Y_PANEL_FAILURE;
 (void)y_persist(d);
}
void y_screen_info(struct y_device *d,uint8_t b[Y_SCREEN_INFO_BYTES]){
 if(d->view.target&&d->screen!=Y_DRAWING&&!matching(d)){
  y_screen_clear(d);d->faults|=YF_STORE;d->screen=Y_PANEL_FAILURE;
 }
 const struct y_view *v=&d->view;
 b[0]=1;b[1]=d->screen;b[2]=v->page;
 b[3]=v->target|(v->approved<<1)|(v->restored<<2)|(v->white<<3);
 ep_put32(b+4,v->revision.number);ep_put32(b+8,v->revision.crc);
 ep_put32(b+12,remaining(d));
}
