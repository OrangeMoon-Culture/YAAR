#include "mock_ring.h"
#include "lamp_policy.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

static struct ep x[7];
static uint8_t name[7][6];
static const uint32_t wrap = UINT32_MAX - 311u;
static int order(const void *a, const void *b) {
    uint32_t ka = ep_crc(0, a, 6) & 0xffffu, kb = ep_crc(0, b, 6) & 0xffffu;
    return (int)ka - (int)kb;
}
static void start(unsigned n, unsigned time) {
    for (unsigned i = 0; i < n; i++) {
        ep_init(x + i, name[i], time, 1, true);
        ep_press(x + i, EP_LEFT_LONG);
        assert(x[i].cfg.mode == EP_SYNC);
    }
}
static void cadence(void) {
    struct ep_cadence h = {0};
    for (unsigned span = EP_SYNC_REFRESH_MS; span <= 96; span++) {
        for (unsigned i = 0; i < EP_SYNC_SPANS + 1; i++) {
            unsigned estimate = ep_period(&h, span);
            assert(estimate >= EP_SYNC_REFRESH_MS && estimate <= 96);
            if (i >= EP_SYNC_SPANS - 1)
                assert(estimate == span);
        }
    }
    assert(ep_period(&h, UINT32_MAX) == 0 && ep_period(&h, 40) == 40);
    for (unsigned i = 0; i < EP_SYNC_SPANS; i++)
        ep_period(&h, (i & 1) ? 40 : 82);
    assert(ep_period(&h, 82) == 68);
    assert(ep_period(&h, 100) == 0 && ep_period(&h, 250) == 0);
    assert(ep_period(&h, 36) == 0 && ep_period(&h, 54) == 54);
    start(1, 0);
    uint8_t p[EP_LEN];
    for (unsigned t = 0; t < EP_BEAT_MS; t += 17)
        for (unsigned dt = 0; dt < 256; dt++) {
            x->phase = t;
            assert(ep_make_after(x, p, dt));
            int trim = dt < 38 || dt > 96 ? 0 : (int)((dt + 2) / 2) - 25;
            assert(ep_get16(p + 9) == (t + 2000 + trim) % 2000);
        }
    puts("PASS refresh history, alternating and stalled hosts, 30208 transmitter timing samples "
         "including wrap");
}
static void clocks(void) {
    struct ep *a = x, *b = x + 1, *c = x + 2;
    uint8_t air[EP_LEN];
    start(3, wrap);
    assert(ep_make(a, air) && air[8] == EP_HEART);
    ep_put16(air + 9, 955);
    b->phase = 80;
    assert(ep_receive_at(b, air, EP_LEN, -62, wrap - 100));
    assert(b->phase == 80 && b->phase_debt == -1000 && b->last_sync == wrap - 100);
    assert(b->sync_hops == 1 && b->leader == a->leader);
    assert(!ep_receive_at(b, air, EP_LEN, -60, wrap - EP_QUEUE_MS - 1));
    ep_tick(b, wrap + 207);
    assert(b->phase == 184 && b->phase_debt == -897);
    ep_tick(b, wrap + 208);
    assert(b->phase == 184 && b->phase_debt == -896);
    ep_tick(b, wrap + 2001);
    assert(b->phase == 1081 && b->phase_debt == 0);
    ep_tick(b, wrap + 4899);
    assert(b->sync_hops == 1);
    ep_tick(b, wrap + 4900);
    assert(b->sync_hops == 0 && b->leader != a->leader);
    unsigned updates = 0;
    for (unsigned dir = 0; dir < 2; dir++)
        for (unsigned gap = 1; gap <= 71; gap++) {
            start(3, wrap);
            b->phase = 1900;
            a->phase = dir ? 875 : 876;
            for (unsigned t = 0; t < 6400; t += gap) {
                ep_tick(a, wrap + t);
                uint32_t old = b->phase;
                ep_tick(b, wrap + t);
                unsigned step = (2000 + b->phase - old) % 2000;
                assert(!t || (step >= gap / 2 && step <= gap + (gap + 1) / 2));
                assert(ep_make(a, air));
                unsigned before = b->phase;
                assert(ep_receive(b, air, EP_LEN, -65));
                assert(b->phase == before);
                if (t > 2010)
                    assert(b->phase == (a->phase + 25) % 2000);
                ++updates;
            }
        }
    ep_identity(b, name[2]);
    assert(!b->sync_hops && b->leader == c->leader && b->phase_debt == 0);
    ep_tick(b, b->now + UINT32_MAX - 6);
    assert(b->phase < 2000 && !b->sync_hops);
    printf("PASS %u receives without display jumps, both slews, queue, timeout, rotation and "
           "uptime wrap\n",
           updates);
}
static void courtesy(void) {
    struct ep *a = x, *b = x + 1;
    start(2, wrap);
    uint16_t own = a->leader;
    uint8_t air[EP_LEN];
    b->phase = 780;
    assert(ep_make(b, air) && ep_receive_at(a, air, EP_LEN, -55, wrap - 18));
    assert(!a->sync_hops && a->leader == own && a->phase == 0 && a->phase_debt == 823);
    assert(ep_make(a, air) && ep_get16(air + 9) == 823 && ep_get16(air + 11) == own);
    b->phase = 1300;
    assert(ep_make(b, air) && ep_receive(a, air, EP_LEN, -55) && a->phase_debt == 823);
    ep_tick(a, wrap + 2000);
    assert(a->phase == 823 && !a->phase_debt);
    start(2, wrap);
    ep_tick(a, wrap + 4000);
    assert(ep_receive(a, air, EP_LEN, -55) && !a->phase_debt);
    puts("PASS first encounter can borrow timing once while joining, without changing leader or "
         "lifetime");
}
static void routes(void) {
    uint8_t air[EP_LEN], old[EP_LEN];
    start(7, 270);
    x[0].cfg.topics = 0x51;
    for (unsigned i = 0; i < 6; i++) {
        x[i].cfg.topics = 0x51;
        assert(ep_make(x + i, air) && air[7] == 0x51);
        if (i && i < 5) {
            assert(air[8] == (0x80 | (i << 1)));
            assert(((ep_get16(air + 9) >> 11) & 3u) == i - 1);
        } else
            assert(air[8] == EP_HEART);
        assert(ep_receive(x + i + 1, air, EP_LEN, -51));
        if (i < 5) {
            assert(x[i + 1].leader == x[0].leader && x[i + 1].sync_hops == i + 1);
            assert(x[i + 1].now - x[i + 1].last_sync == 125 * i);
            assert(x[i + 1].phase_debt == (int)(25 * (i + 1)));
        } else
            assert(!x[6].sync_hops && x[6].leader != x[0].leader);
        if (i == 1)
            memcpy(old, air, sizeof old);
    }
    struct ep *b = x + 1, *c = x + 2;
    ep_tick(c, 275);
    old[8] = 0x80 | 2 * 2;
    ep_put16(old + 9, (ep_get16(old + 9) & 0xf800u) | 780u);
    assert(ep_receive(c, old, EP_LEN, -58) && c->last_sync == 145 && c->phase_debt == 48);
    old[8] = EP_HEART;
    ep_put16(old + 9, 780);
    assert(ep_receive(c, old, EP_LEN, -58) && c->last_sync == 145 && c->phase_debt == 48);
    /* Replies among remaining passes must not keep refreshing an absent root. */
    for (uint32_t t = 300; t <= 5270; t += 10) {
        for (unsigned i = 1; i < 7; i++)
            ep_tick(x + i, t);
        for (unsigned i = 1; i < 7; i++) {
            assert(ep_make(x + i, air));
            for (unsigned j = 1; j < 7; j++)
                if (j != i)
                    assert(ep_receive(x + j, air, EP_LEN, -50));
        }
    }
    for (unsigned i = 1; i < 7; i++)
        assert(x[i].leader != x[0].leader);
    assert(!b->sync_hops);
    ep_link(c, true);
    assert(!c->sync_hops && !c->phase_debt);
    ep_link(c, false);
    start(3, 270);
    assert(ep_make(x, air));
    air[8] = 0x80;
    assert(ep_receive(c, air, EP_LEN, -50) && !c->sync_hops);
    air[8] = 0x82;
    ep_put16(air + 9, 0x0800);
    assert(ep_receive(c, air, EP_LEN, -50) && !c->sync_hops);
    air[8] = 0xd0;
    ep_put16(air + 9, 0);
    assert(ep_receive(c, air, EP_LEN, -50) && !c->sync_hops);
    air[8] = EP_HEART;
    ep_put16(air + 9, 2000);
    assert(ep_receive(c, air, EP_LEN, -50) && !c->sync_hops);
    air[8] = EP_BREATHE;
    ep_put16(air + 9, 200);
    assert(ep_receive(c, air, EP_LEN, -50) && !c->sync_hops);
    c->cfg.options |= EP_PRIVATE;
    c->cfg.topics = 0xf0;
    assert(ep_make(c, air) && !air[7]);
    puts("PASS 4 bounded relays, no recirculation after departure, old and malformed samples, "
         "privacy");
}
/* Exercise normal arbitration of two fixtures with the same 16-bit rank. */
static void same_rank(void) {
    static uint32_t first[65536];
    uint8_t id[2][6] = {{0}}, air[EP_LEN];
    for (uint32_t i = 1;; i++) {
        assert(i < 100000);
        ep_put32(id[0], i);
        unsigned key = ep_crc(0, id[0], 6) & 0x7ffffu;
        unsigned j = first[key & 65535u];
        if (j) {
            ep_put32(id[1], j);
            if ((ep_crc(0, id[1], 6) & 0x7ffffu) != key)
                break;
        } else
            first[key & 65535u] = i;
    }
    for (unsigned i = 0; i <= 1; i++) {
        ep_init(x + i, id[i], 0, 1, true);
        ep_press(x + i, EP_LEFT_LONG);
    }
    assert(x[0].leader == x[1].leader && x[0].sync_tag != x[1].sync_tag);
    struct ep *lower = x + (x[0].sync_tag > x[1].sync_tag), *other = x + (lower == x);
    assert(ep_make(other, air) && ep_receive(lower, air, EP_LEN, -62) && !lower->sync_hops);
    assert(ep_make(lower, air) && ep_receive(other, air, EP_LEN, -62) && other->sync_hops == 1);
    assert(lower->sync_tag == other->sync_tag);
    /* Full equality is deliberately a draw, never a self-reinforcing relay. */
    ep_init(other, id[other == x + 1], 0, 1, true);
    ep_press(other, EP_LEFT_LONG);
    other->sync_tag = lower->sync_tag;
    assert(ep_receive(other, air, EP_LEN, -62) && !other->sync_hops);
    puts("PASS tie breaking with identical low 16 bits and full-key draw");
}
static void admission(void) {
    struct ep *a = x;
    start(1, wrap);
    assert(ep_profile_id(a) == EP_SYNC_WAKE);
    ep_tick(a, wrap + 3100);
    ep_press(a, EP_LEFT);
    assert(a->cfg.effect == EP_BREATHE && ep_profile_id(a) == EP_SYNC_WAKE && a->sync_at == wrap);
    ep_tick(a, wrap + 3999);
    assert(ep_profile_id(a) == EP_SYNC_WAKE);
    ep_tick(a, wrap + 4000);
    assert(ep_profile_id(a) == EP_SYNC_RX);
    ep_press(a, EP_LEFT);
    assert(ep_profile_id(a) == EP_PASSIVE);
    ep_press(a, EP_LEFT);
    assert(ep_profile_id(a) == EP_SYNC_RX);
    ep_tick(a, wrap + 59999);
    ep_press(a, EP_LEFT_LONG);
    ep_press(a, EP_LEFT_LONG);
    assert(ep_profile_id(a) == EP_SYNC_RX);
    ep_tick(a, wrap + 60000);
    ep_press(a, EP_LEFT_LONG);
    ep_press(a, EP_LEFT_LONG);
    assert(ep_profile_id(a) == EP_SYNC_WAKE);
    ep_press(a, EP_LEFT);
    ep_press(a, EP_LEFT);
    ep_press(a, EP_LEFT);
    assert(ep_profile_id(a) == EP_SYNC_RX);
    for (unsigned i = 0; i < 9; i++) {
        ep_init(a, name[0], wrap, 1, true);
        if (i == 0)
            a->cfg.options |= EP_QUIET;
        if (i == 1)
            a->cfg.options |= EP_ECONOMY;
        if (i == 2)
            a->conserve = 1;
        if (i == 3)
            ep_supply(a, 3649, false, true);
        if (i == 4)
            ep_supply(a, 3799, true, true);
        if (i == 5)
            ep_supply(a, 4050, true, false);
        if (i == 6)
            a->cfg.effect = EP_SOLID;
        if (i == 7)
            ep_supply(a, 3650, false, true);
        if (i == 8)
            ep_supply(a, 3800, true, true);
        ep_press(a, EP_LEFT_LONG);
        assert((ep_profile_id(a) == EP_SYNC_WAKE) == (i >= 7));
        assert(a->sync_used == (i >= 7));
    }
    ep_supply(a, 3799, true, true);
    ep_supply(a, 3950, true, true);
    assert(ep_profile_id(a) == EP_SYNC_RX);
    start(1, wrap);
    ep_press(a, EP_BOTH_LONG);
    assert(ep_profile_id(a) == EP_OFF);
    ep_press(a, EP_BOTH_LONG);
    assert(ep_profile_id(a) == EP_SYNC_RX);
    start(1, wrap);
    ep_link(a, true);
    assert(ep_profile_id(a) == EP_OFF);
    ep_link(a, false);
    assert(ep_profile_id(a) == EP_SYNC_RX);
    puts("PASS 4000 ms acquisition, cooldown through button changes, pause, link, supply and "
         "reserve policy");
}
static unsigned total(const struct ep_output *out, unsigned level) {
    unsigned result = 0;
    for (unsigned i = 0; i < EP_PIXELS; i++)
        for (unsigned k = 0; k < 3; k++) {
            assert(out->pixel[i][k] <= level);
            assert(out->pixel[i][k] == out->pixel[9 - i][k]);
            result += out->pixel[i][k];
        }
    return result;
}
static void brightness(void) {
    unsigned frames = 0, scenes = 0;
    start(1, 0);
    for (unsigned rev = 0; rev < 2; rev++)
        for (unsigned color = 0; color < 8; color++)
            for (unsigned effect = 0; effect < 4; effect++)
                for (unsigned level = 1; level <= 255; level++) {
                    x->edge_lights = rev;
                    x->cfg.color = color;
                    x->cfg.effect = effect == 3 ? EP_HEART : effect;
                    x->cfg.options = effect == 3 ? 0 : EP_REDUCE_FLASH;
                    x->cfg.brightness = level;
                    unsigned lo[] = {8000, 8000}, hi[] = {0, 0}, prev[] = {0, 0};
                    for (unsigned t = 0; t < 2000; t += 40) {
                        struct ep_output out;
                        x->phase = t;
                        ep_render(x, &out);
                        for (unsigned usb = 0; usb < 2; usb++) {
                            y_light_budget(&out, usb);
                            unsigned sum = total(&out, level);
                            assert(sum <= out.crest && out.crest <= 12 * level);
                            assert(!usb || sum <= Y_USB_PWM);
                            assert(!!sum == (effect != 3 || t < 250 || t >= 450));
                            if (effect < 2)
                                assert(t <= 1000 ? sum >= prev[usb] : sum <= prev[usb]);
                            if (sum < lo[usb])
                                lo[usb] = sum;
                            if (sum > hi[usb])
                                hi[usb] = sum;
                            prev[usb] = sum;
                            ++frames;
                        }
                    }
                    for (unsigned usb = 0; usb < 2; usb++) {
                        assert(hi[usb] &&
                               (effect == EP_SOLID ? hi[usb] == lo[usb] : hi[usb] > lo[usb]));
                        if (effect < 2 && level >= 12)
                            assert(lo[usb] * 10 <= hi[usb] * 6);
                        ++scenes;
                    }
                }
    ep_supply(x, 3520, false, true);
    struct ep_output out;
    ep_render(x, &out);
    assert(!total(&out, 0) && !out.crest);
    printf("PASS %u PWM frames, %u scenarios, C2/D2, all brightness/colour codes, both supplies, "
           "symmetric and bounded\n",
           frames, scenes);
}
/* Worst-case sustained phase corrections, not just a single resync. */
static void rail(void) {
    unsigned starts = 0, trials = 0, frames = 0;
    struct y_device d = {.s = x};
    for (unsigned revision = 0; revision < 2; revision++)
        for (unsigned usb = 0; usb < 2; usb++)
            for (unsigned warp = 0; warp < 3; warp++)
                for (unsigned interval = 5; interval <= 100; interval += 5)
                    for (unsigned offset = 0; offset < 2000; offset += 127) {
                        start(1, wrap);
                        struct lamp_model m;
                        lamp_init(&m, x);
                        d.model = revision ? 3 : 1;
                        x->edge_lights = revision;
                        x->cfg.options = 0;
                        x->cfg.color = (interval + offset) % 8;
                        x->cfg.brightness = offset == 0 ? 1 : 255;
                        x->phase = offset;
                        ep_supply(x, 3920, usb, true);
                        unsigned first = 0, second = 0;
                        bool was_on = false;
                        for (unsigned t = 0; t < 6800; t += interval) {
                            x->phase_debt = warp == 0   ? -1000
                                            : warp == 1 ? 999
                                                        : (int)(t % 2000u) - 1000;
                            ep_tick(x, wrap + t);
                            lamp_poll(&m, &d);
                            assert(!m.reason && m.starts <= 1);
                            bool full = x->phase < 250 || (x->phase >= 450 && x->phase < 700);
                            if (full && !was_on) {
                                assert(!first || t + 1 - first >= 1000);
                                first = second;
                                second = t + 1;
                            }
                            was_on = full;
                            ++frames;
                        }
                        assert(m.starts == 1 && m.enabled && first);
                        starts += m.starts;
                        ep_press(x, EP_BOTH_LONG);
                        lamp_poll(&m, &d);
                        assert(!m.enabled);
                        ++trials;
                    }
    printf("PASS %u rail trials, %u polls, %u cold starts, 5..100 ms cadence, bounded bright onsets "
           "and immediate pause\n",
           trials, frames, starts);
}
int main(void) {
    for (unsigned i = 0; i < 7; i++)
        name[i][0] = 1 + i;
    qsort(name, 7, sizeof *name, order);
    cadence();
    clocks();
    routes();
    courtesy();
    same_rank();
    admission();
    brightness();
    rail();
    return 0;
}
