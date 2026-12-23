"""Trace rays backwards from the sensing face through the exported FE1 triangle mesh.
Requires release.py --preview. No random sampling and no illumination calibration.
"""
from pathlib import Path
import argparse, json, math
import numpy as np
import trimesh
from trimesh.ray.ray_pyembree import RayMeshIntersector

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "verification/E1/sight.txt"
N = 1.584
K = math.log(0.5) / math.log(math.cos(math.radians(55)))
PHI = (math.sqrt(5) - 1) / 2


def check(flag, why):
    if not flag:
        raise ValueError(why)


def mask(y, z, hw, hh, r):
    return np.maximum(0, np.abs(y) - hw + r) ** 2 + np.maximum(0, np.abs(z) - hh + r) ** 2 <= r * r


def scene(m, p, offset=0, plain=False):
    fn = ROOT / ".work/mcad/FE1" / p / (m + ".json")
    data = json.loads(fn.read_text())
    a = data["w"] / 2
    check(data["model"] == m and data["dy"] == (0 if p == "Daily" else -12.5), "bad preview")
    items = data["parts"]
    lens = np.array(items["SkyLens"]["xyz"])
    eye = np.array(items["U15"]["xyz"])
    v = -(lens[:, 0] + a)
    check(abs(v.min() - 5.37) < 1e-5 and abs(v.max() - 5.87) < 1e-5, "lens faces")
    check(abs(eye[:, 0].min() + a - 0.625) < 1e-5, "U15 face")
    check(abs(lens[:, 1].max() + lens[:, 1].min() + 41.1) < 1e-4, "window Y")
    check(abs(lens[:, 2].max() + lens[:, 2].min() - 3.90) < 1e-4, "window Z")
    # Optical coordinate: +v outward from left side, Y along USB, Z toward display.
    xyz = []
    tri = []
    lookup = []
    labels = ["open"]
    base = 0
    for key, o in items.items():
        if o["category"] == "graphics" or key == "U15" or (plain and key.startswith("Shade")):
            continue
        verts = np.array(o["xyz"])
        verts[:, 0] = -(a + verts[:, 0])
        verts[:, 1] = -verts[:, 1] - 20.55
        verts[:, 2] -= 1.95
        if key == "SkyBond":
            verts[:, 2] += offset
        xyz.append(verts)
        tri.append(np.array(o["tri"]) + base)
        lookup.extend([len(labels)] * len(o["tri"]))
        base += len(verts)
        labels.append(key)
    mesh = trimesh.Trimesh(np.vstack(xyz), np.vstack(tri), process=False)
    rays = RayMeshIntersector(mesh)
    indices = np.array(lookup + [0])

    def cast(points, dirs):
        return indices[
            rays.intersects_first(np.ascontiguousarray(points), np.ascontiguousarray(dirs))
        ]

    return labels, cast


def points(n):
    i = np.arange(n)
    x = ((i + 0.5) / n) ** (1 / (1 + K))
    r = np.sqrt(1 - x * x)
    t = 2 * math.pi * ((i * PHI + 0.5) % 1)
    return np.array([x, r * np.cos(t), r * np.sin(t)]).T.copy()


