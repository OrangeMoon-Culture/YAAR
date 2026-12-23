/* Incremental charge during the 5.7 s post-contact segment. The 5+ s
 * preceding local qualification is excluded. Model no other traffic. */
#include "mock_ring.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct ep a, b;

static void segment(unsigned model, unsigned level, int reduced, int pulse, int receipt_ms) {
    struct lamp_model m;
    struct y_device d = {.s = &a, .model = model};
    ep_init(&a, (uint8_t[]){1, 2, 3, 4, 5, 6}, 0, 1, true);
    ep_init(&b, (uint8_t[]){2, 2, 3, 4, 5, 6}, 0, 1, true);
    a.edge_lights = y_raw_glass(model);
    a.cfg.brightness = level;
    if (!reduced)
        a.cfg.options &= ~EP_REDUCE_FLASH;
    if (!pulse)
        a.cfg.options &= ~EP_HAPTIC;
    a.cfg.mode = b.cfg.mode = EP_RADAR;
    ep_arm(&a);
    ep_arm(&b);
    uint8_t air[EP_LEN];
    for (unsigned t = 0; t <= 9000 && !(a.confirmed && b.confirmed); t += 110) {
        ep_tick(&a, t);
        ep_tick(&b, t);
        assert(ep_make(&a, air));
        ep_receive(&b, air, EP_LEN, -41);
        assert(ep_make(&b, air));
        air[8] &= 3;
        ep_receive(&a, air, EP_LEN, -41);
    }
    assert(a.confirmed && b.confirmed && !a.echoed && ep_make(&b, air) && air[8] == 7);
    assert(ep_profile_id(&a) == EP_NORMAL && ep_advert_ms(&a, EP_NORMAL) == 100);
    lamp_init(&m, &a);
    unsigned start = a.touched_at, on = 0, rail = 0, motor = 0, edges = 0, codes = 0, peak = 0,
             lit = 0;
    for (unsigned ms = 0; ms < EP_RECEIPT_MS; ms += 15) {
        struct ep_output out;
        ep_tick(&a, start + ms);
        if (receipt_ms >= 0 && ms == (unsigned)receipt_ms) {
            assert(ep_receive(&a, air, EP_LEN, -41) && a.echoed);
        }
        ep_render(&a, &out);
        lamp_poll(&m, &d);
        assert(!m.reason && !(m.enabled && out.motor));
        assert(a.confirmed && ep_profile_id(&a) == EP_NORMAL && ep_advert_ms(&a, EP_NORMAL) == 100);
        if (out.motor) {
            motor += 15;
            if (!on)
                edges++;
        }
        on = out.motor;
        if (m.enabled)
            rail += 15;
        unsigned sum = 0;
        for (unsigned i = 0; i < 30; i++)
            sum += m.regs[0x14 + i];
        if (sum)
            lit += 15;
        if (peak < sum)
            peak = sum;
        codes += sum * 15;
        if (ms >= 1230 && ms <= 5160) {
            for (unsigned i = 0; i < 10; i++) {
                bool enabled = out.pixel[i][0] || out.pixel[i][1] || out.pixel[i][2];
                assert(enabled == (!a.echoed || (i != 1 && i != 8)));
            }
        }
    }
    assert(a.echoed == (receipt_ms >= 0));
    assert(edges == (pulse ? 3 : 0) && peak <= level * 12 + 15 && lit <= rail);
    bool seen = a.echoed;
    ep_tick(&a, start + EP_RECEIPT_MS);
    lamp_poll(&m, &d);
    assert(!m.enabled && !a.confirmed && !a.echoed && !a.fast_reply &&
           ep_advert_ms(&a, EP_NORMAL) == 180);
    /* Integral assumptions shared with docs/07. The TX delta excludes oscillator
     * start-up, reconfiguration, flash, base current, reception and other jobs. */
    double tx = (6.4 * 2.35 / 105 - 6.4 * 2.35 / 185) * EP_RECEIPT_MS / 3600000.;
    double current = model <= 2 ? 5. : 73.5 / 37.4;
    double led =
        (6.57 * rail + current * codes / 255 * 4.90 / (3.70 * .82) + m.frames * 9) / 3600000.;
    double vib = motor * 80 / 3600000.;
    printf("%s,%u,%d,%d,%d,%d,%u,%u,%u,%u,%u,%u,%u,%u,%.8f,%.8f,%.8f,%.8f\n",
           ((const char *[]){"AK50", "EF47", "AK50D", "EF47D"})[model - 1], level, reduced, pulse,
           receipt_ms, seen, m.starts, m.frames, rail, lit, edges, motor, codes, peak, tx, led, vib,
           tx + led + vib);
}
int main(void) {
    puts("model,brightness,reduced,haptics,receipt_ms,echoed,starts,updates,rail_ms,lit_ms,pulses,"
         "motor_ms,pwm_ms,peak_codes,tx_delta_mAh,led_mAh,haptic_80mA_mAh,increment_mAh");
    for (unsigned model = 1; model <= 4; model++)
        for (int level = 0; level < 4; level++)
            for (int smooth = 0; smooth <= 1; smooth++)
                for (int pulse = 0; pulse <= 1; pulse++)
                    for (int i = 0; i < 4; i++)
                        segment(model, ((unsigned[]){1, 24, 90, 255})[level], smooth, pulse,
                                ((int[]){-1, 0, 1500, 4800})[i]);
}
