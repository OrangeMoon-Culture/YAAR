"""Shared solid primitives. Board centre is x=0. Input y increases towards USB.
The exported STEP uses +X right, +Y toward antenna, +Z toward the rear display.
All dimensions are in mm. The front of the acrylic is at negative Z.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from functools import cached_property
from math import hypot
import sys
import cadquery as cq
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hardware" / "source"))
from assembly import ReadBoard, require
from cad import component_map, BOARDS

SWATCH = {
    "nylon": "#23363D",
    "cap": "#DA5D30",
    "black": "#132127",
    "pcb": "#153D3C",
    "mask": "#14434A",
    "gold": "#D2A554",
    "metal": "#939D9F",
    "ic": "#1E292F",
    "jst": "#F1EBDE",
    "light": "#D5E7E2",
    "button": "#E37942",
    "tp": "#C8D8D8",
    "guide": "#6CC7C8",
    "card": "#145B66",
    "lid": "#2C464E",
    "epd": "#244066",
    "screen": "#E9EADA",
    "glass": "#9DE2F2",
    "cell": "#AEB9BE",
    "tape": "#D69739",
    "lead": "#973529",
    "cable": "#403A48",
    "marker": "#FFBC57",
    "coating": "#51676A",
    "screw": "#748B90",
}


def solid(obj):
    return obj.val() if isinstance(obj, cq.Workplane) else obj


def block(x0, x1, y0, y1, z0, z1, r=0):
    require(x1 > x0 and y1 > y0 and z1 > z0, (x0, x1, y0, y1, z0, z1))
    plane = cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0)
    if r > 0:
        require(2 * r < min(x1 - x0, y1 - y0), ("corner", r))
        plane = plane.edges("|Z").fillet(r)
    return plane.val().translate(((x0 + x1) / 2, -(y0 + y1) / 2, (z0 + z1) / 2))


def box(x, y, w, h, z0, z1, r=0):
    return block(x - w / 2, x + w / 2, y - h / 2, y + h / 2, z0, z1, r)


def rod(x, y, d, z0, z1):
    return cq.Solid.makeCylinder(d / 2, z1 - z0, (x, -y, z0))


def tube(x, y, d, bore, z0, z1):
    return rod(x, y, d, z0, z1).cut(rod(x, y, bore, z0 - 0.1, z1 + 0.1))


def join(*shapes):
    return shapes[0].fuse(*shapes[1:]).clean() if len(shapes) > 1 else shapes[0]


def remove(s, *cutters):
    return s.cut(*cutters).clean()


def many(items):
    return cq.Compound.makeCompound(list(items))


def cylinder_between(a, b, r):
    start = cq.Vector(a[0], -a[1], a[2])
    delta = cq.Vector(b[0], -b[1], b[2]) - start
    return cq.Solid.makeCylinder(r, delta.Length, start, delta.normalized())


def cable(points, r):
    seg = [cylinder_between(a, b, r) for a, b in zip(points, points[1:])]
    # Envelopes of flexible wire bundles. Spherical joints conservatively cover bends.
    return many(
        seg + [cq.Solid.makeSphere(r, (x, -y, z), angleDegrees1=-90) for x, y, z in points[1:-1]]
    )


def screw(x, y, d, start, end, head, ht, front=False):
    z0, z1 = (start - ht, start) if front else (end, end + ht)
    body = join(rod(x, y, d, start, end), rod(x, y, head, z0, z1))
    cut = (z0 - 0.1, z0 + 0.34) if front else (z1 - 0.34, z1 + 0.1)
    return remove(body, box(x, y, head * 0.70, 0.42, *cut))


def mirrored(x, part):
    return part if x > 0 else part.mirror("YZ")


def bounds(obj):
    # Do not inherit an approximate bounding box from previous STL meshing.
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(obj.wrapped, b, False, False)
    x0, y0, z0, x1, y1, z1 = b.Get()
    return x0, x1, -y1, -y0, z0, z1


@dataclass
class Item:
    name: str
    section: str
    material: str
    shape: cq.Shape
    process: str = "reference"
    alpha: float = 1.0

    @cached_property
    def limits(self):
        return bounds(self.shape)

    @property
    def color(self):
        return SWATCH[self.material]


class Set:
    def __init__(self, model):
        self.b = ReadBoard(model)
        self.model = model
        self.w, self.h = self.b.w, self.b.h
        self.a = self.w / 2
        self.ext = self.a + 5.20
        self.top = -11.5
        self.bottom = self.h + 6.3
        self.items = {}
        self.paths = {}
        self.bends = {}
        self.blanks = {}
        self.refs = component_map(model)
        self.clips = [(k * (self.a - 3.9), -5.75) for k in (-1, 1)]
        self.seats = [(p.x - self.a, p.y) for p in self.b.holes if p.ref.startswith("H")]
        self.fix = [(s * (self.a + 2.85), y) for s in (-1, 1) for y in (7, 51, self.h - 4.5)]
        self.dy = 5.0 if model == "EF47" else -0.65
        self.mx = 18.15 if model == "EF47" else 19.45
        self.panel = [(x, y + self.dy) for x in (-14, 14) for y in (12.5, 55.5)]
        require(self.b.rev == "C1" and len(self.seats) == 4, "rev C1 hardware required")

    def add(self, name, section, material, shape, process="reference", alpha=1.0):
        require(name not in self.items and material in SWATCH, name)
        self.items[name] = Item(name, section, material, shape, process, alpha)
        return shape

    def __getitem__(self, name):
        return self.items[name].shape

    def outside(self, z0, z1):
        return block(-self.ext, self.ext, self.top, self.bottom, z0, z1, 4.8)

    def tab(self, z0, z1):
        return box(0, -6, 19.6, 4.25, z0, z1, 2)

    def plugs(self):
        return [box(0, self.h + 3.7, 15.6, 8.9, -2.32, 5.78, 0.5)]

    def keys(self):
        m = self.a
        return [
            mirrored(s, tool)
            for s in (-1, 1)
            for tool in [
                block(m - 0.08, m + 5.7, 18.8, 24.2, -0.58, 1.98),
                block(m + 1.65, m + 3.47, 17.35, 25.65, -1.52, 2.92),
            ]
        ]


def swept(u, key, material, r, segments):
    """Circular bundle sweep, with tangent-matched Bézier or circular joins."""
    edges = []
    for curve in segments:
        p = [cq.Vector(x, -y, z) for x, y, z in curve]
        edge = (
            {
                2: lambda: cq.Edge.makeLine(*p),
                3: lambda: cq.Edge.makeThreePointArc(*p),
                4: lambda: cq.Edge.makeBezier(p),
            }
        )[len(p)]()
        if edges:
            require((edges[-1].endPoint() - edge.startPoint()).Length < 1e-7, key + " disconnected")
            require(edges[-1].tangentAt(1).dot(edge.tangentAt(0)) > 0.999999, key + " kink")
        edges.append(edge)
    path = cq.Wire.assembleEdges(edges)
    bend = max(max(e.curvatures([j / 100 for j in range(101)])) for e in edges)
    require(bend * r < 0.98, (key, "radius smaller than wire", 1 / bend))
    plane = cq.Plane(origin=path.startPoint(), normal=path.tangentAt(0))
    geom = cq.Workplane(plane).circle(r).sweep(path, isFrenet=False).val()
    require(geom.isValid() and len(geom.Solids()) == 1, (key, "sweep"))
    u.paths[key] = (path.Length(), r, 1 / bend)
    u.bends[key] = path
    u.add(key, "loom", material, geom)
