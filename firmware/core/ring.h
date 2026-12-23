#ifndef YAAR_RING_H
#define YAAR_RING_H
#include "instruments.h"
#define Y_LP 0x30u
#define Y_COLOURS 30u
#define Y_RING_RETRY_MS 3000u
#include "demand.h"
/* Maximum gap after a lit frame. A zero must release immediately even
 * when this call shares the previous millisecond. */
enum y_blank { Y_BLANK_OFF=0, Y_GAP=250, Y_HEART_GAP=300 };
enum y_switch { Y_DISABLE, Y_ENABLE, Y_MONITOR };
enum y_lamp_result { Y_LAMP_OK, Y_LAMP_DIM, Y_LAMP_RAIL, Y_LAMP_BUS, Y_LAMP_COOLDOWN, Y_LAMP_LOCKED };
struct y_lamp_io {
 struct y_bus bus;
 /* All callbacks use bus.ctx. Select returns zero on success.
  * ENABLE may return Y_POWER_DEFER before asserting the rail.
  * MONITOR arms the falling edge latch before enabling current sinks.
  * Good returns exactly 0 or 1, or a negative error. */
 int (*select)(void *,enum y_switch);
 int (*good)(void *);
 int (*millivolts)(void *);
 void (*wait_ms)(void *);
};
struct y_ring {
 struct y_lamp_io io;
 uint32_t lit,failed,previous_fault,probe_at;
 uint8_t strikes;
 bool active,retry,uncertain,probing;
 uint8_t last[Y_COLOURS];
};
static inline bool y_ring_held(const struct y_ring *r){return r->strikes>=3;}
enum y_lamp_result y_ring_loss(struct y_ring *,uint32_t now);
enum y_lamp_result y_ring_probe(struct y_ring *,uint32_t now,const uint8_t *rgb);
enum y_lamp_result y_ring_off(struct y_ring *);
enum y_lamp_result y_ring_render(struct y_ring *,uint32_t now,const uint8_t *rgb,enum y_blank keep);
#endif
