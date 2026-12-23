"""Gmsh/CalculiX engineering screens for FE1. Linear displacements only."""
import hashlib, argparse
from contextlib import chdir
import numpy as np
from housing import *

sys.path.append(str(ROOT / "mechanical/analysis"))
from mesh import tetra, write_case

DIR = ROOT / ".work/fe1-static"
SIZES = {
    "back": [2.10, 1.55, 1.18],
    "motor": [0.98, 0.74, 0.56],
    "tray": [1.50, 1.10, 0.80],
    "Daily": [2.15, 1.62, 1.25],
    "Vault": [2.15, 1.62, 1.25],
    "Plain": [2.15],
    "Bare": [1.50],
}
CASES = {
    "back": ("lens", "cell", "side", "lead"),
    "motor": ("normal", "peel"),
    "Plain": ("touch", "centre"),
    "Bare": ("plate", "corner"),
    "tray": ("plate", "corner"),
    **{p: ("strap", "offset", "touch", "centre") for p in PROFILES},
}
SUPPORTS = {m: (("rim", "bolt") if m == "back" else ("bolt",)) for m in SIZES}
MODELS = tuple(BOARDS)


def source_hash(mode):
    # Invalidate only the affected families of meshes.
    folder = ROOT / "mechanical"
    files = [
        Path(__file__),
        folder / "analysis/mesh.py",
        folder / "source/form.py",
        ROOT / "hardware/source/daylight.py",
        HERE / "chassis.py",
        folder / "side/layout.py",
    ]
    if mode in (*PROFILES, "Plain") or mode == "back":
        files.extend([HERE / "front.py", HERE / "plunger.py", folder / "side/guide.py"])
    if mode == "back":
        files.append(HERE / "housing.py")
    if mode == "motor":
        files.append(HERE / "wiring.py")
    if mode in ("tray", "Bare"):
        files.append(folder / "side/reader.py")
    if mode in (*PROFILES, "tray"):
        files.append(HERE / "webs.py")
    return hashlib.sha256(
        b"\n".join(f.read_bytes().replace(b"\r\n", b"\n") for f in files)
    ).hexdigest()


def solids(model, mode):
    u = FrameSet(model, mode if mode in PROFILES else "Daily")
    if mode == "back":
        rear(u)
        a = u["Back"]
    elif mode in ("tray", "Bare"):
        populate(u, mode == "tray")
        a = u["Carrier"]
    elif mode == "motor":
        motor(u)
        a = u["HapticBracket"]
    else:
        frame(u, mode != "Plain")
        a = u["Frame"]
    require(a.isValid() and len(a.Solids()) == 1, "single positive body")
    return u, a


def label(model, mode, size):
    return f"{model}_{mode}_{round(size*100)}"


def cases():
    for model in MODELS:
        for mode, sizes in SIZES.items():
            for support in SUPPORTS[mode]:
                for case in CASES[mode]:
                    for size in sizes:
                        yield model, mode, size, support, case


