#ifndef YAAR_PANEL_H
#define YAAR_PANEL_H
#include "nvm.h"
#define Y_REFRESH_MIN 180000u
#define Y_REFRESH_DAILY 86400000u
#define Y_PANEL_SIGNALS 6
struct y_panel_isolation {
 int (*suspend)(void);
 int (*disconnect)(unsigned);
 int (*cut)(void);
};
int panel_isolate(const struct y_panel_isolation *,bool *);
struct y_panel_ops {
 int (*power)(bool);
 int (*reset)(void);
 int (*busy)(void);
 int (*command)(uint8_t,const uint8_t *,size_t);
 int (*send)(const uint8_t *,size_t);
};
enum panel_stage {Y_PANEL_OFF,Y_RAIL,Y_RESET,Y_SOFT,Y_WAVE,Y_SEND_DATA,Y_DISPLAY,Y_SLEEP};
struct y_panel {
 struct y_panel_ops ops;
 const uint8_t *image;
 uint32_t t,refresh;
 unsigned used;
 enum panel_stage stage;
 bool seen_busy,waited;
};
void panel_init(struct y_panel *,struct y_panel_ops,uint32_t now,bool previously_used);
bool panel_can_refresh(struct y_panel *,uint32_t now);
int panel_start(struct y_panel *,uint32_t now,const uint8_t *page);
int panel_poll(struct y_panel *,uint32_t now);
int panel_stop(struct y_panel *);
#endif
