// Exercise both state machines, including the foreground refresh of the air frame.
// Not controller emulation. All EP operations below occur in process on artificial data.
extern "C" {
#include "echo.h"
}
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <vector>
#include <string>

struct Rng {
    uint64_t x;
    uint32_t next() {
        uint64_t v = x += UINT64_C(0x9e3779b97f4a7c15);
        v = (v ^ (v >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
        v = (v ^ (v >> 27)) * UINT64_C(0x94d049bb133111eb);
        return (v ^ (v >> 31)) >> 32;
    }
    int below(unsigned n) { return (uint64_t(next()) * n) >> 32; }
};
struct Air {
    int peers, offset, gap;
    double success() const { return .8 * std::exp(-.752 * peers * (.5 / 185 + .5 / 645)); }
};
enum Scenario { WALK, AUTO, MANUAL, SOLO, WEAK, PHOTO, RHYTHM };
struct Board {
    ep unit;
    int next, last, scan_origin, next_refresh, received, contact, first;
    int choice, adv; // simulated controller state
    int scan, window;
    uint8_t data[EP_LEN];
    Rng clk;
    void configure(int t, int id, Scenario scenario, uint64_t seed) {
        next = last = scan_origin = next_refresh = 0;
        contact = first = received = 0;
        clk.x = seed;
        uint8_t eid[6] = {uint8_t(id + 1), 1, 2, 3, 4, 5};
        ep_init(&unit, eid, t / 1000, 1, true);
        auto cfg = unit.cfg;
        cfg.mode = scenario == PHOTO ? EP_TEAM : scenario == RHYTHM ? EP_SYNC : EP_RADAR;
        cfg.team = 174;
        if (scenario == AUTO || scenario == WEAK)
            cfg.options |= EP_AUTO;
        const bool configured = ep_configure(&unit, &cfg);
        assert(configured);
        if (scenario == MANUAL || (scenario == SOLO && !id))
            ep_arm(&unit);
        if (scenario == PHOTO && id == 0) {
            bool success = ep_send(&unit, EP_PHOTO);
            assert(success);
        }
        if (scenario == RHYTHM)
            unit.phase = clk.below(2000);
        choice = -1;
        adv = 0;
    }
    // Only a profile switch restarts the controller. Test variants share seeds.
    void step(int t, bool reference, int hold, const Air &air) {
        ep_tick(&unit, t / 1000);
        int role = ep_profile_id(&unit);
        int spacing = ep_profiles[role].adv;
#ifdef AIR_BASELINE
        assert(reference && hold == 0);
#else
        if (hold < 0)
            spacing = ep_advert_ms(&unit, role);
        else if (unit.confirmed && unit.now - unit.touched_at < unsigned(hold))
            spacing = 100;
#endif
        if (choice == role && adv == spacing && t < next_refresh)
            return;
        bool changed = choice != role || adv != spacing;
        if (changed) {
            auto p = ep_profiles[role];
            scan = p.interval;
            window = p.window;
            if (role == EP_NORMAL) {
                scan = reference ? 320 : 428;
                window = reference ? 80 : 107;
            }
            if (role == EP_SQUAD_RX) {
                scan = reference ? 224 : 340;
                window = reference ? 104 : 158;
            }
            if (role == EP_SYNC_RX) {
                scan = reference ? 480 : 643;
                window = reference ? 80 : 107;
            }
            if (!reference) {
                assert(p.interval == scan && p.window == window);
            }
            scan *= 625;
            window *= 625;
            adv = spacing;
            int period = adv * 1000 + 5000 + air.offset;
            bool initial = choice < 0;
            scan_origin = initial ? t - clk.below(scan) : t + 4000;
            next = initial ? t + clk.below(period) : t + 4000 + clk.below(18000);
            if (initial)
                last = next - period;
            choice = role;
        }
        // Host wakes 40 ms while active, refresh no more frequently than 45 ms.
        // Approximate a 45..80 ms hold, then take a fresh frame at the next tick.
        bool ok = ep_make(&unit, data);
        assert(ok);
        next_refresh = t + 45000 + clk.below(35001);
    }
    void schedule(const Air &a) {
        last = next;
        next += adv * 1000 + a.offset + clk.below(10001);
    }
    bool listens(int t, const Air &a) const {
        if (t < scan_origin || last + 2350 > t || t + 2350 > next)
            return false;
        int t0 = t - scan_origin;
        int delta = t0 % scan;
        int index = t0 / scan;
        if (delta >= window) {
            delta -= scan;
            index++;
        }
        delta += (index % 3) * 650;
        return delta >= a.gap && delta + 376 <= window;
    }
};
struct Trial {
    int first, second, one, both, photo, err, sync, echo;
};
static Trial run(Scenario scenario, const Air &a, bool reference, int hold, uint64_t seed) {
    constexpr int start = 4000000, limit = 15000000;
    Board b[2];
    for (int id = 0; id < 2; id++) {
        b[id].configure(start, id, scenario, seed + id * 3141592653u);
        b[id].step(start, reference, hold, a);
    }
    const double ok = a.success();
    const int horizon = scenario == WALK     ? 5000000
                        : scenario == RHYTHM ? 6000000
                        : scenario == PHOTO  ? 8000000
                                             : limit;
    Rng fading{seed + UINT64_C(0x720e54ccfdb2fdc0)};
    int photo = 0, err = 0, echo = 0;
    for (int now = start; now <= start + horizon;) {
        // Chronological 10 ms foreground ticks model stale-frame limits. The
        // observation itself is delivered immediately, before the next tick.
        for (auto &x : b)
            x.step(now, reference, hold, a);
        const int tx = b[0].next <= b[1].next ? 0 : 1;
        Board &src = b[tx];
        Board &dst = b[1 - tx];
        if (src.next > now) {
            now = std::min(now + 10000, src.next);
            continue;
        }
        bool rx = dst.listens(now, a) && fading.next() < ok * 4294967296.;
        src.schedule(a);
        if (!rx)
            continue;
        int db = (scenario == WEAK ? -76 : -42) + fading.below(9) - 4;
        ep_receive(&dst.unit, src.data, EP_LEN, db);
        if (!dst.first)
            dst.first = now - start + 376;
        dst.received++;
        if (dst.unit.confirmed && !dst.contact) {
            dst.contact = now - start + 376;
            assert(dst.contact >= 5000000);
        }
        if (scenario == PHOTO && tx == 0 && !photo && dst.unit.message_visible) {
            photo = now - start + 376;
            err = int(dst.unit.msg.due) - int(src.unit.msg.due);
        }
        if (scenario == WALK && b[0].first && b[1].first)
            break;
#ifndef AIR_BASELINE
        if (!reference && dst.unit.echoed)
            echo |= 1 << (1 - tx);
#endif
        if (b[0].contact && b[1].contact && (reference || echo == 3))
            break;
    }
    int l = b[0].contact, r = b[1].contact;
    int ph = std::abs(int(b[0].unit.phase) - int(b[1].unit.phase));
    return {b[0].first, b[1].first, std::max(l, r),          l && r ? std::max(l, r) : 0,
            photo,      err,        std::min(ph, 2000 - ph), echo};
}
struct Task {
    Scenario scene;
    Air air;
    bool original;
    int hold;
    std::string report;
};
static void examine(Task &task, int n, bool search) {
    int single = 0, pair = 0, pair5 = 0, one = 0, both = 0, both8 = 0, both10 = 0, photos = 0,
        early = 0, dual = 0, half = 0;
    std::vector<int> errors;
    for (int k = 0; k < n; k++) {
        uint64_t seed = UINT64_C(0x100000001b3) * uint64_t(k + 1) + (search ? 1017 : 232187);
        auto r = run(task.scene, task.air, task.original, task.hold, seed);
        single += r.first > 0 && r.first <= 1000000;
        if (r.first && r.second) {
            int last = std::max(r.first, r.second);
            pair += last <= 1000000;
            pair5 += last <= 5000000;
        }
        if (r.echo) {
            assert(r.both);
            dual += r.echo == 3;
            half += r.echo != 3;
        }
        one += r.one > 0;
        both += r.both > 0;
        both8 += r.both > 0 && r.both <= 8000000;
        both10 += r.both > 0 && r.both <= 10000000;
        if (r.photo) {
            photos++;
            early += r.photo <= 1000000;
            errors.push_back(std::abs(r.err));
        }
        if (task.scene == RHYTHM)
            errors.push_back(r.sync);
    }
    if (task.scene == WEAK || task.scene == SOLO || task.scene == WALK)
        assert(!one);
    if (!errors.size())
        errors.push_back(0);
    std::sort(errors.begin(), errors.end());
    auto pct = [n](int v) { return (100. * v) / n; };
    const char *names[] = {"walk", "auto", "manual", "one_armed", "weak", "photo", "rhythm"};
    char raw[400];
    std::snprintf(raw, sizeof(raw),
                  "%s,%d,%d,%s,%d,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%d,%d,%.3f,%.3f",
                  names[task.scene], task.air.peers, task.air.offset,
                  task.original ? "before" : "candidate", task.hold, n, pct(single), pct(pair),
                  pct(pair5), pct(one - both), pct(both8), pct(both10), pct(both), pct(early),
                  pct(photos), errors[errors.size() / 2], errors[errors.size() * 95 / 100],
                  pct(dual), pct(half));
    task.report = raw;
}
int main(int argc, char **argv) {
    const bool search = argc > 1 && !std::strcmp(argv[1], "--search");
    std::vector<Task> tasks;
    for (Air a : std::array<Air, 4>{{{0, 0, 0}, {245, 0, 0}, {799, 0, 0}, {245, 5000, 1100}}}) {
        if (search) {
            for (auto sc : {AUTO, MANUAL})
                for (int hold : {0, 500, 1200, 1800, 2700, 5700})
                    tasks.push_back({sc, a, false, hold, {}});
        } else
            for (auto sc : {WALK, AUTO, MANUAL, SOLO, WEAK, PHOTO, RHYTHM})
                for (bool ref : {true, false})
                    tasks.push_back({sc, a, ref, ref ? 0 : -1, {}});
    }
#ifdef AIR_BASELINE
    tasks.erase(std::remove_if(tasks.begin(), tasks.end(), [](auto &t) { return !t.original; }),
                tasks.end());
#endif
#pragma omp parallel for schedule(dynamic)
    for (int i = 0; i < int(tasks.size()); i++)
        examine(tasks[i], search ? 3072 : 8192, search);
    std::puts("scenario,others,offset_us,schedule,hold_ms,n,one_way_1s_pct,bidirectional_1s_pct,"
              "bidirectional_5s_pct,asymmetric_touch_pct,mutual_8s_pct,mutual_10s_pct,mutual_15s_"
              "pct,photo_by_1s_pct,photo_scheduled_pct,abs_error_p50_ms,abs_error_p95_ms,both_"
              "echoes_pct,one_echo_pct");
    for (auto &t : tasks)
        std::puts(t.report.c_str());
}
