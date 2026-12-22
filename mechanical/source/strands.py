"""FA2 screen wire study. All curves oriented from J3 toward display P1, millimetres.
Analytic clamped cubic B-splines. A set of poles is kept with each size so that
geometry inspection does not require repeating nonlinear optimization.
"""
from pathlib import Path
from math import sin, cos, pi, ceil
import numpy as np
from scipy.interpolate import BSpline, make_interp_spline, CubicSpline
from scipy.optimize import minimize
from scipy.spatial import cKDTree
import json
import os

ROOT = Path(__file__).resolve().parents[2]
SAVED = ROOT / "mechanical" / "paths"
SIGNAL = ("EPD_V", "GND", "DIN", "CLK", "CS", "DC", "RST", "BUSY")
RADIUS = 0.325
SH_FREE = 1.2
PH_FREE = 0.90
N = 21


def cross_section():
    # One core and seven strands around it. Untied ends can spread and turn.
    a = np.arange(7) * 2 * pi / 7 + 0.2
    xy = np.r_[np.zeros((1, 2)), 0.79 * np.stack((np.cos(a), np.sin(a)), axis=-1)]
    return xy[xy[:, 0].argsort()]


def positions(model):
    return (15.0, -0.65) if model == "AK50" else (13.5, 5.0)


def template(model, lift=0):
    j, dy = positions(model)
    p1 = 61.7 + dy + PH_FREE
    y = 66.16 + dy
    base = 4.9 + lift
    guide = []
    for i, (dx, dz) in enumerate(cross_section()):
        x0 = j + i - 3.5
        x1 = i * 2 - 7
        mid = y - 6.65
        path = [
            [x0, 37.45 + SH_FREE, 1.63],
            [x0, 39.82, 1.63],
            [0.5 * (x0 + 18.7 + dx), 44.1, 1.9 + 0.92 * dz],
            [18.7 + dx, 50, 2 + dz],
        ]
        for k in range(1, 5):
            f = k / 4
            # Untwist the change of orientation gradually in the free span.
            theta = pi * f * 0.45
            x = 18.7 + dx * cos(theta) - dz * sin(theta)
            z = 2 + (1.2 + lift * 0.22) * f + dx * sin(theta) + dz * cos(theta)
            path.append([x, 50 + (mid - 50) * f, z])
        for k in range(1, 9):
            f = k / 8
            theta = pi * (0.45 + 0.55 * f)
            off = dx * cos(theta) - dz * sin(theta)
            c = pi * 0.5 * f
            x = 12.05 + (6.65 + off) * cos(c)
            v = mid + (6.65 + off) * sin(c)
            z = 3.2 + lift * 0.22 + (1.7 + lift * 0.78) * f + dx * sin(theta) + dz * cos(theta)
            path.append([x, v, z])
        r = y - p1 - dx
        for k in range(9):
            c = pi * 0.5 * (1 - k / 8)
            path.append([x1 + r * (1 - cos(c)), p1 + r * sin(c), base - dz * sin(c)])
        q = np.asarray(path, float)
        length = np.r_[0, np.linalg.norm(np.diff(q, axis=0), axis=-1).cumsum()]
        s = CubicSpline(length, q, bc_type=((1, [0, 1, 0]), (1, [0, -1, 0])))
        t = np.linspace(0, length[-1], N - 2)
        poles = make_interp_spline(
            t, s(t), bc_type=([(1, [0.0, 1.0, 0.0])], [(1, [0.0, -1.0, 0.0])])
        ).c
        guide.append(poles)
    return np.array(guide)


def spline(poles):
    n = len(poles)
    knots = np.r_[np.zeros(3), np.arange(n - 2), np.repeat(n - 3, 3)]
    return BSpline(knots, poles, 3)


def basis(k):
    sp = spline(np.eye(N))
    t = np.linspace(0, N - 3, (N - 3) * k + 1)
    return tuple(sp(t, d) for d in range(3))


def norm(x):
    return np.linalg.norm(x, axis=-1, keepdims=True)


def speeds(q, b):
    p, d, dd = (a @ q for a in b)
    v = norm(d)
    unit = d / v
    proj = (unit * dd).sum(-1, keepdims=True)
    normal = dd - unit * proj
    k = norm(normal) / v**2
    return p, d, dd, v, unit, proj, normal, k


