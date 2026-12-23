#include "lightbox.h"
/* A time tick is 1/1536 of one PWM cycle. Simulate a 29 kHz oscillator,
 * three equally spaced groups and evenly distributed extra dithering ticks.
 * Use conventional round-to-nearest 12-bit duty. Phase and distribution are
 * assumptions, not an observed TI internal sequence. */
enum { T = 1536, HALF_MS = 29 * T / 2, PERIOD = 8 * T };
uint32_t lb_wave(unsigned code, unsigned t) {
    unsigned q = (code * 4096u + 127u) / 255u;
    unsigned n = t / T;
    unsigned tail = t % T;
    unsigned before = (n & 7u) * q / 8;
    unsigned width = 3 * (((n & 7u) + 1) * q / 8 - before);
    return 3 * ((n >> 3) * q + before) + (tail < width ? tail : width);
}
bool lb_validate(const struct lb_field *x) {
    uint64_t total = 0;
    for (unsigned i = 0; i < LB_SOURCES; i++)
        total += x->source[i];
    return total <= LB_MAX && x->external <= 150000000u && x->floor <= 10000000u;
}
/* Total returned light times 12 times the duration in ticks. Detector
 * spectral sensitivity is approximated by the 2 mA photometric ratios.
 * Wide range sensitivity runs scale the distinct emitter contributions. */
static uint64_t returned(const struct lb_field *x, const uint8_t *v, unsigned ind, uint32_t phase,
                         unsigned ticks) {
    uint64_t sum = 0;
    bool lit = false;
    for (unsigned i = 0; i < 10; i++, v += 3) {
        if (!(v[0] | v[1] | v[2]))
            continue;
        lit = true;
        uint32_t t = phase + (i % 3) * T / 3;
        unsigned level = 0;
        for (unsigned j = 0; j < 3; j++) {
            if (v[j])
                level += (j == 1 ? 10u : 1u) * (lb_wave(v[j], t + ticks) - lb_wave(v[j], t));
        }
        sum += (uint64_t)level * x->source[i];
    }
    uint64_t steady = x->charging ? x->source[10] : 0;
    if (ind >= 1 && ind <= 3)
        steady += x->source[10 + ind];
    if (lit)
        steady += 1000ull * x->floor;
    return sum + 12 * steady * ticks;
}
uint32_t lb_mean(const struct lb_field *x, const uint8_t rgb[30], unsigned indicator) {
    return (uint32_t)((returned(x, rgb, indicator, 0, PERIOD) + 6000ull * PERIOD) /
                      (12000u * PERIOD));
}
void lb_begin(struct lb_context *c, unsigned pct, bool short_it) {
    c->integrated = 0;
    c->energy = c->ambient = 0;
    c->fresh = false;
    c->skip = 5; /* assumed oscillator start 2.5 ms */
    c->width = (uint16_t)(pct < 70 || pct > 130 ? 0 : short_it ? (pct + 1) / 2 : 2 * pct);
}
/* Duration/overlap expressed in half-ms quanta. If two results fit before
 * shutdown, expose only the last completed conversion. Partial conversions
 * leave the previous value latched. Caller separately enforces timing limits. */
void lb_accumulate(struct lb_context *c, const struct lb_field *x, const uint8_t rgb[30],
                   unsigned indicator, unsigned dt_ms) {
    if (!dt_ms || dt_ms > 1000 || !c->width || !lb_validate(x))
        return;
    unsigned length = dt_ms * 2;
    if (c->skip) {
        unsigned delay = c->skip < length ? c->skip : length;
        c->skip -= delay;
        c->phase = (c->phase + delay * HALF_MS) % PERIOD;
        length -= delay;
    }
    while (length) {
        unsigned span = c->width - c->integrated;
        if (span > length)
            span = length;
        length -= span;
        unsigned ticks = span * HALF_MS;
        c->ambient += (uint64_t)span * x->external;
        c->energy += returned(x, rgb, indicator, c->phase, ticks);
        c->phase = (c->phase + ticks) % PERIOD;
        c->integrated += span;
        if (c->integrated == c->width) {
            uint64_t unit = 12000ull * HALF_MS, total = unit * c->width;
            c->last = (uint32_t)((c->energy + c->ambient * unit + total / 2) / total);
            c->fresh = true;
            c->integrated = 0;
            c->energy = c->ambient = 0;
        }
    }
}
