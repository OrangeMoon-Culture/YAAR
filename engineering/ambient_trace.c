/* Compile with production policy, rendering and rail controller. Synthetic stimuli.
 * One 60 s lap at nominal E1 geometry and shifted sensor conversion phases. */
#include "mock_window.h"
#include "mock_ring.h"
#include "lamp_policy.h"
#include <stdio.h>
#include <assert.h>
enum scene { BEACON, STEADY, WAVE, BREATH, LOCATE, CUE, SLEEP };
static struct ep pass;
static struct y_device d;
static struct lamp_model m;
static const char *labels[] = {"idle", "solid", "heart", "breathe", "locate", "cue", "sleep"};
static void run(unsigned model, unsigned scene, unsigned mode, unsigned br, unsigned leak,
                unsigned offset) {
    const uint32_t base = UINT32_MAX - 27000;
    ep_init(&pass, (uint8_t[]){1, 2, 3, 4, 5, 6}, base, 1, true);
    pass.cfg.brightness = br;
    pass.cfg.options = 0;
    pass.cfg.color = 1;
    pass.edge_lights = true;
    pass.daylight_limit = mode != 0;
    if (scene == STEADY || scene == WAVE || scene == BREATH) {
        pass.cfg.mode = EP_SYNC;
        pass.cfg.effect = scene == STEADY ? EP_SOLID : scene == WAVE ? EP_HEART : EP_BREATHE;
    } else if (scene == CUE)
        pass.cfg.mode = EP_SOLO;
    else if (scene == SLEEP)
        pass.asleep = true;
    d = (struct y_device){.model = model, .s = &pass, .day = {.mode = mode}};
    lamp_init(&m, &pass);
    struct mock_window sensor = {.conf = 1};
    struct y_window_io bus = window_bus(&sensor);
    unsigned next = offset + 500, peak = 0, frames = 0, rail = 0, dark = 0, bag = 0, after = 0,
             after_dt = 0;
    unsigned samples = 0, illuminated = 0, saturated = 0, unstable = 0, fold = 0;
    uint64_t pwm = 0, bright_sum = 0, bag_sum = 0, theater_sum = 0;
    for (unsigned t = 0; t < 60000;) {
        ep_tick(&pass, base + t);
        if (t >= next) {
            if (scene == LOCATE)
                ep_locate(&pass);
            if (scene == CUE)
                ep_cue(&pass, (next / 10000) % 5 + 1, false, false, false);
            next += 10000;
        }
        struct y_window *w = &d.day;
        unsigned raw = 0;
        for (unsigned i = 0; i < 30; i++)
            raw += m.regs[0x14 + i];
        unsigned local = t > offset ? t - offset : 0;
        unsigned phase = local / 15000;
        static const unsigned levels[] = {740000, 2000, 100, 740000};
        sensor.now = pass.now;
        sensor.input = levels[phase];
        sensor.emitting = m.ring.active || m.ring.uncertain;
        /* Effective contamination specified at the optical die. Keep a fixed
         * floor while lit as a conservative alternative to linear attenuation. */
        sensor.leak = raw ? leak : 0;
        unsigned last = w->seq, prior = w->target;
        y_window_poll(&d, &bus, sensor.emitting);
        if (w->seq != last) {
            if (w->dirty || w->saturated || w->unstable)
                assert(w->target <= prior);
            samples++;
            illuminated += w->dirty;
            saturated += w->saturated;
            unstable += w->unstable;
        }
        unsigned prev_starts = m.starts;
        lamp_poll(&m, &d);
        if (scene == STEADY && mode == Y_COVER && prev_starts != m.starts) {
            assert(m.starts <= 2 && phase == (m.starts == 1 ? 0u : 3u));
            assert(!w->folded && w->cap && !w->dirty && !w->unstable && !w->saturated);
        }
        unsigned sum = 0;
        for (unsigned i = 0; i < 30; i++)
            sum += m.regs[0x14 + i];
        assert(sum <= 12 * 255 && !m.reason && !d.faults && !sensor.early);
        if (!mode)
            assert(!samples && sensor.ops == 5);
        if (w->folded)
            assert(!sum);
        unsigned usual = pass.asleep                                                 ? 5000
                         : pass.cue_row || pass.locating || pass.cfg.mode == EP_SYNC ? 40
                                                                                     : 1000;
        unsigned dt = y_window_wait(&d, pass.now, usual);
        if (dt > 60000 - t)
            dt = 60000 - t;
        if (scene == CUE || scene == LOCATE)
            if (next > t && next < t + dt)
                dt = next - t;
        assert(dt && dt <= usual);
        if (sum > peak)
            peak = sum;
        if (m.ring.active)
            rail += dt;
        if (!sum)
            dark += dt;
        pwm += (uint64_t)sum * dt;
        /* Clip integration at actual stimulus edges, not to a tick boundary. */
        for (unsigned p = 0; p < 4; p++) {
            unsigned start = p ? 15000 * p + offset : 0,
                     end = p == 3 ? 60000 : 15000 * (p + 1) + offset;
            unsigned a = start > t ? start : t, b = end < t + dt ? end : t + dt;
            if (b <= a)
                continue;
            unsigned z = b - a;
            if (p == 0)
                bright_sum += (uint64_t)sum * z;
            if (p == 1)
                theater_sum += (uint64_t)sum * z;
            if (p == 2) {
                bag += sum ? z : 0;
                bag_sum += (uint64_t)sum * z;
                if (w->folded)
                    fold += z;
            }
            if (p == 3 && local >= 50000) {
                after += sum * z;
                after_dt += z;
            }
        }
        t += dt;
        frames++;
    }
    unsigned on = sensor.on_ms + ((sensor.conf & 1) ? 0 : 60000 + base - sensor.start);
    assert(on <= 60000 && after_dt && sensor.writes <= sensor.ops);
    printf("%u,%s,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%llu,%u,%u,%u,%u,%u,%u,%llu,%llu,%llu,%"
           "u,%u\n",
           model, labels[scene], mode, br, leak, offset, frames, on, sensor.ops, sensor.writes,
           samples, illuminated, unstable, saturated, m.starts, m.frames, (unsigned long long)pwm,
           peak, rail, dark, bag, fold, after_dt, (unsigned long long)bright_sum,
           (unsigned long long)theater_sum, (unsigned long long)bag_sum, after, d.day.cap);
}
int main(void) {
    for (unsigned model = 5; model <= 6; model++)
        for (unsigned scene = 0; scene <= SLEEP; scene++)
            for (unsigned mode = 0; mode <= 2; mode++)
                for (unsigned i = 0; i < 4; i++)
                    for (unsigned leak = 0; leak < (mode == 2 && scene == STEADY ? 10u : 1u);
                         leak++)
                        for (unsigned shift = 0; shift < 5; shift++)
                            run(model, scene, mode, ((unsigned[]){1, 24, 142, 255})[i],
                                ((unsigned[]){0, 100, 350, 600, 800, 850, 900, 1000, 2000,
                                              12000})[leak],
                                shift * 137);
    return 0;
}
