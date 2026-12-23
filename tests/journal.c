/* Bound-device admission, settings rollback, storage durability and tap lifecycle. */
#include "mock_owner.h"
static struct ep_log logbook;
static struct ep b;
static uint8_t frame[EP_LEN], reply[EP_LEN];
static void open_book(unsigned rule, unsigned n, bool automatic) {
    start(1);
    s.policy = rule;
    mode(EP_RADAR);
    s.cfg.topics = 0x10;
    s.cfg.options |= automatic ? EP_AUTO : 0;
    assert(!y_persist(&d));
    assert(!ep_mount(&logbook, nv, &s));
    for (unsigned i = 0; i < n; i++) {
        struct ep_record r = {.kind = EP_NEAR, .rssi = -70};
        ep_put32(r.peer, i + 1);
        r.peer[4] = 0xca;
        assert(!s.store.put(s.store.ctx, i, &r) && ep_restore(&s, i, &r));
    }
    ep_init(&b, (uint8_t[]){33, 55, 23, 12, 99, 77}, s.now, 2, true);
    b.cfg.mode = EP_RADAR;
    b.cfg.topics = 1;
}
static void after(unsigned t) {
    ep_tick(&s, s.now + t);
    ep_tick(&b, s.now);
}
static bool hear(unsigned tag, unsigned m, unsigned topic, int db) {
    uint8_t p[EP_LEN] = {EP_VERSION << 4 | m, 0xab, 0xcd};
    ep_put32(p + 3, tag + 1);
    p[7] = (uint8_t)topic;
    p[8] = 1;
    return ep_receive(&s, p, sizeof p, db);
}
static void fill(unsigned m, unsigned n, unsigned topic) {
    for (unsigned i = 0; i < n; i++)
        assert(hear(i + 10000u * m + 100000u * topic, m, topic, -69));
}
static void verify_slots(void) {
    unsigned cases = 0;
    const unsigned caps[4][4] = {
        {1536, 1536, 1536, 1536}, {1280, 1440, 1504, 1536}, {0, 1440, 1504, 1536}, {0, 0, 0, 1536}};
    for (unsigned p = 0; p < 4; p++)
        for (unsigned k = 0; k < 4; k++)
            for (unsigned i = 0; i <= EP_CAP + 1; i++) {
                unsigned c = caps[p][k];
                assert(ep_slots(p, k, i) == (c > i ? c - i : 0));
                cases++;
            }
    assert(!ep_slots(4, 0, 0) && !ep_slots(1, 4, 0) && !ep_slots(1, 2, UINT32_MAX));
    printf("PASS %u rule x category x capacity checks, overflow and malformed enums\n", cases);
}
static void fair(void) {
    open_book(EP_FAIR, 0, true);
    fill(EP_BEACON, 1700, 0);
    assert(s.count == 1280 && s.held == 1);
    fill(EP_BEACON, 500, 1);
    assert(s.count == 1440 && s.held == 3);
    fill(EP_ANCHOR, 63, 2);
    assert(s.count == 1503 && ep_automatic(&s));
    for (unsigned i = 0; i < 4; i++) {
        after(160);
        assert(hear(3, EP_RADAR, 0, -38));
    }
    assert(s.targeting && s.boosting && ep_make(&s, frame) && frame[8] == 3);
    assert(hear(17, EP_ANCHOR, 1, -60));
    assert(s.count == 1504 && !s.targeting && !s.boosting && !ep_automatic(&s));
    assert(ep_make(&s, frame) && !frame[8] && !ep_get32(frame + 9));
    fill(EP_ANCHOR, 12, 3);
    assert(s.count == 1504 && s.held == 7);
    for (unsigned i = 0; i < 32; i++) {
        ep_press(&s, EP_BOTH);
        after(2100);
    }
    assert(s.count == 1536 && ep_profile_id(&s) == EP_PASSIVE && logbook.tail == 32 * (1536 + 1));
    uint32_t hash = ep_digest(&s);
    boot(1);
    assert(!ep_mount(&logbook, nv, &s));
    assert(!s.held && s.policy == EP_FAIR && s.count == 1536 && hash == ep_digest(&s));
    for (unsigned i = 0; i < s.count; i++) {
        const struct ep_record *r = &s.records[i];
        assert(r->kind == (i < 1440 ? EP_NEAR : i < 1504 ? EP_LIGHTHOUSE : EP_MARK));
        if (i < 1440)
            assert(r->topic == (i >= 1280));
    }
    ep_link(&s, true);
    assert(ep_commit(&s, s.generation, s.count, hash));
    ep_link(&s, false);
    assert(s.policy == EP_FAIR && ep_automatic(&s) && !s.count);
    open_book(EP_TOPICS, 0, true);
    s.cfg.options |= EP_PRIVATE;
    fill(EP_RADAR, 500, 1);
    assert(!s.count && s.held == 1);
    s.cfg.options &= ~EP_PRIVATE;
    fill(EP_RADAR, 128, 1);
    fill(EP_BEACON, 2200, 8);
    assert(s.count == 128);
    s.cfg.team = 7;
    mode(EP_TEAM);
    uint8_t team[EP_LEN] = {EP_VERSION << 4 | EP_TEAM, 12, 4, 3, 2, 1, 9, 7};
    s.policy = EP_HAND;
    assert(ep_receive(&s, team, sizeof team, -34) && s.trend && !ep_hand_lock(&s));
    assert(s.count == 128 && s.held == 5);
    ep_link(&s, true);
    assert(!ep_commit(&s, s.generation, s.count, ep_digest(&s) ^ 1) && s.held == 5);
    assert(ep_commit(&s, s.generation, s.count, ep_digest(&s)) && !s.held);
    puts("PASS 1280 walk + 160 reciprocal + 64 lighthouse + 32 marks, remount, no eviction, "
         "private topics, team light and authenticated clear");
}
static void quiet(void) {
    assert(ep_profile_id(&s) == EP_OFF && !ep_make(&s, frame));
    assert(!hear(1, EP_RADAR, 1, -36) && !hear(1, EP_ANCHOR, 1, -36));
}
static void hand(void) {
    open_book(EP_HAND, 0, true);
    assert(ep_hand_lock(&s) && !ep_automatic(&s));
    quiet();
    ep_press(&s, EP_LEFT_LONG);
    quiet();
    assert(s.cfg.mode == EP_RADAR);
    ep_press(&s, EP_RIGHT);
    quiet();
    assert(!(s.actions & EP_W_LINK));
    ep_press(&s, EP_LEFT);
    assert(ep_make(&s, frame) && frame[8] == 1 && s.armed);
    assert(ep_make(&b, reply) && !ep_receive_at(&s, reply, sizeof reply, -42, s.now - 1));
    after(14999);
    assert(s.armed && ep_profile_id(&s) == EP_BURST && !hear(3, EP_ANCHOR, 0, -33));
    after(1);
    quiet();
    assert(!s.armed && !s.count);
    ep_press(&s, EP_LEFT);
    ep_press(&s, EP_LEFT);
    quiet();
    ep_press(&s, EP_LEFT);
    ep_press(&s, EP_RIGHT);
    quiet();
    ep_press(&s, EP_LEFT);
    ep_press(&s, EP_RIGHT_LONG);
    assert((s.actions & EP_W_LINK) && !(s.actions & EP_W_CANCEL) && !s.armed);
    ep_press(&s, EP_RIGHT);
    assert(!(s.actions & EP_W_LINK) && (s.actions & EP_W_CANCEL));
    ep_press(&s, EP_BOTH_LONG);
    quiet();
    assert(s.cfg.mode == EP_PAUSED && ep_hand_lock(&s));
    ep_press(&s, EP_BOTH_LONG);
    quiet();
    assert(s.cfg.mode == EP_RADAR && ep_hand_lock(&s));
    ep_press(&s, EP_BOTH);
    ep_press(&s, EP_DOUBLE);
    assert(s.page == 1 && s.count == 1 && s.records[0].kind == EP_MARK);
    ep_timer(&s, 1);
    after(60000);
    quiet();
    assert(s.count == 2 && s.records[1].kind == EP_TIMER && s.reminding);
    ep_press(&s, EP_BOTH_LONG);
    ep_press(&s, EP_LEFT_LONG);
    assert(ep_solo_lock(&s));
    for (unsigned i = 0; i < 100; i++) {
        after(80);
        ep_press(&s, EP_LEFT);
        quiet();
    }
    assert(!s.held && s.count == 2);
    puts("PASS invitation ages, tick rollover, pre-arm queue, cancel on either key, maintenance, "
         "pause, marks, timer, solo");
}
static void step(bool third, bool partner) {
    assert(ep_make(&s, frame) && ep_make(&b, reply));
    if (third)
        hear(277, EP_RADAR, 1, -40);
    if (partner)
        assert(ep_receive(&s, reply, EP_LEN, -39));
    ep_receive(&b, frame, EP_LEN, -39);
    after(150);
}
static void exchange(void) {
    for (unsigned p = 0; p <= EP_HAND; p++) {
        open_book(p, 1535, true);
        ep_timer(&s, 1);
        after(59000);
        ep_press(&s, EP_LEFT);
        ep_arm(&b);
        ep_press(&s, EP_BOTH);
        for (unsigned i = 0; i < 38; i++)
            step(false, true);
        assert(s.count == 1536 && s.reminding && (s.held & 8) && s.records[1535].kind == EP_TOUCH);
        assert(s.confirmed && s.echoed && b.confirmed && b.echoed);
        assert(!hear(23, EP_RADAR, 0, -40) && !hear(1, EP_ANCHOR, 1, -30));
        ep_tick(&s, s.touched_at + EP_RECEIPT_MS - 1);
        assert(ep_profile_id(&s) == EP_NORMAL);
        ep_tick(&s, s.touched_at + EP_RECEIPT_MS);
        assert(!s.confirmed);
        if (p == EP_HAND)
            quiet();
        else
            assert(ep_profile_id(&s) == EP_PASSIVE);
        boot(1);
        assert(!ep_mount(&logbook, nv, &s) && s.count == 1536 && s.records[1535].kind == EP_TOUCH);
    }
    open_book(EP_HAND, 0, true);
    ep_arm(&s);
    ep_arm(&b);
    for (unsigned i = 0; i < 60; i++)
        step(true, true);
    assert(!s.count && !s.confirmed && !s.alert && !s.targeting);
    for (unsigned i = 0; i < 40; i++)
        step(false, false);
    quiet();
    assert(!s.count);
    open_book(EP_HAND, 0, true);
    ep_arm(&s);
    ep_arm(&b);
    for (unsigned i = 0; i < 38; i++)
        step(false, true);
    assert(s.count == 1 && s.confirmed && s.echoed && !s.alert);
    ep_press(&s, EP_LEFT);
    quiet();
    ep_press(&s, EP_LEFT);
    for (unsigned i = 0; i < 38; i++)
        step(false, true);
    assert(!s.confirmed && s.count == 1);
    ep_press(&s, EP_RIGHT);
    quiet();
    puts("PASS last row held through timer and bookmark, both receipts, remount, equal-strength "
         "third peer, repeat and early close");
}

