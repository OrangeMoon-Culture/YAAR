/* Independent pulse area, range and integration checks. */
#include "lightbox.h"
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>

static void pwm(void) {
    unsigned count = 0;
    for (unsigned code = 0; code < 256; code++) {
        unsigned q = (4096 * code + 127) / 255;
        unsigned t = 0, sum = 0, fraction = 0;
        for (unsigned j = 0; j < 16; j++) {
            unsigned ticks = q / 8;
            fraction += q % 8;
            if (fraction >= 8) {
                ticks++;
                fraction -= 8;
            }
            for (unsigned i = 0; i < 1536; i++, t++) {
                assert(lb_wave(code, t) == sum);
                if (i < 3 * ticks)
                    sum++;
                count++;
            }
        }
        assert(lb_wave(code, t) == sum && sum == 6 * q);
    }
    printf("PASS %u PWM tick comparisons over 256 physical channel codes.\n", count);
}
static void units(void) {
    uint8_t px[30] = {0};
    struct lb_field box = {0};
    for (unsigned j = 0; j < 10; j++) {
        memset(box.source, 0, sizeof box.source);
        box.source[j] = 12000000;
        for (unsigned i = 0; i < 30; i++) {
            px[i] = 255;
            assert(lb_mean(&box, px, 0) == (i / 3 == j ? (i % 3 == 1 ? 10000 : 1000) : 0));
            px[i] = 0;
        }
    }
    memset(box.source, 0, sizeof box.source);
    for (unsigned i = 10; i < 14; i++)
        box.source[i] = i * 100000;
    box.charging = true;
    for (unsigned k = 0; k <= 3; k++)
        assert(lb_mean(&box, px, k) == (k ? (20 + k) * 100 : 1000));
    box = (struct lb_field){.source = {LB_MAX}, .floor = 10000000, .external = 150000000};
    assert(lb_validate(&box));
    memset(px, 255, sizeof px);
    struct lb_context c = {0};
    lb_begin(&c, 130, false);
    lb_accumulate(&c, &box, px, 0, 150);
    assert(c.fresh && c.last == 160250000);
    box.external++;
    assert(!lb_validate(&box));
    box.external = 0;
    box.source[1] = 1;
    assert(!lb_validate(&box));
    box.source[1] = 0;
    box.floor++;
    assert(!lb_validate(&box));
    puts("PASS 30 PWM registers against 10 independent optical paths, four status lamps and "
         "maximum validated sum.");
}
static void exposure(void) {
    struct lb_field box = {0};
    uint8_t px[30] = {0};
    struct lb_context c = {.phase = 213};
    lb_begin(&c, 100, false);
    lb_accumulate(&c, &box, px, 0, 53);
    box.external = 100000;
    lb_accumulate(&c, &box, px, 0, 49);
    assert(!c.fresh && c.integrated == 199);
    lb_accumulate(&c, &box, px, 0, 1);
    assert(c.fresh && c.last == 49500 && c.integrated == 1);
    box.external = 50000;
    lb_accumulate(&c, &box, px, 0, 99);
    assert(c.last == 49500);
    lb_accumulate(&c, &box, px, 0, 1);
    assert(c.last == 50250);
    lb_begin(&c, 70, true);
    lb_accumulate(&c, &box, px, 0, 19);
    assert(!c.fresh);
    lb_accumulate(&c, &box, px, 0, 1);
    assert(c.fresh && c.last == 50000 && !c.integrated);
    lb_begin(&c, 131, false);
    lb_accumulate(&c, &box, px, 0, 155);
    assert(!c.fresh);
    for (unsigned i = 0; i < 30; i++)
        px[i] = (uint8_t)(13 * i);
    for (unsigned i = 0; i < 14; i++)
        box.source[i] = 1000001 * (i + 1);
    unsigned n = 0;
    for (unsigned s = 0; s < 2; s++)
        for (unsigned pct = 70; pct <= 130; pct++)
            for (unsigned step = 1; step <= 65; step++) {
                struct lb_context a = {.phase = (pct * step) % 12288}, b = a;
                lb_begin(&a, pct, s);
                lb_begin(&b, pct, s);
                unsigned width = s ? 45 : 150;
                lb_accumulate(&a, &box, px, 2, width);
                while (width) {
                    unsigned take = width < step ? width : step;
                    lb_accumulate(&b, &box, px, 2, take);
                    width -= take;
                }
                assert(a.fresh && b.fresh && a.last == b.last && a.integrated == b.integrated &&
                       a.phase == b.phase);
                assert(a.energy == b.energy && a.ambient == b.ambient);
                n++;
            }
    printf("PASS %u segmented exposure invariants, timing edges, startup lag and most recent "
           "completed result.\n",
           n);
}
int main(void) {
    pwm();
    units();
    exposure();
    return 0;
}
