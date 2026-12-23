#ifndef YAAR_AGENDA_H
#define YAAR_AGENDA_H
#include "nvm.h"
#define Y_AGENDA_ROWS 5u
#define Y_AGENDA_INFO_BYTES 25u
#define Y_AGENDA_GRACE 45u
#define Y_AGENDA_MARGIN 15u
struct y_device;
struct y_agenda {
 struct ep_plan plan;
 uint32_t due[Y_AGENDA_ROWS];
 uint8_t lead[Y_AGENDA_ROWS],count;
 bool dark,error,cleanup,deferred;
};
void y_agenda_restore(struct y_device *);
int y_agenda_set(struct y_device *,const uint8_t *,unsigned);
void y_agenda_info(const struct y_device *,uint8_t out[Y_AGENDA_INFO_BYTES]);
void y_agenda_poll(struct y_device *);
#endif
