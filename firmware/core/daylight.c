/* A complete, stopped conversion at each exposure. VEML7700 Rev 1.8, 84286
 * tables 1, 4, 5 and 8. See AN 84323 for tolerance and auto-memorization.
 * No busy waiting, automatic storage or changes to radio, cues or haptics. */
#include "link.h"
#include "demand.h"
#include <string.h>

enum { CONF = 0, PSM = 3, ALS = 4, ID = 7, SLEEP = 1, LOW_GAIN = 0x1000, SHORT = 0x300 };
enum { RETREAT_MS = 420, REARM_MS = 12000 };
enum { STANDARD_MS = 150, SHORT_MS = 45, PAIR_LIMIT = 550, ANTI_FLAP = 1350 };
static uint32_t clock_ms(const struct y_window_io *io) { return io->now(io->bus.ctx); }
static bool read16(const struct y_window_io *io, uint8_t reg, uint16_t *v) {
    const struct y_bus *b = &io->bus;
    uint8_t data[2];
    if (!b->read || b->read(b->ctx, Y_ALS, reg, data, 2))
        return false;
    *v = ep_get16(data);
    return true;
}
static bool match(const struct y_window_io *io, uint8_t reg, uint16_t expect) {
    uint16_t v;
    return read16(io, reg, &v) && v == expect;
}
static bool set(const struct y_window_io *io, uint8_t reg, uint16_t v) {
    const struct y_bus *b = &io->bus;
    uint8_t data[2];
    ep_put16(data, v);
    return b->write && !b->write(b->ctx, Y_ALS, reg, data, 2);
}
static bool park(const struct y_window_io *io) {
    return set(io, CONF, SLEEP) && match(io, CONF, SLEEP);
}
static void forget(struct y_device *d) {
    struct y_window *w = &d->day;
    w->fresh = false;
    w->brighter = w->refractory = w->crossing = false;
    w->observed = w->sinking = d->s->daylight_shade = 0;
    w->next = w->lower = w->streak = 0;
    w->wide = w->detail = w->first = 0;
    w->cap = w->target = d->s->daylight_cap = 0;
}
static void failed(struct y_device *d, const struct y_window_io *io, bool known) {
    struct y_window *w = &d->day;
    /* A NACK after a write is ambiguous. Shutdown is best effort. Never
     * write to an unknown chip, never count an old conversion as fresh. */
    if (known)
        (void)set(io, CONF, SLEEP);
    forget(d);
    d->faults |= YF_WINDOW;
    w->phase = Y_RETRY;
    w->running = false;
    if (w->errors < 255)
        w->errors++;
    w->fired = clock_ms(io);
    w->gap = w->errors == 1 ? 1500 : w->errors < 4 ? 5000 : 30000;
}
void y_window_off(struct y_device *d, const struct y_window_io *io) {
    if (!y_daylight(d->model))
        return;
    struct y_window *w = &d->day;
    forget(d);
    w->running = false;
    if (!match(io, ID, Y_ALS_ID)) {
        failed(d, io, false);
        return;
    }
    if (!park(io) || !set(io, PSM, 0) || !match(io, PSM, 0)) {
        failed(d, io, true);
        return;
    }
    w->phase = Y_REST;
    w->gap = 0;
    if (!w->mode)
        d->faults &= (uint16_t)~YF_WINDOW;
}
static uint16_t config(const struct y_window *w) {
    /* Begin with 1/8 gain at 100 ms. Below ~54 lx use 1x, otherwise
     * cross-check at 1/8, 25 ms. No high-gain overexposure in daylight. */
    if (w->phase == Y_WIDE)
        return LOW_GAIN;
    return w->first < 100 ? 0 : LOW_GAIN | SHORT;
}
static bool start(struct y_window *w, const struct y_window_io *io, uint8_t phase) {
    w->phase = phase;
    uint16_t c = config(w);
    if (!set(io, CONF, c | SLEEP) || !match(io, CONF, c | SLEEP) || !set(io, CONF, c))
        return false;
    /* Start the timer AFTER the write. The loop's timestamp predates TWIM. */
    w->fired = clock_ms(io);
    w->gap = (c & SHORT) ? SHORT_MS : STANDARD_MS;
    if (phase == Y_WIDE)
        w->began = w->fired;
    return true;
}
static bool collect(const struct y_window *w, const struct y_window_io *io, uint16_t *raw) {
    uint16_t c = config(w);
    return match(io, CONF, c) && match(io, PSM, 0) && set(io, CONF, c | SLEEP) &&
           match(io, CONF, c | SLEEP) && read16(io, ALS, raw);
}
static bool demand(const struct y_device *d) {
    const struct ep *s = d->s;
    if (!d->day.mode || !s->bound || !ep_high_load(s) || d->test || d->job != Y_IDLE || d->reboot ||
        d->released || d->screen == Y_DRAWING || d->screen == Y_WAITING || d->lamp_hold ||
        d->lamp_missing)
        return false;
    /* An authenticated settings preview or an actual effect. A silent
     * wearable will not wake the CPU just to keep an unused estimate. */
    if (s->connected)
        return d->authenticated || s->locating;
    if (s->cfg.mode == EP_PAUSED || !s->cfg.brightness)
        return false;
    if (s->confirmed || s->armed || s->targeting || s->reminding || s->locating || s->cue_row ||
        s->peek_band)
        return true;
    if (s->cfg.mode == EP_TEAM)
        return s->message_visible || s->trend || s->guard_state == 2;
    return !(s->cfg.options & EP_QUIET) && s->cfg.mode != EP_SOLO &&
           (s->cfg.mode == EP_SYNC || s->cfg.mode == EP_ANCHOR || s->alert || s->timer_on);
}
static uint8_t level(uint32_t counts, bool up) {
    /* Units of 0.0672 lx nominal. 25% deadband between up and down. */
    unsigned n = up ? 4 : 5;
    if (counts * n >= 4 * 7143u)
        return 255;
    if (counts * n >= 4 * 1637u)
        return 160;
    if (counts * n >= 4 * 328u)
        return 88;
    if (counts * n >= 4 * 60u)
        return 36;
    return 12;
}
static bool held(struct y_window *w, uint32_t now, bool yes) {
    if (!yes) {
        w->streak = 0;
        return false;
    }
    if (!w->streak)
        w->since = now;
    if (w->streak < 3)
        w->streak++;
    return w->streak >= 3 && now - w->since >= ANTI_FLAP;
}
/* A cover-mode concert effect otherwise stays in a low band indefinitely
 * after leaving a dim auditorium. Only a sustained rise can
 * request a break. No deliberate dip over photos, reminders, tests, contacts or cues.
 * A new cold start must be affordable even before we choose to fade down. */
