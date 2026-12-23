// Independently scheduled hosts, scans, radio updates and queue service.
// This is a Monte Carlo timing comparison. It is not a BLE controller model.
#include "rhythm_port.h"
#include "cadence.h"
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <string>
#include <vector>
using namespace std;
using frame = array<uint8_t, 13>;
using row = array<int, 16>;
using Port = const beat_port *;

struct Rng {
    uint64_t x;
    unsigned next() {
        uint64_t z = x += UINT64_C(0x9e3779b97f4a7c15);
        z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
        return (z ^ (z >> 31)) >> 32;
    }
    int below(unsigned max) { return (uint64_t(next()) * max) >> 32; }
};
static Port load(const char *path) {
    auto lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        fprintf(stderr, "%s\n", dlerror());
        exit(1);
    }
    auto open = reinterpret_cast<decltype(&rhythm_port)>(dlsym(lib, "rhythm_port"));
    assert(open);
    return open();
}
enum Shape { PAIR, LINE, COMPLETE, SPLIT, EXIT, SPARSE };
struct Scene {
    const char *name;
    Shape shape;
    int n, other, max_queue, end;
    bool linked(int i, int j, int ms) const {
        if (i == j)
            return false;
        if (shape == SPLIT && ms >= 10000 && ms < 22000)
            return (i < n / 2) == (j < n / 2);
        if (shape == EXIT && ms >= 10000 && (!i || !j))
            return false;
        if (shape == LINE)
            return abs(i - j) == 1;
        if (shape == SPARSE)
            return min(abs(i - j), n - abs(i - j)) <= 2;
        return true;
    }
};
static const Scene scenes[] = {
    {"clear", PAIR, 2, 0, 10, 12000},     {"queue", PAIR, 2, 245, 480, 12000},
    {"floor", PAIR, 2, 245, 12, 12000},   {"wall", PAIR, 2, 799, 12, 12000},
    {"row", LINE, 4, 0, 14, 20000},       {"blocked", LINE, 4, 245, 14, 20000},
    {"ring", SPARSE, 12, 245, 80, 20000}, {"hall", COMPLETE, 12, 245, 80, 20000},
    {"split", SPLIT, 8, 245, 32, 34000},  {"leave", EXIT, 6, 0, 40, 22000}};
