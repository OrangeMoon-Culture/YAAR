/* Same window driver, rendering, command processor and NOR writes as firmware.
 * A mock of the side-looking sensor supplies deterministic optical stimuli. */
#include "mock_owner.h"
#include "mock_window.h"
#include "mock_ring.h"
#include "lamp_policy.h"
static struct mock_window m;
static struct y_window_io io;
static struct lamp_model lamp;
static unsigned checks;
static bool force_light;
static void begin(unsigned ml, unsigned kind) {
    start(Y_AK50E);
    s.cfg.brightness = 255;
    s.cfg.effect = EP_SOLID;
    s.cfg.options = 0;
    mode(EP_SYNC);
    d.day.mode = kind;
    assert(!y_persist(&d));
    boot(Y_AK50E);
    assert(s.daylight_limit == (kind != Y_MANUAL) && !s.daylight_cap);
    m = (struct mock_window){.now = s.now, .conf = 1, .input = ml, .last = 65535};
    lamp_init(&lamp, &s);
    io = window_bus(&m);
    force_light = false;
}
static void step(unsigned dt) {
    m.now += dt;
    ep_tick(&s, m.now);
    m.emitting = force_light || lamp.ring.active || lamp.ring.uncertain;
    uint8_t target = d.day.target, seq = d.day.seq;
    y_window_poll(&d, &io, m.emitting);
    if (d.day.seq != seq) {
        if (m.early || !(m.conf & 1))
            fprintf(stderr, "bad read at %u input=%u early=%u conf=%u fault=%u fail=%u\n", m.now,
                    m.input, m.early, m.conf, m.fault, m.fail);
        assert(!m.early && (m.conf & 1));
        if (d.day.dirty || d.day.unstable || d.day.saturated)
            assert(d.day.target <= target);
    }
    ep_tick(&s, m.now);
    lamp_poll(&lamp, &d);
    assert(s.cfg.brightness == 255 && s.daylight_cap == d.day.cap);
    unsigned sum = 0;
    for (unsigned j = 0; j < 30; j++)
        sum += lamp.regs[0x14 + j];
    assert(sum <= 12 * 255);
    if (d.day.mode && !d.day.cap)
        assert(!sum);
    if (d.day.folded)
        assert(!sum && !d.day.cap && !d.day.target);
    if (d.day.phase == Y_RETRY)
        assert(!d.day.cap && !d.day.target);
    uint8_t st[Y_DAY_BYTES];
    y_window_info(&d, st);
    assert(st[0] == d.day.mode && st[2] == (d.day.mode ? d.day.cap : 255));
    if (!(st[1] & 1))
        assert(ep_get16(st + 8) == UINT16_MAX && !ep_get32(st + 4));
    assert(y_window_wait(&d, m.now, 123) <= 123);
    checks++;
}
static void run(unsigned ms) {
    for (unsigned i = 0; i < ms; i += 10)
        step(10);
}
static void basic(void) {
    for (unsigned model = 1; model <= 4; model++) {
        begin(0, Y_MANUAL);
        d.model = model;
        y_window_off(&d, &io);
        run(50);
        assert(!m.ops && !s.daylight_limit && lamp.ring.active);
    }
    begin(1000, Y_MANUAL);
    m.conf = 0;
    m.psm = 7;
    run(1000);
    assert(m.conf == 1 && !m.psm && m.ops == 5);
    run(9000);
    assert(m.ops == 5 && lamp.ring.active);
    begin(1000, Y_ADAPT);
    s.cfg.mode = EP_BEACON;
    run(5000);
    assert(!m.on_ms && m.ops == 5 && !d.day.running && !d.day.cap);
    mode(EP_SYNC);
    run(2000);
    assert(d.day.cap == 12 && lamp.ring.active);
    unsigned n = m.ops;
    ep_tick(&s, m.now + 30000);
    m.now = s.now;
    step(1);
    assert(!d.day.cap && m.ops > n);
    puts("PASS C2 and D2 use no sensor, manual warm reset shutdown, idle, old conversion, stale "
         "ambient discarded");
}
static void optical(void) {
    unsigned levels[][2] = {
        {0, 12},       {100, 12},     {2000, 12},     {3500, 12},      {6000, 36},    {18000, 36},
        {25000, 88},   {53000, 88},   {54000, 88},    {60000, 88},     {150000, 160}, {450000, 160},
        {500000, 255}, {990000, 255}, {2000000, 255}, {30000000, 255}, {60000000, 0}};
    for (unsigned i = 0; i < sizeof levels / sizeof *levels; i++) {
        begin(levels[i][0], Y_ADAPT);
        run(320);
        assert(!d.day.cap && !lamp.starts);
        run(2400);
        if (d.day.cap != levels[i][1])
            fprintf(stderr, "stimulus %u cap %u expected %u\n", levels[i][0], d.day.cap,
                    levels[i][1]);
        assert(d.day.cap == levels[i][1] && lamp.starts == !!d.day.cap);
        if (d.day.cap)
            assert(d.day.dirty && !d.day.saturated && !d.day.unstable);
        else
            assert(d.day.saturated);
    }
    begin(900000, Y_ADAPT);
    force_light = true;
    run(3000);
    assert(!d.day.cap && !lamp.starts);
    force_light = false;
    run(3000);
    assert(d.day.cap == 255 && lamp.starts == 1);
    m.input = 1000;
    run(2200);
    assert(d.day.cap == 12);
    m.input = 650000;
    run(3000);
    assert(d.day.cap == 12 && lamp.starts == 1);
    m.leak = 900000;
    m.input = 0;
    run(2100);
    assert(d.day.cap == 12 && lamp.starts == 1);
    s.cfg.mode = EP_RADAR;
    run(100);
    assert(!lamp.ring.active);
    mode(EP_SYNC);
    m.input = 165000;
    run(2000);
    assert(d.day.cap == 160 && lamp.starts == 2);
    puts("PASS 17 window levels from 0 to 60000 simulated lx, gain boundary, fade, all-lit veto, "
         "leakage, no forced dark frames");
}
static void bag(void) {
    begin(900000, Y_COVER);
    run(1800);
    assert(d.day.cap == 255 && lamp.starts == 1);
    m.input = 0;
    run(500);
    assert(!d.day.folded);
    m.input = 7000;
    run(1500);
    assert(!d.day.folded);
    m.input = 0;
    run(3400);
    assert(d.day.folded && !lamp.ring.active && !d.day.cap);
    m.input = 5000;
    run(3300);
    assert(d.day.folded);
    m.input = 400000;
    run(1000);
    assert(d.day.folded);
    run(3300);
    assert(!d.day.folded && d.day.cap == 160 && lamp.starts == 2);
    s.cfg.mode = EP_TEAM;
    s.message_visible = true;
    s.msg = (struct ep_msg){m.now + 8000, m.now + 11000, 91, EP_PHOTO, 2};
    s.msg_at = m.now;
    m.input = 0;
    run(3600);
    assert(!d.day.folded && d.day.cap == 160 && lamp.starts == 2);
    begin(100, Y_COVER);
    run(2600);
    assert(d.day.folded && !lamp.starts);
    s.tone = true;
    s.haptic = 1;
    s.tone_at = m.now;
    struct ep_output out;
    ep_render(&s, &out);
    assert(out.motor);
    s.tone = false;
    s.connected = true;
    ep_render(&s, &out);
    assert(out.indicator == EP_BLUE);
    puts("PASS cover duration, transient shadow, reopening hysteresis, startup in dark, photo "
         "lock, haptic and indicator isolation");
}
static void faults(void) {
    for (unsigned f = 1; f <= 6; f++) {
        begin(800000, Y_ADAPT);
        m.fault = f;
        run(6000);
        assert(!d.day.cap && !lamp.starts);
        if (f == 4)
            assert(!m.writes);
        if (f <= 1 || f >= 4)
            assert(m.ops < 32 && (d.faults & YF_WINDOW));
        if (f == 2)
            assert(d.day.unstable);
        if (f == 3)
            assert(d.day.saturated);
        m.fault = 0;
        run(8300);
        assert(d.day.cap == 255 && !(d.faults & YF_WINDOW));
    }
    begin(800000, Y_ADAPT);
    while (!d.day.seq)
        step(5);
    unsigned n = m.ops;
    for (unsigned i = 1; i <= n; i++) {
        begin(800000, Y_ADAPT);
        m.fail = i;
        run(900);
        assert(!lamp.starts && d.day.phase == Y_RETRY && d.day.errors == 1 && !d.day.fresh);
        m.fail = 0;
        run(4000);
        assert(d.day.cap == 255 && lamp.starts == 1 && !(d.faults & YF_WINDOW));
    }
    begin(100000, Y_ADAPT);
    run(2000);
    assert(lamp.ring.active);
    m.fault = 1;
    run(1000);
    assert(!lamp.ring.active && !d.day.cap && d.day.phase == Y_RETRY);
    run(90000);
    assert(d.day.errors >= 4 && d.day.errors < 10);
    m.fault = 0;
    run(34000);
    assert(lamp.ring.active);
    printf("PASS %u single I2C cuts, NACK, frozen and saturated output, wrong ID, config and PSM, "
           "lit unplug, retry and recovery\n",
           n);
}
static void timing(void) {
    unsigned n = 0;
    for (unsigned delay = 0; delay <= 12; delay += 2) {
        for (unsigned tick = 1; tick <= 75; tick += 4) {
            begin(800000, Y_ADAPT);
            m.delay = delay;
            for (unsigned i = 0; i < 4000; i += tick)
                step(tick);
            assert(!m.early && d.day.cap == 255 && lamp.starts == 1);
            begin(3000, Y_ADAPT);
            m.delay = delay;
            for (unsigned i = 0; i < 4000; i += tick)
                step(tick);
            unsigned pair = 2 * ((150 + tick - 1) / tick) * tick + 13 * delay;
            if (pair > 550)
                assert(!m.early && !d.day.cap && !lamp.starts);
            else {
                if (m.early || d.day.cap != 12 || lamp.starts != 1)
                    fprintf(stderr, "bad timing delay=%u tick=%u pair=%u cap=%u starts=%u\n", delay,
                            tick, pair, d.day.cap, lamp.starts);
                assert(!m.early && d.day.cap == 12 && lamp.starts == 1);
            }
            n += 2;
        }
    }
    begin(900000, Y_ADAPT);
    step(1);
    step(149);
    assert(d.day.phase == Y_WIDE && !lamp.starts);
    step(1);
    assert(d.day.phase == Y_DETAIL);
    step(401);
    assert(!d.day.fresh && !d.day.cap && !lamp.starts);
    run(2400);
    assert(lamp.ring.active);
    d.job = Y_FW_JOB;
    step(10);
    assert(!lamp.ring.active && (m.conf & 1) && !d.day.running);
    d.job = Y_IDLE;
    run(2000);
    assert(d.day.cap == 255);
    s.low = true;
    step(1);
    assert(!lamp.ring.active && !d.day.cap && (m.conf & 1));
    printf("PASS %u timing scenarios including 32-bit wrap, delayed transfers, first conversion "
           "wait, stall, OTA and low battery\n",
           n);
}
static void expect_dip(unsigned level) {
    begin(level, Y_COVER);
    run(2200);
    assert(lamp.starts == 1 && lamp.ring.active);
    m.input = 740000;
    for (unsigned i = 0; i < 300 && !d.day.sinking; i++)
        step(10);
    assert(d.day.dirty && d.day.sinking && d.day.cap == d.day.sinking && d.day.observed);
    assert(!d.day.target && d.day.refractory && (m.conf & 1));
}
static unsigned pixel_sum(void) {
    unsigned n = 0;
    for (unsigned i = 0; i < 30; i++)
        n += lamp.regs[0x14 + i];
    return n;
}
static void retreat(void) {
    const unsigned start[] = {2000, 8000, 40000, 160000};
    const unsigned caps[] = {12, 36, 88, 160};
    unsigned cuts = 0;
    for (unsigned i = 0; i < 4; i++) {
        expect_dip(start[i]);
        uint32_t at = m.now;
        unsigned ops = m.ops;
        assert(d.day.sinking == caps[i]);
        unsigned last = d.day.cap, prev = pixel_sum();
        while (d.day.sinking) {
            assert(y_window_wait(&d, m.now, 50) == 20 && y_window_wait(&d, m.now, 3) == 3);
            step(10);
            assert(d.day.cap <= last && pixel_sum() <= prev && !d.day.target && m.ops == ops);
            last = d.day.cap;
            prev = pixel_sum();
            assert(m.now - at <= 420);
        }
        assert(m.now - at == 420 && !lamp.ring.active && !last && !prev && !d.day.folded);
        assert(y_window_wait(&d, m.now, 50) == 1);
        uint8_t seq = d.day.seq;
        for (unsigned n = 0; n < 55 && !d.day.target; n++) {
            step(10);
            assert(!d.day.sinking && d.day.observed);
            if ((uint8_t)(d.day.seq - seq) < 2) {
                assert(!d.day.cap && !d.day.target && lamp.starts == 1);
            }
        }
        assert((uint8_t)(d.day.seq - seq) == 2 && !d.day.dirty && d.day.target == 255);
        assert(m.ops - ops == 32);
        cuts = m.ops - ops;
        run(4000);
        assert(d.day.cap == 255 && lamp.starts == 2 && !s.daylight_shade);
    }
    for (unsigned i = 1; i <= cuts; i++) {
        expect_dip(2000);
        m.fail = m.ops + i;
        run(1000);
        assert(lamp.starts == 1 && d.day.phase == Y_RETRY && !d.day.sinking && !d.day.observed &&
               !d.day.refractory && !s.daylight_shade && (d.faults & YF_WINDOW));
        run(4500);
        assert(lamp.starts == 2 && d.day.cap == 255 && !(d.faults & YF_WINDOW));
    }
    for (unsigned i = 1; i <= 3; i++) {
        expect_dip(2000);
        m.fault = i;
        run(3000);
        assert(lamp.starts == 1 && !d.day.cap && !d.day.sinking);
        m.fault = 0;
        run(8000);
        assert(lamp.starts == 2 && d.day.cap == 255);
    }
    expect_dip(8000);
    force_light = true;
    run(25000);
    assert(!d.day.cap && !d.day.sinking && lamp.starts == 1);
    force_light = false;
    run(3000);
    assert(d.day.cap == 255 && lamp.starts == 2);
    expect_dip(40000);
    step(Y_DAY_STALE + 1);
    assert(!d.day.sinking && !d.day.cap && !d.day.refractory && !lamp.ring.active);
    expect_dip(40000);
    run(170);
    uint8_t held = d.day.cap;
    ep_cue(&s, 2, false, false, false);
    step(10);
    assert(s.cue_row && d.day.cap == held && d.day.target == held && !d.day.sinking);
    expect_dip(2000);
    s.conserve = 1;
    run(300);
    assert(!d.day.sinking && d.day.cap == d.day.target && lamp.starts == 1);
    expect_dip(2000);
    s.low = true;
    step(10);
    assert(!lamp.ring.active && !d.day.sinking && !d.day.running && !s.daylight_shade);
    expect_dip(2000);
    run(450);
    lamp.fault = 2;
    run(1000);
    assert(!lamp.ring.active && lamp.starts == 1 && d.faults & YF_LED_RAIL);
    printf("PASS four monotone retreats, two clean pairs, %u I2C interruptions, stale, repeated "
           "contamination, cue, battery and stuck-high PG\n",
           cuts);
}
static void glints(void) {
    begin(2000, Y_COVER);
    run(3200);
    assert(d.day.cap == 12 && s.daylight_shade == 255);
    m.leak = 19000;
    run(85000);
    assert(d.day.cap == 12 && lamp.starts == 2 && !d.day.refractory && d.day.observed);
    m.leak = 23000;
    run(5000);
    assert(lamp.starts == 2 && d.day.cap == 12);
    m.leak = 2000;
    run(2000);
    assert(!d.day.observed);
    m.leak = 0;
    m.input = 740000;
    run(5000);
    assert(lamp.starts == 3 && d.day.cap == 255);
    begin(2000, Y_COVER);
    run(3000);
    s.battery = 3649;
    m.input = 740000;
    run(18000);
    assert(d.day.cap == 12 && !d.day.sinking && lamp.starts == 1);
    s.battery = 3799;
    s.usb = true;
    run(4500);
    assert(d.day.cap == 12 && !d.day.sinking && lamp.starts == 1);
    s.battery = 3900;
    run(4500);
    assert(d.day.cap == 255 && lamp.starts == 2);
    begin(2000, Y_COVER);
    run(3000);
    m.input = 740000;
    for (unsigned i = 0; i < 160 && !d.day.brighter; i++)
        step(10);
    assert(d.day.brighter);
    m.input = 2000;
    run(5000);
    assert(lamp.starts == 1 && !d.day.brighter && d.day.cap == 12);
    puts("PASS single glint, fixed self-return, re-arm, battery and USB thresholds");
}
static void doorway(void) {
    const unsigned levels[] = {2000, 8000, 30000, 120000};
    const uint8_t caps[] = {24, 36, 88, 160};
    for (unsigned j = 0; j < 4; j++) {
        for (unsigned mode = Y_ADAPT; mode <= Y_COVER; mode++) {
            begin(740000, mode);
            run(3500);
            assert(d.day.cap == 255 && d.day.dirty && lamp.starts == 1);
            for (unsigned retry = 0; retry < 2; retry++) {
                m.input = 740000;
                for (unsigned i = 0; i < 150 && d.day.phase != Y_DETAIL; i++)
                    step(5);
                assert(d.day.phase == Y_DETAIL && d.day.first > 1000);
                m.input = levels[j];
                uint8_t seq = d.day.seq;
                for (unsigned i = 0; i < 10 && d.day.seq == seq; i++)
                    step(5);
                assert(d.day.seq != seq && d.day.unstable && !d.day.saturated);
                bool once = mode == Y_COVER && !retry && j;
                assert(d.day.crossing == once && d.day.target == (once ? caps[j] : 24));
                assert(d.day.gap == (once ? 20 : 375));
            }
            run(250);
            assert(d.day.cap <= 24);
        }
    }
    for (unsigned glitch = 2; glitch <= 3; glitch++) {
        begin(740000, Y_COVER);
        run(3000);
        m.fault = glitch;
        run(1600);
        assert(!d.day.crossing && !d.day.sinking && d.day.cap == 24 && lamp.starts == 1);
    }
    puts("PASS one prompt check for mixed doorway exposures, repeat mismatch, dim samples, frozen "
         "ADC and saturation clamped");
}
static void memory(void) {
    unsigned n = 0;
    for (unsigned model = 5; model <= 6; model++) {
        start(model);
        s.policy = EP_HAND;
        mode(EP_RADAR);
        d.panel = 1;
        d.day.mode = Y_COVER;
        memset(image, 42, sizeof image);
        assert(!ep_save(&nv, EP_CARD1, image, sizeof image));
        d.cards = 2;
        assert(!y_screen_request(&d, 1) && y_screen_begin(&d));
        y_screen_finish(&d, Y_DONE);
        schedule(22, 3, false);
        assert(!y_persist(&d));
        memcpy(save, flash + EP_CONFIG_ADDR, sizeof save);
        ops = 0;
        d.day.mode = Y_ADAPT;
        assert(!y_persist(&d));
        unsigned span = ops;
        assert(span > 4096);
        ops = 0;
        assert(!y_persist(&d) && !ops);
        for (unsigned i = 0; i <= span; i++) {
            memcpy(flash + EP_CONFIG_ADDR, save, sizeof save);
            boot(model);
            assert(d.day.mode == Y_COVER && s.daylight_limit);
            d.day.mode = Y_ADAPT;
            limit = (int)i;
            int rc = y_persist(&d);
            boot(model);
            assert(s.daylight_limit && d.day.mode == (rc ? Y_COVER : Y_ADAPT));
            assert(d.panel && s.page == 1 && d.view.approved && d.agenda.count == 1 &&
                   ep_hand_lock(&s));
            n++;
        }
        uint8_t record[32];
        memcpy(record, ep_load(&nv, EP_SETTINGS, 32), sizeof record);
        record[3] = 7;
        assert(!ep_save_settings(&nv, record, NULL));
        assert(y_restore(&d) < 0);
    }
    printf("PASS %u byte-level interrupted settings writes, old-or-new mode, no repeated writes, "
           "receipt, hand lock, agenda and corrupt-mode rejection\n",
           n);
}
int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    basic();
    optical();
    bag();
    faults();
    timing();
    retreat();
    glints();
    doorway();
    memory();
    printf("PASS %u combined driver, render, status and lamp checks\n", checks);
    return 0;
}
