"""FD2 case for the saved D2 layouts only. X=0 at PCB centre, +Y toward USB
in the functions; STEP contains coordinates X,-Y,+Z. Display on F at +Z.
"""
import os, sys
from pathlib import Path

os.environ["YAAR_HARDWARE_REV"] = "D2"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from form import *
import slim, flex
from guide import GUIDE

SWATCH.update(
    {
        "shell": "#243139",
        "well": "#19282E",
        "stand": "#415058",
        "guide": "#93DEE7",
        "strap": "#344C56",
        "plus": "#DE5125",
        "negative": "#273139",
        "sense1": "#F1B343",
        "sense2": "#57AAAB",
        "bar": "#758C93",
        "shim": "#ECDAC1",
        "binder": "#D08520",
        "canvas": "#F0ECE1",
        "poly": "#B3D2D9",
        "fold": "#D78139",
        "tail": "#273F5E",
        "seal": "#709294",
    }
)


class Side(Set):
    design = "FD2"
    ledge = -3.80
    depth = 5.80
    floor = -2.90
    key_y = 35.50
    # Measured over the actual actuator and carrier, max dimensions used for fits.
    actuator_y = 61.2
    bearing = 5.48
    bridge_top = 6.80
    foot_z = 5.39
    rear = 9.18
    ceiling = 7.55

    def __init__(self, model):
        self.model = model
        self.b = ReadBoard(model)
        self.w, self.h = self.b.w, self.b.h
        self.ca = self.h - slim.EXTRA
        self.a = self.w / 2
        self.refs = slim.component_map(model)
        self.ext = self.a + 5.65
        self.top = -10.65
        self.bottom = self.h + 2.6
        self.clips = [(k * (self.a - 3.90), -5.75) for k in (-1, 1)]
        self.seats = [(p.x - self.a, p.y) for p in self.b.holes if p.ref.startswith("H")]
        require(self.b.rev == "D2" and len(self.seats) == 4, "requires a D2 board")
        self.items = {}
        self.paths = {}
        self.bends = {}
        self.blanks = {}
        self.dy = 0
        self.log = []
        self.xs = self.a + 3.12
        self.side_mount = [(-self.xs, 57.5), (-self.xs, 67.5)]
        self.panel_mount = [(s * self.xs, y) for s in (-1, 1) for y in (4.65, 43.15)]
        # Cover rails have their own fasteners except at the four screen supports.
        self.fix = self.panel_mount + [
            (s * self.xs, y)
            for s in (-1, 1)
            for y in (23.0, 82.1 if self.ca == 100 else 76.0, self.h - 13.25)
        ]
        if self.ca > 100:
            self.fix.extend([(s * self.xs, 100.0) for s in (-1, 1)])
        self.mx = 5.55 - self.a
        self.glass = slim.display(model)
        self.pack = slim.pack(model)
        self.tail = flex.Tail()
        self.path = self.tail.path(self.glass[0] - self.a + self.glass[2] / 2)
        require(not flex.check(self.tail, self.path), "nominal screen seat")
        require(abs(self.path.center_y - self.glass[1]) < 1e-6, "FPC alignment")
        require(abs(self.b.pos["J3"][0] - self.a - 1.60 - self.tail.tip_x) < 1e-6, "J3 seated")
        require(abs(self.b.pos["J3"][1] - flex.SLOT_Y) < 1e-6, "J3 Y")
        self.apx = self.path.active
        self.spy = self.path.center_y
        self.emitter = []
        for i in range(1, 11):
            x, y, angle, side = self.b.pos[f"D{i}"]
            require(abs(abs(x - self.a) - self.a + 1) < 1e-7 and side == "B", "LED edge")
            self.emitter.append((-1 if x < self.a else 1, y))

    def keys(self):
        a, y = self.a, self.key_y
        return [
            mirrored(s, tool)
            for s in (-1, 1)
            for tool in (
                block(a - 0.05, a + 6.2, y - 2.68, y + 2.68, -0.34, 1.98),
                block(a + 1.65, a + 3.47, y - 4.18, y + 4.18, -0.38, 2.98),
            )
        ]

    def lighten(self, front):
        # Open toward the split line for powder evacuation. Rounded blind wells
        # leave both skins continuous. Preserve bearing shoulders and light wells.
        a = self.a
        cuts = []
        for s in (-1, 1):
            holes = self.fix + (self.side_mount if front else [])
            avoid = [(y - 2.47, y + 2.47) for x, y in holes if s * x > 0]
            if front:
                avoid.extend((y - 3.55, y + 3.55) for k, y in self.emitter if k == s)
                avoid.append((self.key_y - 5.31, self.key_y + 5.31))
                low, high = -3.6, self.ca + 0.82
                x0, x1, z0, z1 = 1.81, 4.61, -8.46, 0.12
            else:
                avoid.extend(((0.40, 8.95), (self.key_y - 6.0, 47.04)))
                if s < 0:
                    avoid.append((53.24, 71.69))
                low, high = 1.0, self.h - 0.84
                x0, x1, z0, z1 = 1.85, 4.97, -0.12, 7.10
            # Width >=2.8, length <=14.0, bridges >=1.3.
            edge = low
            for lo, hi in sorted(avoid + [(high, high)]):
                end = min(high, lo)
                d = end - edge
                if d >= 3.4:
                    from math import ceil

                    count = ceil(d / 14.0)
                    h = (d - 1.35 * (count - 1)) / count
                    for k in range(count):
                        y = edge + k * (h + 1.35)
                        cuts.append(mirrored(s, block(a + x0, a + x1, y, y + h, z0, z1, 0.84)))
                edge = max(edge, hi)
        return cuts

    def plugs(self):
        return [block(-7.8, 7.8, self.h - 0.74, self.h + 10, -2.32, 5.78, 0.48)]

    def position(self, ref):
        x, y, ang, side = self.b.pos[ref]
        return x - self.a, y, ang, side

    def add_gap(self, text, value, minimum=0.0):
        require(value >= minimum - 1e-5, (text, value, "need", minimum))
        self.log.append(f"  {text}: {value:.4f} mm.")


