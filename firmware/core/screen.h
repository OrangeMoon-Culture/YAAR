#ifndef YAAR_SCREEN_H
#define YAAR_SCREEN_H
#include "link.h"
#define Y_SCREEN_INFO_BYTES 16
/* Shared display policy. Only an explicit request or a matching receipt may start a refresh. */
void y_screen_boot(struct y_device *,bool);
void y_screen_restore(struct y_device *);
void y_screen_clear(struct y_device *);
int y_screen_before_edit(struct y_device *,unsigned);
int y_screen_request(struct y_device *,unsigned);
void y_screen_keys(struct y_device *);
bool y_screen_due(struct y_device *);
const uint8_t *y_screen_begin(struct y_device *);
void y_screen_finish(struct y_device *,enum y_screen);
void y_screen_info(struct y_device *,uint8_t[Y_SCREEN_INFO_BYTES]);
#endif
