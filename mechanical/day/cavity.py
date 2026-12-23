"""Look behind the FE1 aperture. Relative *internal* diffuse coupling only.
Give each full PMMA section and luminous package a common radiance. Launch rays
from a point on the receiving face. All other solids are opaque and diffuse,
except the inner window which returns a specular fraction. No absolute lux.
Run with the CAD Python environment and release.py --preview meshes.
"""
from collections import Counter
from pathlib import Path
from itertools import product
import argparse, json, math
import numpy as np
import trimesh
from trimesh.ray.ray_pyembree import RayMeshIntersector
from sight import ROOT, K, PHI, N, check, points


SOURCES = {f"Prism{i}" for i in range(1, 11)} | {f"D{i}" for i in (*range(1, 11), 17, 18, 19, 20)}


def radiation(key):
    return key in SOURCES


def optics(key):
    # Cavity inside the port. Light-grey shell, dark shell and dark with
    # low-reflectance treatment. Bounds to probe, NOT material properties.
    if key == "open" or key == "U15" or radiation(key):
        return [0.0, 0.0, 0.0]
    if key.startswith("Shade") or key == "SkyBond":
        return [0.08, 0.08, 0.02]
    if key in ("Carrier", "Frame", "Back"):
        return [0.60, 0.10, 0.025]
    if key == "PCB":
        return [0.32, 0.32, 0.32]
    return [0.42, 0.42, 0.42]


def geometry(model, profile, plain=False, kit="FE1", gate=True):
    from transfer import verify_pads, REFS

    verify_pads(model)
    check(set(REFS) == {s for s in SOURCES if s.startswith("D")}, "emitter set")
    source = ROOT / ".work/mcad" / kit / profile / (model + ".json")
    s = json.loads(source.read_text())
    a = s["w"] / 2
    check(SOURCES <= set(s["parts"]), "missing source geometry")
    check(("ShadeGate" in s["parts"]) == (kit == "S1"), "geometry revision")
    for key, item in s["parts"].items():
        if not gate and key.startswith(("ShadeTie", "ShadeGate")):
            continue
        if item["category"] == "graphics" or (plain and key.startswith("Shade")):
            continue
        v = np.array(item["xyz"], dtype=float)
        v[:, 0] = -v[:, 0] - a
        v[:, 1] = -v[:, 1] - 20.55
        v[:, 2] -= 1.95
        yield key, trimesh.Trimesh(v, np.array(item["tri"]), process=False)


