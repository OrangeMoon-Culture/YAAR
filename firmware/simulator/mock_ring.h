#ifndef YAAR_MOCK_RING_H
#define YAAR_MOCK_RING_H
#include "ring.h"
#include "link.h"
/* Simulated peripherals only. The sequencing and error handling live in core/ring.c. */
struct lamp_model {
 struct y_ring ring;
 struct ep *pass;
 bool enabled,watch;
 uint8_t wait,fault,reason;
 uint8_t regs[64];
 uint16_t starts,frames;
};
void lamp_init(struct lamp_model *,struct ep *);
void lamp_poll(struct lamp_model *,struct y_device *);
#endif
