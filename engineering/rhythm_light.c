/* Register-level comparison. Use the complete driver, mock rail and two
 * independently compiled renderers. PWM sums are not photometric measurements. */
#include "mock_ring.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct ep pass;
static void scene(const char *version, unsigned model, unsigned usb, unsigned color, unsigned level,
                  unsigned style) {
    struct y_device d = {.s = &pass, .model = model};
    struct lamp_model m;
    ep_init(&pass, (uint8_t[]){1, 2, 3, 4, 5, 6}, 0, 1, true);
    lamp_init(&m, &pass);
    pass.edge_lights = y_raw_glass(model);
    ep_supply(&pass, 3920, usb, true);
    pass.cfg.mode = EP_SYNC;
    pass.cfg.effect = style == 3 ? EP_HEART : style;
    pass.cfg.brightness = level;
    pass.cfg.color = color;
    if (style == 3)
        pass.cfg.options &= ~EP_REDUCE_FLASH;
    unsigned lo = 7650, hi = 0, levels = 0, sum = 0, lit = 0;
    bool seen[7651] = {0};
    for (unsigned t = 0; t < 2000; t += 40) {
        ep_tick(&pass, t);
        lamp_poll(&m, &d);
        assert(!m.reason);
        unsigned count = 0;
        if (m.enabled)
            for (unsigned i = 0; i < 30; i++)
                count += m.regs[0x14 + i];
        if (count)
            lit++;
        if (count < lo)
            lo = count;
        if (count > hi)
            hi = count;
        if (!seen[count])
            levels++;
        seen[count] = true;
        sum += count;
        assert(count <= 12u * level + 15u && (!usb || count <= 300u));
    }
    static const char *const effects[] = {"soft", "breathe", "solid", "heart"};
    printf("%s,%s,%u,%u,%u,%s,%u,%u,%.2f,%u,%u,%u,%u\n", version, pass.edge_lights ? "D2" : "C2",
           usb, color, level, effects[style], lo, hi, sum / 50., levels, lit, m.starts, m.frames);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    const unsigned levels[] = {1, 2, 12, 25, 90, 255};
    for (unsigned model = 1; model <= 3; model += 2)
        for (unsigned usb = 0; usb <= 1; usb++)
            for (unsigned color = 0; color < 8; color++)
                for (unsigned k = 0; k < sizeof levels / sizeof *levels; k++)
                    for (unsigned style = 0; style < 4; style++)
                        scene(argv[1], model, usb, color, levels[k], style);
    return 0;
}
