"""Analytic wire construction, conservative boxes and sampled centreline gaps."""
from housing import *
from wiring import *
from math import pi, ceil
from itertools import combinations
import numpy as np
from scipy.spatial import cKDTree
from review import obstacles
from fit import LIMIT, penetrates, no_hit


def samples(u, pin, stroke, pitch):
    parts = route(u, pin, stroke)
    xyz = []
    length = 0.0
    for k, seg in enumerate(parts):
        a, b = np.array(seg[0]), np.array(seg[-1])
        if len(seg) == 2:
            size = np.linalg.norm(b - a)
            xyz.append(np.linspace(a, b, ceil(size / pitch) + 1))
        else:
            vertex = np.array(seg[1])
            mid = (a + b) / 2 if k == 1 else np.array([a[0], b[1], a[2]])
            angle = pi if k == 1 else pi / 2
            av = a - mid
            bv = vertex - mid if k == 1 else b - mid
            radius = np.linalg.norm(av)
            size = radius * angle
            require(abs(av @ bv) < 1e-6 and abs(np.linalg.norm(bv) - radius) < 1e-6, "arc")
            t = np.linspace(0, angle, ceil(size / pitch) + 1)[:, None]
            points = mid + np.cos(t) * av + np.sin(t) * bv
            require(np.linalg.norm(points[-1] - b) < 1e-6, "arc endpoint")
            require(
                np.linalg.norm(mid + av * np.cos(angle / 2) + bv * np.sin(angle / 2) - vertex)
                < 1e-6,
                "arc waypoint",
            )
            xyz.append(points)
        length += size
    require(abs(length - u.paths[f"Pack{pin}"][0]) < 1e-6, "non-constant length")
    return cKDTree(np.vstack(xyz))


def lines(u):
    # For each segment, a change in stroke delta moves the nearest point by
    # at most |delta|, because only the plug and U-bend translate. Sampling
    # loss <= one pitch plus one stroke step for the two paths together.
    num, pitch = 375, 0.014
    gap = 1.0e3
    for k in range(num + 1):
        trees = [samples(u, i, k * PULL / num, pitch) for i in range(1, 5)]
        for T, V in combinations(trees, 2):
            gap = min(gap, T.query(V.data, distance_upper_bound=0.81)[0].min() - 2 * HALF)
    require(np.isfinite(gap), "no proximity observations")
    u.add_gap(
        "Lead separation with arc/stroke discretization allowance", gap - pitch - PULL / num, 0.14
    )
    u.log.append(
        f"PASS {num+1} JST positions from 0 to {PULL:.2f}, {4*(num+1)} fixed lengths to 1 nm in model."
    )
    for name, (s, r, k) in u.paths.items():
        if name.startswith("Pack"):
            require(k - r >= 12 * r, "inner radius target")
        else:
            require(k >= 1.80, "LRA root bend")
        u.log.append(f"  {name}: length {s:.3f}, diameter {2*r:.3f}, minimum centre bend {k:.3f}.")
    u.add_gap("Motor lead surfaces", u["LRA1"].distance(u["LRA2"]), 0.44)
    u.add_gap("Black motor lead to pack", u["LRA2"].distance(u["Battery"]), 1.00)


def bounds_check(u):
    skip = {"J2Mate", *[f"Pack{i}" for i in range(1, 5)]}
    x = u.position("J2")[0] + 4.45
    yc = u.position("J2")[1]
    x0 = x + STRAIGHT
    y0, y1 = yc - 1.5, yc + 1.5
    low, high = LOW - HALF, HIGH + HALF
    plug = block(x - 1.75, x + PULL, yc - 2.5, yc + 2.5, 0.15, 2.95)
    sweep = [
        ("SH housing", plug),
        ("plugs", block(x, x0 + PULL / 2, y0 - HALF, y1 + HALF, low, LOW + HALF)),
        (
            "half turns",
            block(x0 - HALF, x0 + PULL / 2 + BEND + HALF, y0 - HALF, y1 + SPAN + HALF, low, high),
        ),
        (
            "quarter turns",
            block(
                TURN - 7 - HALF,
                x0 + PULL / 2 + HALF,
                u.h - 31.5,
                y1 + SPAN + HALF,
                HIGH - HALF,
                high,
            ),
        ),
    ]
    count = sum(obstacles(u, b, n, skip) for n, b in sweep)
    require(penetrates(plug.translate((0, 1.8, 0)), u["Battery"]) > LIMIT, "oversize entry")
    u.log.append(f"PASS four continuous swept boxes, {count} narrow checks. Offset plug rejected.")
    # Check the larger procurement gauge separately, including the backing film.
    guide = block(x - 1.875, x + 6.125, yc - 4.0, yc + 4.0, 0.35, 3.1)
    no_hit(guide, u["Battery"])
    u.add_gap("Oversize corridor to pack nominal only", guide.distance(u["Battery"]), 0.10)
    u.add_gap("Modelled moving plug to pack", plug.distance(u["Battery"]), 1.60)
    u.add_gap("Modelled moving plug to insulator", plug.distance(u["Barrier"]), 1.35)
    u.add_gap("J2 to insulator", u["J2"].distance(u["Barrier"]), 0.84)


if __name__ == "__main__":
    import sys

    u = make(*sys.argv[1:])
    bounds_check(u)
    print(*u.log, sep="\n", flush=True)
    lines(u)
    print(*u.log, sep="\n")
