/* Multi-angle detector study for the same FE1 light pipes and cloth.
 * Coordinates on the 0.5 mm plate. y down along the PCB, z towards the EPD. */
#define FE1_PROBE
#include "corner.cpp"
namespace {
constexpr int W = 200, H = 160;
bool channels = false;
struct Mask {
    std::array<V, 8> polygon;
    // Clip a ray segment from the lower to upper film plane against the
    // counter-clockwise strip profile. Include rays blocked only on an edge.
    bool covers(PassPoint p) const {
        double lo = 0, hi = .05;
        for (int i = 0; i < 8; i++) {
            V v = polygon[i], e = polygon[(i + 1) % 8] - v;
            double h = e.x * (p.z - v.z) - e.z * (p.y - v.x), slope = e.x * p.tz - e.z * p.ty;
            if (std::abs(slope) < 1e-12) {
                if (h < 0)
                    return false;
            } else if (slope > 0)
                lo = std::max(lo, -h / slope);
            else
                hi = std::min(hi, -h / slope);
            if (lo > hi)
                return false;
        }
        return true;
    }
};
struct Flux {
    std::array<double, 28> by_source{};
    double a[H][W]{};
    void collect(PassPoint p, double energy, const Mask &mask, int source = 0) {
        if (channels) {
            by_source[source] += energy;
            if (!mask.covers(p))
                by_source[14 + source] += energy;
            return;
        }
        int x = (int)std::floor((p.y + .025 * p.ty) * 20 + W / 2);
        int y = (int)std::floor((p.z + .025 * p.tz) * 20 + H / 2);
        verify(x >= 0 && x < W && y >= 0 && y < H && energy >= 0);
        a[y][x] += energy;
    }
    void write() const {
        if (channels) {
            for (double v : by_source)
                std::cout << v << " ";
            std::cout << "\n";
        } else
            std::cout.write((const char *)a, sizeof a);
    }
};
struct Observer {
    V ctr;
    Mask mask{};
    Flux flux{};
    void record(V p, bool side, double energy, int source, int n) {
        PassPoint h;
        double value = atEye(p, side, ctr, &h);
        if (value <= 0)
            return;
        verify(source >= 0 && source < 14 && n >= 0 && n < B);
        flux.collect(h, value * energy, mask, source);
    }
};
std::vector<Observer> observers;
double normalise, unitWeight, rho[B];
void observe(V p, bool side, double v, int source, int n) {
    if (p.x < top - 1e-6)
        return;
    double energy = v * rho[n] * (source < 10 ? normalise : unitWeight);
    for (auto &o : observers)
        o.record(p, side, energy, source, n);
}
/* Direct rays from a uniform diffuse exterior. Integrate over the same
 * cosine-power sensitivity as sight.py. No calibration factor. */
void sky(Observer &o, int count) {
    double f = .5;
    for (int i = 0; i < count; i++) {
        double x = std::pow((i + .5) / count, 1. / (1 + sense)), r = std::sqrt(1. - x * x);
        double Y = r * std::cos(f * 2 * pi) / x, Z = r * std::sin(f * 2 * pi) / x;
        f += .6180339887498948482;
        if (f >= 1.)
            f -= 1.;
        if (std::abs(Y) > .86 || std::abs(Z) > .71)
            continue;
        auto plate = spec(1, nPC, x);
        double dy = o.ctr.y - 20.55, dz = o.ctr.z - 1.95, through = .5 * x / (nPC * plate.c);
        auto clear = [&](double dist, double w, double h, double rad) {
            return rounded(dy + dist * Y, dz + dist * Z, w, h, rad);
        };
        double near = 5.37 - o.ctr.x, far = near + through;
        if (!clear(near - .15, 3.95, 3.05, .56) || !clear(near, 4.08, 3.18, .64) ||
            !clear(far, 4.95, 3.95, .75) || !clear(far + .25, 5.12, 4.15, .85))
            continue;
        PassPoint q{dy + far * Y, dz + far * Z, Y, Z};
        o.flux.collect(q, (1 - plate.R) * (1 - plate.R) / count, o.mask);
    }
}
} // namespace
int main(int argc, char **argv) {
    channels = argc == 3 && std::string(argv[2]) == "--channels";
    verify(argc == 1 || argc == 2 || channels);
    std::cout << std::setprecision(13);
    double cut = argc >= 2 ? std::stod(argv[1]) : 0;
    verify(cut >= 0 && cut <= 2.00);
    tests();
    int n, count, number;
    double albedo;
    std::cin >> n >> albedo;
    verify(n >= 1 && n <= 81 && albedo > 0 && albedo <= 1);
    observers.resize(n);
    for (auto &o : observers) {
        std::cin >> o.ctr.x >> o.ctr.y >> o.ctr.z;
        verify(std::abs(o.ctr.x - eye) <= .201 && std::abs(o.ctr.y - 20.55) <= .601 &&
               std::abs(o.ctr.z - 1.95) <= .601);
        if (channels) {
            for (auto &v : o.mask.polygon)
                std::cin >> v.x >> v.z;
            verify(std::cin.good());
        }
        sky(o, 1 << 20);
        o.flux.write();
    }
    for (int i = 0; i < B; i++)
        rho[i] = std::pow(albedo, i + 1);
    while (std::cin >> count >> number) {
        Exit e;
        std::array<V, 7> v{};
        std::cin >> e.half >> e.n >> e.glue >> e.seat >> e.scatter >> e.decay >> e.mount.x >>
            e.mount.y >> e.mount.z >> e.halfAngle;
        for (auto &p : v)
            std::cin >> p.x >> p.z;
        verify(count >= 4096 && number >= 0 && v[3].z == v[4].z && v[3].z < -4.0);
        for (int i = 0; i < 7; i++)
            e.faces[i].from(v[i], v[(i + 1) % 7]);
        e.guard = v[3].z - .32 - cut;
        e.generate(count);
        normalise = e.lumens / count;
        unitWeight = 1. / count;
        std::cerr << std::setprecision(12) << e.front / count << " " << e.central / count << " "
                  << e.rim / count << "\n";
        for (int i = 0; i < number; i++) {
            Cloth c;
            uint64_t seed = 0;
            double above, gap;
            std::cin >> c.w >> above >> gap >> seed;
            for (auto &y : c.rows)
                std::cin >> y;
            verify(std::cin.good() && above > 0 && gap > 0 && c.w >= 47);
            c.guard = e.guard;
            c.floor = e.guard - above;
            c.wall = top + gap;
            for (auto &o : observers)
                o.flux = {};
            c.estimate(e, count, seed, channels);
            for (auto &o : observers)
                o.flux.write();
        }
    }
    verify(std::cout.good());
}
