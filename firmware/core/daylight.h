/* E1 side-looking VEML7700-TR. Values are counts at the window, not room lux.
 * Only the selected mode is stored in NOR. Two exposures live in RAM. */
#ifndef YAAR_DAYLIGHT_H
#define YAAR_DAYLIGHT_H
#include "instruments.h"

#define Y_ALS 0x10u
#define Y_ALS_ID 0xc481u
#define Y_DAY_BYTES 12u
#define Y_DAY_STALE 1800u
enum y_day_mode { Y_MANUAL, Y_ADAPT, Y_COVER };
enum y_window_phase { Y_UNCHECKED, Y_REST, Y_WIDE, Y_DETAIL, Y_RETRY };
struct y_window {
    uint32_t fired, stamp, fade, since, began, asked, observed;
    uint16_t wide, detail, first, gap;
    uint8_t mode, phase, cap, target, errors, seq, next, lower, streak;
    uint8_t sinking;
    bool fresh, folded, dirty, contaminated, saturated, unstable, running;
    bool brighter, refractory, crossing;
};
struct y_device;
struct y_window_io {
    struct y_bus bus;
    uint32_t (*now)(void *);
};
void y_window_poll(struct y_device *, const struct y_window_io *, bool lit);
void y_window_off(struct y_device *, const struct y_window_io *);
uint32_t y_window_wait(const struct y_device *, uint32_t now, uint32_t other_wait);
void y_window_info(const struct y_device *, uint8_t out[Y_DAY_BYTES]);
#endif
