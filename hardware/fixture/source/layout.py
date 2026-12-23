"""PF1 probe heads. Coordinates in mm as viewed from the operator's side.
Badge F up, probe barrels soldered on head B and pointing down. Never mirror X.
Run C2 and D2 imports in separate processes (the badge family is process-wide).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "hardware" / "fixture"
REPORT = ROOT / "verification" / "fixture"
sys.path.insert(0, str(ROOT / "hardware" / "source"))
from assembly import ReadBoard, require
from family import BOARDS, REV, component_map
from parts import Part, Pad
from cad import uid, num, xy, q, write, natural

VERSION = "PF1"
NETS = "unused +3V3 SWDIO GND SWDCLK RESET_N VBAT_SENSE SYS BAT PG_N T_OK NTC2 TS VBUS VLED PACK_OK_N LED_PG HAP_V".split()
LABELS = "x 3V3 DIO GND CLK RST ADC SYS BAT PG- T_OK NTC2 TS VBUS VLED PK- LG HAP".split()
PROBE = "Mill-Max 0985-0-15-20-71-14-11-0"
HEADER = "Samtec FTSH-105-01-L-D-007"
SWD = {1: "+3V3", 2: "DIO", 3: "GND", 4: "CLK", 5: "GND", 6: "", 8: "", 9: "", 10: "NRST"}
DNP = {6, 11, 12}
R = {
    1: 1000,
    5: 10000,
    6: 1000000,
    7: 1000,
    8: 1000,
    9: 100000,
    10: 100000,
    11: 1000000,
    12: 1000000,
    13: 1000,
    14: 1000,
    15: 100000,
    16: 100000,
    17: 1000,
    21: 220,
    22: 220,
    23: 330,
}
VALUES = {220: "220R", 330: "330R", 1000: "1K", 10000: "10K", 100000: "100K", 1000000: "1M"}
# Unit vector from pogo to readout, in the drawing plane.
DIR = {
    1: -1,
    5: -1,
    6: -1,
    7: -1,
    8: -1j,
    9: 1,
    10: -1,
    11: 1,
    12: -1,
    13: -1,
    14: -1,
    15: 1,
    16: 1,
    17: 1,
}
PITCH = 3.81
WIDTH = 22.0
THICKNESS = 2.00
DUT_T = 1.20
GAP = 5.58
STOPS = DUT_T + GAP
FREE = 0.247 * 25.4
BARREL = 0.186 * 25.4
TAIL = 0.103 * 25.4
DIAM = 0.043 * 25.4
HEAD = 0.019 * 25.4
POST_X = 15.0
GUIDE = 2.065
PILOT = 2.02
EAR = 8.0
BOLT = 3.45
TIPLINES = dict(P1="VTREF INPUT", P3="ONLY GROUND", P5="OPEN DRAIN")
HI = {f"P{n}" for n in DNP}


def th(num, x, y, d, dr, net, pin, form="circle"):
    return Pad(str(num), x, y, d, d, net, pin, drill=(dr, dr), shape=form)


def hole(i, x, y, dr, body):
    return Part(
        f"H{i}",
        "NPTH",
        "Unplated",
        f"MOUNT{int(dr*1000)}",
        "Mount",
        x,
        y,
        (body, body, 0),
        [Pad("", 0, 0, dr, dr, drill=(dr, dr), shape="circle")],
    )


def end(z):
    return round(z.real, 5), round(z.imag, 5)


class Head:
    def __init__(self, model):
        self.board = b = ReadBoard(model)
        self.parts = component_map(model)
        self.name = model + "-" + VERSION
        self.folder = BASE / self.name
        self.folder.mkdir(exist_ok=True)
        self.w, self.h = w, h = b.w, b.h
        self.swd = {}
        self.holes = sorted((p.x, p.y) for p in b.holes if p.w == p.h == 2.1)
        require(len(self.holes) == 4 and b.rev == REV, (model, self.holes, b.rev))
        self.posts = [
            (x, round(y, 3))
            for x in (-POST_X, w + POST_X)
            for y in (-1.5, h * 0.415, h - 22.5, h - 3.8)
        ]
        self.rods = self.holes[0], self.holes[-1]
        self.bushes = [hole(i + 1, x, y, GUIDE, 3.4) for i, (x, y) in enumerate(self.rods)]
        self.bushes.extend(hole(i + 3, x, y, BOLT, 8.4) for i, (x, y) in enumerate(self.posts))
        a = w / 2
        # Mill or route with a 2 mm or smaller cutter, interior vertices may leave R1.
        self.perim = [
            (-WIDTH, -EAR + 3),
            (-WIDTH + 3, -EAR),
            (a - 14, -EAR),
            (a - 14, 5.0),
            (a + 14, 5.0),
            (a + 14, -EAR),
            (w + WIDTH - 3, -EAR),
            (w + WIDTH, -EAR + 3),
            (w + WIDTH, h - 3),
            (w + WIDTH - 3, h),
            (a + 8, h),
            (a + 8, h - 6),
            (a - 8, h - 6),
            (a - 8, h),
            (-WIDTH + 3, h),
            (-WIDTH, h - 3),
        ]
        self.cs, self.contacts, self.traces, self.vias, self.readouts = {}, {}, [], [], {}
        self.silk = []
        for i in range(1, 18 if REV == "D2" else 17):
            item = b.lands[f"TP{i}.1"]
            require(
                item.side == "F"
                and item.net == NETS[i]
                and item.shape == "circle"
                and item.w == item.h
                and item.w >= 1.1,
                item,
            )
            self.contacts[i] = item
            self.tap(i, item)
        self.debug()

    def place(self, ref, value, mpn, pkg, where, body, pads, notes="", rot=0, side=0):
        require(ref not in self.cs, ref)
        self.cs[ref] = Part(ref, value, mpn, pkg, "PF1", *end(where), body, pads, side, rot, notes)

    def line(self, net, *path, side="F", width=0.26):
        for a, b in zip(path, path[1:]):
            if abs(a - b) > 1e-6:
                self.traces.append((net, side, width, end(a), end(b)))

    def silk_text(self, z, s, h=0.88, rot=0, side="F"):
        self.silk.append((*end(z), s, h, rot, side))

    def resistor(self, i, p, unit, n1, n2):
        ref = f"R{i}"
        v = VALUES[R[i]]
        self.place(
            ref,
            v,
            "Yageo RC0603FR-07" + v + "L",
            "R_0603",
            p,
            (1.6, 0.8, 0.8),
            [
                Pad(k + 1, x, 0, 0.90, 0.96, net)
                for k, (x, net) in enumerate([(-0.8, n1), (0.8, n2)])
            ],
            "1% " + ("probe damping" if i > 20 else "monitor protection"),
            rot={1: 0, -1: 180, 1j: 270, -1j: 90}[unit],
        )
        return p - 0.8 * unit, p + 0.8 * unit

    def tap(self, i, item):
        loc = complex(item.x, item.y)
        net = item.net
        ref = f"P{i}"
        self.place(
            ref,
            "0985-0",
            PROBE,
            "MM0985",
            loc,
            (DIAM, DIAM, FREE),
            [th(1, 0, 0, 1.32, 0.56, net, "TIP")],
            "DNP unless qualifying high impedance measurement"
            if i in DNP
            else TIPLINES.get(ref, "DUT TP" + str(i)),
            side=1,
        )
        self.silk_text(loc - 2.4 if i <= 5 else loc - 1.60j, ref, 0.82, side="B")
        if i not in DIR:
            return
        u = DIR[i]
        out = "M" + str(i)
        r1, r2 = self.resistor(i, loc + u * 2.65, u, net, out)
        pt = loc + u * 6.40
        ret = pt + (u if i != 9 else -1j) * PITCH
        self.readouts[i] = (end(pt), end(ret))
        self.place(
            f"TP{i}",
            "READ",
            "ENIG",
            "TP_PORT",
            pt,
            (2.1, 2.1, 0),
            [th(1, 0, 0, 2.1, 1.0, out, "READ", "rect")],
            "High impedance input only",
        )
        self.place(
            f"TG{i}",
            "GND",
            "ENIG",
            "TP_RETURN",
            ret,
            (2.1, 2.1, 0),
            [th(1, 0, 0, 2.1, 1.0, "GND", "REF")],
            "Signal return only",
        )
        self.line(net, loc, r1)
        self.line(out, r2, pt)
        name = f"{i} {LABELS[i]}" + ("*" if i in DNP else "")
        center = pt + (u * PITCH / 2 if i != 9 else 0)
        if u == -1j:
            self.silk_text(center + (5.1 if i == 8 else -5.8), name)
            self.silk_text(loc - 2.65j + (2.8 if i == 8 else -2.8), f"R{i}", 0.80)
        else:
            self.silk_text(center + (2.45j if i not in (10, 13, 15) else -2.45j), name)
            self.silk_text(loc + 2.65 * u + (-1.55j if i == 1 else 1.5j), f"R{i}", 0.80)

    def debug(self):
        # Samtec top view P1 lower left, P2 upper left, then rotate CW 90 deg.
        w, h = self.w, self.h
        center = w + 10 + 12.5j
        lands = []
        for k, net in SWD.items():
            a = (k - 1) // 2 * 1.27 - 2.54
            b = 0.635 if k % 2 else -0.635
            self.swd[k] = center + 1j * complex(a, b)
            lands.append(
                th(
                    k,
                    a,
                    b,
                    1.05,
                    0.71,
                    net,
                    {
                        1: "VTREF",
                        2: "DIO",
                        3: "GND",
                        4: "CLK",
                        5: "GND",
                        6: "NC6",
                        8: "NC8",
                        9: "NC9",
                        10: "NRST",
                    }[k],
                    "rect" if k == 1 else "circle",
                )
            )
        self.place(
            "J1",
            "CORTEX 9",
            HEADER,
            "FTSH_007",
            center,
            (6.35, 3.43, 4.6),
            lands,
            "Pin 7 absent / 9 open / VTref sense only",
            rot=270,
        )

        def pogo(i):
            p = self.contacts[i]
            return complex(p.x, p.y)

        v = self.swd[1]
        self.line("+3V3", pogo(1), v - (v.imag - pogo(1).imag) * (1 + 1j), v, width=0.38)
        for i, r, out, j, y in [(2, 21, "DIO", 2, 6.8), (4, 22, "CLK", 4, 18.5)]:
            q0 = self.swd[j]
            r1, r2 = self.resistor(r, w + 14.85 + q0.imag * 1j, -1, NETS[i], out)
            via = w + 18 + round(q0.imag, 1) * 1j
            a = w + 5 + pogo(i).imag * 1j
            b = w + 18 + y * 1j
            dy = y - a.imag
            self.line(NETS[i], pogo(i), a, a + abs(dy) + dy * 1j, b, via, side="B")
            self.vias.append((NETS[i], end(via)))
            self.line(NETS[i], via, via.real - abs(via.imag - r1.imag) + r1.imag * 1j, r1)
            self.line(out, r2, q0)
            self.silk_text(w + 14.85 + q0.imag * 1j + (-1.62j if i == 2 else 1.62j), f"R{r}", 0.80)
        r1, r2 = self.resistor(23, w + 3 + 17.35j, 1, "RESET_N", "NRST")
        self.line("RESET_N", pogo(5), pogo(5) + (17.35 - pogo(5).imag) * (1 + 1j), r1)
        self.line("NRST", r2, w + 10.635 + 17.35j, self.swd[10])
        self.silk_text(w + 3 + 19.15j, "R23", 0.80)
        self.silk_text(w + 7.3 + 9.96j, "1", 1.13)
        self.silk_text(w + 10 + 6.83j, "J1   SWD", 1.08)
        self.silk_text(w + 14 + 21.45j, "VTref IN", 1.13)
        self.silk_text(w + 10 + 24.2j, "9 OPEN  /  SHORT LEAD", 0.85)
        self.silk_text(w + 10 + 5.9j, "J1   KEY 7", 1.0, side="B")
        self.silk_text(w + 7.45 + 9.96j, "1", 1.18, side="B")
        for i in (2, 3, 4):
            self.silk_text(pogo(i) - 2.7, f"P{i}", 0.82)
        self.silk_text(pogo(1) + 2.9, "P1", 0.82)
        self.silk_text(pogo(5) + 2.85 - 0.75j, "P5", 0.82)
        self.silk_text(w / 2 + 27.4j, self.name, 2.72)
        self.silk_text(w / 2 + 32j, "YAAR   /   OPEN BENCH", 1.5)
        self.silk_text(w / 2 + 36j, "* FIT ONLY FOR Hi-Z", 1.10)
        self.silk_text(w / 2 + 39j, "SQ SENSE   /   ROUND GND", 1.03)
        self.silk_text(w / 2 + 26j, self.name, 2.5, side="B")
        self.silk_text(w / 2 + 31j, "PROBES TOWARD DUT F", 1.40, side="B")
        self.silk_text(-15 + 19j, "NO CELL", 1.18)
        self.silk_text(-15 + 22j, "J3 OFF", 1.13)
        self.silk_text(complex(-5, h - 4), "USB   >", 1.18)
        self.silk_text(complex(w + 5, h - 4), "<   USB", 1.18)
        self.silk_text(complex(1, -3.5), REV + "   ANT  >", 1.0)
        self.silk_text(complex(w - 1, -3.5), "<  ANT   " + REV, 1.0)
        self.silk_text(complex(w + 14, h - 37), "READ ONLY", 1.12)
        self.silk_text(complex(w + 14, h - 34), "NO SUPPLY", 1.0)
        self.silk_text(complex(-14, h - 34), "1 GOhm *", 1.15)
        self.silk_text(complex(-14, h - 31), "10 MOhm", 1.05)
        self.silk_text(complex(w - 7, 47), "MONITOR PAIRS", 1.06)
        self.silk_text(complex(w - 7, 51), "01   RAIL     05   RESET", 0.93)
        self.silk_text(complex(w - 7, 54), "09   PG-      10   T_OK", 0.93)
        self.silk_text(complex(w - 7, 57), "14   VLED    16   LED_PG", 0.93)
        self.silk_text(complex(w - 7, 60), "15   PACK_OK_N", 0.93)
        self.silk_text(complex(w - 7, 64), "VERIFY   P3   FIRST", 0.98)
        self.silk_text(complex(-14, 30), "01", 1.45)
        self.silk_text(complex(-14, 33), "SEAT", 1.04)
        self.silk_text(complex(w + 15, 30), "02", 1.45)
        self.silk_text(complex(w + 15, 33), "OHMS", 1.04)
