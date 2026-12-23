/* Ten hours in synthetic half-hour cohorts. Tests admission, not RF range.
 * A new stationary pass on every cohort is a new ephemeral ID, not a person.
 * Both builds use the real encounter state machine and real log mount. */
#include "nvm.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static struct ep a, b, check;
static struct ep_log book, mirror;
static unsigned bytes, erasures;
static uint8_t flash[EP_STORAGE_SIZE];
static int write_nv(void *ctx, uint32_t off, const void *data, size_t n) {
    assert(!ctx && !(off % 4) && !(n % 4) && off + n <= EP_PAPER_ADDR);
    for (unsigned i = 0; i < n; i++)
        assert(flash[off + i] == 255);
    memcpy(flash + off, data, n);
    bytes += n;
    return 0;
}
static int erase_nv(void *ctx, uint32_t off, size_t n) {
    assert(!ctx && !(off % 4096) && !(n % 4096) && off + n <= EP_PAPER_ADDR);
    memset(flash + off, 255, n);
    erasures += n / 4096;
    return 0;
}
static struct ep_nvm nv = {flash, NULL, write_nv, erase_nv};
static void mode(unsigned m) {
    struct ep_config c = a.cfg;
    c.mode = m;
    assert(ep_configure(&a, &c));
}
static void packet(unsigned cohort, unsigned number, unsigned m, bool match) {
    uint8_t p[EP_LEN] = {EP_VERSION << 4 | m, 0x73, (uint8_t)cohort};
    ep_put32(p + 3, number + 1);
    if (m == EP_TEAM)
        ep_put16(p + 7, 43);
    else if (m == EP_ANCHOR)
        ep_put16(p + 8, (uint16_t)(number + 1));
    else
        p[7] = match ? 1 : 2;
    for (unsigned i = 0; i < 3; i++) {
        if (ep_profiles[ep_profile_id(&a)].window)
            ep_receive(&a, p, EP_LEN, -61);
        ep_tick(&a, a.now + 150);
    }
}
static unsigned pair(unsigned cohort, bool request) {
    uint8_t x[EP_LEN], y[EP_LEN];
    ep_init(&b, (uint8_t[]){42, 5, 8, 1, 7, (uint8_t)(cohort + 1)}, a.now, 2, true);
    b.cfg.mode = EP_RADAR;
    b.cfg.topics = 1;
    ep_arm(&b);
    if (request)
        ep_arm(&a);
    for (unsigned i = 0; i < 78; i++) {
        if (ep_make(&a, x) && ep_make(&b, y)) {
            if (ep_profiles[ep_profile_id(&a)].window)
                ep_receive(&a, y, EP_LEN, -39);
            if (ep_profiles[ep_profile_id(&b)].window)
                ep_receive(&b, x, EP_LEN, -39);
        }
        if (a.echoed && b.echoed)
            return 1;
        ep_tick(&a, a.now + 150);
        ep_tick(&b, b.now + 150);
    }
    return 0;
}
static void cohort(unsigned n, unsigned policy, unsigned match_mod, unsigned automatic) {
    memset(flash, 255, sizeof flash);
    bytes = erasures = 0;
    ep_init(&a, (uint8_t[]){1, 2, 3, 4, 5, 6}, 0, 18, true);
    ep_clock(&a, 1800000000u);
    assert(!ep_mount(&book, nv, &a));
#ifndef LEGACY
    a.policy = policy;
#endif
    a.cfg.team = 43;
    a.cfg.topics = 0x10;
    if (automatic)
        a.cfg.options |= EP_AUTO;
    mode(EP_RADAR);
    unsigned replies = 0, first_full = 0, first_reject = 0, late = 0, late_replies = 0;
    for (unsigned slot = 0; slot < 20; slot++) {
        unsigned start = slot * 1800000;
        ep_tick(&a, start);
        ep_identity(&a, (uint8_t[]){1, 2, 3, 4, 5, (uint8_t)(slot + 8)});
        for (unsigned i = 0; i < n; i++) {
            unsigned before = a.count;
            packet(slot, i, EP_BEACON, (slot * n + i) % match_mod == match_mod - 1);
            if (!first_reject && a.count == before)
                first_reject = slot + 1;
        }
        ep_tick(&a, start + 750000);
        for (unsigned i = 0; i < 3; i++)
            packet(slot, n + i, EP_ANCHOR, false);
        if (slot % 2) {
            mode(EP_TEAM);
            packet(slot, n + 3, EP_TEAM, false);
            mode(EP_RADAR);
        }
        ep_tick(&a, start + 900000);
        if (slot % 4 == 1) {
            ep_timer(&a, 1);
            ep_tick(&a, start + 960000);
            assert(a.reminding);
        }
        ep_tick(&a, start + 1250000);
        if (slot % 2)
            ep_press(&a, EP_BOTH);
        ep_tick(&a, start + 1620000);
        unsigned ok = pair(slot, !automatic);
        replies += ok;
        if (slot >= 16)
            late_replies += ok;
        if (!first_full && a.count == EP_CAP)
            first_full = slot + 1;
        ep_init(&check, a.id, a.now, 10, true);
        assert(!ep_mount(&mirror, nv, &check));
        assert(!a.io_fault && ep_digest(&check) == ep_digest(&a) && check.count == a.count);
        assert(bytes / 32 == 1 + (book.tail - 32) / 32 && erasures == 0);
    }
    unsigned k[7] = {0};
    for (unsigned i = 0; i < a.count; i++) {
        const struct ep_record *r = &a.records[i];
        if (r->kind == EP_NEAR && r->topic)
            k[0]++;
        else
            k[r->kind]++;
        if (r->kind == EP_TOUCH && ep_get32(r->stamp) >= 1800000000u + 16u * 1800u)
            late++;
    }
    assert(k[EP_TOUCH] == replies && late == late_replies);
    if (!automatic && policy > 0 && policy <= 3)
        assert(replies == 20 && k[EP_MARK] == 10 && k[EP_TIMER] == 5);
    if (policy == 3)
        assert(!k[0] && !k[1] && !k[3] && !k[4] && replies == (automatic ? 0 : 20));
    if (policy == 2)
        assert(!k[1]);
    if (!automatic && n >= 96 && !policy)
        assert(replies < 20);
    printf("%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n", n, match_mod, policy, automatic,
           a.count, k[1], k[0], k[2], k[3], k[4], k[5], k[6], first_reject, first_full, late,
           bytes / 32, erasures);
}
int main(void) {
    const unsigned groups[] = {0, 32, 76, 96, 245, 799, 1400};
#ifdef LEGACY
    const unsigned policies = 1;
#else
    const unsigned policies = 4;
#endif
    for (unsigned i = 0; i < sizeof groups / sizeof *groups; i++)
        for (unsigned mod = 3; mod <= 12; mod += 9)
            for (unsigned automatic = 0; automatic < 2; automatic++)
                for (unsigned policy = 0; policy < policies; policy++)
                    cohort(groups[i], policy, mod, automatic);
    return 0;
}
