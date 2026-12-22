"""Dry structural checks for FA2. Dimensions mm. Loads N. Stress MPa."""
from pathlib import Path
from contextlib import chdir
import sys
import hashlib
import argparse
import os

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work" / "fem"
sys.path.insert(0, str(ROOT / "mechanical" / "source"))
from compact import Compact, face, rear, block, require
import numpy as np


def blank(model, mode):
    u = Compact(model)
    if mode == "back":
        rear(u)
        s = u["Back"]
    else:
        face(u)
        s = u["Frame"].intersect(block(-45, 45, -14, 14.6, -18, 2))
    require(s.isValid() and len(s.Solids()) == 1, "STEP source")
    return u, s


def tetra(s, h, label):
    import gmsh

    # The shell is read through STEP since that is also the shop's input.
    s.exportStep(label + ".step")
    gmsh.initialize()
    try:
        for name, value in [
            ("General.Terminal", 0),
            ("General.NumThreads", 1),
            ("Mesh.MeshSizeFromCurvature", 0),
            ("Mesh.MeshSizeMax", h),
            ("Mesh.MeshSizeMin", h * 0.65),
            ("Mesh.Optimize", 1),
            ("Mesh.SecondOrderLinear", 1),
        ]:
            gmsh.option.setNumber(name, value)
        mesh = gmsh.model.mesh
        gmsh.model.occ.importShapes(label + ".step")
        gmsh.model.occ.synchronize()
        require(len(gmsh.model.getEntities(3)) == 1, "meshing body")
        mesh.generate(3)
        mesh.setOrder(2)
        tags, p, _ = mesh.getNodes()
        nodes = np.empty((int(max(tags)) + 1, 3), float)
        nodes[0] = 0
        nodes[tags] = p.reshape(-1, 3)
        require(np.all(np.sort(tags) == np.arange(1, len(nodes))), "nonconsecutive nodes")
        require(
            mesh.getElementTypes(3).tolist() == [11] and mesh.getElementTypes(2).tolist() == [9],
            "element type",
        )
        el = mesh.getElementsByType(11)[1].reshape(-1, 10).astype(int)
        # Last two edge nodes in Gmsh are reversed relative to C3D10.
        el[:, [8, 9]] = el[:, [9, 8]]
        tr = mesh.getElementsByType(9)[1].reshape(-1, 6).astype(int)
    finally:
        gmsh.finalize()
    for cell, edges in (
        (el, [(0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)]),
        (tr, [(0, 1), (1, 2), (2, 0)]),
    ):
        for k, (a, b) in enumerate(edges, start=cell.shape[1] - len(edges)):
            err = nodes[cell[:, k]] - 0.5 * (nodes[cell[:, a]] + nodes[cell[:, b]])
            require(np.max(abs(err)) < 1e-6, ("edge node ordering", k, err.max()))
    d = nodes[el[:, 1:4]] - nodes[el[:, 0, None]]
    volumes = np.linalg.det(d) / 6
    require(
        volumes.min() > 1e-10 and abs(volumes.sum() / s.Volume() - 1) < 0.02,
        "determinant or volume",
    )
    return nodes, el, tr, volumes.sum() / s.Volume() - 1


def fixtures(u, m, n, t, support):
    p = n[t]
    centroid = p.mean(1)
    x, y, z = centroid.T
    y = -y
    X, Y, Z = n.T
    Y = -Y
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2

    def plane(ax, value):
        return np.max(abs(p[:, :, ax] - value), axis=1) < 1e-5

    def near(arr, a):
        return abs(arr - a) < 1e-5

    def load(face, direction, force):
        total = area[face].sum()
        require(total > 5, "no distributed force")
        ff = np.zeros(len(n))
        # Integral of a quadratic triangle's vertex functions is zero;
        # the three midside functions each integrate to A/3.
        np.add.at(ff, t[face, 3:], (area[face] * force / (3.0 * total))[:, None])
        require(abs(ff.sum() - force) < 1e-6, "total force")
        return (direction, ff, total)

    if m == "hanger":
        cut = near(Y, 14.60)
        bc = [(i, 1, 3) for i in np.flatnonzero(cut)]
        strip = plane(1, 8.125)
        return bc, {"strap": load(strip, 2, 20.0), "offset": load(strip & (x > 3), 2, 20.0)}
    dist = np.min([np.hypot(X - a, Y - b) for a, b in u.fix], axis=0)
    side = (abs(X) > u.a + 0.82) & (Y > 0) & (Y < u.h)
    ends = ((Y < -0.88) | (Y > u.h + 0.88)) & (abs(X) < u.a)
    rested = near(Z, 12.8) & (dist > 3.42) & (side | ends)
    if u.model == "EF47":
        # FA2 carrier's D-shaped socket under the additional pair of feet.
        rested &= ~((abs(Y - 83.2) < 3.42) & (abs(X) < 27.56))
    collars = near(Z, 12.5) & (dist < 2.25)
    on = rested if support == "rim" else collars
    ids = np.flatnonzero(on)
    require(len(ids) > 50, "supports")
    # Only suppress rigid x-y motion, leave transverse rotations free.
    left = ids[np.argmin(X[ids])]
    right = ids[np.argmax(X[ids])]
    bc = [(i, 3, 3) for i in ids] + [(left, 1, 2), (right, 2, 2)]
    lens = plane(2, 12.60)
    press = plane(2, 14.10) & (abs(x) < 5) & (abs(y - u.h + 17) < 5)
    return bc, {"lens": load(lens, 3, -10.0), "bag": load(press, 3, -10.0)}