class World:
    def __init__(self, entries):
        names = ["open"]
        meshes = []
        label = []
        for k, m in entries:
            label.extend([len(names)] * len(m.faces))
            names.append(k)
            meshes.append(m)
        self.names = names
        self.idf = np.array(label)
        self.mesh = trimesh.util.concatenate(meshes)
        self.cast = RayMeshIntersector(self.mesh)
        self.normals = np.asarray(self.mesh.face_normals)
        self.vertex = np.asarray(self.mesh.triangles[:, 0])
        self.surface = np.array([optics(k) for k in names])
        self.is_source = np.array([radiation(k) for k in names])

    def impact(self, P, D):
        a = self.cast.intersects_first(P, D)
        hit = np.flatnonzero(a >= 0)
        normals = self.normals[a[hit]]
        dot = np.einsum("ij,ij->i", D[hit], normals)
        # Orient towards the incoming hemisphere even for flipped meshes.
        t = np.einsum("ij,ij->i", self.vertex[a[hit]] - P[hit], normals) / dot
        ok = (t > -1e-4) & (np.abs(dot) > 1e-10)
        check(np.count_nonzero(~ok) <= 2, "grazing ray failure")
        hit = hit[ok]
        p = P[hit] + D[hit] * t[ok, None]
        normal = normals[ok] * np.where(dot[ok] > 0, -1.0, 1.0)[:, None]
        return hit, self.idf[a[hit]], p, normal

    def packet(self, dirs, rng, origin=(-0.625, 0.0, 0.0), depth=6):
        n = len(dirs)
        weights = np.ones((n, 3))
        pos = np.tile(np.asarray(origin, float), (n, 1))
        # Micrometre offset to avoid re-intersecting the package face.
        pos[:, 0] += 0.001
        first = np.zeros(n, dtype=int)
        parent = np.zeros(n, dtype=int)
        for k in range(depth + 1):
            if not len(pos):
                break
            ids, key, pt, normal = self.impact(pos, dirs)
            if k == 0:
                check(len(ids) == n, "unsealed")
            weights = weights[ids]
            dirs = dirs[ids]
            first = key if k == 0 else first[ids]
            parent = parent[ids]
            src = self.is_source[key]
            yield k, key[src], first[src], parent[src], weights[src]
            if k == depth:
                break
            live = (~src) & (key != self.names.index("U15"))
            parent = key[live]
            first = first[live]
            pt = pt[live]
            normal = normal[live]
            dirs = dirs[live]
            weights = weights[live]
            rho = self.surface[parent]
            lens = parent == self.names.index("SkyLens")
            reflected = lambertian(normal, rng)
            if lens.any():
                c = -np.einsum("ij,ij->i", dirs[lens], normal[lens]).clip(-1, 0)
                x = np.sqrt(1 - (1 - c * c) / N**2)
                R = 0.5 * (((c - N * x) / (c + N * x)) ** 2 + ((N * c - x) / (N * c + x)) ** 2)
                rho[lens] = (2 * R / (1 + R))[:, None]
                reflected[lens] = dirs[lens] + 2 * c[:, None] * normal[lens]
            dirs = reflected
            pos = pt + 0.001 * normal
            weights *= rho


def lambertian(normals, rng):
    # z uniform on [-1,1], uniform azimuth. Normalising a random unit
    # vector plus the surface normal gives a cosine-weighted hemisphere.
    u = rng.uniform(-1, 1, len(normals))
    v = rng.uniform(0, 2 * np.pi, len(normals))
    w = np.sqrt(1 - u**2)
    d = np.column_stack((w * np.cos(v), w * np.sin(v), u)) + normals
    return d / np.linalg.norm(d, axis=1)[:, None]


def collect(world, n=131072, seed=9711, depth=6, origin=(-0.625, 0.0, 0.0)):
    rng = np.random.default_rng(seed)
    dirs = points(n)
    data = np.zeros((depth + 1, 4))
    sources = np.zeros((len(world.names), 4))
    heads = np.zeros_like(sources)
    ends = np.zeros_like(sources)
    for begin in range(0, n, 65536):
        for k, src, first, last, weights in world.packet(
            dirs[begin : begin + 65536], rng, origin, depth
        ):
            if not len(src):
                continue
            accum = np.column_stack((np.ones(len(src)), weights))
            data[k] += accum.sum(axis=0)
            np.add.at(sources, src, accum)
            np.add.at(heads, first, accum)
            np.add.at(ends, last, accum)
    check(
        np.allclose(data.sum(axis=0), sources.sum(axis=0))
        and np.all(data[:, 1:] >= 0)
        and np.all(data[:, 1:] <= data[:, :1]),
        "bad energy",
    )
    return data, sources, heads, ends


OUT = ROOT / "verification/E1"


