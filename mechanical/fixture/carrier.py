"""PF1 nests, presolder tool and populated assembly with routable lead envelopes."""
from nest import *
from itertools import combinations
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from math import pi

TOP = STOPS + THICKNESS
# Locate and compress the telescoping pins while soldering; no populated DUT.
BUSH = 4.55
BLIND = 1.030
LONG = 13.50
LOW = 2.45
STEEL = "#AABAC4"
BRASS = "#E0BB68"
PEEK = "#D5C8AD"
ACCENT = "#F09847"
PALETTE = dict(
    front="#333941",
    rear="#213742",
    pogo=BRASS,
    head="#236B68",
    boss=PEEK,
    base=PEEK,
    stud=STEEL,
    nut="#454A54",
    wire="#CF8458",
    case="#E8DDC5",
    led="#EEF4ED",
)


def sleeve(x, y, d, inside, z0, z1):
    return rod(x, y, d, z0, z1).cut(rod(x, y, inside, z0 - 1, z1 + 1))


def guide(x, y, d, z0, z1):
    return rod(x, y, d, z0, z1 - 0.38).fuse(
        cq.Solid.makeCone(d / 2, d / 2 - 0.3, 0.38, (x, -y, z1 - 0.38))
    )


def badge(t):
    b = rect(0, 0, t.w, t.h, 0, DUT_T, 3)
    holes = []
    for p in t.board.holes:
        dx, dy = p.dr
        holes.append(
            rod(p.x, p.y, dx, -1, DUT_T + 1)
            if dx == dy
            else rect(
                p.x - dx / 2,
                p.y - dy / 2,
                p.x + dx / 2,
                p.y + dy / 2,
                -1,
                DUT_T + 1,
                dx / 2 - 0.001,
            )
        )
    return b.cut(*holes)


def pogo(p):
    x, y = p.x, p.y
    # Stepped bounding revolute profile, never used to machine the purchased pin.
    s = rod(x, y, 0.016 * 25.4, STOPS, STOPS + TAIL)
    for d, lo, hi in ((0.043, 0, 0.025), (0.042, 0.025, 0.053), (0.037, 0.053, 0.186)):
        s = s.fuse(rod(x, y, d * 25.4, STOPS - hi * 25.4, STOPS - lo * 25.4))
    stem = rod(x, y, HEAD, DUT_T + HEAD / 2, STOPS - BARREL)
    tip = cq.Solid.makeSphere(
        HEAD / 2, (x, -y, DUT_T + HEAD / 2), angleDegrees1=-90, angleDegrees2=0
    )
    return s.fuse(stem, tip).clean()


def solder(t):
    # Matched pilots have to see the same holes in the tool and in the head.
    w, h = t.w, t.h
    p = rect(0.10, 0.1, w - 0.10, h - 0.1, 0, BUSH, 2.7)
    voids = [rod(site.x, site.y, BLIND, DUT_T, BUSH + 1) for site in t.contacts.values()]
    voids.extend(rod(x, y, GUIDE, -1, BUSH + 1) for x, y in t.rods)
    voids.extend(rod(x, y, 2.25, -1, BUSH + 1) for x, y in t.short)
    out = p.cut(*voids)
    require(out.isValid() and len(out.Solids()) == 1, "assembly jig")
    return out


def hose(x, y, z, plan, od, sgn, dest):
    # One 90 degree bend in XY with a straight start section. y increases toward USB.
    a, r = plan
    p0 = (x, -y, z)
    p1 = (x, -y + a, z)
    p2 = (x + sgn * r, -y + a + r, z)
    pc = (x + sgn * r * (1 - 2**-0.5), -y + a + r * 2**-0.5, z)
    p3 = (dest, p2[1], z)
    wire = cq.Wire.assembleEdges(
        [cq.Edge.makeLine(p0, p1), cq.Edge.makeThreePointArc(p1, pc, p2), cq.Edge.makeLine(p2, p3)]
    )
    plane = cq.Plane(origin=p0, xDir=(1, 0, 0), normal=(0, 1, 0))
    return cq.Workplane(plane).circle(od / 2).sweep(wire).val()


def leads(t):
    # Test harness with 0.8 mm envelopes, backshell exits and paired haptic tails.
    w = t.w
    x, y, *_ = t.board.pos["J2"]
    out = {
        "J2_mated": rect(x - 2.50, y - 4.45, x + 2.5, y - 2.70, DUT_T + 0.15, DUT_T + 2.95, 0.10)
    }
    for i in range(1, 5):
        a = t.board.lands[f"J2.{i}"]
        out[f"J2_{i}"] = hose(a.x, y - 4.45, DUT_T + 1.55, (0.9, a.x - 3.25), 0.8, -1, -WIDTH - 4)
    # Fixtures must hold the wire shapes. J4 includes a vertical solder leg.
    for i in (1, 2):
        a = t.board.lands[f"J4.{i}"]
        side = 1 if REV == "C2" else -1
        xout = t.board.pos["J4"][0] + side * 3.55
        arm = hose(
            a.x,
            a.y,
            DUT_T + 1.35,
            (0.68, abs(xout - a.x)),
            0.64,
            side,
            w + WIDTH + 4 if side > 0 else -WIDTH - 4,
        )
        out[f"J4_{i}"] = arm.fuse(rod(a.x, a.y, 0.63, DUT_T, DUT_T + 1.35))
    return out


def bounds(s):
    bb = Bnd_Box()
    BRepBndLib.AddOptimal_s(s.wrapped, bb, False, False)
    return tuple(bb.Get())


