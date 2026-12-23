/* Independent native time loop for the browser's integrated optical experiment.
 * No bridge or pouch adapter. One CRC32 per full 961-frame trace. */
#include "lightbox.h"
#include "returns.h"
#include "mock_ring.h"
#include "mock_window.h"
#include "optics.h"
#include <stdio.h>
#include <assert.h>

static struct ep s;
static struct y_device d;
static struct lamp_model lamp;
static uint32_t run(unsigned board, unsigned scene, unsigned g, unsigned width, unsigned mode) {
    ep_init(&s, (uint8_t[]){0xee, 0x10, 1, 2, 0, 1}, 0, 4096, true);
    s.cfg = (struct ep_config){EP_SYNC, EP_SOLID, 255, 0, 0, 0, 0, 25, 0};
    s.daylight_limit = s.edge_lights = true;
    d = (struct y_device){.s = &s, .model = board < 2 ? Y_AK50E : Y_EF47E, .day = {.mode = mode}};
    lamp_init(&lamp, &s);
    struct mock_window sensor = {.conf = 1};
    struct y_window_io bus = window_bus(&sensor);
    struct lb_context c = {0};
    unsigned gain = ((unsigned[]){100, 300, 650})[g], pct = ((unsigned[]){100, 70, 130})[width];
    const struct lb_field free_air = {.external = 740000};
    struct lb_field interior = {.external = ((unsigned[]){2000, 100, 550, 100})[scene],
                                .floor = scene == 3 ? 900 : 0};
    for (unsigned i = 0; i < 14; i++) {
        uint64_t value = optics_peaks[board][i];
        interior.source[i] = (uint32_t)((value * (i < 10 ? gain : 100) + 50) / 100);
    }
    assert(lb_validate(&interior));
    uint32_t crc = 0;
    for (unsigned t = 0; t <= 24000; t += 25) {
        ep_tick(&s, t);
        sensor.now = t;
        sensor.emitting = lamp.ring.active || lamp.ring.uncertain;
        if (c.fresh)
            sensor.input = c.last;
        y_window_poll(&d, &bus, sensor.emitting);
        if (!(sensor.conf & 1) && sensor.start == t)
            lb_begin(&c, pct, sensor.conf == 0x1300);
        struct ep_output o;
        ep_render(&s, &o);
        lamp_poll(&lamp, &d);
        assert(!d.faults && !sensor.early && !lamp.reason);
        const struct lb_field *box = t >= 6000 && t < 16000 ? &interior : &free_air;
        const uint8_t *rgb = lamp.regs + 0x14;
        struct y_window *w = &d.day;
        uint8_t b[52] = {w->cap, w->folded, w->dirty, w->unstable, lamp.starts, lamp.ring.active};
        ep_put32(b + 6, lb_mean(box, rgb, o.indicator));
        ep_put32(b + 10, c.last);
        ep_put32(b + 14, box->external);
        b[18] = s.daylight_shade;
        b[19] = w->sinking ? 1 : w->crossing ? 2 : w->brighter ? 3 : 0;
        b[20] = w->phase;
        b[21] = w->seq;
        y_apfa_reverse(b + 22, rgb);
        crc = ep_crc(crc, b, sizeof b);
        if (!(sensor.conf & 1))
            lb_accumulate(&c, box, rgb, o.indicator, 25);
        else
            c.phase = (c.phase + 1113600u) % 12288u;
    }
    return crc;
}
int main(void) {
    puts("board,scene,gain,clock,mode,crc32");
    for (unsigned board = 0; board < 4; board++)
        for (unsigned scene = 0; scene < 4; scene++)
            for (unsigned gain = 0; gain < 3; gain++)
                for (unsigned clock = 0; clock < 3; clock++)
                    for (unsigned m = 1; m <= 2; m++)
                        printf("%u,%u,%u,%u,%u,%u\n", board, scene, gain, clock, m,
                               run(board, scene, gain, clock, m));
    return 0;
}
