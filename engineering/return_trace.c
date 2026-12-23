/* LED register -> optics -> paired ALS -> brightness -> LED closed loop.
 * Native harness. No hardware actions. Input is one optical scene per line.
 * No ISR timing, transfer time, actual optics or real radio. */
#include "lightbox.h"
#include "mock_window.h"
#include "mock_ring.h"
#include "lamp_policy.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct ep pass;
static struct lamp_model light;
static struct y_device d;
static bool plate;

struct sample {
    unsigned id, model, code, color, effect, mode, shift, middle_mlx, duration, gain_x100,
        floor_mlx, pct, phase, mask, reduced, debug, period;
    struct lb_field box;
    unsigned begin, end;
};
static bool input(struct sample *x) {
    int read =
        scanf("%u%u%u%u%u%u%u%u%u%u%u%u%u%u%u%u%u", &x->id, &x->model, &x->code, &x->color,
              &x->effect, &x->mode, &x->shift, &x->middle_mlx, &x->duration, &x->gain_x100,
              &x->floor_mlx, &x->pct, &x->phase, &x->mask, &x->reduced, &x->debug, &x->period);
    if (read == EOF)
        return false;
    assert(read == 17 && (x->model == 5 || x->model == 6) && x->code > 0 && x->code <= 255 &&
           x->color < 8);
    assert(x->effect <= 2 && x->mode <= 2 && x->shift < 2000 && x->middle_mlx <= 150000000);
    assert(x->duration <= 90000 && x->duration > 0 && x->gain_x100 <= 1600 &&
           x->floor_mlx <= 10000000);
    assert(x->pct >= 70 && x->pct <= 130 && x->phase < 12288 && x->mask <= 2 && x->reduced <= 1);
    assert(x->period >= 5 && x->period <= 65);
    x->box = (struct lb_field){.external = x->middle_mlx, .floor = x->floor_mlx};
    for (unsigned i = 0; i < LB_SOURCES; i++) {
        unsigned v;
        assert(scanf("%u", &v) == 1 && v <= LB_MAX);
        x->box.source[i] = (uint32_t)(((uint64_t)v * (i < 10 ? x->gain_x100 : 100) + 50) / 100);
    }
    x->begin = x->end = 740000;
    if (plate) {
        assert(scanf("%u%u", &x->begin, &x->end) == 2);
        assert(x->begin <= 100000000 && x->end <= 100000000);
    }
    assert(lb_validate(&x->box));
    return true;
}