static bool decorative(const struct ep *s) {
    return s->daylight_limit && s->cfg.mode == EP_SYNC && !(s->cfg.options & EP_QUIET) &&
           !s->connected && !s->locating && !s->armed && !s->confirmed && !s->targeting &&
           !s->message_visible && !s->reminding && !s->cue_row && !s->peek_band && !s->tone;
}
static bool retestable(const struct ep *s) {
    return decorative(s) && !s->conserve && y_may_start(s, Y_LOAD_RING);
}
static bool retreat(struct y_device *d, uint32_t count, uint32_t now) {
    struct y_window *w = &d->day;
    bool candidate = w->brighter;
    w->brighter = false;
    if (w->mode != Y_COVER || !w->dirty || w->folded || !w->cap || w->cap != w->target ||
        !retestable(d->s))
        return false;
    /* Lock out repeated dips from a constant self-reflection. To re-arm,
     * first see half the old stimulus, or a new rise to at least 1.5x.
     * The cool-down is latched across 32-bit time wrap. */
    if (w->refractory && now - w->asked >= REARM_MS)
        w->refractory = false;
    if (count * 2u <= w->observed)
        w->observed = 0;
    if (w->refractory || count * 2u < w->observed * 3u || count < 100 ||
        (w->cap >= 88 && w->cap >= d->s->cfg.brightness) || level(count * 4 / 5, true) <= w->cap)
        return false;
    if (!candidate) {
        w->brighter = true;
        return false;
    }
    w->next = w->lower = w->streak = w->target = 0;
    w->sinking = w->cap;
    w->fade = w->asked = now;
    w->refractory = true;
    w->observed = count;
    return true;
}
static uint8_t shade(uint8_t cap) {
    if (cap >= 88)
        return 0;
    if (cap <= 12)
        return 255;
    unsigned keep = cap <= 36 ? (cap - 12u) * 64 / 24 : 64 + (cap - 36u) * 191 / 52;
    return (uint8_t)(255 - keep);
}
static void decide(struct y_device *d, uint32_t now, bool photo) {
    struct y_window *w = &d->day;
    uint32_t a = w->wide * 8u;
    uint32_t b = w->detail * (w->wide < 100 ? 1u : 32u);
    uint32_t small = a < b ? a : b, large = a < b ? b : a;
    uint32_t count = w->wide < 100 ? b : small;
    /* Allow a modest ratio error and one coarse LSB. Flickering sources
     * and motion may fail this test too. Neither permits a positive step. */
    bool qualified = !w->saturated && !w->unstable;
    w->crossing = false;
    w->saturated = w->wide >= 65000u || w->detail >= 65000u;
    w->unstable = !w->saturated && ((large * 5u > small * 8u + (w->wide < 100 ? 40u : 160u)) ||
                                    (w->wide && w->wide == w->detail));
    if (w->saturated || w->unstable) {
        w->brighter = false;
        w->next = w->lower = w->streak = 0;
        if (w->target > w->cap)
            w->target = w->cap;
        /* One pair can straddle a doorway. If BOTH exposures still imply a
         * comfortably lit space, allow a single prompt retry at or below the
         * lower band (at most 160). No rise or recovery on mismatched data.
         * Repeated disagreement, a frozen ADC, saturation, dim samples or
         * other modes use the old ceiling immediately. */
        w->crossing = qualified && w->unstable && w->dirty && w->mode == Y_COVER &&
                      w->wide != w->detail && w->cap > 24 && small >= 80 && retestable(d->s);
        unsigned clamp = w->crossing ? (small >= 1637 ? 160 : small >= 328 ? 88 : 36) : 24;
        if (!photo && w->target > clamp)
            w->target = (uint8_t)clamp;
        return;
    }
    if (retreat(d, count, now))
        return;
    if (w->mode == Y_COVER) {
        if (w->folded) {
            if (!held(w, now, !w->dirty && count >= 100))
                return;
            w->folded = false;
            w->streak = 0;
            /* Three qualified pairs have already been observed. */
            w->next = level(count, true);
        } else if (held(w, now, !photo && count <= 14)) {
            w->folded = true;
            w->observed = 0;
            w->cap = w->target = w->streak = w->lower = w->next = 0;
            return;
        } else if (count <= 14 && !w->cap) {
            w->target = w->next = 0;
            return;
        }
    }
    uint8_t low = level(count, false), high = level(count, true);
    /* A contaminated pair can lower the target, never authorize a rise.
     * Even after an intentional retreat, two clean pairs are mandatory. */
    if (!w->dirty && high > w->target && !photo) {
        if (w->next) {
            w->target = high < w->next ? high : w->next;
            w->next = 0;
        } else
            w->next = high;
    } else
        w->next = 0;
    if (low < w->target && !photo) {
        if (w->lower) {
            w->target = low > w->lower ? low : w->lower;
            w->lower = 0;
        } else
            w->lower = low;
    } else
        w->lower = 0;
}
static void fade(struct y_device *d, uint32_t now) {
    struct y_window *w = &d->day;
    uint32_t elapsed = now - w->fade;
    if (w->sinking) {
        uint32_t t = now - w->asked;
        w->fade = now;
        if (t >= RETREAT_MS)
            w->cap = w->sinking = 0;
        else
            w->cap = (uint8_t)((w->sinking * (RETREAT_MS - t) + RETREAT_MS - 1) / RETREAT_MS);
    } else if (w->target == w->cap)
        w->fade = now;
    else if (elapsed >= 20) {
        /* Cap catch-up on a delayed loop. The user's own limit is applied
         * again by ep_render before any crest/current normalization. */
        unsigned step = (elapsed > 60 ? 60 : elapsed);
        w->fade = now;
        if (w->target > w->cap) {
            step /= 3;
            w->cap = w->cap + step >= w->target ? w->target : (uint8_t)(w->cap + step);
        } else
            w->cap = w->cap <= w->target + step ? w->target : (uint8_t)(w->cap - step);
    }
    d->s->daylight_cap = w->cap;
    d->s->daylight_shade = w->mode == Y_COVER && w->cap ? shade(w->cap) : 0;
}
void y_window_poll(struct y_device *d, const struct y_window_io *io, bool lit) {
    if (!y_daylight(d->model))
        return;
    struct y_window *w = &d->day;
    uint32_t now = clock_ms(io);
    if (w->phase == Y_RETRY && now - w->fired < w->gap)
        return;
    if (w->phase == Y_UNCHECKED || w->phase == Y_RETRY) {
        y_window_off(d, io);
        if (w->phase != Y_REST)
            return;
        now = clock_ms(io);
    }
    if (!demand(d)) {
        if (w->phase != Y_REST && !park(io)) {
            failed(d, io, true);
            return;
        }
        w->phase = Y_REST;
        w->running = false;
        w->gap = 0;
        forget(d);
        return;
    }
    w->running = true;
    if (w->fresh && now - w->stamp > Y_DAY_STALE) {
        if (w->phase != Y_REST && !park(io)) {
            failed(d, io, true);
            return;
        }
        forget(d);
        w->phase = Y_REST;
        w->gap = 0;
    }
    if (w->sinking) {
        /* No exposure straddles the fade. A new foreground action can
         * interrupt it at the present cap, never above the last authorization. */
        if (!retestable(d->s)) {
            w->sinking = 0;
            w->target = w->cap;
        }
        fade(d, now);
        return;
    }
    if (w->crossing && w->phase == Y_REST && w->cap > w->target) {
        /* Both integrations must see the new ceiling. Sampling during
         * the downward ramp would measure our own change as another fault. */
        fade(d, now);
        return;
    }
    if (w->phase != Y_REST)
        w->contaminated |= lit;
    if (now - w->fired >= w->gap) {
        if (w->phase == Y_REST) {
            w->contaminated = lit;
            if (!start(w, io, Y_WIDE)) {
                failed(d, io, true);
                return;
            }
        } else {
            uint16_t raw;
            if (!collect(w, io, &raw)) {
                failed(d, io, true);
                return;
            }
            now = clock_ms(io);
            if (now - w->began > PAIR_LIMIT) {
                /* Conversions are valid individually, not as a pair. */
                forget(d);
                w->phase = Y_REST;
                w->gap = 0;
                w->fired = now;
            } else if (w->phase == Y_WIDE) {
                w->first = raw;
                if (!start(w, io, Y_DETAIL)) {
                    failed(d, io, true);
                    return;
                }
            } else {
                w->wide = w->first;
                w->detail = raw;
                w->dirty = w->contaminated;
                w->fresh = true;
                w->stamp = now;
                w->seq++;
                bool photo = d->s->message_visible && d->s->msg.cmd == EP_PHOTO;
                decide(d, now, photo && w->cap);
                w->phase = Y_REST;
                w->fired = now;
                w->gap = w->sinking ? 0 : (w->next || w->crossing) ? 20 : w->folded ? 475 : 375;
                d->faults &= (uint16_t)~YF_WINDOW;
            }
        }
    }
    fade(d, clock_ms(io));
}
uint32_t y_window_wait(const struct y_device *d, uint32_t now, uint32_t other) {
    const struct y_window *w = &d->day;
    if (!w->running)
        return other;
    if (w->sinking || (w->crossing && w->phase == Y_REST && w->cap > w->target))
        return other < 20 ? other : 20;
    uint32_t dt = now - w->fired, wait = dt >= w->gap ? 1 : w->gap - dt;
    if (w->cap != w->target && wait > 20)
        wait = 20;
    return wait < other ? wait : other;
}