def lengths(q):
    # Eight-point Gauss integration on each polynomial interval.
    x, w = np.polynomial.legendre.leggauss(8)
    ts = (np.arange(N - 3)[:, None] + (1 + x) * 0.5).reshape(-1)
    return norm(spline(np.eye(N))(ts, 1) @ q).reshape(8, -1, 8).sum(1) @ w * 0.5


def data(q, k=24):
    pts, d, dd, v, unit, proj, n, curve = speeds(q, basis(k))
    edges = cKDTree(pts.reshape(-1, 3)).query_pairs(0.88, output_type="ndarray")
    i, j = edges.T
    mask = i // pts.shape[1] != j // pts.shape[1]
    r = pts.reshape(-1, 3)
    a, b = i[mask], j[mask]
    dist = norm(r[a] - r[b]).ravel()
    zmin = pts[:, :, 2].min()
    return dict(
        radius=float(1 / curve.max()),
        spacing=float(dist.min(initial=0.88)),
        maxY=float(pts[:, :, 1].max()),
        minZ=float(zmin),
        lengths=lengths(q).round(4).tolist(),
    )


def solve(model, lift, reference=None, qty=155):
    start = template(model, lift)
    if reference is not None:
        start = reference + start - template(model, 0)
    q = start.copy()
    # Use the same material length when the module is raised.
    goal = lengths(reference) if reference is not None else None
    mask = np.ones_like(q, dtype=bool)
    mask[:, [0, 1, -2, -1]] = False

    def optimize(x):
        q[mask] = x
        p, d, dd, v, u, a, n, k = speeds(q, b)
        m = p.shape[1]
        cost = 0.0
        # Penalize tight bends k = |a_normal|/|velocity|^2, and discontinuities
        # in parameter speed. Gentle soft spring to the nominal centre path.
        gk = 6.0 * np.maximum(0, k - 1 / 3.96)
        cost += np.sum(gk**2)
        gk *= 12.0
        gn = gk * n / np.maximum(norm(n) * v**2, 1e-12)
        gd = -2.0 * gk * k * u / v - gn * a / v
        gd2 = gn
        pull = q - start
        cost += reg * (pull**2).sum()
        gq = 2 * reg * pull
        # Distribute adjustment over adjacent poles instead of introducing kinks.
        bend = np.diff(pull, 2, axis=1)
        cost += reg * 0.4 * (bend**2).sum()
        gq += reg * 0.8 * (np.diff(np.pad(bend, ((0, 0), (2, 2), (0, 0))), 2, axis=1))
        # Independent strand spacing. Never count neighbouring points of one strand.
        pts = p.reshape(-1, 3)
        i, j = cKDTree(pts).query_pairs(0.733, output_type="ndarray").T
        take = i // m != j // m
        i, j = i[take], j[take]
        delta = pts[i] - pts[j]
        dist = norm(delta)
        short = dist - 0.733
        cost += np.sum(short**2)
        gp = np.zeros_like(pts)
        line = 2 * short * delta / np.maximum(dist, 1e-10)
        np.add.at(gp, i, line)
        np.add.at(gp, j, -line)
        gp = gp.reshape(p.shape)
        # Control entry and avoid the pack platform and PCB.
        for axis, limit, s in [
            (1, 66.60 if model == "AK50" else 72.8, 1),
            (2, 0.95, -1),
            (0, 19.8, 1),
        ]:
            over = s * np.maximum(0, (p[:, :, axis] - limit) * s)
            cost += np.sum(over**2)
            gp[:, :, axis] += 2 * over
        if goal is not None:
            w = np.full((1, m, 1), 1.0 / density)
            w[:, [0, -1], :] *= 0.5
            excess = (v * w).sum(axis=1, keepdims=True) - goal[:, None, None]
            cost += np.sum(excess**2) * 2
            gd += 4 * w * u * excess
        grad = gq + b[0].T @ gp + b[1].T @ gd + b[2].T @ gd2
        return cost, grad[mask]

    for density, reg in [(4, 0.007), (8, 0.00025)]:
        b = basis(density)
        res = minimize(
            optimize,
            q[mask],
            method="L-BFGS-B",
            jac=True,
            options=dict(maxiter=qty, ftol=1e-10, maxcor=16),
        )
        q[mask] = res.x
    return q


