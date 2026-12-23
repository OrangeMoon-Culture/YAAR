"""FE1 case study. Two depths, one common back. Dimensions in mm.

In code x=0 at PCB centre, y=0 at antenna and +y toward USB.
STEP coordinates are (x,-y,z). +z points toward the e-paper.
"""
import os, sys
from dataclasses import replace
from pathlib import Path

os.environ["YAAR_HARDWARE_REV"] = "E1"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "source"), str(HERE.parent / "side")]
# Bind the CAD readers to E1 before importing the FD2 tooling primitives.
from form import *
from family import REV
import daylight, layout, flex, reader
from guide import Guide

os.environ["YAAR_HARDWARE_REV"] = "E1"
require(REV == "E1" and set(BOARDS) == set(daylight.BOARDS), "fresh E1 process required")

SWATCH.update({"rim": "#47575E", "baffle": "#172627", "signal": "#F6C887", "frosted": "#DCDADA"})
PROFILES = ("Daily", "Vault")


class FrameSet(layout.Side):
    design = "FE1"
    floor = -3.15
    ledge = -4.50
    # The optical socket through the split is part of the e-paper cover.
    ay = 20.55
    az = 1.95

    def __init__(self, model, profile):
        require(model in BOARDS and profile in PROFILES, "unknown frame")
        self.model, self.profile = model, profile
        self.daily = profile == "Daily"
        self.b = ReadBoard(model)
        self.w, self.h = BOARDS[model]
        self.ca = self.h
        a = self.a = self.w / 2
        h = self.h
        self.refs = component_map(model)
        self.ext = a + 5.65
        # Vault shifts a full acrylic upward to uncover the status strip.
        self.dy = 0.0 if self.daily else -12.50
        self.top = self.dy - 10.65
        self.bottom = h + (5.15 if self.daily else 2.60)
        self.clips = [(s * (a - 3.9), self.dy - 5.75) for s in (-1, 1)]
        self.seats = [(p.x - a, p.y) for p in self.b.holes if p.ref.startswith("H")]
        require(self.b.rev == "E1" and len(self.seats) == 4, "E1 board required")
        self.items, self.paths, self.bends, self.blanks = {}, {}, {}, {}
        self.log = []
        self.xs = a + 3.12
        self.side_mount = [(-self.xs, h - 26.75), (-self.xs, h - 18.5)]
        self.panel_mount = [(s * self.xs, y) for s in (-1, 1) for y in (4.65, 43.15)]
        self.fix = self.panel_mount + [
            (s * self.xs, y) for s in (-1, 1) for y in (0.5 * h + 8.0, h - 6.30)
        ]
        self.fix.extend([(self.xs, 23.0), (self.xs, h - 22.0)])
        if h > 110:
            self.fix.extend([(s * self.xs, 50.8) for s in (-1, 1)])
        self.mx = 4.90 - a
        self.actuator_y = h - 20
        self.glass = daylight.display(model)
        self.pack = daylight.pack(model)
        self.tail = flex.Tail()
        self.path = self.tail.path(self.glass[0] - a + self.glass[2] / 2)
        require(not flex.check(self.tail, self.path), "screen seat")
        require(abs(self.path.center_y - self.glass[1]) < 1e-6, "FPC alignment")
        require(abs(self.b.pos["J3"][0] - a - 1.60 - self.tail.tip_x) < 1e-6, "J3 depth")
        require(abs(self.b.pos["J3"][1] - flex.SLOT_Y) < 1e-6, "J3 Y")
        self.apx = self.path.active
        self.spy = self.path.center_y
        self.emitter = []
        for i in range(1, 11):
            x, y, ang, side = self.b.pos[f"D{i}"]
            require(abs(abs(x - a) - a + 1) < 1e-7 and side == "B", "APFA axis")
            self.emitter.append((-1 if x < a else 1, y))
        x, y, ang, side = self.b.pos["U15"]
        require((x, y, ang, side) == (1.80, self.ay, 0, "F"), "ambient aperture")
        self.depth = 0.60 if self.daily else 5.80
        self.rim = round(self.ledge - self.depth, 3)
        self.guide = Guide(tip=round(self.rim - 0.65, 3))
        self.pivlen = 6 if self.daily else 7
        self.bore_end = round(self.rim - 0.73 + self.pivlen + 1.00, 3)
        self.frame_bore = -4.50
        self.board_bore = -3.60
        self.backseat = 7.72
        self.backlen = 11
        self.coinlen = 9
        self.fz = 5.39

    def tab(self, z0, z1):
        return box(0, self.dy - 6.0, 19.6, 4.25, z0, z1, 2)


def populate(u, reinforced=True):
    # The slot, display and side switches match FD2. J2 changed orientation.
    layout.circuit(u)
    x, y, ang, side = u.position("J2")
    require(
        ang == 90 and side == "F" and abs(x + 4.0) < 1e-5 and abs(y - u.h + 27.4) < 1e-5,
        "J2 orientation",
    )
    w, d, t = u.refs["J2"].body
    for key in ("J2", "J2Mate"):
        del u.items[key]
    u.add("J2", "board", "jst", box(x + 0.45, y, d, w, 0, t, 0.12))
    u.add("J2Mate", "loom", "jst", block(x + 2.70, x + 4.45, y - 2.50, y + 2.50, 0.15, 2.95, 0.12))
    reader.display(u)
    # Common through-relief for the boost inductor across both PCB widths.
    tray = u.items["Carrier"]
    u.items["Carrier"] = replace(
        tray, shape=remove(tray.shape, block(-13.0, -4.50, 20.35, 27.25, 2.90, 4.70, 0.95))
    )
    if reinforced:
        from webs import bridge

        u.items["Carrier"] = replace(tray, shape=bridge(u, u["Carrier"]))


if __name__ == "__main__":
    from fit import collisions

    for m in BOARDS:
        u = FrameSet(m, "Daily")
        populate(u)
        print(m, u.seats, u.emitter, len(u.items), len(u.refs), u.guide.points, collisions(u))
