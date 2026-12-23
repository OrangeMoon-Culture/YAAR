/* TI DRV2605L on a dedicated, switched two-wire bus. D2 only. */
#ifndef YAAR_HAPTICS_H
#define YAAR_HAPTICS_H
#include "instruments.h"
#define Y_DRV 0x5au
#define Y_LRA_CLAMP 41u
#define Y_LRA_PERIOD 43u
#define Y_LRA_RAMP_MS 3u
#define Y_LRA_COOL_MS 32u
#define Y_LRA_SETUP_MS 35u
#define Y_LRA_CUTOFF_MS 95u
#define Y_LRA_POLL_MS 10u
enum y_lra_result {
 Y_LRA_OK=0, Y_LRA_LINES, Y_LRA_BUS, Y_LRA_PART, Y_LRA_DRIVER, Y_LRA_CONFIG, Y_LRA_TIME
};
struct y_haptic_port {
 struct y_bus bus;
 /* All callbacks use bus.ctx. Arm must sample supply, then start a non-renewable
  * hardware one-shot. 1 = started, 0 = no power permission, -1 = hardware fault.
  * Cut always floats both lines before clearing the one-shot's output. */
 int (*arm)(void *);
 void (*cut)(void *);
 uint32_t (*now)(void *);
 void (*delay)(void *,unsigned ms);
};
struct y_lra {
 uint32_t start,off,last_check;
 enum y_lra_result fault;
 bool running,held,cooling;
};
enum y_lra_result y_haptic(struct y_lra *,const struct y_haptic_port *,bool requested);
#endif
