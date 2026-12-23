// Paired queue and packet timing experiment, no RF hardware.
// Link against the new C core. Keep the original 1.8 C objects local to dlopen.
extern "C" {
#include "echo.h"
}
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <dlfcn.h>
#include <vector>

using namespace std;
struct History {
    decltype(&ep_init) init;
    decltype(&ep_configure) configure;
    decltype(&ep_make) make;
    decltype(&ep_send) send;
    decltype(&ep_receive) receive;
    decltype(&ep_tick) tick;
    decltype(&ep_render) render;
    explicit History(const char *lib) {
        auto h = dlopen(lib, RTLD_NOW | RTLD_LOCAL);
        if (!h) {
            fprintf(stderr, "%s\n", dlerror());
            exit(1);
        }
#define LOAD(x)                                                                                    \
    x = reinterpret_cast<decltype(x)>(dlsym(h, "ep_" #x));                                         \
    assert(x)
        LOAD(init);
        LOAD(configure);
        LOAD(make);
        LOAD(send);
        LOAD(receive);
        LOAD(tick);
        LOAD(render);
#undef LOAD
    }
};
static uint32_t seed;
static unsigned rnd(unsigned range) {
    seed = seed * 1664525u + 1013904223u;
    return (uint64_t(seed) * range) >> 32;
}
struct Case {
    const char *name;
    unsigned loss_pct, queue, min_rtt, rtt, close_max;
};
struct Result {
    int accepted = 0, early = 0, all = 0, wide = 0, one = 0, unusable = 0;
    vector<int> last, span, common;
};
struct Node {
    ep s;
    uint32_t zero;
    bool new_fw;
    int accepted;
};
static int quantile(vector<int> &v, unsigned pct) {
    assert(!v.empty());
    sort(v.begin(), v.end());
    return v[(v.size() - 1) * pct / 100];
}
struct Frame {
    int start, end, due;
};
static Frame white(const History &old, Node &n, int phase) {
    auto tick = n.new_fw ? ep_tick : old.tick;
    auto render = n.new_fw ? ep_render : old.render;
    int due = int(n.s.msg.due - n.zero);
    int first = due + (phase + 40 - due % 40) % 40;
    assert(int(n.s.now - n.zero) < first || n.s.now - n.zero == unsigned(first));
    int last = first;
    for (;; first += 40) {
        tick(&n.s, n.zero + first);
        ep_output light{};
        render(&n.s, &light);
        if (light.signal == EP_PHOTO &&
            (light.pixel[0][0] || light.pixel[0][1] || light.pixel[0][2])) {
            for (auto &px : light.pixel)
                for (int j = 0; j < 3; j++)
                    assert(px[j] == light.pixel[0][j]);
            break;
        }
        assert(first < due + 800);
    }
    last += EP_PICTURE_MS;
    tick(&n.s, n.zero + last);
    assert(!n.s.message_visible && !n.s.forwarding);
    return Frame{first, last, due};
}
static void test(const History &old, unsigned mask, Case cfg, int trial, Result &sum) {
    static Node nodes[4];
    seed = 0x21976ac7u + 0xa78c4915u * trial;
    array<int, 4> phase;
    for (unsigned i = 0; i < 4; i++) {
        Node &n = nodes[i];
        n.new_fw = mask & (1u << i);
        n.zero = i == unsigned(trial % 4) ? UINT32_MAX - rnd(9000) : seed * 130303;
        uint8_t id[] = {uint8_t(10 + i), 3, 5, 1, 7, 2};
        (n.new_fw ? ep_init : old.init)(&n.s, id, n.zero, 2, true);
        ep_config c = n.s.cfg;
        c.mode = EP_TEAM;
        c.team = 513;
        c.options |= EP_RELAY;
        assert((n.new_fw ? ep_configure : old.configure)(&n.s, &c));
        n.s.edge_lights = (trial + i) % 2;
        phase[i] = rnd(40);
    }
    // Old origin only has local sending. Its zero is that send, never a GATT ack.
    const int rtt = int(cfg.min_rtt + rnd(cfg.rtt - cfg.min_rtt + 1));
    int send_ms = int(rnd(rtt + 1)), return_ms = rtt - send_ms;
    int disconnect = return_ms + int(rnd(cfg.close_max + 1));
    if (rtt > 800 || disconnect > 1250) {
        sum.unusable++;
        return;
    }
    ++sum.accepted;
    auto &a = nodes[0];
    a.accepted = 0;
    if (a.new_fw && cfg.rtt) {
        a.accepted = disconnect;
        ep_tick(&a.s, a.zero + disconnect);
        assert(ep_countdown(&a.s, a.zero));
    } else
        assert((a.new_fw ? ep_send : old.send)(&a.s, EP_PHOTO));
    const ep_profile &rf = ep_profiles[EP_SQUAD_RX];
    assert(rf.adv == 120 && rf.interval == 340 && rf.window == 158);
    for (unsigned i = 1; i < 4; i++) {
        Node &src = nodes[i - 1], &dst = nodes[i];
        // Controller clock in 1/8 ms. Random initial advertising and listening phases.
        unsigned scan = rnd(rf.interval * 5);
        int interval = rf.adv * 8 + int(rnd(9)) * 5, refresh = 45 + rnd(36);
        int tx = 8 * src.accepted + int(rnd(interval));
        for (;; tx += interval + int(rnd(81))) {
            if (tx > 8 * 9000)
                return;
            if ((tx + scan) % (rf.interval * 5) >= unsigned(rf.window) * 5 ||
                rnd(100) < cfg.loss_pct)
                continue;
            int at = tx / 8;
            int q = int(rnd(cfg.queue + 1));
            if (q > 500)
                continue;
            int data_at = src.accepted + ((at - src.accepted) / refresh) * refresh;
            (src.new_fw ? ep_tick : old.tick)(&src.s, src.zero + data_at);
            uint8_t frame[EP_LEN];
            assert((src.new_fw ? ep_make : old.make)(&src.s, frame));
            if (!frame[9])
                return;
            assert((frame[9] >> 4) == 4 - i && frame[12] <= 81 - i);
            dst.accepted = at + q;
            (dst.new_fw ? ep_tick : old.tick)(&dst.s, dst.zero + dst.accepted);
            assert(dst.new_fw ? ep_receive_at(&dst.s, frame, EP_LEN, -55, dst.zero + at)
                              : old.receive(&dst.s, frame, EP_LEN, -55));
            if (dst.s.message_visible) {
                if (dst.new_fw)
                    assert(dst.s.msg.until - dst.zero == unsigned(at + 100 * frame[12] - 100));
                break;
            }
        }
    }
    int start = 0, end = 100000, first = 100000;
    for (unsigned i = 0; i < 4; i++) {
        Frame frame = white(old, nodes[i], phase[i]);
        start = max(start, frame.start);
        end = min(end, frame.end);
        first = min(first, frame.start);
        if (i == 3)
            sum.last.push_back(frame.due - 8000);
    }
    sum.span.push_back(start - first);
    sum.common.push_back(max(0, end - start));
    sum.early += end <= start;
    // First available frame within 150 ms of the target; sensor cadence and buffering
    // are unknown, stress separately with an additional 0..150 ms of assumed frame age.
    int shots = 0, wide = 0;
    for (int i = 0; i < 3; i++) {
        int error = rtt / 2 - send_ms + int(rnd(151));
        error -= int(rnd(151));
        int original = 8500 + 800 * i + error;
        if (original >= start && original < end)
            wide++;
        int t = 8920 + 540 * i + error;
        if (t >= start && t < end)
            shots++;
    }
    sum.wide += wide == 3;
    sum.one += shots > 0;
    sum.all += shots == 3;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    History old(argv[1]);
    const Case cases[] = {{"local", 10, 12, 0, 0, 0},
                          {"local_stall", 42, 500, 0, 0, 0},
                          {"phone", 10, 12, 24, 240, 70},
                          {"phone_edge", 50, 400, 0, 800, 350},
                          {"phone_timeout", 76, 580, 200, 1700, 1000}};
    constexpr int trials = 24000;
    puts("scenario,origin,hop1,hop2,hop3,trials,timeout,eligible,delivered,skew_p05_ms,skew_p50_ms,"
         "skew_p95_ms,span_p50_ms,span_p95_ms,span_max_ms,overlap_p05_ms,overlap_p50_ms,no_overlap,"
         "hits_one,hits_all,wide_hits_all");
    for (auto cfg : cases)
        for (unsigned mask = 0; mask < 16; ++mask) {
            if (cfg.rtt && !(mask & 1))
                continue;
            Result r;
            for (int i = 0; i < trials; i++)
                test(old, mask, cfg, i, r);
            auto fw = [&](int i) { return (mask >> i) & 1 ? "1.9" : "1.8"; };
            printf("%s,%s,%s,%s,%s,%d,%d,%d,%zu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n", cfg.name,
                   fw(0), fw(1), fw(2), fw(3), trials, r.unusable, r.accepted, r.last.size(),
                   quantile(r.last, 5), quantile(r.last, 50), quantile(r.last, 95),
                   quantile(r.span, 50), quantile(r.span, 95), quantile(r.span, 100),
                   quantile(r.common, 5), quantile(r.common, 50), r.early, r.one, r.all, r.wide);
        }
}