static void lap(const struct sample *x) {
    const unsigned mark = UINT32_MAX - 8250, enter = 6000 + x->shift, exit = enter + x->duration,
                   end = exit + 12000;
    ep_init(&pass, (uint8_t[]){1, 2, 3, 4, 5, 6}, mark, 1, true);
    pass.cfg = (struct ep_config){
        EP_SYNC, x->effect, x->code, x->reduced ? EP_REDUCE_FLASH : 0, 0, 0, x->color, 30, 0};
    assert(ep_valid_config(&pass.cfg));
    pass.daylight_limit = x->mode != 0;
    pass.edge_lights = true;
    d = (struct y_device){.s = &pass, .model = x->model, .day = {.mode = x->mode}};
    lamp_init(&light, &pass);
    struct mock_window m = {.conf = 1};
    struct y_window_io bus = window_bus(&m);
    struct lb_context c = {.phase = x->phase};
    const struct lb_field free_air = {.external = x->begin};
    const struct lb_field destination = {.external = x->end};
    unsigned awake = 0;
    unsigned folded = 0, first_fold = 0, dark = 0, mask_time = 0, mid_cap = 0, reopen = 0,
             after_cap = 0, stabilized = 0, mid_rail_ms = 0, last = 0, max12 = 0, peak = 0,
             in_out = 0, pairs = 0, invalid = 0, rises = 0, rail_off = 0, starts = 0, full = 0,
             drop = 0;
    unsigned fall_at = 0, shortest = UINT32_MAX, mid_cut = 0, after_cut = 0, total_after = 0;
    uint64_t energy = 0, mid_pwm = 0;
    for (unsigned t = 0; t < end;) {
        ep_tick(&pass, mark + t);
        m.now = pass.now;
        struct y_window *w = &d.day;
        unsigned before = w->seq, prior = w->target, prior_phase = w->phase;
        if (c.fresh)
            m.input = c.last;
        y_window_poll(&d, &bus, light.ring.active || light.ring.uncertain);
        if ((prior_phase == Y_WIDE || prior_phase == Y_DETAIL) && w->phase != prior_phase)
            assert(c.fresh);
        if (!(m.conf & 1) && m.start == m.now)
            lb_begin(&c, x->pct, m.conf == 0x1300);
        if (w->seq != before) {
            pairs++;
            invalid += w->unstable || w->saturated;
            if (w->dirty || w->saturated || w->unstable)
                assert(w->target <= prior);
            rises += w->target > prior;
        }
        struct ep_output view;
        ep_render(&pass, &view);
        lamp_poll(&light, &d);
        uint8_t rgb[30];
        memcpy(rgb, light.regs + 0x14, 30);
        bool masked = x->mask && w->cap && w->cap <= 36;
        if (masked) {
            /* Counterfactual attenuation, applied to the optical signal only.
             * 1 = shut the first two rows. 2 = quarter duty, rounded down. */
            for (unsigned i = 9; i < 21; i++)
                rgb[i] = x->mask == 1 ? 0 : rgb[i] / 4;
        }
        unsigned sum = 0;
        for (unsigned i = 0; i < 30; i++)
            sum += rgb[i];
        assert(!light.reason && !m.early && !d.faults && sum <= 3060);
        if (w->folded)
            assert(!sum && !light.ring.active);
        unsigned dt = y_window_wait(&d, pass.now, x->period);
        assert(dt && dt <= x->period);
        if (t + dt > end)
            dt = end - t;
        if (t < enter && t >= 4000 && w->cap > full)
            full = w->cap;
        if (t >= exit && !awake && !w->folded && w->cap)
            awake = t - exit + 1;
        if (t >= exit && !reopen && w->cap == 255)
            reopen = t - exit + 1;
        if (t >= exit + 9000 && w->cap > after_cap)
            after_cap = w->cap;
        if (t >= enter + 3000 && t < exit && w->cap > stabilized)
            stabilized = w->cap;
        if (t >= enter && t < exit && w->folded && !first_fold)
            first_fold = t - enter + 1;
        if (t >= enter && t < exit)
            mid_cap = w->cap;
        if (t > 2500 && !light.ring.active && last) {
            rail_off++;
            fall_at = t;
            mid_cut += t >= enter && t < exit;
            after_cut += t >= exit;
        }
        if (!last && light.ring.active && fall_at) {
            unsigned idle = t - fall_at;
            if (idle < shortest)
                shortest = idle;
            if (t >= exit)
                total_after += t - (fall_at > exit ? fall_at : exit);
            fall_at = 0;
        }
        if (t > 2500 && !last && light.ring.active)
            in_out++;
        if (t > 2500 && t < enter && !sum)
            drop += dt;
        last = light.ring.active;
        if (t >= enter && t < exit && light.starts != starts)
            starts = light.starts;
        unsigned current = lb_mean(&x->box, rgb, view.indicator);
        if (x->debug && (w->seq != before || w->target != prior))
            fprintf(stderr, "%5u %3u %5u %5u %5u %3u %3u %u %u %u %u %u %u %u %u\n", t, w->seq,
                    w->wide, w->detail, sum, w->cap, w->target, w->folded, w->dirty, w->unstable,
                    w->saturated, m.input, current, view.indicator, light.starts);
        energy += (uint64_t)sum * dt;
        for (unsigned a = t; a < t + dt;) {
            bool middle = a >= enter && a < exit;
            unsigned b = t + dt;
            if (a < enter && b > enter)
                b = enter;
            if (a < exit && b > exit)
                b = exit;
            unsigned u = b - a;
            if (middle) {
                if (w->folded)
                    folded += u;
                if (!sum)
                    dark += u;
                if (masked)
                    mask_time += u;
                if (light.ring.active)
                    mid_rail_ms += u;
                mid_pwm += (uint64_t)sum * u;
                if (current > peak)
                    peak = current;
                if (w->cap == 12 && current > max12)
                    max12 = current;
            }
            if (!(m.conf & 1))
                lb_accumulate(&c, middle ? &x->box : a < enter ? &free_air : &destination, rgb, view.indicator, u);
            else
                c.phase = (c.phase + u * 44544u) % 12288u;
            a = b;
        }
        t += dt;
    }
    assert(!x->mode || full == 255);
    if (plate) {
        printf("%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n", x->id, first_fold, mid_cap, awake, reopen,
               d.day.cap, d.day.folded, peak, max12, light.starts);
        return;
    }
    printf("%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%llu,%llu,%u,%u,%u,%u,%u,%"
           "u,%u\n",
           x->id, folded, first_fold, dark, mask_time, mid_cap, reopen, after_cap, stabilized,
           mid_rail_ms, max12, peak, in_out, pairs, invalid, rises, rail_off, light.starts,
           light.frames, starts, (unsigned long long)energy, (unsigned long long)mid_pwm, full,
           drop, d.day.cap, mid_cut, after_cut, shortest == UINT32_MAX ? 0 : shortest, total_after);
}

int main(int argc, char **argv) {
    plate = argc == 2 && !strcmp(argv[1], "--plate");
    assert(plate || argc == 1);
    struct sample x;
    while (input(&x))
        lap(&x);
    return 0;
}
