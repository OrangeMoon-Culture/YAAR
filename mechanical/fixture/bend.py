"""Spring loading envelope on PF1. All continuum FE inputs in mm, N, MPa."""
from contextlib import chdir
import argparse
import hashlib
import os
import json
import re
from jig import *
import numpy as np

sys.path.insert(0, str(ROOT / "mechanical" / "analysis"))
from mesh import write_case


def tetra(s, h, label):
    import gmsh

    # PF1 keeps the actual pilots, bores and vias. Do not spread the lead pitch onto the entire plane.
    s.exportStep(label + ".step")
    gmsh.initialize()
    try:
        for name, value in [
            ("General.Terminal", 0),
            ("General.NumThreads", 1),
            ("Mesh.MeshSizeExtendFromBoundary", 0),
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


DIR = ROOT / ".work" / "pf1" / "bend"
MIN_T = 1.92
E = 16000
NU = 0.16
DEFAULT = (2.90, 2.15, 1.55)
CASES = ("all", "normal", "cable")


def label(t, h):
    return t.name.replace("-", "_") + f"_{round(h*100):03d}"


def signature(t):
    files = [
        Path(__file__),
        HERE / "jig.py",
        ROOT / "mechanical/analysis/mesh.py",
        t.board.path,
        t.lid.path,
    ]
    return hashlib.sha256(
        b"\n".join(f.read_bytes().replace(b"\r\n", b"\n") for f in files)
    ).hexdigest()


def build(t, h, cases=CASES):
    name = label(t, h)
    nodes, el, tr, dv = tetra(lid(t, 0, MIN_T), h, name)
    x, y, z = nodes.T
    y = -y
    face = np.abs(z) < 1e-6
    face[0] = False

    def group(p, r, side=face):
        return np.flatnonzero(side & (np.hypot(x - p[0], y - p[1]) < r))

    # Restrict vertical motion at the 8 annular, preloaded standoff contacts.
    # One X and two Y constraints eliminate rigid translation and rotation.
    rings = [group(p, 3.20) for p in t.posts]
    require(min(map(len, rings)) >= 5, "not enough nodes on seat")
    fixed = np.concatenate(rings)
    bc = [(i, 3, 3) for i in fixed] + [(fixed[0], 1, 2), (rings[-1][-1], 2, 2)]
    tips = []
    for site in t.contacts.values():
        g = group((site.x, site.y), 0.55)
        require(len(g) >= 6, ("tip", site, g))
        tips.append(g)
    np.savez_compressed(
        name + ".npz",
        points=nodes[1:],
        tetra=len(el),
        dv=dv,
        key=signature(t),
        supports=fixed,
        **{f"P{i}": v for i, v in enumerate(tips, 1)},
    )
    for case in cases:
        loads = np.zeros(len(nodes))
        for i, g in enumerate(tips, 1):
            if case == "normal" and i in DNP:
                continue
            # Independent upper screening force, not a manufacturer limit.
            loads[g] += (0.59 if case == "normal" else 1.20) / len(g)
        if case == "cable":
            port = group((t.w + 10, 12.5), 3.25, z > MIN_T - 1e-6)
            require(len(port) > 6, "SWD cable")
            loads[port] += 3.0 / len(port)
        write_case(name + "_" + case, f"{E},{NU}", bc, (3, loads, 0), nodes, el)
        Path(name + "_" + case + ".N").write_text(str(loads.sum()), "ascii")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesh", type=float, nargs="+", default=DEFAULT)
    ap.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    ap.add_argument("--models", nargs="+", choices=BOARDS, default=list(BOARDS))
    opt = ap.parse_args()
    DIR.mkdir(exist_ok=True, parents=True)
    with chdir(DIR):
        for m in opt.models:
            t = Tool(m)
            for h in opt.mesh:
                build(t, h, opt.cases)


if __name__ == "__main__":
    main()
