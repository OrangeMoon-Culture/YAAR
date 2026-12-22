"""Read back mm STL files; sample nearly opposing walls with Embree."""
from pathlib import Path
import numpy as np
import trimesh
from trimesh.ray.ray_pyembree import RayMeshIntersector
from form import require


def inspect(path, shape, debug=False):
    mesh = trimesh.load_mesh(str(path))
    require(mesh.is_volume and mesh.is_watertight and mesh.is_winding_consistent, (path, "bad STL"))
    require(mesh.body_count == 1, (path, "separated parts"))
    require(
        abs(mesh.volume / shape.Volume() - 1) < 0.0025,
        (path, "volume difference", mesh.volume, shape.Volume()),
    )
    samples, faces = trimesh.sample.sample_surface(mesh, max(18000, int(mesh.area * 5)), seed=1122)
    xyz = np.vstack([mesh.triangles_center, samples])
    src = np.r_[np.arange(len(mesh.faces)), faces]
    ray = -mesh.face_normals[src]
    hit = RayMeshIntersector(mesh).intersects_first(xyz + 0.001 * ray, ray)
    ok = hit >= 0
    require(ok.mean() > 0.999, ("wall rays missed", path, ok.mean()))
    normals = mesh.face_normals[hit]
    cos = np.einsum("ij,ij->i", ray, normals)
    plane = mesh.triangles_center[hit] - xyz
    distance = np.einsum("ij,ij->i", plane, normals) / np.maximum(cos, 0.0001)
    valid = ok & (cos > 0.96) & (distance > 0.001)
    widths = np.where(valid, distance, np.inf)
    worst = np.argmin(widths)
    if debug:
        print(
            path.name,
            round(widths[worst], 4),
            np.sum(widths < 0.79),
            len(widths),
            "start",
            xyz[worst].round(2),
            "normal",
            ray[worst].round(3),
            "end",
            (xyz[worst] + widths[worst] * ray[worst]).round(2),
        )
    return widths[worst], valid.sum()


def write_stls(u, d, debug=False):
    d.mkdir(parents=True, exist_ok=True)
    widths = {}
    for name, part in u.items.items():
        if part.process not in ("PA12", "TPU"):
            continue
        file = d / (name + ".stl")
        s = u.blanks.get(name, part.shape)
        require(s.exportStl(str(file), 0.002, 0.08, relative=False), file)
        widths[name] = inspect(file, s, debug)
    return widths


if __name__ == "__main__":
    from model import Set, card_case, carrier, BOARDS, ROOT

    for m in BOARDS:
        u = Set(m)
        card_case(u)
        carrier(u)
        write_stls(u, ROOT / ".work" / "walls" / m, True)