def generate(m):
    base = solve(m, 0, qty=370)
    poses = [base]
    if m == "EF47":
        poses.extend(solve(m, h / 4, base, qty=370) for h in range(1, 7))
    return np.round(np.asarray(poses), 7)


def outfile(m):
    if m not in ("AK50", "EF47"):
        raise ValueError(m)
    return SAVED / (m + ".json")


def save(m):
    q = generate(m)
    path = outfile(m)
    print(m, data(q[0]), max(abs(lengths(v) - lengths(q[0])).max() for v in q))
    path.parent.mkdir(exist_ok=True, parents=True)
    lines = [
        "[" + ",".join(json.dumps(sp.tolist(), separators=(",", ":")) for sp in pose) + "]"
        for pose in q
    ]
    path.write_text("[\n" + ",\n".join(lines) + "\n]\n", "utf8", newline="\n")


def load(m):
    return np.asarray(json.loads(outfile(m).read_text("utf8")), float)


def make_wire(poles):
    import cadquery as cq

    c = spline(poles)

    def coord(p):
        return cq.Vector(p[0], -p[1], p[2])

    seg = []
    for i in range(N - 3):
        seg.append(
            cq.Edge.makeBezier(
                [
                    coord(c(i)),
                    coord(c(i) + c(i, 1) / 3),
                    coord(c(i + 1) - c(i + 1, 1) / 3),
                    coord(c(i + 1)),
                ]
            )
        )
    s, t = seg[0].startPoint(), seg[-1].endPoint()
    start = s + cq.Vector(0, SH_FREE, 0)
    end = t + cq.Vector(0, PH_FREE, 0)
    path = cq.Wire.assembleEdges([cq.Edge.makeLine(start, s), *seg, cq.Edge.makeLine(t, end)])
    plane = cq.Plane(origin=start, normal=(0, -1, 0))
    shape = cq.Workplane(plane).circle(RADIUS).sweep(path, isFrenet=False).val()
    return path, shape


def install(u, lift):
    from form import require

    idx = round(4 * lift)
    require(abs(lift - idx / 4) < 1e-6 and idx >= 0, "unsupported lift")
    q = load(u.model)[idx]
    for i, poles in enumerate(q):
        path, shape = make_wire(poles)
        require(shape.isValid() and len(shape.Solids()) == 1, ("loom", i))
        u.add("Strand" + str(i + 1), "loom", "cable", shape)
    u.leads = q


def trace(q, k=96):
    # Lower bound for the local radius and upper bound for distance along
    # the curve to the nearest sample, including the two straight reliefs.
    h = 0.5 / k
    t = (np.arange((N - 3) * k) + 0.5) / k
    c = spline(np.eye(N))
    p, v, a, j = [c(t, i) @ q for i in range(4)]
    da = norm(j) * h
    dv = (norm(a) + da) * h
    vmin = norm(v) - dv
    vmax = norm(v) + dv
    if np.min(vmin) <= 0:
        raise ValueError("singular parametrization")
    # (v x a)' = v x j; jerk is constant on each cubic interval.
    curvature = (norm(np.cross(v, a)) + vmax * da) / vmin**3

    def straight(end, l):
        return q[:, end, None, :] - np.linspace(0, l, ceil(l * k) + 1)[None, :, None] * np.array(
            [0, 1, 0]
        )

    pts = np.concatenate([straight(0, SH_FREE)[:, ::-1], p, straight(-1, PH_FREE)], axis=1)
    return pts, float(np.max(vmax) * h), float(1 / np.max(curvature))


def zones(m, high):
    _, dy = positions(m)
    end = 61.7 + dy
    short = m == "AK50"
    tail = 67.22 if short else 73.48
    split = 13.75 if short else 12.40
    return [
        (10.72 if short else 9.32, 20.25, 37.45, 50, 0.38, 3.56),
        (16.93, 20.25, 50, 60.92 + dy, 0.39, 5.45),
        (16.45, 20.25, 60.92 + dy, end, 2.16, 5.96),
        (-7.70, split, end, tail, 2.22, 7.53 if short else 8.7),
        (split, 20.25, end, tail, 2.22, 6.76 if short or not high else 8.70),
    ]


