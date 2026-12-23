"""Tessellate the service jig, including true soldermask openings and silkscreen."""
from pathlib import Path
import sys, zipfile, io, json, tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mechanical" / "fixture"))
from carrier import *
import cam
import shapely as sh
import numpy as np


def mesh(p):
    v, f = p.tessellate(0.003, 0.14)
    return [[round(x, 5) for x in q.toTuple()] for q in v], f


def plane(geo, z):
    parts = sh.get_parts(geo.simplify(0.01, preserve_topology=True))
    tris = sh.get_parts(sh.constrained_delaunay_triangles(parts))
    coords = sh.get_coordinates(tris).reshape(-1, 4, 2)[:, :3]
    xyz = np.column_stack((coords.reshape(-1, 2) * [1, -1], np.full(len(tris) * 3, z)))
    return xyz.round(5).tolist(), np.arange(len(xyz)).reshape(-1, 3).tolist()


def plots(d):
    for head in (True, False):
        m = d.name if head else d.board.model
        rev = "PF1" if head else REV
        if head:
            fab = zipfile.ZipFile(BASE / "cam" / (m + ".zip"))
            holes = sh.union_all([Point(x, y).buffer(r / 2, quad_segs=24) for x, y, r in d.drills])
        else:
            with zipfile.ZipFile(
                ROOT / "hardware" / "prototype" / (m + "-" + rev + ".zip")
            ) as pack:
                fab = zipfile.ZipFile(
                    io.BytesIO(pack.read(next(q for q in pack.namelist() if q.endswith(".zip"))))
                )
            holes = sh.union_all(
                [
                    cam.pad("C" if p.dr[0] == p.dr[1] else "O", *p.dr, p.x, p.y)
                    for p in d.board.holes
                ]
            )
        with fab, tempfile.TemporaryDirectory() as td:
            for side, face in (("F", "Top"), ("B", "Bot")):
                if not head and side == "B":
                    continue
                z = (TOP if head else DUT_T) + 0.009 if side == "F" else STOPS - 0.009

                def load(role, attr):
                    f = Path(td) / (m + "-" + side + "_" + role + ".gbr")
                    f.write_bytes(fab.read(f.name))
                    return cam.Plot(f, m, rev, attr + "," + face).solid()

                mask = load("Mask", "Soldermask")
                art = load("Silkscreen", "Legend")
                key = ("PF_" if head else "DUT_") + "CAM_" + side
                yield key + "_art", plane(art, z), "#F9F6E8"
                board = d.lid if head else d.board
                exposed = sh.union_all(
                    [p.outline() for p in board.lands.values() if p.side == side or p.dr]
                )
                yield key + "_cu", plane(exposed.intersection(mask).difference(holes), z), "#F7C765"


def save(m):
    t = Nest(m)
    s = Carrier(t, "service")
    out = {k: (*mesh(v), s.colors[k]) for k, v in s.solids.items()}
    for key, p, c in plots(t):
        out[key] = (*p, c)
    out["Locator"] = (*mesh(solder(t)), "#D7C9AB")
    dest = ROOT / ".work/mcad/PF1"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / (m + ".json")).write_text(
        json.dumps(dict(w=t.w, h=t.h, parts=out), separators=(",", ":")), "ascii"
    )
    print(m, len(out), sum(len(p[1]) for p in out.values()))


if __name__ == "__main__":
    for m in sys.argv[1:] or BOARDS:
        save(m)
