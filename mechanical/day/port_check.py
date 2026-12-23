"""Mesh-level optical acceptance for S1. CAD Python + exported S1 meshes."""
import numpy as np
from itertools import product
from cavity import geometry, World
from sight import trace, check, ROOT
from flux import BOARD, CORNERS
from window import STRIP, read, clear
from s1 import APERTURE, BRIDGE, MASK_V
import argparse, math


def surface(model, profile, mode):
    def solids():
        for k, g in geometry(model, profile, kit="S1"):
            if k == "U15" or mode == "open" and k == "Strip":
                continue
            if mode == "no_gate" and k.startswith(("ShadeTie", "ShadeGate")):
                continue
            if mode == "gate_flip" and k == "ShadeGate":
                g.vertices[:, 2] = -0.30 - g.vertices[:, 2]
            if mode == "film_flip" and k == "Strip":
                g.vertices[:, 2] *= -1
            yield k, g

    w = World(solids())
    ids = np.r_[w.idf, 0]
    return (
        w.names,
        lambda p, d: ids[w.cast.intersects_first(np.ascontiguousarray(p), np.ascontiguousarray(d))],
    )


def envelope():
    # Bound the illuminated rectangle at the outer plane of the gate.
    # A ray transmitted past v=5.22 must be inside the 7.9 x 6.1 throat.
    margin = 1.0
    for u, y, z in CORNERS:
        for t in MASK_V:
            for shift in (-0.05, 0.05):
                h = (t + shift - u) / (5.22 - u)
                for fy, fz in product((-3.95, 3.95), (-3.05, 3.05)):
                    Y = abs((y - 20.55) * (1 - h) + fy * h) + 0.10
                    Z = abs((z - 1.95) * (1 - h) + fz * h) + 0.10
                    # Two axial inequalities and the 0.16 corner chamfer.
                    margin = min(
                        margin, 1.32 - Y, 0.98 - Z, (1.32 + 0.98 - 0.16 - Y - Z) / math.sqrt(2)
                    )
    check(margin > 0, "gate closed")
    return margin


def run(i):
    model, profile = BOARD[i]
    a, d = read("candidate" + str(i))
    expected = d[0].reshape(9, -1) @ STRIP[:2].T
    poses = [(x, y - 20.55, z - 1.95) for x, y, z in CORNERS]
    groups = {}
    n = 262144
    for mode in ("open", "no_gate", "normal", "film_flip", "gate_flip"):
        sc = surface(model, profile, mode)
        results = []
        for q in poses:
            power, leak, other, *_ = trace(sc, n, q)
            check(leak == other == 0, "direct opening")
            results.append(power)
        groups[mode] = np.asarray(results)
    b = groups["normal"]
    unchanged = np.max(np.abs(groups["no_gate"] - b))
    error = np.max(np.abs(expected[:, 0] - b))
    wrong = np.max(np.abs(expected[:, 1] - groups["film_flip"]))
    flipped = np.max(b - groups["gate_flip"])
    check(error < 0.0015 and wrong < 0.0015, "mesh vs 50 um sweep")
    check(unchanged < 0.00001, "gate affects field")
    check(flipped > 0.001, "reverse gate control")
    return f"{model} {profile} mesh nominal {b[0]:.6f} open {groups['open'][0]:.6f}, all {b.min():.6f}..{b.max():.6f}. Grid delta {error:.6f}, film reversed {wrong:.6f}, gate delta {unchanged:.6f}, upside down gate loss {flipped:.6f}."


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    cli.add_argument("-j", type=int, default=4)
    opts = cli.parse_args()
    lines = [
        "S1. Direct light from uniform exterior through tessellated assembly. 262144 rays, nine eyes, five controls per model.",
        "Power relative to unobstructed cos^1.24697 sensor. No diffuse or internally reflected light.",
        f"PASS gate interval: endpoint displacement +/-0.10 in y,z, +/-0.05 in v. Worst half-plane slack {envelope():.5f} mm.",
        "Offset probes ignore tilt and panel deformation. Point sensor outside nominal shell, ideal flat interfaces.",
    ]
    with ProcessPoolExecutor(opts.j) as pool:
        lines += list(pool.map(run, range(4)))
    s = "\n".join(lines) + "\n"
    out = ROOT / "verification/E1/s1-sight.txt"
    if opts.check:
        check(out.read_text("utf8") == s, "stale")
    else:
        out.write_text(s, "utf8", newline="\n")
    print(s)
