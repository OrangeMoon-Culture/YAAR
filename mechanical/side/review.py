"""Fit checks use saved board coordinates and the actual case solids."""
from layout import *
from loom import *
from fit import collisions, penetrates, LIMIT, overlap
from itertools import combinations
from math import ceil
from scipy.spatial import cKDTree
import numpy as np


def obstacles(u, thing, part, skip=()):
    count = 0
    extent = bounds(thing)
    for key, item in u.items.items():
        if key in skip or item.section == "graphics" or not overlap(extent, item.limits):
            continue
        vol = penetrates(thing, item.shape)
        require(vol <= LIMIT, (part, "hits", key, vol))
        count += 1
    return count


def line_clearances(u):
    # Every curve in the battery loom is a line, a half circle or a quarter circle.
    # Equally spaced arc-length samples on each edge. Translation of the socket
    # by delta produces at most |delta| Hausdorff motion of the entire centreline.
    pitch = 0.014
    steps = 250
    gap = 1000.0
    changes = []
    for j in range(1, 5):
        length, rad, minrad = u.paths[f"Pack{j}"]
        require(minrad - rad >= 6 * 2 * rad, "inner bend")
        assert abs(minrad - BEND) < 1e-7
    for position in range(steps + 1):
        q = JST_SWEEP * position / steps
        curves = []
        for i in range(1, 5):
            xyz = []
            length = 0.0
            for part in pack_segments(u, i, q):
                start = np.array(part[0])
                end = np.array(part[-1])
                if len(part) == 2:
                    size = np.linalg.norm(start - end)
                    xyz.extend(np.linspace(start, end, ceil(size / pitch) + 1))
                else:
                    vertex = np.array(part[1])
                    half = abs(start[0] - end[0]) > 4.0 and abs(start[2] - end[2]) > 4.0
                    origin = np.array((start + end) / 2 if half else [end[0], start[1], start[2]])
                    r = np.linalg.norm(start - origin)
                    angle = pi if half else pi / 2
                    size = r * angle
                    a = start - origin
                    b = vertex - origin if half else end - origin
                    assert abs(a @ b) < 1e-8 and abs(np.linalg.norm(b) - r) < 1e-7
                    theta = np.linspace(0, angle, ceil(size / pitch) + 1)[:, None]
                    seg = origin + np.cos(theta) * a + np.sin(theta) * b
                    assert np.linalg.norm(seg[-1] - end) < 1e-6
                    assert (
                        np.linalg.norm(
                            origin + np.cos(angle / 2) * a + np.sin(angle / 2) * b - vertex
                        )
                        < 1e-6
                    )
                    xyz.extend(seg)
                length += size
            changes.append(abs(length - u.paths[f"Pack{i}"][0]))
            curves.append(cKDTree(np.array(xyz)))
        for left, right in combinations(curves, 2):
            gap = min(gap, left.query(right.data)[0].min() - 2 * HALF)
    # Each nearest point is within pitch/2 on its path and half of one translation
    # step of a sample. Subtract those errors twice. This is a geometric bound only.
    u.add_gap("Wire separation incl. sampling allowance", gap - pitch - JST_SWEEP / steps, 0.14)
    require(max(changes) < 1e-6, ("length changes", max(changes)))
    u.log.append(
        f"PASS JST {steps+1} insertion poses, {4*(steps+1)} arc length checks; variation <1 nm."
    )


def wiring(u):
    x0 = u.position("J2")[0]
    ray = u.h - 38.45
    x = x0 - 1.5
    X = x0 + 1.5
    skip = {"J2Mate", *[f"Pack{i}" for i in range(1, 5)]}
    z0, z1 = LOW - HALF, HIGH + HALF
    # Axis-aligned volumes bound the entire withdrawal. Test against actual surfaces,
    # including carrier and motor leads. Translation ends and battery are fixed.
    count = obstacles(
        u, block(x0 - 2.5, x0 + 2.5, ray - JST_SWEEP, ray + 1.75, 0.15, 2.95), "SH plug", skip
    )
    for name, gauge in [
        (
            "U turn",
            block(
                x - SPAN - HALF,
                X + HALF,
                ray - FREE - JST_SWEEP / 2 - BEND - HALF,
                ray - FREE + HALF,
                z0,
                z1,
            ),
        ),
        ("crimp exits", block(x - HALF, X + HALF, ray - FREE - JST_SWEEP / 2, ray, z0, LOW + HALF)),
        (
            "upper fan",
            block(
                x - SPAN - HALF, REACH, ray - FREE - JST_SWEEP / 2, u.h - 33 + HALF, HIGH - HALF, z1
            ),
        ),
    ]:
        count += obstacles(u, gauge, name, skip)
    u.log.append(
        f"PASS four bounding solids for continuous plug and harness movement; {count} narrow checks."
    )
    line_clearances(u)
    for name, (size, r, k) in u.paths.items():
        require(name.startswith("Pack") or k >= 1.80, "motor leads")
        u.log.append(
            f"  {name}: centreline {size:.4f} mm, diameter {r*2:.3f}, radius {k:.4f} (sampled on motor)."
        )
    u.add_gap("Motor leads", u["LRA1"].distance(u["LRA2"]), 0.40)
    u.add_gap("Return lead to pack", u["LRA2"].distance(u["Battery"]), 0.30)


if __name__ == "__main__":
    for model in BOARDS:
        u = Side(model)
        circuit(u)
        battery(u)
        actuator(u)
        wiring(u)
        print(model, *u.log, sep="\n", flush=True)