static void settings(unsigned model, unsigned page, unsigned p, unsigned m) {
    start(model);
    d.panel = 1;
    s.policy = p;
    s.cfg.team = 918;
    s.cfg.anchor = 223;
    s.cfg.options |= EP_AUTO;
    s.cfg.topics = 0x12;
    mode(m);
    memset(image, 0x3c, sizeof image);
    assert(!ep_save(&nv, (enum ep_file)page, image, sizeof image));
    d.cards = 1u << page;
    assert(!y_screen_request(&d, page) && y_screen_begin(&d));
    y_screen_finish(&d, Y_DONE);
    schedule(22, 3, false);
    assert(!y_persist(&d));
    boot(model);
    assert(s.cfg.mode == m && s.policy == p && s.bound && s.page == page && d.view.approved &&
           d.view.restored);
    assert(d.agenda.count == 1 && !d.agenda.error);
    struct ep_rule rule;
    assert(ep_read_rule(&nv, &rule) == 1 && rule.policy == p && rule.mode == m);
    const uint8_t *r = ep_load(&nv, EP_SETTINGS, 32);
    assert(!(r[20] & 15) && (r[31] & EP_SAVED_PAUSE));
    if (m == EP_PAUSED)
        assert(ep_solo_lock(&s));
    if (m == EP_RADAR && p == EP_HAND)
        quiet();
}
static void persistence(bool emit) {
    unsigned cases = 0;
    for (unsigned m = 1; m <= (emit?4u:6u); m++)
        for (unsigned page = 0; page <= 1; page++)
            for (unsigned rule = EP_FAIR; rule <= EP_HAND; rule++)
                for (unsigned mode = 0; mode <= EP_SOLO; mode++) {
                    settings(m, page, rule, mode);
                    cases++;
                    if (emit)
                        assert(fwrite(flash, 1, sizeof flash, stdout) == sizeof flash);
                }
    if (emit)
        return;
    printf("PASS %u combinations of six models, both shown pages, three guarded rules, seven "
           "modes, receipt and agenda\n",
           cases);
    settings(1, 1, EP_HAND, EP_RADAR);
    unsigned off = (unsigned)(ep_load(&nv, EP_SETTINGS, 32) - flash) + 96;
    for (unsigned i = 0; i < 96; i++) {
        flash[off + i / 8] ^= 1u << (i % 8);
        boot(1);
        quiet();
        assert(s.bound && s.policy == EP_ORDERED && s.cfg.mode == EP_PAUSED && ep_solo_lock(&s));
        assert(d.agenda.count == 1 && d.view.approved && (d.faults & YF_STORE));
        ep_press(&s, EP_BOTH_LONG);
        quiet();
        assert(s.cfg.mode == EP_SOLO);
        flash[off + i / 8] ^= 1u << (i % 8);
    }
    memset(flash + off, 255, 12);
    boot(1);
    quiet();
    assert(s.cfg.mode == EP_PAUSED && ep_solo_lock(&s));
    puts("PASS 96 single-bit rule errors and erased tail, preserve approved display, agenda and "
         "fail to locked pause");
}
static void update(unsigned test) {
    if (test == 0)
        s.policy = EP_HAND;
    else if (test == 1)
        s.policy = EP_TOPICS;
    else if (test == 2) {
        s.cfg.topics = 0;
        s.cfg.options &= ~EP_AUTO;
        s.cfg.options |= EP_PRIVATE;
    } else
        mode(EP_SOLO);
}
static bool final_state(unsigned test) {
    if (test == 0)
        return s.policy == EP_HAND && s.cfg.mode == EP_RADAR;
    if (test == 1)
        return s.policy == EP_TOPICS && s.cfg.mode == EP_RADAR;
    if (test == 2)
        return s.policy == EP_FAIR && s.cfg.mode == EP_RADAR && s.cfg.topics == 0 &&
               !(s.cfg.options & EP_AUTO) && (s.cfg.options & EP_PRIVATE);
    return s.policy == EP_FAIR && s.cfg.mode == EP_SOLO;
}
static void corrupt_current(unsigned test) {
    unsigned off = (unsigned)(ep_load(&nv, EP_SETTINGS, 32) - flash) - 32;
    flash[off] ^= 1;
    boot(1);
    assert(s.bound && (final_state(test) || ep_solo_lock(&s)));
    if (test == 0 || test == 3)
        quiet();
    flash[off] ^= 1;
}
static void cuts(void) {
    unsigned total = 0, pauses = 0;
    for (unsigned test = 0; test < 4; test++) {
        start(1);
        s.cfg.topics = 0x12;
        s.cfg.options |= EP_AUTO;
        if (test)
            s.policy = EP_FAIR;
        mode(EP_RADAR);
        schedule(25, 4, false);
        s.cfg.brightness = 108;
        assert(!y_persist(&d));
        memcpy(save, flash + EP_CONFIG_ADDR, sizeof save);
        ops = 0;
        update(test);
        assert(!y_persist(&d));
        unsigned costs = ops;
        assert(costs > 8192);
        boot(1);
        assert(final_state(test));
        ops = 0;
        assert(!y_persist(&d) && !ops);
        for (unsigned i = 0; i <= costs; i++) {
            total++;
            memcpy(flash + EP_CONFIG_ADDR, save, sizeof save);
            boot(1);
            update(test);
            limit = (int)i;
            int rc = y_persist(&d);
            assert((rc == 0) == (i == costs));
            boot(1);
            assert(s.bound && d.agenda.count == 1 && !d.agenda.error);
            if (!rc)
                assert(final_state(test));
            else if (ep_solo_lock(&s)) {
                pauses++;
                quiet();
            } else
                assert(s.policy == (test ? EP_FAIR : EP_ORDERED) && s.cfg.mode == EP_RADAR &&
                       s.cfg.topics == 0x12 && (s.cfg.options & EP_AUTO));
            /* Retry the intended full configuration on top of either state. */
            if (rc) {
                mode(EP_RADAR);
                s.policy = test ? EP_FAIR : EP_ORDERED;
                update(test);
                assert(!y_persist(&d));
                boot(1);
                assert(final_state(test));
            }
            corrupt_current(test);
        }
    }
    printf("PASS %u byte cuts/retries (%u intermediate locked pauses), retire active bank after "
           "success, policy/mode/topics/auto, duplicate write suppression\n",
           total, pauses);
}
static void record_cuts(void) {
    open_book(EP_HAND, 1535, true);
    unsigned offset = logbook.tail;
    for (unsigned cut_at = 0; cut_at <= 32; cut_at++) {
        memset(flash + offset, 255, 32);
        boot(1);
        assert(!ep_mount(&logbook, nv, &s) && s.count == 1535);
        ep_init(&b, (uint8_t[]){33, 55, 23, 12, 99, 77}, s.now, 2, true);
        b.cfg.mode = EP_RADAR;
        ep_arm(&s);
        ep_arm(&b);
        limit = (int)cut_at;
        for (unsigned i = 0; i < 38 && !s.io_fault; i++)
            step(false, true);
        assert(s.confirmed == (cut_at == 32));
        if (cut_at < 32) {
            assert(s.io_fault);
            quiet();
        }
        boot(1);
        assert(!ep_mount(&logbook, nv, &s) && s.count == 1535 + (cut_at == 32));
        assert(s.records[1534].kind == EP_NEAR);
        if (cut_at == 32)
            assert(s.records[1535].kind == EP_TOUCH);
    }
    puts("PASS 33 last-record cuts, no acknowledgement or false touch on torn write");
}
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--images")) {
        persistence(true);
        return 0;
    }
    verify_slots();
    fair();
    hand();
    exchange();
    persistence(false);
    cuts();
    record_cuts();
    return 0;
}
