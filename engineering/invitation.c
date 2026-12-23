/* Energy-accounting trace for one explicit invitation. Software + register
 * model only. No RF measurements or assumption that the other pass responds. */
#include "mock_ring.h"
#include <assert.h>
#include <stdio.h>
static struct ep a, b;
static void run(unsigned model, unsigned scene, unsigned brightness, unsigned motor,
                unsigned offset) {
    struct y_device d = {.s = &a, .model = model};
    struct lamp_model m;
    ep_init(&a, (uint8_t[]){1, 2, 3, 4, 5, 6}, offset, 1, true);
    ep_init(&b, (uint8_t[]){2, 3, 4, 5, 6, 7}, offset, 2, true);
    a.policy = b.policy = EP_HAND;
    a.cfg.mode = b.cfg.mode = EP_RADAR;
    a.edge_lights = y_raw_glass(model);
    a.cfg.brightness = brightness;
    if (!motor)
        a.cfg.options &= ~EP_HAPTIC;
    lamp_init(&m, &a);
    ep_press(&a, EP_LEFT);
    unsigned t = 0, burst = 0, rx = 0, green = 0, blue = 0, rail = 0, pwm = 0, pulses = 0, on = 0,
             loops = 0, next = 0, armed = 0;
    bool high = false;
    while (t <= 25000u) {
        ep_tick(&a, t + offset);
        ep_tick(&b, t + offset);
        if (scene == 1 && t >= 2000 && a.armed)
            ep_press(&a, EP_RIGHT);
        if (scene >= 2 && t >= (scene == 2 ? 0 : 9000) && !armed) {
            ep_press(&b, EP_LEFT);
            armed = 1;
        }
        if (armed && t >= next) {
            uint8_t fa[EP_LEN], fb[EP_LEN];
            if (ep_make(&a, fa) && ep_make(&b, fb)) {
                ep_receive(&a, fb, sizeof fb, -40);
                ep_receive(&b, fa, sizeof fa, -40);
            }
            next = t + 120;
        }
        lamp_poll(&m, &d);
        assert(!m.reason);
        struct ep_output out;
        ep_render(&a, &out);
        unsigned role = ep_profile_id(&a);
        if (role == EP_OFF && !a.feedback) {
            assert(!m.enabled && !out.motor && !a.armed && !a.confirmed);
            break;
        }
        unsigned dt = a.confirmed || a.tone ? 15u : 40u;
        if (role == EP_BURST)
            burst += dt;
        else if (role == EP_NORMAL) {
            assert(a.confirmed && ep_advert_ms(&a, role) == 100);
            rx += dt;
        } else
            assert(role == EP_OFF);
        if (out.indicator == EP_GREEN)
            green += dt;
        if (out.indicator == EP_BLUE)
            blue += dt;
        if (out.motor) {
            assert(!m.enabled);
            on += dt;
            if (!high)
                pulses++;
        }
        high = out.motor;
        if (m.enabled) {
            unsigned sum = 0;
            rail += dt;
            for (unsigned i = 0; i < 30; i++)
                sum += m.regs[0x14 + i];
            assert(sum <= 12 * brightness + 15);
            pwm += sum * dt;
        }
        t += dt;
        loops++;
    }
    assert(t <= 25000 && a.count == (scene >= 2) && b.count == a.count);
    assert(pulses == (scene >= 2 && motor ? 3 : 0));
    assert((!scene && burst == 15000) || (scene == 1 && burst == 2000) ||
           (scene >= 2 && rx >= 5700 && burst <= 15000));
    static const char *const names[] = {"unanswered", "cancelled", "together", "late"};
    printf("%s,%s,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n", a.edge_lights ? "D2" : "C2",
           names[scene], brightness, motor, offset, t, loops, burst, rx, green, blue, m.starts,
           m.frames, rail, pwm, pulses, on);
}
int main(void) {
    const unsigned levels[] = {24, 90, 255};
    for (unsigned model = 1; model <= 3; model += 2)
        for (unsigned scene = 0; scene < 4; scene++)
            for (unsigned i = 0; i < 3; i++)
                for (unsigned h = 0; h < 2; h++)
                    for (unsigned t = 0; t < 3000; t += 100)
                        run(model, scene, levels[i], h, t);
    return 0;
}