def coarse(b1, b2):
    return math.sqrt(sum(max(b1[i] - b2[i + 3], b2[i] - b1[i + 3], 0.0) ** 2 for i in range(3)))


def rgb(code):
    return cq.Color(*[int(code[i : i + 2], 16) / 255 for i in (1, 3, 5)])


class Carrier:
    def __init__(self, t, mode):
        self.t = t
        self.mode = mode
        self.solids = {}
        self.colors = {}
        self.add("Base", "base", t.base())
        for i, (x, y) in enumerate(t.rods, 1):
            self.add(f"Pilot_{i}", "boss", guide(x, y, PILOT, -ZBASE + 0.3, LONG), ACCENT)
        for i, (x, y) in enumerate(t.short, 1):
            self.add(f"Short_{i}", "boss", guide(x, y, SHORT, -ZBASE + 0.3, LOW), ACCENT)
        for i, (x, y) in enumerate(t.stops, 1):
            self.add(f"End_{i}", "boss", guide(x, y, STOP, -ZBASE + 0.3, 4.3), ACCENT)
        for i, (x, y) in enumerate(t.posts, 1):
            start = -ZBASE + CB_DEPTH
            self.add(
                f"Stud_{i}",
                "stud",
                rod(x, y, 3, start, start + 20).fuse(rod(x, y, 5.5, start - 3, start)),
            )
            self.add(f"Spacer_{i}", "boss", sleeve(x, y, 8, 3.45, 0, STOPS))
            self.add(f"Washer_{i}", "stud", sleeve(x, y, 7, 3.2, TOP, TOP + 0.5))
            self.add(f"Nut_{i}", "nut", sleeve(x, y, 9.0, 3, TOP + 0.5, TOP + 6))
        self.add("Head", "head", lid(t))
        for i, p in t.contacts.items():
            if mode == "service" and i in DNP:
                continue
            self.add(f"Probe_{i}", "pogo", pogo(p), "#CF7763" if i in DNP else None)
        for k, c in t.cs.items():
            if k.startswith("R"):
                self.add("PF_" + k, "front", rect(*c.bounds(), TOP, TOP + c.body[2], 0.05))
        if mode != "solder":
            self.add("DUT", "front", badge(t), "#252F42")
            for side, pop in (("F", t.front), ("B", t.back)):
                for k, (p, h) in pop.items():
                    color = (
                        "led"
                        if k.startswith("D") and side == "B"
                        else (
                            "case"
                            if k in ("J2", "J3")
                            else "stud"
                            if k in ("U1", "J1")
                            else "front"
                        )
                    )
                    self.add(
                        "DUT_" + k,
                        color,
                        rect(*p.bounds, *((DUT_T, DUT_T + h) if side == "F" else (-h, 0)), 0.04),
                    )
            for k, v in leads(t).items():
                self.add(
                    "Harness_" + k,
                    "wire",
                    v,
                    "#BB5055"
                    if k in ("J2_1", "J4_1")
                    else "#293743"
                    if k in ("J2_4", "J4_2")
                    else "#6DB6C9"
                    if k == "J2_2"
                    else "#F3C14A"
                    if k == "J2_3"
                    else None,
                )
            # The isolation block and the nine solder tails are shown as a single housing
            # with square posts. Tail length and total height are clearance envelopes.
            x, y, *_ = t.lid.pos["J1"]
            self.add(
                "SWD_header",
                "nut",
                rect(x - 1.715, y - 3.175, x + 1.715, y + 3.175, TOP, TOP + 1.6, 0.12),
            )
            for k, z in t.swd.items():
                x, y = end(z)
                self.add(
                    f"SWD_post_{k}",
                    "pogo",
                    rect(x - 0.205, y - 0.205, x + 0.205, y + 0.205, TOP + 1.60, TOP + 4.65, 0),
                )
                self.add(
                    f"SWD_tail_{k}",
                    "pogo",
                    rect(x - 0.205, y - 0.205, x + 0.205, y + 0.205, TOP - 2.51, TOP, 0),
                )
        else:
            self.add("Square_tool", "boss", solder(t), "#9EABB2")

    def add(self, name, kind, solid, color=None):
        require(
            name not in self.solids
            and solid.isValid()
            and len(solid.Solids()) == 1
            and solid.Volume() > 0.0001,
            name,
        )
        self.solids[name] = solid
        self.colors[name] = color or PALETTE[kind]

    def scene(self):
        a = cq.Assembly(name=self.t.name + "_" + self.mode)
        for tag, s in self.solids.items():
            a.add(s, name=tag, color=rgb(self.colors[tag]))
        return a

    def audit(self):
        boxes = {k: bounds(s) for k, s in self.solids.items()}
        # AABB threshold is one-sided. Every close pair receives a solid intersection.
        # Include fitted pairs such as nuts and studs. Threads represented by smooth M3.
        count = 0
        collisions = []
        for i, j in combinations(self.solids, 2):
            if coarse(boxes[i], boxes[j]) > 1e-5:
                continue
            count += 1
            one, two = self.solids[i], self.solids[j]
            vol = one.intersect(two).Volume()
            if vol > 1e-6:
                collisions.append((i, j, round(vol, 5)))
        require(not collisions, ("clash", self.t.name, self.mode, len(collisions), collisions[:9]))
        n = len(self.solids)
        return f"{self.mode}: {n} solids, {n*(n-1)//2} pairs, {count} exact tests"