def xz(profile, y0, y1):
    return (
        cq.Workplane("XZ", origin=(0, -y0, 0))
        .polyline(list(profile))
        .close()
        .extrude(y1 - y0)
        .val()
    )


def yz(profile, x0, x1):
    return (
        cq.Workplane("YZ", origin=(x0, 0, 0))
        .polyline([(-y, z) for y, z in profile])
        .close()
        .extrude(x1 - x0)
        .val()
    )


def circuit(u):
    b, a, h = u.b, u.a, u.h
    holes = []
    for p in b.holes:
        x, y = p.x - a, p.y
        w, d = p.dr
        if w == d:
            holes.append(rod(x, y, w, -2, 0.3))
        else:
            holes.append(box(x, y, w, d, -2, 0.3, w / 2 - 0.001))
    u.add("PCB", "board", "pcb", remove(block(-a, a, 0, h, -1.2, 0, 3), *holes))
    for ref, c in u.refs.items():
        if ref.startswith("TP") or ref == "J4":
            continue
        x, y, angle, side = u.position(ref)
        if ref == "J2":
            y -= 0.45
        w, d, t = c.body
        if angle % 180:
            w, d = d, w
        z0, z1 = (0.0, t) if side == "F" else (-1.20 - t, -1.20)
        mat = {"J": "jst", "C": "tape", "R": "black", "F": "coating"}.get(ref[0], "ic")
        if ref in ("U1", "J1", "L1", "L2"):
            mat = "metal"
        if side == "B" and ref.startswith("D"):
            mat = "light"
        g = box(x, y, w, d, z0, z1, min(0.12, w / 6, d / 6))
        if ref == "J1":
            g = remove(g, box(x, h - 0.8, 8.32, 3.50, 0.42, 2.99, 0.48))
        elif ref == "J3":
            # Nominal fully mated bottom-contact slot. Section stop at 4.4 mm.
            g = remove(g, box(u.tail.tip_x + 2.35, y, 4.7, 12.64, 0.52, 0.90))
        elif ref.startswith("SW"):
            s = abs(x)
            housing = box(s + 0.03, y, 2.90, 3.50, 0, 1.35, 0.12)
            tip = block(s + 1.35, s + 2.10, y - 0.85, y + 0.85, 0.10, 1.20, 0.10)
            g = mirrored(x, join(housing, tip))
        u.add(ref, "board", mat, g)
    # Graphics are intentionally absent in mechanical clashes and STEP.
    pads = []
    for p in b.lands.values():
        x = p.x - a
        lo, hi = (-1.207, -1.20) if p.side == "B" else (0, 0.007)
        if p.shape == "circle":
            pad = rod(x, p.y, p.w, lo, hi)
        elif p.dr:
            pad = remove(
                box(x, p.y, p.w, p.h, lo, hi, 0.48), box(x, p.y, *p.dr, lo - 0.1, hi + 0.1, 0.299)
            )
        else:
            pad = box(x, p.y, p.w, p.h, lo, hi)
        pads.append(pad)
    u.add("Lands", "graphics", "gold", many(pads))
    for i, (x, y) in enumerate(u.seats):
        u.add("BoardFix" + str(i + 1), "mount", "screw", screw(x, y, 1.6, -3.0, 0, 3.3, 1.18))
    x, y, _, _ = u.position("J2")
    u.add("J2Mate", "loom", "jst", block(x - 2.5, x + 2.5, y - 4.45, y - 2.70, 0.15, 2.95, 0.12))
