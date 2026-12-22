#ifndef YAAR_LAMP_POLICY_H
#define YAAR_LAMP_POLICY_H
#include "ring.h"
#include "link.h"
/* Drive the same test pattern, lock and diagnostics on hardware and the browser bench. */
void y_test_pattern(struct y_device *,struct ep_output *);
enum y_lamp_result y_lamp_update(struct y_device *,struct y_ring *,uint32_t now,const uint8_t *);
void y_lamp_status(struct y_device *,const struct y_ring *,enum y_lamp_result);
#endif
