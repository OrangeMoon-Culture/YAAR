"""PF1 insulated nest and DUT support windows. One model fits one head."""
from jig import *
import math
import csv
from dataclasses import dataclass
from shapely import Polygon, Point, box, union_all
from shapely.affinity import translate, rotate, scale

ZBASE = 8.0
PORT = 7.50
WITHDRAW = 0.32
SHORT = 1.75
# Datum pins are slip matched to each set of boards and rechecked after bonding.
MAIN = 2.035
RELIEF = 1.78
STOP = 3.0
CB_DIAM = 6.70
CB_DEPTH = 3.60


def rect(x, y, x1, y1, z0, z1, r):
    a = prism([(x, y), (x1, y), (x1, y1), (x, y1)], z0, z1)
    if not r:
        return a
    return cq.Workplane(obj=a).edges("|Z").fillet(r).val()


@dataclass(frozen=True)
class Window:
    tag: str
    x: float
    y: float
    x1: float
    y1: float
    radius: float

    def zone(self):
        r = self.radius
        return box(self.x + r, self.y + r, self.x1 - r, self.y1 - r).buffer(r, quad_segs=32)

    def solid(self, z0=-ZBASE - 1, z1=1):
        return rect(self.x, self.y, self.x1, self.y1, z0, z1, self.radius)


def body(t, k):
    x, y, angle, s = t.board.pos[k]
    w, h, z = t.parts[k].body
    if angle % 180:
        w, h = h, w
    if k == "J2":
        y -= 0.45
    if k == "J3" and REV == "C2":
        y += 0.45
    return box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), z


def population(t, s):
    return {
        k: body(t, k)
        for k in t.parts
        if t.board.pos[k][3] == s and not k.startswith("TP") and k != "J4"
    }


class Nest(Tool):
    def __init__(self, model):
        super().__init__(model)
        w, h = self.w, self.h
        b = self.board
        self.stops = [(x, h + WITHDRAW + STOP / 2) for x in (9, w - 9)]
        self.short = [p for p in self.holes if p not in self.rods]
        self.windows = []
        for i in range(1, 11):
            ref = f"D{i}"
            x, y, _, _ = b.pos[ref]
            if REV == "C2":
                self.windows.append(Window(ref, x - 2.75, y - 2.5, x + 2.75, y + 2.5, 1.10))
            elif i != 3 or model != "EF47D":
                # Side emission in a through window. The illuminated outer wall
                # can be inspected below the jig. Not an intensity reference.
                l, r = (-5.5, 2.95) if x < w / 2 else (w - 2.95, w + 5.5)
                self.windows.append(Window(ref, l, y - 2.75, r, y + 2.75, 1.1))
        for name, x in (("D19+D20", 9.5), ("D17+D18", w - 13)):
            self.windows.append(Window(name, x - 1.55, h - 8.25, x + 5.05, h - 3.75, 1.10))
        if REV == "D2":
            x = b.pos["C34"][0]
            self.windows.append(Window("C34-C41", x - 2.45, 11.30, x + 2.45, 29.75, 1.05))
            x, y, *_ = b.pos["U4"]
            self.windows.append(Window("U4", x - 6.75, y - 4.20, x + 6.75, y + 10.20, 5.45))
            self.windows.append(
                Window(
                    "U8" + ("+D3" if model == "EF47D" else ""),
                    -5.5 if model == "EF47D" else 1.22,
                    57.8,
                    16.0,
                    66.90,
                    1.10,
                )
            )
        self.windows.append(Window("J1", w / 2 - PORT, h - 8.3, w / 2 + PORT, h + 8, 1.25))
        a = WIDTH
        self.outer = [
            (-a, -7),
            (-a + 3, -10),
            (w + a - 3, -10),
            (w + a, -7),
            (w + a, h + 2),
            (w + a - 3, h + 5),
            (-a + 3, h + 5),
            (-a, h + 2),
        ]
        self.bores = [(x, y, MAIN) for x, y in self.rods] + [(x, y, RELIEF) for x, y in self.short]
        self.bores += [(x, y, 3.5) for x, y in self.posts] + [(x, y, 3.03) for x, y in self.stops]
        self.partition = union_all([z.zone() for z in self.windows])
        self.nest = Polygon(self.outer).difference(self.partition)
        self.badge = box(3, 3, w - 3, h - 3).buffer(3, quad_segs=48)
        self.support = self.nest.intersection(self.badge).difference(
            union_all([Point(x, y).buffer(1.20) for x, y in self.holes])
        )
        self.front, self.back = [population(self, k) for k in ("F", "B")]

    def base(self):
        tools = [z.solid() for z in self.windows]
        tools.extend(rod(x, y, d, -ZBASE - 1, 1) for x, y, d in self.bores)
        tools.extend(rod(x,y,CB_DIAM,-ZBASE-1,-ZBASE+CB_DEPTH) for x,y in self.posts)
        s = prism(self.outer, -ZBASE, 0).cut(*tools)
        require(
            s.isValid()
            and len(s.Solids()) == 1
            and abs(
                s.Volume()+len(self.posts)*CB_DEPTH*math.pi/4*(CB_DIAM**2-3.50**2)
                - (self.nest.area - sum(math.pi * d * d / 4 for x, y, d in self.bores)) * ZBASE
            )
            < 2,
            "nest CAD",
        )
        return s