def measure(model, profile):
    from itertools import product

    lines = []
    rows = []
    slopes = {}
    n = 1048576
    for name, plain, kit, gate in [
        ("open", True, "FE1", False),
        ("FE1", False, "FE1", False),
        ("strip", False, "S1", False),
        ("bridge", False, "S1", True),
    ]:
        w = World(geometry(model, profile, plain, kit, gate))
        samples = []
        for seed in [9711, 1863, 73141] if not plain else [9711]:
            d, b, first, last = collect(w, n if not plain else n // 4, seed, 8)
            total = d.sum(axis=0)
            count = n if not plain else n // 4
            check(int(d[0, 0]) == (242 if plain else 0), "line of sight")
            check(total[0] <= count and total[0] > 0, "terminal paths")
            check(total[1] >= total[2] >= total[3] > 0, "reflectance ordering")
            for kind, g in [("depth", d), ("emitter", b), ("first", first), ("last", last)]:
                for idx, r in enumerate(g):
                    if kind != "depth" and r[0] == 0:
                        continue
                    rows.append(
                        [
                            model,
                            profile,
                            name,
                            count,
                            seed,
                            kind,
                            idx if kind == "depth" else w.names[idx],
                            int(r[0]),
                            *(f"{v*1e6/count:.7f}" for v in r[1:]),
                        ]
                    )
            samples.append(total[1:] * 1e6 / count)
        result = np.array(samples)
        slopes[name] = result.mean(axis=0)
        pretty = " / ".join(f"{v:.2f}" for v in slopes[name])
        lines.append(
            f"{model} {profile} {name:7} {pretty} ppm. Dark seed range {result[:,1].min():.2f} to {result[:,1].max():.2f}."
        )
        print(lines[-1], flush=True)
    ratio = slopes["bridge"] / slopes["strip"]
    check(np.all(ratio[:2] < 0.85), "recheck baffle benefit")
    check(slopes["bridge"][1] < 0.05 * slopes["open"][1], "recheck clip benefit")
    lines.append(
        "  With suspended gate relative to the same optics without gate "
        + " / ".join(f"{v:.2%}" for v in ratio)
        + "."
    )
    return rows, lines


def validate():
    import csv, io

    # Independent first-hit validation above uses sight.py's control count.
    rng = np.random.default_rng(5173)
    q = points(262144)[::2]
    d = lambertian(q, rng)
    dot = (d * q).sum(axis=1)
    check(
        np.min(dot) > 0
        and np.allclose(np.linalg.norm(d, axis=1), 1)
        and abs(dot.mean() - 2 / 3) < 0.004,
        "diffuse normal distribution",
    )
    return [
        "S1 internal coupling. Relative ppm of full facing hemisphere of unit radiance. No conversion to lux.",
        "All ten guides and 14 emitting component envelopes equally luminous. Zero external incident light.",
        "Same aperture outside both S1 options. This calculation follows only internally reflected light.",
        "Scenarios light / dark / extra dark. Diffuse reflection on frame, back and carrier = 60 / 10 / 2.5 percent.",
        "Shades and black bond = 8 / 8 / 2 percent, PCB = 32 percent, other solids = 42 percent.",
        "Window specular effective 2R/(1+R), coincident reflections, no walkoff. Treat the sensor package as a sink.",
        "The strip is outside the window. No internal return from strip or PC edges modelled separately.",
        "Use 8 interactions, offset 1 um. Fixed angular set. Three scatter seeds x 1048576 per assembly.",
        "Open = no C clips, one 262144-ray control per assembly, all 242 direct hits recovered. None on clipped assemblies.",
        "Cosine diffuse test passed. CSV depth 0 is direct. First and last are viewed from the detector.",
        "Each csv group repartitions the same contributions. Do not add groups together.",
    ]


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    import csv, io

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    lines = validate()
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        "board profile build rays seed group index paths light_ppm dark_ppm extra_dark_ppm".split()
    )
    with ProcessPoolExecutor(args.j) as pool:
        jobs = [
            pool.submit(measure, m, p) for m, p in product(("AK50E", "EF47E"), ("Daily", "Vault"))
        ]
        for job in jobs:
            rows, metrics = job.result()
            lines += metrics
            writer.writerows(rows)
    for ext, res in [("csv", stream.getvalue()), ("txt", "\n".join(lines) + "\n")]:
        file = OUT / ("cavity." + ext)
        if args.check:
            check(file.read_text("utf8") == res, "stale " + file.name)
        else:
            file.write_text(res, "utf8", newline="\n")
    print(
        "PASS assembly, emitter mapping, reactions, first-hit control and eight-bounce gate study."
    )
