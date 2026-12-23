#include "pouch.h"
#include "returns.h"

/* Accept a change at the current simulated instant. Subsequent time belongs
 * to the new stimulus. Switching from the point sampler requires idle ALS. */
bool pouch_stage(struct pouch *p, const struct y_device *d, const struct mock_window *m,
                 unsigned profile, unsigned ambient, unsigned gain, unsigned pct, unsigned floor) {
    if (!y_daylight(d->model) || profile > 2 || gain > 1600 || pct < 70 || pct > 130 ||
        (!p->enabled && !(m->conf & 1)))
        return false;
    struct lb_field field = {.external = ambient, .floor = floor, .charging = d->s->usb};
    if (profile) {
        unsigned index = (d->model == Y_EF47E ? 2 : 0) + profile - 1;
        for (unsigned i = 0; i < LB_SOURCES; i++) {
            uint64_t value = optics_peaks[index][i];
            field.source[i] = (uint32_t)((value * (i < 10 ? gain : 100u) + 50) / 100);
        }
    }
    if (!lb_validate(&field))
        return false;
    if (!p->enabled)
        *p = (struct pouch){.enabled = true, .at = d->s->now};
    p->field = field;
    p->pct = (uint8_t)pct;
    return true;
}
void pouch_poll(struct pouch *p, struct y_device *d, struct mock_window *m, const uint8_t rgb[30]) {
    struct y_window_io port = window_bus(m);
    unsigned dt = m->now - p->at;
    uint32_t started = m->start;
    uint16_t before = m->conf;
    if (dt > 1000) {
        /* A skipped loop invalidates any pair: y_window_poll enforces both
         * PAIR_LIMIT and stale limits. Don't synthesize missing frames. */
        p->c = (struct lb_context){0};
    } else if (!(before & 1)) {
        lb_accumulate(&p->c, &p->field, rgb, p->indicator, dt);
    } else
        p->c.phase = (p->c.phase + dt * 44544u) % 12288u;
    m->input = p->c.fresh ? p->c.last : 0;
    y_window_poll(d, &port, m->emitting);
    if (!(m->conf & 1) && (before != m->conf || started != m->start))
        lb_begin(&p->c, p->pct, m->conf == 0x1300);
    p->at = m->now;
    p->field.charging = d->s->usb;
}
/* Mean contribution at the current PWM duties, and the last completed
 * integration, which is intentionally a different quantity. */
void pouch_status(const struct pouch *p, const struct y_device *d, const uint8_t rgb[30],
                  uint8_t out[16]) {
    const struct y_window *w = &d->day;
    ep_put32(out, lb_mean(&p->field, rgb, p->indicator));
    ep_put32(out + 4, p->c.last);
    ep_put32(out + 8, p->field.external);
    out[12] = d->s->daylight_shade;
    out[13] = w->sinking ? 1 : w->crossing ? 2 : w->brighter ? 3 : 0;
    out[14] = w->phase;
    out[15] = w->seq;
}
