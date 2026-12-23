// Scan timing check with 0..10 ms advDelay, interfering traffic and optional fades.
// Pure offline scenario model. No user data, RF activity or credentials.
// Compile with g++ -std=c++17 -O3 -fopenmp. Run with --search for alternatives.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

struct Point {
    int interval, window; // 625 us units
};
struct Mode {
    const char *name;
    int tx;
    std::vector<int> peers;
    std::vector<Point> options; // reference first, candidates after it
};
static std::vector<Mode> modes = {
    {"radar",
     180,
     {640, 180, 320, 480, 160, 100},
     {{320, 80}, {428, 107}, {218, 54}, {432, 108}, {434, 108}, {436, 109}, {217, 54}}},
    {"economy",
     320,
     {640, 180, 320, 480, 160, 100},
     {{640, 40}, {1132, 71}, {1129, 70}, {1128, 70}, {1125, 70}}},
    {"rest",
     480,
     {640, 180, 320, 480, 160, 100},
     {{1600, 32}, {2004, 40}, {2304, 46}, {2561, 51}, {1601, 32}, {2559, 51}}},
    {"team", 120, {120}, {{224, 104}, {340, 158}, {338, 157}, {287, 133}, {285, 132}}},
    {"sync", 160, {160}, {{480, 80}, {643, 107}, {325, 54}, {648, 108}, {644, 107}}}};
