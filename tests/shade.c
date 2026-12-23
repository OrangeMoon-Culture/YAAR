/* End-to-end optical invariants. Exercise the public renderer before
 * and after USB limiting without replacing the colour matrix. */
#include "lamp_policy.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct ep pass;
static unsigned cases[3];
static unsigned sum(const struct ep_output *o) {
    unsigned n = 0;
    for (unsigned i = 0; i < 10; i++)
        for (unsigned k = 0; k < 3; k++)
            n += o->pixel[i][k];
    return n;
}
static void stimulus(unsigned mode) {
    ep_init(&pass, (uint8_t[]){1, 0, 0, 0, 0, 1}, 12000, 1, true);
    pass.cfg.mode = mode;
    pass.cfg.options = 0;
    pass.cfg.brightness = 255;
    pass.daylight_limit = true;
    pass.daylight_cap = 255;
}
static void static_frame(unsigned kind) {
    struct ep_output a, b;
    pass.daylight_shade = 0;
    ep_render(&pass, &a);
    pass.daylight_shade = 255;
    ep_render(&pass, &b);
    assert(!memcmp(&a, &b, sizeof a));
    assert(sum(&a) <= 3060);
    y_light_budget(&b, true);
    assert(sum(&b) <= 300);
    for (unsigned i = 0; i < 10; i++)
        for (unsigned k = 0; k < 3; k++)
            assert(b.pixel[i][k] <= a.pixel[i][k]);
    cases[kind]++;
}
static void alerts(void) {
    stimulus(EP_RADAR);
    pass.alert = true;
    for (unsigned edge = 0; edge <= 1; edge++)
        for (unsigned color = 0; color < 8; color++)
            for (unsigned topic = 0; topic < 5; topic++)
                for (unsigned t = 0; t < 2000; t++) {
                    pass.edge_lights = edge;
                    pass.cfg.color = color;
                    pass.topic = topic ? 1u << (topic - 1) : 0;
                    pass.alert_at = pass.now - t;
                    for (unsigned code = 252; code <= 255; code++) {
                        pass.cfg.brightness = code;
                        static_frame(0);
                    }
                }
}
static void foreground(void) {
    for (unsigned variant = 0; variant < 16; variant++) {
        stimulus(EP_SYNC);
        switch (variant) {
        case 0:
            pass.locating = true;
            break;
        case 1:
        case 2:
            pass.confirmed = true;
            pass.echoed = variant == 2;
            break;
        case 3:
            pass.reminding = true;
            break;
        case 4:
            pass.armed = true;
            break;
        case 5:
            pass.targeting = true;
            break;
        case 6:
        case 7:
        case 8:
        case 9:
        case 10:
            pass.cue_row = variant - 5;
            break;
        case 11:
            pass.cfg.mode = EP_TEAM;
            pass.message_visible = true;
            pass.msg.cmd = EP_PHOTO;
            break;
        case 12:
            pass.cfg.mode = EP_SOLO;
            pass.peek_row = 1;
            pass.peek_band = 3;
            break;
        case 13:
            pass.cfg.mode = EP_ANCHOR;
            break;
        case 14:
            pass.cfg.mode = EP_TEAM;
            pass.trend = 4;
            break;
        case 15:
            pass.cfg.mode = EP_RADAR;
            pass.timer_on = true;
            pass.timer_ms = 60000;
            break;
        }
        for (unsigned t = 0; t <= 8300; t += 40) {
            pass.phase = t % 2000;
            pass.timer_at = pass.cue_at = pass.touched_at = pass.near_at = pass.now - t;
            pass.msg.due = pass.now + 8000 - t;
            for (unsigned variant_bits = 0; variant_bits < 8; variant_bits++) {
                pass.edge_lights = variant_bits & 1;
                pass.cfg.options = variant_bits & 2 ? EP_REDUCE_FLASH : 0;
                pass.cue_lead = (variant_bits & 4) != 0;
                for (unsigned j = 0; j < 8; j++) {
                    pass.daylight_cap = ((uint8_t[]){0, 1, 12, 24, 36, 88, 160, 255})[j];
                    static_frame(1);
                }
            }
        }
    }
}
static void shield(void) {
    stimulus(EP_SYNC);
    pass.edge_lights = true;
    for (unsigned effect = 0; effect <= 2; effect++)
        for (unsigned color = 0; color < 8; color++)
            for (unsigned phase = 0; phase < 2000; phase += 40)
                for (unsigned flags = 0; flags < 2; flags++)
                    for (unsigned code = 1; code <= 255; code++) {
                        pass.phase = phase;
                        pass.cfg.color = color;
                        pass.cfg.effect = effect;
                        pass.cfg.options = flags ? EP_REDUCE_FLASH : 0;
                        pass.daylight_cap = code;
                        struct ep_output a, b;
                        pass.daylight_shade = 0;
                        ep_render(&pass, &a);
                        pass.daylight_shade = 255;
                        ep_render(&pass, &b);
                        assert(a.crest == b.crest && a.indicator == b.indicator &&
                               a.motor == b.motor);
                        assert(sum(&a) <= 12 * code && (!sum(&a) || sum(&b) > 0));
                        for (unsigned usb = 0; usb <= 1; usb++) {
                            y_light_budget(&a, usb);
                            y_light_budget(&b, usb);
                            assert(sum(&b) <= sum(&a) && sum(&a) <= (usb ? 300 : 3060));
                            for (unsigned i = 0; i < 10; i++)
                                for (unsigned k = 0; k < 3; k++)
                                    assert(b.pixel[i][k] == (i < 2 || i >= 8 ? 0 : a.pixel[i][k]));
                        }
                        cases[2]++;
                    }
}
int main(void) {
    alerts();
    foreground();
    shield();
    printf("PASS %u near-limit radar frames, %u foreground views, %u cover frames with unchanged "
           "other rows, symmetry and USB ceiling\n",
           cases[0], cases[1], cases[2]);
    return 0;
}