def fixtures(u, mode, points, tr, how):
    nodes = points[tr]
    x, y, z = nodes.mean(1).T
    y = -y
    X, Y, Z = points.T
    Y = -Y
    areas = (
        np.linalg.norm(np.cross(nodes[:, 1] - nodes[:, 0], nodes[:, 2] - nodes[:, 0]), axis=1) / 2
    )

    def plane(i, p):
        return abs(nodes[:, :, i] - p).max(axis=1) < 1e-5

    def load(mask, axis, total):
        area = areas[mask].sum()
        require(area > 3.0, ("small force region", area))
        f = np.zeros(len(points))
        np.add.at(f, tr[mask, 3:], (areas[mask] * total / (3 * area))[:, None])
        require(abs(f.sum() - total) < 1e-7, "lumped forces")
        return axis, f, area

    def near(pts):
        return np.min([np.hypot(X - cx, Y - cy) for cx, cy in pts], axis=0)

    def fixed(pts, z, r):
        ids = np.flatnonzero((abs(Z - z) < 1e-5) & (near(pts) < r))
        require(len(ids) > 12 and ids.min() > 0, "clamp")
        return [(i, 1, 3) for i in ids]

    if mode in (*PROFILES, "Plain"):
        tree = fixed(u.fix, 0, 2.10)
        slot = plane(1, 8.125 - u.dy)
        base = plane(2, u.ledge)
        tx, ty = u.position("U14")[:2]
        return tree, dict(
            strap=load(slot, 2, 20.0),
            offset=load(slot & (x > 3), 2, 20.0),
            touch=load(base & (abs(x - tx) < 5) & (abs(y - ty) < 5), 3, 10.0),
            centre=load(base & (abs(x) < 5) & (abs(y - u.h / 2) < 5), 3, 10.0),
        )
    if mode in ("tray", "Bare"):
        tree = fixed(u.panel_mount, 4.45, 2.02)
        seat = plane(2, 4.45)
        return tree, dict(
            plate=load(seat & (abs(x + 7) < 10) & (abs(y - 23) < 11), 3, -0.50),
            corner=load(seat & (abs(x + 3) < 5) & (abs(y - 34) < 4), 3, -0.50),
        )
    if mode == "motor":
        tree = fixed(u.side_mount, u.fz, 2.02)
        coin = plane(2, u.bearing) & (np.hypot(x - u.mx, y - u.actuator_y) < 3.86)
        return tree, dict(normal=load(coin, 3, -1.0), peel=load(coin & (x > u.mx + 1), 3, 1.0))
    collars = (abs(Z - u.backseat) < 1e-5) & (near(u.fix) < 2.10)
    rail = (abs(X) > u.a + 0.90) & (abs(X) < u.a + 5.55) & (Y > 0) & (Y < u.h)
    ends = ((Y < -0.90) | (Y > u.h + 0.90)) & (abs(X) < u.a)
    rim = (abs(Z) < 1e-5) & (rail | ends)
    ids = np.flatnonzero(rim if how == "rim" else collars)
    require(len(ids) > 45 and np.ptp(X[ids]) > 50 and ids.min() > 0, "lid boundary")
    i, j = ids[np.argmin(X[ids])], ids[np.argmax(X[ids])]
    bc = [(k, 3, 3) for k in ids] + [(i, 1, 2), (j, 2, 2)]
    surf = plane(2, u.rear)
    P = lambda cx, cy: load(surf & (abs(x - cx) < 5) & (abs(y - cy) < 5), 3, -10.0)
    return bc, dict(
        lens=load(plane(2, 7.68), 3, -10.0),
        cell=P(0, u.pack[1]),
        side=P(u.mx, u.actuator_y),
        lead=P(11, u.h - 24.0),
    )


def prepare(model, mode, resolution):
    u, g = solids(model, mode)
    tag = source_hash(mode)
    for size in resolution:
        name = label(model, mode, size)
        points, el, tr, dv = tetra(g, size, name)
        np.savez_compressed(name + ".npz", nodes=points, tr=tr, el=el, dv=dv, source=tag)
        for support in SUPPORTS[mode]:
            bc, loads = fixtures(u, mode, points, tr, support)
            for case, load in loads.items():
                if case not in CASES[mode]:
                    continue
                write_case(f"{name}_{support}_{case}", "1500.,0.36", bc, load, points, el)
        require(tag == source_hash(mode), "input geometry changed during build")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=MODELS)
    ap.add_argument("--part", choices=SIZES)
    ap.add_argument("--coarse", action="store_true")
    ap.add_argument("--refine", action="store_true")
    args = ap.parse_args()
    DIR.mkdir(parents=True, exist_ok=True)
    with chdir(DIR):
        for model in MODELS if not args.model else [args.model]:
            for part in SIZES if not args.part else [args.part]:
                h = SIZES[part]
                prepare(model, part, h[:1] if args.coarse else h[1:] if args.refine else h)
