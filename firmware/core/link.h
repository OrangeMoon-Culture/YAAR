#ifndef YAAR_LINK_H
#define YAAR_LINK_H
#include "nvm.h"
#include "models.h"
#include "energy.h"
#include "daylight.h"
#include "agenda.h"
#define YAAR_RX 244
#define YAAR_TX 244
#define YAAR_INFO 76
#define YAAR_IMAGE_LIMIT (0x62000u-0x1000u)
#define YAAR_AGE 1800u
#ifndef YAAR_MAJOR
#define YAAR_MAJOR 1
#define YAAR_MINOR 12
#define YAAR_PATCH 0
#endif
#define YAAR_FORMAT 1
enum y_op {
 Y_AUTH=1, Y_INFO, Y_CLOCK, Y_BIND, Y_CONFIG, Y_LOCATE, Y_TIMER, Y_CALL,
 Y_READ=16, Y_ACK, Y_RELEASE,
 Y_PAPER=32, Y_PUT, Y_SAVE, Y_SHOW, Y_PANEL, Y_ERASE, Y_PAGE_READ, Y_SCREEN_INFO,
 Y_UPGRADE=48, Y_SEND, Y_APPLY, Y_ABORT,
 Y_TEST=64, Y_HEALTH, Y_GOAL, Y_LAMP_CHECK, Y_AGENDA, Y_AGENDA_INFO, Y_NEXT, Y_GROUP_LIGHT, Y_JOURNAL, Y_DAYLIGHT
};
enum y_code {
 Y_OK, Y_UNKNOWN, Y_ACCESS, Y_ARGUMENT, Y_STATE, Y_CONFLICT, Y_IO, Y_POWER, Y_CRC, Y_BUSY, Y_IMAGE
};
enum y_job { Y_IDLE, Y_PAPER_JOB, Y_FW_JOB };
enum y_screen { Y_NONE, Y_WAITING, Y_DRAWING, Y_DONE, Y_PANEL_FAILURE, Y_NEED_POWER };
enum y_fault {
 YF_SENSOR=1, YF_LED=2, YF_ADC=4, YF_PANEL=8, YF_STORE=16, YF_RADIO=32, YF_KEY=64,
 YF_OTA=128, YF_OVERRUN=256, YF_WATCHDOG=512, YF_TIME=1024, YF_GUARD=2048,YF_LED_RAIL=4096,YF_HAPTIC=8192,YF_WINDOW=16384
};
struct y_port {
 int (*mac)(const uint8_t *,size_t,const uint8_t *,size_t,uint8_t[32]);
 int (*begin)(uint32_t);
 int (*write)(const uint8_t *,size_t);
 int (*finish)(uint32_t,uint32_t);
 void (*cancel)(void);
};
struct y_view {
 struct ep_revision revision;
 uint8_t page;
 bool target,approved,restored,white;
};
struct y_device {
 struct y_view view;
 uint32_t refreshed;
 bool cooled;
 struct ep *s;
 struct ep_nvm *n;
 struct y_port port;
 struct y_energy energy;
 struct y_agenda agenda;
 struct y_window day;
 uint8_t model,owner[16],salt[16],nonce[16],panel,cards,screen,charging,usb_high;
 uint8_t job,job_page,send_after,test,attempts;
 uint8_t paper[EP_PAPER_BYTES];
 uint16_t faults;
 uint32_t seq,size,pos,crc,desired,last_slot,drops,test_at;
 uint32_t group_light_at;
 bool group_light_pending;
 bool ready,authenticated,reboot,closed,released,lamp_hold,probe,lamp_missing;
 uint32_t lamp_failed;
};
static inline bool y_usb_limit(const struct y_device *d){
 return d->s->usb&&(!d->usb_high||d->energy.usb_hold);
}
bool y_owner_read(const uint8_t page[28],unsigned model,uint8_t owner[16]);
void y_init(struct y_device *,struct ep *,struct ep_nvm *,struct y_port,uint8_t,const uint8_t[16]);
int y_restore(struct y_device *);
int y_persist(struct y_device *);
int y_rotate(struct y_device *);
void y_open(struct y_device *,const uint8_t[16],uint8_t hello[20]);
void y_close(struct y_device *);
size_t y_handle(struct y_device *,const uint8_t *,size_t,uint8_t[YAAR_TX]);
#endif
