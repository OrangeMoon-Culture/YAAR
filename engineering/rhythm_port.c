/* Thin C-only adapter so that baseline and release both run unmodified in-process. */
#include "rhythm_port.h"
#include "echo.h"
#include <stdbool.h>
#include <assert.h>

static _Thread_local struct ep units[16];
#ifdef TUNABLE
_Thread_local unsigned rate_choice, hold_choice, back_choice;
#endif
static void tune(unsigned rate, unsigned hold, unsigned back) {
#ifdef TUNABLE
    rate_choice = rate;
    hold_choice = hold;
    back_choice = back;
#else
    (void)rate;
    (void)hold;
    (void)back;
#endif
}
static uint32_t origin(uint32_t seed) {
    uint8_t id[6] = {0x23, 0x17};
    ep_put32(id + 2, seed);
    return (uint16_t)ep_crc(0, id, 6);
}
static void start(int i, uint32_t seed, uint32_t ms, int offset, int effect, int fresh) {
    uint8_t id[6] = {0x23, 0x17};
    ep_put32(id + 2, seed);
    struct ep *s = &units[i];
    ep_init(s, id, ms, 1, true);
    struct ep_config c = s->cfg;
    c.mode = EP_SYNC;
    c.effect = effect;
    assert(ep_configure(s, &c));
#ifdef LEGACY
    (void)fresh;
#else
    assert(ep_profiles[EP_SYNC_RX].adv == 160 && ep_profiles[EP_SYNC_RX].interval == 643 &&
           ep_profiles[EP_SYNC_RX].window == 107);
    assert(EP_SYNC_WAKE_MS == 4000 && ep_profiles[EP_SYNC_WAKE].adv == 160 &&
           ep_profiles[EP_SYNC_WAKE].interval == 160 && ep_profiles[EP_SYNC_WAKE].window == 116);
    if (fresh < 0)
        s->sync_met = true; /* Rank-only ablation. */
    if (!fresh)
        s->sync_wake = false;
    assert(ep_profile_id(s) == (fresh ? EP_SYNC_WAKE : EP_SYNC_RX));
#endif
    s->edge_lights = i & 1;
    s->phase = offset;
    assert(s->leader == origin(seed));
}
static void make(int i, uint32_t ms, uint8_t *packet, unsigned elapsed) {
    struct ep *s = &units[i];
    ep_tick(s, ms);
#ifdef LEGACY
    (void)elapsed;
    assert(ep_make(s, packet) && packet[0] == (16 | EP_SYNC));
#else
    assert(EP_SYNC_REFRESH_MS == 38);
    assert(ep_make_after(s, packet, elapsed) && packet[0] == (16 | EP_SYNC));
#endif
}
static int hear(int i, uint32_t ms, const uint8_t *p, uint32_t capture) {
    struct ep *s = &units[i];
    ep_tick(s, ms);
    unsigned phase = s->phase;
    bool ok = ep_receive_at(s, p, EP_LEN, -60, capture);
    assert(ok && !s->count && !s->tone);
#ifndef LEGACY
    assert(s->phase == phase);
#endif
    return (int)s->phase != (int)phase;
}
static int phase(int i, uint32_t ms) {
    struct ep *s = &units[i];
    ep_tick(s, ms);
    assert(s->phase < 2000 && !s->count);
    return s->phase;
}
static int rank(int i) { return units[i].leader; }
static int hops(int i) {
#ifdef LEGACY
    (void)i;
    return -1;
#else
    return units[i].sync_hops;
#endif
}
const struct beat_port *rhythm_port(void) {
    static const struct beat_port ops = {origin, start, make, hear, phase, rank, hops, tune};
    return &ops;
}
