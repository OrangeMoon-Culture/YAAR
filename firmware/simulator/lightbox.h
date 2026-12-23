/* Integrating optical reference for FE1. Never linked in a hardware build.
 * Inputs refer to illuminance at the photodiode. No claim of calibrated lux.
 * The field holds source responses for physical D1..10 and D17..20. */
#ifndef YAAR_LIGHTBOX_H
#define YAAR_LIGHTBOX_H
#include <stdbool.h>
#include <stdint.h>
enum { LB_SOURCES = 14, LB_MAX = 250000000, LB_EXPOSURE_MAX = 130 };
struct lb_field {
    uint32_t source[LB_SOURCES]; /* micro-lux at the reference drive */
    uint32_t external;           /* milli-lux */
    uint32_t floor;              /* extra milli-lux while any PWM is requested */
    bool charging;
};
struct lb_context {
    uint64_t ambient, energy;
    uint32_t phase, integrated, last;
    uint16_t width, skip;
    bool fresh;
};
bool lb_validate(const struct lb_field *);
void lb_begin(struct lb_context *, unsigned integration_pct, bool short_it);
void lb_accumulate(struct lb_context *, const struct lb_field *, const uint8_t rgb[30],
                   unsigned indicator, unsigned dt_ms);
uint32_t lb_mean(const struct lb_field *, const uint8_t rgb[30], unsigned indicator);
uint32_t lb_wave(unsigned code, unsigned t);
#endif