struct Case {
    const char *name;
    int others, extra_us, gap_us, drift_ppm;
    bool fade;
};
static const std::array<Case, 6> cases = {{
    {"empty", 0, 0, 0, 0, false},
    {"line", 245, 0, 0, 0, false},
    {"hall", 799, 0, 0, 0, false},
    {"packed", 1599, 0, 0, 0, false},
    {"long", 245, 5000, 1100, 500, false},
    {"shadow", 245, 0, 1100, -500, true},
}};
// One stream per trial, common across listening schedules. SplitMix64 for simulation.
struct Stream {
    uint64_t state;
    uint32_t get() {
        uint64_t z = (state += UINT64_C(0x9e3779b97f4a7c15));
        z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
        return (z ^ (z >> 31)) >> 32;
    }
    int below(unsigned n) { return (uint64_t(get()) * n) >> 32; }
    int delay() { return ((1 + below(327)) * 1000000ULL + 16384) / 32768; }
    bool chance(double p) { return get() < p * 4294967296.; }
};
static constexpr int max_opts = 8;
static constexpr int ad_air = 2350, packet = 376;
static const int limits[] = {1, 2, 3, 5, 10, 20, 30};
struct Results {
    int first[7]{}, three = 0;
    double truncated = 0;
};
struct Batch {
    int mode, peer, scenario;
    std::array<Results, max_opts> records;
};
static void simulate(Batch &b, int n, uint64_t seed) {
    auto &m = modes.at(b.mode);
    auto &c = cases.at(b.scenario);
    const int step = b.peer * 1000 + c.extra_us;
    const int own = m.tx * 1000 + c.extra_us;
    const double per_us = c.others * (.5 / 645000 + .5 / 185000);
    const double ok = 0.80 * std::exp(-2 * packet * per_us);
    const auto &options = m.options;
    int size = int(options.size());
    assert(size <= max_opts);
    // Sorted local advertisements, 2.35 ms busy time each. Independent relative
    // phase; retain an event starting just before our simulated walk begins.
    for (int trial = 0; trial < n; trial++) {
        Stream r{seed + UINT64_C(0x100000001b3) * (uint64_t(trial) + uint64_t(b.peer) * 4000000)};
        int timing[max_opts], first[max_opts], count[max_opts]{};
        const uint32_t position = r.get();
        const int channel = r.below(3);
        const int start = r.below(650000);
        const int phase = r.below(50000);
        int tx = r.below(own + 5000) - (own + 5000);
        int t = r.below(step + 5000);
        for (int j = 0; j < size; j++) {
            timing[j] = uint64_t(position) * (625 * options[j].interval) >> 32;
            first[j] = 31000000;
        }
        // Unknown advertiser phase is approximated uniform over the mean interval.
        // A valid report requires the entire packet in the RX window. Model nominal
        // channels spaced 650 us apart, no scan response. No inference of range.
        while (t <= 30000000) {
            while (tx + ad_air < t)
                tx += own + r.delay();
            int loss = r.chance(ok);
            if (c.fade && (((start + t) % 650000 < 205000) || ((phase + t) % 50000 < 4000)))
                loss = 0;
            if (loss) {
                int listen = t + int(int64_t(t) * c.drift_ppm / 1000000);
                for (int j = 0; j < size; j++) {
                    if (first[j] < 31000000 && t >= 6000000)
                        continue;
                    auto o = options[j];
                    const int i = 625 * o.interval;
                    const int end = 625 * o.window;
                    const int point = timing[j] + listen;
                    const int ix = point / i;
                    int mod = point - ix * i;
                    // The listening window may open part-way through this train.
                    int which = (channel + ix) % 3;
                    int chan_offset = 650 * which;
                    int hit = mod + chan_offset;
                    if (mod >= end) {
                        chan_offset = 650 * ((which + 1) % 3);
                        hit = mod - i + chan_offset;
                    }
                    int rx = t + chan_offset;
                    if (hit < c.gap_us || hit + packet > end)
                        continue;
                    if (rx < tx + ad_air && rx + packet > tx)
                        continue;
                    int finish = rx + packet;
                    if (finish < first[j])
                        first[j] = finish;
                    if (finish <= 6000000)
                        count[j]++;
                }
            }
            t += step + r.delay();
        }
        for (int j = 0; j < size; j++) {
            auto &out = b.records[j];
            for (int k = 0; k < 7; k++)
                if (first[j] <= limits[k] * 1000000)
                    out.first[k]++;
            out.three += count[j] >= 3;
            out.truncated += std::min(30000000, first[j]) * 1e-6;
        }
    }
}
int main(int argc, char **argv) {
    const bool sweep = argc == 2 && !std::strcmp(argv[1], "--sweep");
    const bool search = sweep || (argc == 2 && !std::strcmp(argv[1], "--search"));
    if (argc != 1 && !search)
        return 1;
    const int n = sweep ? 8192 : (search ? 16384 : 65536);
    if (sweep) {
        Mode radar = modes.front(), copy = radar;
        modes.clear();
        copy.options.resize(1);
        for (int t = 112; t <= 540; t++) {
            if (t == 320)
                continue;
            int w = (402 * t - 2 * 320) / (5 * 320);
            copy.options.push_back({t, w});
            if (copy.options.size() == max_opts || t == 540) {
                modes.push_back(copy);
                copy.options.resize(1);
            }
        }
    }
    std::vector<Batch> batches;
    for (unsigned m = 0; m < modes.size(); m++)
        for (int peer : modes[m].peers)
            for (unsigned c = 0; c < cases.size(); c++)
                batches.push_back({int(m), peer, int(c), {}});
#pragma omp parallel for schedule(dynamic)
    for (int i = 0; i < int(batches.size()); i++)
        simulate(batches[i], n, search ? 9138857 : 4550911);
    std::puts("mode,adv_ms,case,other_nodes,interval_ticks,window_ticks,n,pct_1s,pct_2s,pct_3s,pct_"
              "5s,pct_10s,pct_20s,pct_30s,pct_3by6s,mean_capped_s");
    for (auto &b : batches) {
        auto &m = modes[b.mode];
        auto &c = cases[b.scenario];
        auto base = m.options[0];
        for (unsigned j = 0; j < (search ? m.options.size() : 2); j++) {
            if (sweep && b.mode != 0 && j == 0)
                continue;
            auto o = m.options[j];
            assert((5 * o.window + 2) * base.interval <= (5 * base.window + 2) * o.interval);
            auto &s = b.records[j];
            std::printf("%s,%d,%s,%d,%d,%d,%d", m.name, b.peer, c.name, c.others, o.interval,
                        o.window, n);
            int previous = 0;
            for (int count : s.first) {
                assert(count >= previous && count <= n);
                previous = count;
                std::printf(",%.3f", count * 100. / n);
            }
            std::printf(",%.3f,%.6f\n", s.three * 100. / n, s.truncated / n);
        }
    }
}
