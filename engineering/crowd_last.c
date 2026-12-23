/* Replay the last free row against the released 1.10.0 core and the candidate.
 * Actual encounter/receipt logic, perfect links, no filesystem or test hooks. */
#include "echo.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct ep a, b;
static void fill_one(struct ep *s, unsigned n) {
    uint8_t f[EP_LEN] = {EP_VERSION << 4 | EP_BEACON, 0xa2, 0x10};
    ep_put32(f + 3, n + 1);
    assert(ep_receive(s, f, sizeof f, -65));
}
static void pair(int both, int autom, int grant) {
    ep_init(&a, (uint8_t[]){1, 2, 3, 4, 5, 6}, 0, 15, true);
    ep_init(&b, (uint8_t[]){2, 2, 3, 4, 5, 6}, 0, 17, true);
    a.cfg.mode = b.cfg.mode = EP_RADAR;
    for (unsigned i = 0; i < EP_CAP - 1; i++) {
        fill_one(&a, i);
        if (both)
            fill_one(&b, i);
    }
    assert(a.count == 1535 && b.count == (both ? 1535 : 0));
    if (autom) {
        a.cfg.options |= EP_AUTO;
        if (grant)
            b.cfg.options |= EP_AUTO;
    } else {
        ep_arm(&a);
        if (grant)
            ep_arm(&b);
    }
    uint8_t fa[EP_LEN], fb[EP_LEN];
    unsigned first = 0, beacon = 0;
    for (unsigned ms = 0; ms < 10000; ms += 150) {
        ep_tick(&a, ms);
        ep_tick(&b, ms);
        assert(ep_make(&a, fa) && ep_make(&b, fb));
        if ((fa[0] & 15) == EP_BEACON && !beacon)
            beacon = ms;
        ep_receive(&a, fb, EP_LEN, -39);
        ep_receive(&b, fa, EP_LEN, -39);
        if (a.confirmed && !first)
            first = ms;
    }
    unsigned end = a.records[a.count - 1].kind;
    printf("%d,%d,%d,%u,%u,%u,%u,%u,%u,%u,%u\n", both, autom, grant, a.count, end, first, beacon,
           a.confirmed, b.confirmed, a.echoed, b.echoed);
#ifdef LEGACY
    assert(a.count == EP_CAP && beacon == 150 && !a.confirmed && !b.confirmed && end == EP_NEAR);
#else
    assert(!beacon);
    if (grant) {
        assert(first >= 5000 && a.count == EP_CAP && end == EP_TOUCH && a.confirmed &&
               b.confirmed && a.echoed && b.echoed);
        ep_tick(&a, a.touched_at + EP_RECEIPT_MS);
        assert(ep_profile_id(&a) == EP_PASSIVE && ep_make(&a, fa) && (fa[0] & 15) == EP_BEACON);
    } else
        assert(!a.confirmed && !b.confirmed && a.count == 1535);
#endif
}
int main(void) {
    for (int both = 0; both < 2; both++)
        for (int automatic = 0; automatic < 2; automatic++)
            for (int grant = 0; grant < 2; grant++)
                pair(both, automatic, grant);
    return 0;
}