def write_case(name, mat, bc, load, nodes, el):
    axis, forces, area = load
    lines = ["*HEADING", name, "*NODE,NSET=ALL"]
    lines.extend("%d,%.8f,%.8f,%.8f" % (i, *p) for i, p in enumerate(nodes[1:], 1))
    lines.append("*ELEMENT,TYPE=C3D10,ELSET=BODY")
    lines.extend(str(i) + "," + ",".join(map(str, cell)) for i, cell in enumerate(el, 1))
    lines.extend(
        [
            "*MATERIAL,NAME=PA",
            "*ELASTIC",
            mat,
            "*SOLID SECTION,ELSET=BODY,MATERIAL=PA",
            "*NSET,NSET=FIXED",
        ]
    )
    lines.extend(str(i) for i in sorted(set(row[0] for row in bc)))
    lines.append("*BOUNDARY")
    lines.extend("%d,%d,%d" % (i, a, b) for i, a, b in bc)
    lines.extend(["*STEP", "*STATIC", "*CLOAD"])
    lines.extend("%d,%d,%.11g" % (i, axis, forces[i]) for i in np.flatnonzero(forces))
    lines.extend(
        [
            "*NODE PRINT,NSET=ALL",
            "U",
            "*NODE PRINT,NSET=FIXED,TOTALS=ONLY",
            "RF",
            "*EL PRINT,ELSET=BODY",
            "S",
            "*END STEP",
        ]
    )
    Path(name + ".inp").write_text("\n".join(lines) + "\n", "ascii", newline="\n")
    print(
        name,
        "nodes",
        len(nodes) - 1,
        "elem",
        len(el),
        "support",
        len(bc),
        "area",
        round(area, 2),
        flush=True,
    )


STUDY = {"back": (1.90, 1.50, 1.15), "hanger": (1.55, 1.25, 0.98)}


def source_hash():
    files = [
        Path(__file__),
        *[ROOT / "mechanical" / "source" / f for f in ("compact.py", "form.py", "model.py")],
    ]
    return hashlib.sha256(
        b"\n".join(p.read_bytes().replace(b"\r\n", b"\n") for p in files)
    ).hexdigest()


def make(model, mode, h, support="rim"):
    u, s = blank(model, mode)
    label = f"{model}_{mode}_{round(100*h)}"
    nodes, el, tr, dv = tetra(s, h, label)
    mat = "1500.,0.36"
    np.savez_compressed(label + ".npz", nodes=nodes, el=el, tr=tr, dv=dv, source=source_hash())
    supports = ["rim", "bolt"] if mode == "back" else ["cut"]
    if support != "all":
        supports = [support]
    for how in supports:
        bc, loads = fixtures(u, mode, nodes, tr, how)
        for case, load in loads.items():
            name = f"{label}_{how}_{case}"
            write_case(name, mat, bc, load, nodes, el)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=["AK50", "EF47"], default="AK50")
    ap.add_argument("--mode", choices=["hanger", "back"], default="back")
    ap.add_argument("--size", type=float, default=2.20)
    ap.add_argument("--support", choices=["rim", "bolt"], default="rim")
    ap.add_argument("--study", action="store_true")
    args = ap.parse_args()
    WORK.mkdir(exist_ok=True, parents=True)
    with chdir(WORK):
        if args.study:
            for mode, sizes in STUDY.items():
                for h in sizes:
                    for model in ("AK50", "EF47"):
                        make(model, mode, h, "all")
        else:
            make(args.model, args.mode, args.size, args.support)