struct Board {
    uint32_t token, base;
    int phase, ppm, first_scan, regular, refresh, cadence;
    vector<int> tx, changes, periods;
    uint32_t now(int ms) const { return base + ms + (int64_t(ms) * ppm / 1000000); }
    void setup(Rng &r, int end) {
        base = UINT32_MAX - unsigned(r.below(22000));
        phase = r.below(2000);
        ppm = r.below(1001) - 500;
        first_scan = r.below(643 * 625);
        regular = r.below(643 * 625);
        cadence = 45 + r.below(36);
        refresh = r.below(cadence);
        int period = 160000 + r.below(9) * 625;
        int first = r.below(period + 5000);
        tx.clear();
        changes.clear();
        for (int at = first; at < (end + 200) * 1000; at += period + r.below(10001))
            tx.push_back(at);
    }
    void variable(int kind, int end, Rng r, bool raw) {
        // Deliberately use a different stream: all candidates see the same
        // losses and topology, even when their local schedules differ.
        r.x ^= UINT64_C(0x30a62ed37c6);
        int t = 0;
        changes.push_back(t);
        periods.assign(1, 0);
        ep_cadence timing{};
        while (t < end) {
            int dt = 38 + r.below(13);
            if (kind == 2)
                dt = 38 + r.below(49);
            if (kind == 3)
                dt = (changes.size() & 1) ? 40 : 82;
            if (kind == 4 && r.below(10) == 0)
                dt = 110 + r.below(71);
            if (kind == 5)
                dt = t < 5250 ? 80 : 40;
            if (kind == 6)
                dt = t < 5250 ? 40 : 80;
            t += dt;
            changes.push_back(t);
            periods.push_back(raw ? dt : ep_period(&timing, dt));
        }
    }
    pair<int, int> update(int ms) const {
        if (changes.empty()) {
            int last = max(0, ms - (ms + refresh) % cadence);
            return {last, last >= cadence ? cadence : 0};
        }
        auto it = upper_bound(changes.begin(), changes.end(), ms) - 1;
        return {*it, periods[it - changes.begin()]};
    }
    bool overlap(int t, int guard) const {
        auto it = lower_bound(tx.begin(), tx.end(), t);
        return (it != tx.end() && *it - t < guard) || (it != tx.begin() && t - *(it - 1) < guard);
    }
    bool listens(int t, int boost, int interval, int window) const {
        if (overlap(t, 2350))
            return false;
        // Observe the same intervals as the production radio, with independent
        // clock skew and initial phases. Account for radio turnaround at a switch.
        int u = t + int(int64_t(t) * ppm / 1000000);
        bool fast = u < boost * 1000;
        if (boost && u >= boost * 1000 && u < boost * 1000 + 6500)
            return false;
        int period = (fast ? interval : 643) * 625, length = (fast ? window : 107) * 625;
        int scan = u + (fast ? first_scan : regular) % period;
        int k = scan / period, local = scan % period;
        if (local >= length) {
            local -= period;
            k++;
        }
        local += (k % 3) * 650;
        return local >= 120 && local + 376 <= length;
    }
};
struct Event {
    int ms, index, src, dst, at, elapsed = 0;
};
struct Trial {
    array<Board, 16> board;
    vector<Event> events;
    vector<frame> frames;
    int n;
    void prepare(const Scene &s, uint64_t seed, Port prod, int boost, int interval, int window,
                 unsigned mask, int refresh, bool raw) {
        Rng r{seed};
        n = s.n;
        for (int i = 0; i < n; i++) {
            auto &b = board[i];
            b.token = r.next();
            b.setup(r, s.end);
            if (refresh < 0)
                b.variable(-refresh, s.end, r, raw);
            if (refresh > 0) {
                b.refresh = int(int64_t(b.refresh) * refresh / b.cadence);
                b.cadence = refresh;
            }
            for (int j = 0; j < i; j++)
                if (prod->origin(b.token) == prod->origin(board[j].token)) {
                    b.token = r.next();
                    j = -1;
                }
        }
        // For lines and root loss, put the smallest rank at an end, by exchanging
        // identities only. Keep random radio offsets on the original nodes.
        if (s.shape == EXIT || s.shape == LINE || s.shape == PAIR) {
            for (int i = 1; i < n; i++)
                if (prod->origin(board[i].token) < prod->origin(board[0].token))
                    swap(board[0].token, board[i].token);
        }
        events.clear();
        int k = 0;
        const double chance = .80 * exp(-.752 * s.other * (.5 / 185 + .5 / 645));
        for (int i = 0; i < n; i++) {
            const auto &b = board[i];
            for (int t : b.tx) {
                if (t >= s.end * 1000)
                    break;
                bool sent = false;
                int stamp = (t + 376) / 1000;
                bool on_air = true;
                for (int j = 0; j < n; j++)
                    if (i != j && board[j].overlap(t, 376) &&
                        (s.shape != EXIT || stamp < 10000 || j != 0)) {
                        on_air = false;
                        break;
                    }
                for (int j = 0; j < n; j++) {
                    // Draw even outside a window, to give each candidate the same uncorrelated
                    // losses.
                    double seen = r.next() / 4294967296.;
                    int q = r.below(s.max_queue + 1);
                    if (!on_air || seen >= chance || !s.linked(i, j, stamp) ||
                        !board[j].listens(t, (mask & (1u << j)) ? boost : 0, interval, window) ||
                        stamp + q > s.end)
                        continue;
                    if (!sent) {
                        auto [at, dt] = b.update(t / 1000);
                        events.push_back({at, k, i, -1, stamp, dt});
                        sent = true;
                    }
                    events.push_back({stamp + q, k, i, j, stamp});
                }
                if (sent)
                    k++;
            }
        }
        frames.resize(k);
        // A receiver's Zephyr queue preserves capture order. Service cannot precede the last item.
        stable_sort(events.begin(), events.end(),
                    [](const Event &a, const Event &b) { return a.at < b.at; });
        row served{};
        for (auto &e : events)
            if (e.dst >= 0)
                e.ms = served[e.dst] = max(served[e.dst], e.ms);
        stable_sort(events.begin(), events.end(), [](const Event &a, const Event &b) {
            if (a.ms != b.ms)
                return a.ms < b.ms;
            return a.dst < 0 && b.dst >= 0;
        });
    }
};
enum Mix { PREVIOUS, CURRENT, EVEN_OLD, ODD_OLD };
struct Option {
    string label;
    Mix mix;
    unsigned rate, hold, legacy;
    int boost = 0, interval = 160, window = 116;
    unsigned entrants = 0xffff;
    int refresh = 0, display = 40;
};
static int spread(row &p, int start, int n) {
    sort(p.begin() + start, p.begin() + n);
    int largest = p[start] + 2000 - p[n - 1];
    for (int i = start + 1; i < n; i++)
        largest = max(largest, p[i] - p[i - 1]);
    return 2000 - largest;
}
struct Measure {
    vector<int> gaps, held;
    int visible = 0;
    int roots = 0, aligned = 0, any_rx = 0, trace = 0, expired = 0, stepped = 0, frames = 0,
        fresh = 0;
    void add(int gap, int held_gap, bool same, bool heard, bool reached, bool ghost, int changes,
             int rx, int largest_hop) {
        gaps.push_back(gap);
        held.push_back(held_gap);
        visible += held_gap <= 100;
        aligned += gap <= 100;
        roots += same;
        any_rx += heard;
        trace += reached;
        expired += ghost;
        stepped += changes;
        frames += rx;
        fresh = max(fresh, largest_hop);
    }
    string summarize(const Scene &s, const Option &o, int t) {
        sort(gaps.begin(), gaps.end());
        sort(held.begin(), held.end());
        int n = gaps.size();
        auto pc = [n](int k) { return k * 100. / n; };
        char out[512];
        snprintf(out, sizeof out,
                 "%s,%s,%d,%d,%d,%d,%u,%u,%u,%d,%d,%d,%d,%d,%d,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%.4f,%."
                 "4f,%d,%d,%d,%d,%d,%.3f\n",
                 s.name, o.label.c_str(), s.n, s.other, t, n, o.rate, o.hold, o.legacy, o.boost,
                 o.interval, o.window, gaps[(n - 1) * 50 / 100], gaps[(n - 1) * 90 / 100],
                 gaps[(n - 1) * 95 / 100], gaps.back(), pc(aligned), pc(roots), pc(any_rx),
                 pc(trace), pc(expired), 1. * stepped / n, 1. * frames / n, fresh, o.refresh,
                 o.display, held[(n - 1) * 50 / 100], held[(n - 1) * 95 / 100], pc(visible));
        return out;
    }
};
struct Run {
    Scene s;
    Option o;
    int count;
    string report;
};
static void simulate(Run &run, Port old, Port now, Port search, int mode) {
    const auto &s = run.s;
    const auto &o = run.o;
    Port current = mode == 0 ? now : search;
    if (mode)
        current->tune(o.rate, o.hold, o.legacy);
    vector<int> times = {2000, 4000, 6000, 12000};
    if (s.shape == EXIT)
        times = {8000, 10000, 12000, 15700, 18000, 22000};
    if (s.shape == SPLIT)
        times = {6000, 10000, 18000, 22000, 24000, 28000, 34000};
    if (s.end == 20000)
        times.push_back(s.end);
    if (mode)
        times = {6000, s.end};
    vector<Measure> stats(times.size());
    Trial a;
    array<Port, 16> engine;
    unsigned modern = 0;
    for (int i = 0; i < s.n; i++) {
        engine[i] =
            (o.mix == PREVIOUS || (o.mix == EVEN_OLD && !(i & 1)) || (o.mix == ODD_OLD && (i & 1)))
                ? old
                : current;
        if (engine[i] != old)
            modern |= 1u << i;
    }
    modern &= o.boost ? o.entrants : 0u;
    for (int trial = 0; trial < run.count; trial++) {
        a.prepare(s, (uint64_t(trial + 1) * UINT64_C(0x100000001b3)) + (mode ? 5153u : 7595993u),
                  now, o.boost, o.interval, o.window, modern, o.refresh,
                  o.label.rfind("raw", 0) == 0);
        int n = a.n;
        row influence{}, received{};
        for (int i = 0; i < n; i++) {
            auto &b = a.board[i];
            engine[i]->start(i, b.token, b.base, b.phase, trial % 2,
                             ((modern >> i) & 1) ? (o.label == "late_rank_only" ? -1 : 1) : 0);
            influence[i] = 1 << i;
        }
        vector<int> carried(a.frames.size());
        size_t event = 0;
        int changed = 0, seen = 0;
        int left = now->origin(a.board[0].token);
        for (unsigned k = 0; k < times.size(); k++) {
            int time = times[k];
            auto process = [&](int until) {
                while (event < a.events.size() && a.events[event].ms <= until) {
                    auto e = a.events[event++];
                    auto &frame = a.frames[e.index];
                    if (e.dst < 0) {
                        engine[e.src]->make(e.src, a.board[e.src].now(e.ms), frame.data(),
                                            o.hold == 25 ? e.elapsed : 0);
                        carried[e.index] = influence[e.src];
                        continue;
                    }
                    auto &b = a.board[e.dst];
                    unsigned stamp = b.now(e.ms);
                    if (stamp - b.now(e.at) > 500u)
                        continue;
                    changed += engine[e.dst]->hear(e.dst, stamp, frame.data(), b.now(e.at));
                    influence[e.dst] |= carried[e.index];
                    received[e.dst] = 1;
                    seen++;
                }
            };
            // Each strip can still show a slightly older frame. Read the exact
            // production phase at its own last render, including corrections in
            // progress. Never advance one of the boots past a queued event.
            array<pair<int, int>, 16> render{};
            row held{};
            for (int i = 0; i < n; i++) {
                const auto &b = a.board[i];
                int lag =
                    (uint64_t(b.base) + unsigned(b.now(time) - b.base) + b.refresh) % o.display;
                render[i] = {time - lag, i};
            }
            sort(render.begin(), render.begin() + n);
            for (int i = 0; i < n; i++) {
                auto [at, j] = render[i];
                process(at);
                held[j] = engine[j]->phase(j, a.board[j].now(at));
            }
            process(time);
            int begin = s.shape == EXIT && time > 10000 ? 1 : 0;
            int root = begin;
            for (int i = begin + 1; i < n; i++)
                if (now->origin(a.board[i].token) < now->origin(a.board[root].token))
                    root = i;
            int rank = now->origin(a.board[root].token);
            bool one = true, heard = false, reached = true, ghost = false;
            row p{};
            int largest_hop = 0;
            for (int i = begin; i < n; i++) {
                p[i] = engine[i]->phase(i, a.board[i].now(time));
                one &= engine[i]->rank(i) == rank;
                heard |= received[i] != 0;
                reached &= (influence[i] & (1 << root)) != 0;
                ghost |= begin && engine[i]->rank(i) == left;
                largest_hop = max(largest_hop, engine[i]->hops(i));
            }
            stats[k].add(spread(p, begin, n), spread(held, begin, n), one, heard, reached, ghost,
                         changed, seen, largest_hop);
        }
    }
    for (unsigned k = 0; k < times.size(); k++)
        run.report += stats[k].summarize(s, o, times[k]);
}
int main(int argc, char **argv) {
    if (argc != 6)
        return 1;
    Port baseline = load(argv[1]), prod = load(argv[2]), search = load(argv[3]);
    int mode = atoi(argv[4]), n = atoi(argv[5]);
    assert(n >= 1);
    vector<Run> runs;
    for (auto s : scenes) {
        if (!mode) {
            for (auto opt : vector<Option>{{"1.9", PREVIOUS, 0, 25, 0, 0, 643, 107},
                                           {"steady", CURRENT, 500, 25, 171, 0, 643, 107},
                                           {"release", CURRENT, 500, 25, 171, 4000, 160, 116},
                                           {"even_1.9", EVEN_OLD, 500, 25, 171, 4000, 160, 116},
                                           {"odd_1.9", ODD_OLD, 500, 25, 171, 4000, 160, 116}})
                runs.push_back({s, opt, n, {}});
            // Both radios in range for the first time, but only one button just pressed.
            if (s.shape == PAIR) {
                runs.push_back(
                    {s, {"late_rank_only", CURRENT, 500, 25, 171, 4000, 160, 116, 1}, n, {}});
                runs.push_back({s, {"late_root", CURRENT, 500, 25, 171, 4000, 160, 116, 1}, n, {}});
                runs.push_back(
                    {s, {"late_follower", CURRENT, 500, 25, 171, 4000, 160, 116, 2}, n, {}});
            }
        } else if (mode == 1) {
            // First study the slope and the air-age centre independently of the relay.
            if (s.shape == PAIR || s.shape == LINE)
                for (unsigned rate : {250u, 333u, 400u, 500u, 600u})
                    for (unsigned hold : {16u, 24u, 32u, 40u, 48u}) {
                        runs.push_back({s, {"slew", CURRENT, rate, hold, 171}, n, {}});
                    }
        } else if (mode == 2) {
            if (s.shape == PAIR)
                continue;
            for (unsigned duty : {0u, 85u, 137u, 171u, 228u, 342u}) {
                for (auto mix : {CURRENT, EVEN_OLD, ODD_OLD})
                    runs.push_back({s,
                                    {mix == CURRENT    ? "new"
                                     : mix == EVEN_OLD ? "even"
                                                       : "odd",
                                     mix, 500, 25, duty, 4000, 160, 116},
                                    n,
                                    {}});
            }
        } else if (mode == 7) {
            if (string(s.name) != "blocked" && string(s.name) != "ring" && string(s.name) != "wall")
                continue;
            for (int schedule : {1, 2, 3, 4, 5, 6}) {
                string label = "n" + to_string(EP_SYNC_SPANS) + "-" + to_string(schedule);
                runs.push_back(
                    {s,
                     {label, CURRENT, 500, 25, 171, 4000, 160, 116, 0xffff, -schedule, 40},
                     n,
                     {}});
            }
        } else if (mode == 6) {
            if (string(s.name) != "blocked" && string(s.name) != "ring" && string(s.name) != "wall")
                continue;
            for (int schedule : {1, 2, 3, 4})
                for (unsigned hold : {24u, 25u, 32u})
                    runs.push_back({s,
                                    {"jitter" + to_string(schedule), CURRENT, 500, hold, 171, 4000,
                                     160, 116, 0xffff, -schedule, 40},
                                    n,
                                    {}});
            for (int schedule : {1, 2, 3, 4})
                runs.push_back({s,
                                {"raw" + to_string(schedule), CURRENT, 500, 25, 171, 4000, 160, 116,
                                 0xffff, -schedule, 40},
                                n,
                                {}});
        } else if (mode == 5) {
            if (string(s.name) != "blocked" && string(s.name) != "ring" && string(s.name) != "wall")
                continue;
            for (int gate : {32, 36, 38, 40, 45})
                for (int step : {5, 15, 21, 38, 40, 43, 55, 80})
                    for (unsigned hold : {20u, 24u, 25u, 28u, 32u}) {
                        int update = (gate + step - 1) / step * step;
                        runs.push_back({s,
                                        {"gate" + to_string(gate), CURRENT, 500, hold, 171, 4000,
                                         160, 116, 0xffff, update, step},
                                        n,
                                        {}});
                    }
        } else if (mode == 4) {
            // Timing stress. 'refresh' is a fixed advertising-data age span.
            // Neither a requested interval nor a measured refresh distribution.
            for (int lag : {45, 64, 86, 125, 200})
                for (int step : {5, 40, 50})
                    runs.push_back(
                        {s,
                         {"timing", CURRENT, 500, 25, 171, 4000, 160, 116, 0xffff, lag, step},
                         n,
                         {}});
        } else if (mode == 3) {
            if (s.shape != PAIR && s.shape != LINE)
                continue;
            runs.push_back({s, {"window", CURRENT, 500, 25, 171, 0, 643, 107}, n, {}});
            for (int t : {1500, 2500, 4000, 6000})
                for (auto w : vector<array<int, 2>>{
                         {160, 116}, {340, 158}, {428, 107}, {257, 147}, {191, 120}}) {
                    runs.push_back({s, {"window", CURRENT, 500, 25, 171, t, w[0], w[1]}, n, {}});
                }
        }
    }
#pragma omp parallel for schedule(dynamic, 1)
    for (int i = 0; i < int(runs.size()); i++)
        simulate(runs[i], baseline, prod, search, mode);
    puts("scene,firmware,nodes,other,at_ms,trials,slew_per_s,air_ms,legacy_ms,wake_ms,interval,"
         "window,p50_ms,p90_ms,p95_ms,max_ms,together_pct,root_pct,any_rx_pct,path_pct,ghost_pct,"
         "step_count,packets,max_hops,refresh_ms,display_ms,held_p50_ms,held_p95_ms,held_together_"
         "pct");
    for (const auto &r : runs)
        fputs(r.report.c_str(), stdout);
}
