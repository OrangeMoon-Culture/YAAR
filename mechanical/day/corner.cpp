/* FE1. Side-view sensor looking through a parallel window at a diffuse pocket.
   Ring guide calculation is the archived FD2 energy screen with the exit rim
   recomputed at tip - 0.32 and the transmitted directions retained. */
#include <cstdint>
#include <vector>
#include <string>
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <iomanip>
#include <stdexcept>
namespace {
constexpr double pi = 3.14159265358979323846;
constexpr double eye = -.625, top = 6.12, nPC = 1.584;
constexpr int B = 8;
const double sense = std::log(.5) / std::log(std::cos(55 * pi / 180.));
void verify(bool p) {
    if (!p)
        throw std::runtime_error("illumination geometry invariant");
}
struct V {
    double x = 0, y = 0, z = 0;
    V operator+(V v) const { return {x + v.x, y + v.y, z + v.z}; }
    V operator-(V v) const { return {x - v.x, y - v.y, z - v.z}; }
    V operator*(double a) const { return {x * a, y * a, z * a}; }
    double dot(V v) const { return x * v.x + y * v.y + z * v.z; }
    double cross(V v) const { return x * v.z - z * v.x; }
    V unit() const { return *this * (1 / std::sqrt(dot(*this))); }
};
struct Sample {
    V p, d;
    double weight;
};
struct Face {
    V a, b, normal;
    void from(V p, V q) {
        a = p;
        b = q;
        V h = b - a;
        normal = V{-h.z, 0, h.x}.unit();
    }
    double cut(V p, V d) const {
        if (d.dot(normal) <= 1e-12)
            return 1e9;
        V v = b - a, w = a - p;
        double det = d.cross(v), f = w.cross(d) / det;
        if (f < -1e-10 || f > 1.0000000001)
            return 1e9;
        double t = w.cross(v) / det;
        return t > 1e-11 ? t : 1e9;
    }
};
struct Fresnel {
    double R, c;
};
Fresnel spec(double n, double m, double c) {
    verify(c >= 0 && c <= 1.00000001);
    double q = 1 - (n / m) * (n / m) * std::max(0., 1 - c * c);
    if (q <= 0)
        return {1, 0};
    double b = std::sqrt(q), s = (n * c - m * b) / (n * c + m * b),
           p = (m * c - n * b) / (m * c + n * b);
    return {(s * s + p * p) * .5, b};
}
struct Exit {
    std::array<Face, 7> faces;
    std::vector<Sample> rays;
    double half = 2.2, n = 1.491, glue = 1, seat = 1.46, scatter = .01, decay = .001;
    V mount{-.50, 0, -1.55};
    double halfAngle = 65, guard = 0, coupled = 0, front = 0, central = 0, retained = 0,
           escaped = 0, rim = 0;
    double lumens = 0;
    void beam(V d) {
        V p = mount;
        if (p.x <= 0 && p.z - d.z * p.x / d.x >= -1.20)
            return;
        p = p + d * ((faces[6].a.x - p.x) / d.x);
        if (std::abs(p.y) > half || p.z > faces[6].b.z || p.z < faces[6].a.z)
            return;
        auto in = spec(1, n, d.x);
        double w = 1 - in.R;
        coupled += w;
        d = {in.c, d.y / n, d.z / n};
        for (int k = 0; k < 80 && w > 1e-8; k++) {
            double t = std::abs(d.y) < 1e-12 ? 1e9 : (std::copysign(half, d.y) - p.y) / d.y;
            V normal{0, std::copysign(1., d.y), 0};
            int side = 7;
            for (int j = 0; j < 7; j++) {
                double u = faces[j].cut(p, d);
                if (u < t) {
                    t = u;
                    side = j;
                    normal = faces[j].normal;
                }
            }
            verify(t >= -1e-9 && t < 100);
            p = p + d * t;
            double cosine = d.dot(normal);
            auto ex = spec(n, side == 1 ? glue : (side == 5 ? seat : 1.), cosine);
            double before = w;
            w *= std::exp(-decay * t);
            double out = w * (1 - ex.R);
            if (side == 3 && out > 0) {
                V aim{n * d.x, n * d.y, -ex.c};
                V q = p + aim * ((p.z - guard) / ex.c);
                if (q.x < 1.64 || q.x > 4.61 || std::abs(q.y) > 2.40) {
                    rim += out;
                    out = 0;
                }
                if (out > 0) {
                    verify(std::abs(q.z - guard) < 1e-6 && std::abs(aim.dot(aim) - 1) < 1e-9);
                    if (out > 1e-7)
                        rays.push_back({q, aim, out});
                    front += out;
                    if (ex.c >= std::cos(pi / 6))
                        central += out;
                }
            }
            w *= ex.R * (1 - scatter);
            escaped += before - w - (side == 3 ? out : 0);
            d = d - normal * (2 * cosine);
        }
        retained += w;
    }
    void generate(int count) {
        double k = std::log(.5) / std::log(std::cos(pi * halfAngle / 180));
        // 0.01/0.01/0.10 cd blue / red / green typical values at 2 mA.
        lumens = .12 * 2 * pi / (k + 1);
        double f = .5;
        for (int i = 0; i < count; i++) {
            double x = std::pow((i + .5) / count, 1 / (1 + k)), r = std::sqrt(1 - x * x);
            beam({x, r * std::cos(f * 2 * pi), r * std::sin(f * 2 * pi)});
            f += .6180339887498948482;
            if (f >= 1)
                f -= 1.;
        }
        verify(std::abs(escaped + retained + front - coupled) < count * 1e-8);
        double total = 0;
        for (auto &s : rays)
            total += s.weight;
        verify(std::abs(total - front) < count * 1e-6);
    }
};

bool rounded(double y, double z, double W, double H, double r) {
    y = std::max(0., std::abs(y) - W + r);
    z = std::max(0., std::abs(z) - H + r);
    return y * y + z * z <= r * r;
}
// Differential illuminance per lumen from a Lambertian point patch.
// Parallel slab: R=(L-g)*t + g*t/sqrt(n^2+(n^2-1)*t^2), t=tan(theta).
// The area-to-solid-angle derivative at the detector is (t/R)*cos^2(theta)/(dR/dt),
// multiplied by the cosine of the direction to the transmitting patch.
struct PassPoint {
    double y, z, ty, tz;
};
double atEye(V p, bool left, V centre = {eye, 20.55, 1.95}, PassPoint *hit = nullptr) {
    double L = p.x - centre.x;
    if (L < top - centre.x - 1e-6)
        return 0;
    double y = p.y - centre.y, z = p.z - centre.z;
    double dy = centre.y - 20.55, dz = centre.z - 1.95;
    if (std::abs(y) > L * .86 || std::abs(z) > L * .71)
        return 0;
    double R = std::hypot(y, z);
    constexpr double g = .50;
    constexpr double n2 = nPC * nPC;
    double t = R / L, scale = 0, k = 0;
    for (int i = 0; i < 6; i++) {
        k = std::sqrt(n2 + (n2 - 1) * t * t);
        scale = L - g + g / k;
        t = R / scale;
    }
    verify(std::abs(std::hypot(1., t) * std::hypot(1., t) - 1 - t * t) < 1e-7);
    double Y = y / scale, Z = z / scale;
    auto thru = [&](double at, double W, double H, double r) {
        return rounded(dy + at * Y, dz + at * Z, W, H, r);
    };
    if (!thru(5.22 - centre.x, 3.95, 3.05, .56) || !thru(5.37 - centre.x, 4.08, 3.18, .64) ||
        !thru(5.37 - centre.x + g / k, 4.95, 3.95, .75) ||
        !thru(top - centre.x - g + g / k, 5.12, 4.15, .85))
        return 0;
    if (hit) {
        double at = 5.37 - centre.x + g / k;
        *hit = {dy + at * Y, dz + at * Z, Y, Z};
    }
    double c = 1 / std::sqrt(1 + t * t);
    double emit = left ? c : -Z * c;
    if (emit <= 0)
        return 0;
    auto f = spec(1, nPC, c);
    double dr = L - g + g * n2 / (k * k * k);
    double val = std::pow(c, sense) * (1 - f.R) * (1 - f.R) * emit * c * c / (dr * scale);
    return val * 1e6 / pi;
}
struct Scramble {
    uint64_t v;
    double next() {
        v += 0x9e3779b97f4a7c15ULL;
        uint64_t z = v;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
        return ((z ^ (z >> 31)) >> 11) * 0x1p-53;
    }
    V diffuse(bool left) {
        double u = next(), a = 2 * pi * next(), c = std::sqrt(1 - u), s = std::sqrt(u);
        double x = s * std::cos(a), y = s * std::sin(a);
        return left ? V{-c, y, x} : V{x, y, c};
    }
};
#ifdef FE1_PROBE
void observe(V, bool, double, int, int);
#endif
struct Cloth {
    double guard, wall, floor, w;
    std::array<double, 5> rows;
    std::array<double, B> e{};
    std::array<std::array<double, B>, 14> by_source{};
    double lost = 0, ends = 0;
    void bounce(V start, V d, double v, Scramble &g, int id) {
        V p = start;
        int j = 0;
        for (; j < B; j++) {
            double tw = d.x > 1e-12 ? (wall - p.x) / d.x : 1e12;
            double tf = d.z < -1e-12 ? (floor - p.z) / d.z : 1e12;
            bool left = tw < tf;
            double t = left ? tw : tf;
            if (t >= 1e11)
                break;
            verify(t >= -1e-9);
            V q = p + d * t;
            // Opaque slab occupying x<=top, z>=guard. At first emergence d.z<0.
            // Check the corner crossing on each subsequent diffuse segment.
            if (j > 0) {
                if (p.z >= guard && p.x >= top && q.x < top &&
                    p.z + d.z * ((top - p.x) / d.x) >= guard)
                    break;
                if (p.x <= top && p.z <= guard && q.z > guard &&
                    p.x + d.x * ((guard - p.z) / d.z) <= top)
                    break;
            }
            p = q;
#ifdef FE1_PROBE
            observe(p, left, v, id, j);
#else
            double gain = v * atEye(p, left);
            e[j] += gain;
            by_source[id][j] += gain;
#endif
            d = g.diffuse(left);
        }
        if (j == B)
            ends += v;
        else
            lost += v;
    }
    // Reference indicators: all driven at nominal 2 mA for comparison.
    // Average through an axisymmetric 2.40-mm bore then a parallel 0.75-mm PC plate.
    // The volume below the shifted acrylic is approximated as clear to the guard.
    void indicators(int count, uint64_t seed) {
        const double y = rows[4] + 7;
        const double k = std::log(.5) / std::log(std::cos(50 * pi / 180));
        const double c0 = 2.65 / std::hypot(2.65, 1.20);
        const double cone = 1 - std::pow(c0, 1 + k);
        const double intensity[] = {.045, .065, .180, .020};
        const double x[] = {9.50 - w, 13. - w, -13., -9.50};
        Scramble g{seed + 217};
        double f = .5;
        for (int i = 0; i < count; i++) {
            // Integrate only the cone visible from an on-axis emission point.
            double c = std::pow(1 - (i + .5) * cone / count, 1 / (k + 1));
            double r = std::sqrt(1 - c * c);
            V d{r * std::cos(2 * pi * f), r * std::sin(2 * pi * f), -c};
            f += .6180339887498948482;
            if (f >= 1)
                f -= 1;
            auto slab = spec(1, nPC, c);
            double h = (-1.85 - guard - .75) / c + .75 / (nPC * slab.c);
            double weight = cone * 2 * pi / (1 + k) * (1 - slab.R) * (1 - slab.R);
            verify(c >= c0 && h > 0);
            for (int a = 0; a < 4; a++) {
                V p{x[a] + h * d.x, y + h * d.y, guard};
                verify(p.x < top);
                bounce(p, d, weight * intensity[a], g, 10 + a);
            }
        }
    }
    void estimate(const Exit &e0, int count, uint64_t seed, bool separate) {
        Scramble random{seed};
        for (auto &s : e0.rays) {
            for (int i = 0; i < 5; i++)
                for (int side : {1, -1}) {
                    V start{side == 1 ? s.p.x : -w - s.p.x, rows[i] + s.p.y, guard};
                    V d{s.d.x * side, s.d.y, s.d.z};
                    bounce(start, d, s.weight, random, side == 1 ? 4 - i : 5 + i);
                }
        }
        verify(std::abs(ends + lost - e0.front * 10) < count * 1e-5);
#ifdef FE1_PROBE
        if (separate)
            indicators(count, seed);
#else
        for (double a : e)
            std::cout << a * e0.lumens / count << " ";
        std::cout << ends / count << " ";
        if (separate) {
            for (int k = 0; k < B; k++) {
                double sum = 0;
                for (unsigned i = 0; i < 10; i++)
                    sum += by_source[i][k];
                verify(std::abs(sum - e[k]) < 1e-8 * (sum + 1));
            }
            indicators(count, seed);
            for (int i = 0; i < 14; i++)
                for (double q : by_source[i])
                    std::cout << q * (i < 10 ? e0.lumens : 1.) / count << " ";
        }
#endif
    }
};
void tests() {
    auto a = spec(1, 1.491, 1);
    verify(std::abs(a.R - std::pow(.491 / 2.491, 2)) < 1e-10);
    verify(spec(1.491, 1, std::sqrt(.5)).R == 1);
    double t = std::pow(1 - spec(1, nPC, 1).R, 2);
    double ref = 1e6 * t / (pi * std::pow(20. - eye - .5 + .5 / nPC, 2));
    verify(std::abs(atEye({20., 20.55, 1.95}, true) - ref) < 1e-8);
    verify(atEye({20., 20.55, 1.95}, false) == 0);
    verify(atEye({20., 35., 1.95}, true) == 0 && atEye({20., 20.55, -9.5}, true) == 0);
    verify(atEye({9., 20.55, -9.}, true) == 0 && atEye({30., 20.55, -9.}, false) > 0);
    Scramble r{91};
    double avg = 0;
    for (int i = 0; i < 65536; i++) {
        V d = r.diffuse(true);
        verify(d.x <= 0 && std::abs(d.dot(d) - 1) < 1e-10);
        avg -= d.x;
    }
    verify(std::abs(avg / 65536 - 2. / 3.) < .004);
}
} // namespace
#ifndef FE1_PROBE
int main(int argc, char **argv) {
    bool split = argc == 2 && std::string(argv[1]) == "--by-source";
    verify(argc == 1 || split);
    tests();
    int count, number;
    std::cout << std::setprecision(12);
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
        e.guard = v[3].z - .32;
        e.generate(count);
        std::cout << e.coupled / count << " " << e.front / count << " " << e.central / count << " "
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
            c.estimate(e, count, seed, split);
            std::cout << "\n";
        }
    }
}
#endif
