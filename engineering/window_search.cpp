// PF1-era receiver tuning, using only relative timing. No radio or device data.
// g++ -std=c++17 -O3 -fopenmp engineering/window_search.cpp -o /tmp/yaar-windows
// OMP_NUM_THREADS=6 /tmp/yaar-windows > .work/window-search.csv
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <vector>

// Unit 1 us. Integrate an unknown listening phase exactly on the circle [0,I).
// The integral of (1-p)^k on arcs covered by k potential receptions is a miss.
// A constant period is ONLY a design screen. Validate with a jittered stream.
struct Edge {
    int t, delta;
};
static std::array<double, 2> integrate(int interval, int span, int period, int count) {
    static const auto probs = [] {
        std::array<std::array<double, 2>, 512> powers{};
        powers[0] = {1, 1};
        for (size_t i = 1; i < powers.size(); i++)
            powers[i] = {powers[i - 1][0] * 0.2, powers[i - 1][1] * 0.6};
        return powers;
    }();
    assert(span > 0 && span < interval && count >= 0 && count < 512);
    Edge e[1024];
    int n = 0, active = 0;
    for (int i = 0, t = 0; i < count; ++i, t = (t + period) % interval) {
        int end = t + span;
        if (end >= interval) {
            ++active;
            end -= interval;
        }
        e[n++] = {t, 1};
        e[n++] = {end, -1};
    }
    std::sort(e, e + n, [](Edge x, Edge y) { return x.t < y.t; });
    int at = 0;
    std::array<double, 2> misses{};
    int integral = 0;
    for (int j = 0; j <= n; ++j) {
        int x = j == n ? interval : e[j].t;
        if (x != at) {
            assert(active >= 0 && active <= count);
            for (int k = 0; k < 2; k++)
                misses[k] += (x - at) * probs[active][k];
            integral += active * (x - at);
            at = x;
        }
        if (j < n)
            active += e[j].delta;
    }
    assert(integral == count * span);
    for (auto &m : misses)
        m = 1 - m / interval;
    return misses;
}

struct Profile {
    const char *name;
    int interval, window, low, high;
    std::array<int, 4> seconds;
    std::array<int, 6> weights; // beacon, radar, economy, rest, team, sync
};
static const std::array<Profile, 5> modes{{
    {"radar", 320, 80, 112, 540, {1, 2, 3, 5}, {38, 36, 10, 6, 0, 10}},
    {"economy", 640, 40, 220, 1200, {2, 5, 10, 20}, {40, 30, 12, 8, 0, 10}},
    {"rest", 1600, 32, 620, 3300, {5, 10, 20, 30}, {40, 30, 12, 8, 0, 10}},
    {"team", 224, 104, 120, 350, {1, 2, 3, 5}, {0, 0, 0, 0, 100, 0}},
    {"sync", 480, 80, 200, 880, {1, 2, 3, 5}, {0, 0, 0, 0, 0, 100}},
}};
static const std::array<int, 6> advertisers = {640, 180, 320, 480, 120, 160};
struct Score {
    int period = 0, window = 0;
    double total = 0, weighted = 0, conservative = 0;
    std::array<double, 6> per{};
};

static Score evaluate(const Profile &p, int t) {
    // 0.25 ms per RX activation as in consumption.py. Round the hardware
    // window DOWN. The duration includes a 376 us full legacy packet.
    const int w = ((5 * p.window + 2) * t - 2 * p.interval) / (5 * p.interval);
    assert((5 * w + 2) * p.interval <= (5 * p.window + 2) * t && w >= 4 && w < t);
    Score out;
    out.period = t;
    out.window = w;
    constexpr std::array<int, 6> offsets = {4, 5, 6, 9, 10, 11};
    for (unsigned a = 0; a < advertisers.size(); a++) {
        if (!p.weights[a])
            continue;
        double average = 0, minimum = 1;
        for (int bias : offsets) {
            const int period = (advertisers[a] + bias) * 1000;
            double sum = 0;
            for (int h : p.seconds) {
                const int T = h * 1000000 - 376;
                const int n = T / period;
                const double r = (T % period) / double(period);
                auto left = integrate(625 * t, 625 * w - 376, period, n);
                auto right = integrate(625 * t, 625 * w - 376, period, n + 1);
                for (int k = 0; k < 2; k++)
                    sum += ((1 - r) * left[k] + r * right[k]) / 8;
            }
            average += sum / offsets.size();
            minimum = std::min(minimum, sum);
        }
        out.per[a] = average;
        out.weighted += average * p.weights[a] / 100.;
        out.conservative += minimum * p.weights[a] / 100.;
    }
    out.total = 0.6 * out.weighted + 0.4 * out.conservative;
    return out;
}
int main() {
    // Constant-step regression checks, including identical phases and wraps.
    assert(std::abs(integrate(20, 5, 20, 2)[0] - .24) < 1e-10);
    assert(std::abs(integrate(20, 5, 5, 4)[0] - .8) < 1e-10);
    assert(std::abs(integrate(20, 5, 15, 4)[1] - .4) < 1e-10);
    std::puts("listener,interval_ticks,window_ticks,score,mean_score,cautious_score,beacon,radar,"
              "economy,rest,team,sync");
    for (auto &p : modes) {
        std::vector<Score> scores(p.high - p.low + 1);
#pragma omp parallel for schedule(static)
        for (int t = p.low; t <= p.high; t++)
            scores[t - p.low] = evaluate(p, t);
        assert(scores[p.interval - p.low].window == p.window);
        for (auto &s : scores) {
            std::printf("%s,%d,%d,%.8f,%.8f,%.8f", p.name, s.period, s.window, s.total, s.weighted,
                        s.conservative);
            for (double v : s.per)
                std::printf(",%.8f", v);
            std::putchar('\n');
        }
    }
}
