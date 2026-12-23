#ifndef YAAR_LAMP_POLICY_H
#define YAAR_LAMP_POLICY_H
#include "ring.h"
#include "link.h"
/* Drive the same test pattern, lock and diagnostics on hardware and the browser bench. */
#define Y_USB_PWM 300u
void y_light_budget(struct ep_output *,bool limit);
void y_test_pattern(struct y_device *,struct ep_output *);
enum y_lamp_result y_lamp_update(struct y_device *,struct y_ring *,const struct ep *,uint32_t now,const uint8_t *);
void y_lamp_status(struct y_device *,const struct y_ring *,enum y_lamp_result);
#endif
