#ifndef YAAR_CONTROLS_H
#define YAAR_CONTROLS_H
#include "echo.h"
#define Y_CC_LEASE_MS 34u
#define Y_CC_PERIOD_MS 10u
#define Y_CC_MAX_GAP_MS (Y_CC_PERIOD_MS*2u+4u)
#define Y_CC_QUALIFY_MS 60u
#define Y_MOTOR_LEASE_MS 110u
#define Y_KEY_HOLD_MS 2000u
#define Y_KEY_DEBOUNCE_MS 24u
#define Y_KEY_DOUBLE_MS 320u
#define Y_KEY_CHORD_MS 180u

struct y_buttons {
 uint32_t edge,down,up;
 uint8_t raw,stable,gesture,pending;
 bool fired,boot,second;
};
void y_keys_init(struct y_buttons *,uint8_t raw,uint32_t now);
int y_keys_step(struct y_buttons *,uint8_t raw,uint32_t now);
bool y_keys_active(const struct y_buttons *);
/* Q4 and PGOOD must be observed together and over several fresh battery readings.
 * This is load management only. The comparator and charger inhibit work independently. */
struct y_pack {
 uint32_t since,fresh;
 uint8_t good;
 bool on;
};
bool y_pack_step(struct y_pack *,uint32_t now,bool usb,bool thermal,unsigned mv,bool fresh);
struct y_cc {
 uint32_t since,last;
 uint8_t side;
 bool on;
};
unsigned y_cc_side(int cc1_mv,int cc2_mv);
bool y_cc_step(struct y_cc *,uint32_t now,bool power_good,int cc1_mv,int cc2_mv);
uint16_t y_adc_mv(unsigned raw,bool battery);
#endif