def trace(surface, n, origin=(-0.625, 0, 0), ideal=False):
    labels, cast = surface
    dirs = points(n)
    starts = np.tile(np.array(origin, dtype=float), (n, 1))
    ids = cast(starts, dirs)
    keep = ids == labels.index("SkyLens")
    covered = np.sum(keep)
    dx, dy, dz = dirs[keep].T
    t = (5.37 - origin[0]) / dx
    c = np.sqrt(1 - (1 - dx**2) / N**2)
    # Plane-parallel uncoated lens, direct transmittance only. A ray striking
    # the cylindrical side of the finite lens is discarded.
    Y = origin[1] + dy * (t + 0.50 / (N * c))
    Z = origin[2] + dz * (t + 0.50 / (N * c))
    start = np.column_stack((np.full(len(Y), 5.871), Y + 0.001 * dy / dx, Z + 0.001 * dz / dx))
    good = mask(Y, Z, 4.95, 3.95, 0.75) & (cast(start, dirs[keep]) == 0)
    R = (((dx - N * c) / (dx + N * c)) ** 2 + ((N * dx - c) / (N * dx + c)) ** 2) / 2
    power = float(np.sum((1 - R[good]) ** 2) / n)
    if ideal:
        # Independent silhouette of a centred, aligned frame. Compare the
        # meshed aperture and step to the drawing parameters.
        x, y, z = dirs.T
        y = y / x
        z = z / x
        t = np.sqrt(1 - (1 - x * x) / N**2)
        out = 6.12 - origin[0] - 0.50 + 0.5 * x / (N * t)
        visible = (
            mask(y * 5.845, z * 5.845, 3.95, 3.05, 0.56)
            & mask(y * 5.995, z * 5.995, 4.08, 3.18, 0.64)
            & mask(y * out, z * out, 5.12, 4.15, 0.85)
        )
        physical = np.zeros(n, bool)
        physical[keep] = good
        delta = (physical != visible).mean()
        check(delta < 0.00035, ("silhouette", delta))
    bright = [
        i
        for i, s in enumerate(labels)
        if s.startswith("Prism") or (s.startswith("D") and s[1:].isdigit())
    ]
    leak = np.isin(ids, bright).sum()
    exit_other = int((ids == 0).sum())
    return power, int(leak), exit_other, int(covered), [labels[int(i)] for i in np.unique(ids)]


def run():
    from itertools import product

    out = [
        "FE1 sensing port. Weighted first intercept over outer hemisphere, response cos(theta)^%.5f. PC n=1.584."
        % K,
        "Flat uncoated slab, no multiple reflections, absorption, scatter or spectral response. Aperture reads actual tessellation.",
    ]
    for m, p in product(("AK50E", "EF47E"), ("Daily", "Vault")):
        s = scene(m, p)
        n = 262144
        d, hit, other, cover, seen = trace(s, n, ideal=True)
        raw, holes, *_ = trace(scene(m, p, plain=True), n)
        check(holes > 150 and abs(raw - d) < 0.00001, "unmasked control")
        out.append(
            f"  Without the edge fences {holes} first hits on luminous parts vs {hit} with fences."
        )
        check(hit == 0, (m, p, "direct visibility", hit))
        check(other == 0, (m, p, "unsealed", other))
        samples = []
        for dv, y, z in product((-0.15, 0.15), (-0.45, 0.45), (-0.45, 0.45)):
            a, b, c, *_ = trace(s, 65536, (-0.625 + dv, y, z))
            check(b == 0 and c == 0, ("edge", b, c))
            samples.append(a)
        check(0.15 < min(samples) <= max(samples) < 0.50, "transmission range")
        out.append(
            f"{m} {p}: {n} centred and 8x65536 corner rays, {cover/n:.5%} hit lens, {d:.5%} directly transmitted. Corners {min(samples):.5%} to {max(samples):.5%}."
        )
        out.append("  First intercept: " + ", ".join(seen) + ".")
        if m == "AK50E" and p == "Daily":
            fine = trace(s, 1048576, ideal=True)[0]
            check(abs(fine - d) < 0.00025, "angular sensitivity")
            control = trace(scene(m, p, 1.1), 131072)[0]
            check(control < d * 0.90, ("bond offset", d, control))
            out.append(
                f"  PASS x4 ray delta {abs(fine-d):.6f}. Shift bond 1.10 mm, transmission {control:.5%}."
            )
    out += [
        "PASS no direct prism, LED or secondary external aperture hit. Centred silhouette disagreement <0.035 percentage point.",
        "One-way first hits do not rule out diffuse, PCB-edge or internal leakage. Corner offsets are sensitivity probes, not process tolerances.",
    ]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    opts = ap.parse_args()
    r = run()
    if opts.check:
        check(REPORT.read_text("utf8") == r, "stale output")
    else:
        REPORT.write_text(r, "utf8", newline="\n")
    print(r)
