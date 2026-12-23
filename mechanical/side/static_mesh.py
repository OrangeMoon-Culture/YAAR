"""FD2 coarse-to-fine contact screening with the production CAD. No load rating."""
import hashlib, argparse
from contextlib import chdir
import numpy as np
from back import Side, ROOT, back, block, require, sys, Path
from face import face
from loom import actuator

sys.path.append(str(ROOT / "mechanical/analysis"))
from mesh import tetra, write_case

DIR = ROOT / ".work/fd2-fem"
SIZES = {"back": [2.1, 1.55, 1.18], "hanger": [1.52, 1.18, 0.94], "motor": [0.98, 0.74, 0.56]}
CASES = {
    "back": ("lens", "cell", "side"),
    "hanger": ("strap", "offset"),
    "motor": ("normal", "peel"),
}
SUPPORTS = {"back": ("bolt", "rim"), "hanger": ("cut",), "motor": ("bolt",)}
MODELS = ("AK50D", "EF47D")


def source_hash(mode):
    files = [
        Path(__file__),
        ROOT / "mechanical/analysis/mesh.py",
        ROOT / "mechanical/source/form.py",
        ROOT / "hardware/source/slim.py",
        *(
            Path(__file__).with_name(f + ".py")
            for f in (
                "layout",
                "guide",
                "flex",
                dict(back="back", hanger="face", motor="loom")[mode],
            )
        ),
    ]
    return hashlib.sha256(
        b"\n".join(p.read_bytes().replace(b"\r\n", b"\n") for p in files)
    ).hexdigest()


def solids(model, mode):
    u = Side(model)
    if mode == "back":
        back(u)
        a = u["Back"]
    elif mode == "hanger":
        face(u)
        a = u["Frame"].intersect(block(-43, 43, -12, 16.5, -16, 1))
    else:
        actuator(u)
        a = u["HapticBracket"]
    require(a.isValid() and len(a.Solids()) == 1, "solid for meshing")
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
        require(area > 3.0, ("empty force", area))
        f = np.zeros(len(points))
        np.add.at(f, tr[mask, 3:], (areas[mask] * total / (3 * area))[:, None])
        require(abs(f.sum() - total) < 1e-6, "force")
        return axis, f, area

    if mode == "hanger":
        ids = np.flatnonzero(abs(Y - 16.5) < 1e-5)
        require(len(ids) > 30, "hanger cut")
        top = plane(1, 8.125)
        return [(i, 1, 3) for i in ids], dict(
            strap=load(top, 2, 20.0), offset=load(top & (x > 3.0), 2, 20.0)
        )
    if mode == "motor":
        ds = np.min([np.hypot(X - cx, Y - cy) for cx, cy in u.side_mount], axis=0)
        ids = np.flatnonzero((abs(Z - u.foot_z) < 1e-5) & (ds < 2.02))
        require(len(ids) > 12, "motor head fixture")
        circles = plane(2, u.bearing) & (np.hypot(x - u.mx, y - u.actuator_y) < 3.86)
        return [(i, 1, 3) for i in ids], dict(
            normal=load(circles, 3, -1.0), peel=load(circles & (x > u.mx + 1), 3, 1.0)
        )
    ds = np.min([np.hypot(X - cx, Y - cy) for cx, cy in u.fix], axis=0)
    collars = (abs(Z - 7.72) < 1e-5) & (ds < 2.10)
    side = (abs(X) > u.a + 0.90) & (abs(X) < u.a + 5.55) & (Y > 0) & (Y < u.h)
    ends = ((Y < -0.90) | (Y > u.h + 0.90)) & (abs(X) < u.a)
    rim = (abs(Z) < 1e-5) & (side | ends)
    ids = np.flatnonzero(rim if how == "rim" else collars)
    require(len(ids) > 45 and np.ptp(X[ids]) > 50, "lid boundary")
    i = ids[np.argmin(X[ids])]
    j = ids[np.argmax(X[ids])]
    bc = [(k, 3, 3) for k in ids] + [(i, 1, 2), (j, 2, 2)]
    lens = plane(2, 7.68)
    surface = plane(2, u.rear)
    cell = surface & (abs(x - 5.0) < 5.0) & (abs(y - u.pack[1]) < 5.0)
    side = surface & (abs(x - u.mx) < 5.0) & (abs(y - u.actuator_y) < 5.0)
    return bc, dict(lens=load(lens, 3, -10.0), cell=load(cell, 3, -10.0), side=load(side, 3, -10.0))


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