def guards(m, high=False):
    # These disjoint cells replace flexible strands only during motion tests.
    from form import block

    return {"LeadZone" + str(i): block(*cell) for i, cell in enumerate(zones(m, high))}


def check_zones(m, idx, p, delta, rad=RADIUS):
    from form import require

    # Work in the original (toward the USB port) Y coordinates. The two
    # straight free lengths end on flat insertion faces, not hemispherical tips.
    _, dy = positions(m)
    margin = rad + delta + 0.035
    pts = p.reshape(-1, 3)
    lo = pts - margin
    hi = pts + margin
    lo[:, 1] = np.maximum(lo[:, 1], 37.45)
    tail = (pts[:, 0] < 8.5) & (pts[:, 1] > 61.69 + dy)
    lo[tail, 1] = np.maximum(lo[tail, 1], 61.7 + dy)
    for i, cell in enumerate(zones(m, idx != 0)):
        x, X, y, Y, z, Z = cell
        inside = (hi[:, 1] > y) & (lo[:, 1] < Y)
        if i == 3:
            inside &= lo[:, 0] < X
        if i == 4:
            inside &= hi[:, 0] > x
        a = lo[inside].min(0)
        b = hi[inside].max(0)
        require(
            (a[0] >= x or i == 4)
            and (b[0] <= X or i == 3)
            and a[2] >= z
            and b[2] <= Z
            and (i < 3 or b[1] <= Y),
            ("wire outside guard", m, idx, i, a, b, cell),
        )
    require(hi[:, 1].max() <= zones(m, idx != 0)[-1][3], "beyond shelf")


def strand_gap(p, delta):
    from scipy.spatial import cKDTree

    gap = 1.0
    for i in range(1, len(p)):
        tree = cKDTree(p[i])
        d = tree.query(p[:i].reshape(-1, 3), distance_upper_bound=gap)[0].min()
        gap = min(gap, d)
    return gap - 2 * (delta + RADIUS)


def qualify(m, verbose=False):
    from form import require

    paths = load(m)
    j, dy = positions(m)
    require(paths.shape == (1 if m == "AK50" else 7, 8, N, 3) and np.isfinite(paths).all(), m)
    refs = lengths(paths[0])
    worst = 0.0
    radius = gap = 100.0
    for idx, q in enumerate(paths):
        for i in range(8):
            require(
                np.allclose(q[i, 0], [j + i - 3.5, 37.45 + SH_FREE, 1.63], rtol=0, atol=1e-7), "J3"
            )
            require(
                np.allclose(
                    q[i, -1], [2 * i - 7, 61.7 + dy + PH_FREE, 4.9 + idx / 4], rtol=0, atol=1e-7
                ),
                "P1",
            )
        for x, y in [(1, 0), (-2, -1)]:
            d = q[:, x] - q[:, y]
            require((d[:, 1] > 0.25).all() and abs(d[:, (0, 2)]).max() < 1e-7, "wire tangent")
        p, delta, r = trace(q)
        require(delta < 0.03 and r >= 3.75, (m, idx, delta, r))
        check_zones(m, idx, p, delta)
        g = strand_gap(p, delta)
        require(g > 0.001, (m, idx, "wire-wire", g))
        worst = max(worst, abs(lengths(q) - refs).max())
        gap = min(gap, g)
        radius = min(r, radius)
        if verbose:
            print(idx, g, r, delta, worst)
    require(worst < 0.005, "unmatched lengths between poses")
    return [
        f"PASS 8 individual display leads OD <=0.65, pitch J3 1 / P1 2, {len(paths)} poses. Spline radius >= {radius:.3f}, wire-to-wire gap >= {gap:.3f} including sampling allowance",
        f"PASS fixed lengths within {worst:.4f} mm. Straight exits J3 {SH_FREE:.2f} / P1 {PH_FREE:.2f}. Centreline incl. exits, NOT cut lengths, mm: "
        + ", ".join(f"{i+1}={l:.3f}" for i, l in enumerate(refs + SH_FREE + PH_FREE)),
    ]


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--solve", action="store_true")
    arg = ap.parse_args()
    for m in ("AK50", "EF47"):
        if arg.solve:
            save(m)
        else:
            print(m, data(load(m)[0]))
