"""DC drop in routed traces and via barrels from actual KiCad segments.
The separate copper.py solver estimates plane contributions. No contact resistance
is assumed at pads. The screening foil and plating numbers need fab confirmation.
"""
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import csv
import math
from collections import defaultdict
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
import sexpdata
from family import BOARDS, REV, report as result_path, component_map
from verify import project, attr, ch, children, loc, require, ORIGIN
from board import ROUTING
from topology import grid, PLANES

# Deliberately below nominal copper thickness. Resistivity in ohm mm.
RHO = 1.724e-5 * (1 + 0.00393 * 40)
ETCH = 0.03
FOIL = (0.030, 0.015, 0.030)
PLATING = 0.018
BARREL = RHO * 1.20 / (math.pi * 0.25 * PLATING)
SHEET = ("plane",)
TEMP = 60


class Network:
    def __init__(self, model, pcb, net, *, split_planes=False):
        self.net = net
        self.parent = {}
        self.edges = {}
        self.length = 0
        self.vias = 0

        def join(a, b):
            x, y = self.root(a), self.root(b)
            if x != y:
                self.parent[y] = x

        def add(a, b, ohm):
            self.root(a)
            self.root(b)
            k = frozenset((a, b))
            self.edges[k] = min(self.edges.get(k, math.inf), ohm)

        def end(segment, k):
            return [grid(v - o) for v, o in zip(ch(segment, k)[1:3], ORIGIN)]

        for seg in children(pcb, "segment"):
            if attr(seg, "net") != net:
                continue
            z = ROUTING.index(attr(seg, "layer"))
            x, y = end(seg, "start")
            u, v = end(seg, "end")
            count = max(abs(x - u), abs(y - v))
            require(count and (x == u or y == v or abs(x - u) == abs(y - v)), "grid")
            length = math.hypot(u - x, v - y) * 0.10
            self.length += length
            width = float(attr(seg, "width")) - ETCH
            ohm = RHO * length / (width * FOIL[z] * count)
            a = (x, y, z)
            for i in range(1, count + 1):
                b = (x + (u - x) * i // count, y + (v - y) * i // count, z)
                add(a, b, ohm)
                a = b
        for via in children(pcb, "via"):
            if attr(via, "net") != net:
                continue
            self.vias += 1
            x, y = map(grid, loc(via))
            if net in PLANES:
                # Full barrel resistance to an ideal common plane from each routing layer.
                for z in range(3):
                    if split_planes:
                        self.root((x, y, z))
                    else:
                        add((x, y, z), SHEET, BARREL)
            else:
                add((x, y, 0), (x, y, 1), BARREL * (0.75 if REV in ("D2", "E1") else 0.65))
                add((x, y, 1), (x, y, 2), BARREL * (0.25 if REV in ("D2", "E1") else 0.35))
        pts = list(self.parent)
        for p in component_map(model).values():
            for pad in p.absolute():
                if pad.net != net:
                    continue
                name = p.ref + "." + pad.number
                for key in pts:
                    if key == SHEET:
                        continue
                    x, y, z = key
                    if not pad.drill and z != p.side * 2:
                        continue
                    if (
                        abs(0.1 * x - pad.x) < pad.w / 2 - 0.015
                        and abs(0.1 * y - pad.y) < pad.h / 2 - 0.015
                    ):
                        join(name, key)
                if pad.drill and net in PLANES:
                    if split_planes:
                        self.root(name)
                    else:
                        join(name, SHEET)
                require(name in self.parent, (model, net, name))
        require(len(self.edges) > 0, net)

    def root(self, k):
        self.parent.setdefault(k, k)
        while k != self.parent[k]:
            self.parent[k] = self.parent[self.parent[k]]
            k = self.parent[k]
        return k

    def simulate(self, sources, loads):
        # Sources tied together only for pads parallel inside the same component.
        # Solve with positive voltage = positive drop from a zero-volt reference.
        for k in [*sources, *loads]:
            require(k in self.parent, (self.net, k))
        fixed = {self.root(name) for name in sources}
        indices = {}
        for key in self.parent:
            point = self.root(key)
            if point not in fixed and point not in indices:
                indices[point] = len(indices)
        n = len(indices)
        rows, cols, vals = [], [], []
        rhs = np.zeros(n)
        branches = []
        for pair, ohm in self.edges.items():
            a, b = [self.root(k) for k in pair]
            if a == b:
                continue
            branches.append((indices.get(a), indices.get(b), ohm))
            for x, y in ((a, b), (b, a)):
                if x in fixed:
                    continue
                rows.append(indices[x])
                cols.append(indices[x])
                vals.append(1 / ohm)
                if y in fixed:
                    continue
                rows.append(indices[x])
                cols.append(indices[y])
                vals.append(-1 / ohm)
        for key, amps in loads.items():
            if self.root(key) not in fixed:
                rhs[indices[self.root(key)]] += amps
        matrix = coo_matrix((vals, (rows, cols)), shape=(n, n)).tocsr()
        voltage = spsolve(matrix, rhs)
        require(np.isfinite(voltage).all(), self.net + " has a disconnected branch")
        require(np.max(np.abs(matrix @ voltage - rhs)) < 1e-8, self.net + " residual")

        def read(i):
            return 0.0 if i is None else voltage[i]

        heat = sum((read(a) - read(b)) ** 2 / r for a, b, r in branches)
        require(abs(heat - np.dot(rhs, voltage)) < 1e-8, (self.net, "power mismatch"))
        return {k: float(read(indices.get(self.root(k)))) for k in loads}, heat


def report(board, table, log):
    pcb = sexpdata.loads((project(board) / (board + ".kicad_pcb")).read_text("utf8"))

    def sweep(net, src, loads, case, ceiling):
        result = Network(board, pcb, net)
        drops, heat = result.simulate(src.split(), loads)
        high = max(drops.values())
        require(0 <= high < ceiling, (board, case, high))
        for pin, v in drops.items():
            table.append(
                [
                    board,
                    case,
                    net,
                    src,
                    pin,
                    f"{1000*loads[pin]:.3f}",
                    f"{1000*v:.5f}",
                    f"{1000*heat:.6f}",
                    f"{result.length:.2f}",
                    result.vias,
                ]
            )
        return high

    pack = sweep("PACK+", "J2.1", {"F2.1": 0.70}, "battery", 0.020)
    bat = sweep("BAT", "F2.2", {"U2.2": 0.350, "U2.3": 0.350, "U10.3": 0.00004}, "battery", 0.055)
    ret = sweep("GND", "J2.4", {"U2.17": 0.70}, "return", 0.025)
    # JST SH: 40 mOhm after environmental tests. Model a short AWG28 harness
    # as 40 mOhm of additional wire and terminations per direction.
    harness = 0.040 + 0.040
    ntc = (ret / 0.70 + harness) * 0.223
    require(ntc < 0.030, "NTC return during charging")
    log.append(f"{board} / 700 mA copper to U2 plus return stubs {(pack+bat+ret)*1e3:.2f} mV")
    log.append(
        f"  J2 return at 223 mA incl. {harness*1e3:.0f} mOhm harness {ntc*1000:.2f} mV before plane"
    )
    # 4 mV extra for plane spread at 0.70 A. PTC R1max is at 20 C only.
    fixed_r = (pack + bat + ret + 0.004) / 0.70 + 0.180 + 2 * harness
    require(0.59 - fixed_r > 0.15, "not enough pack ESR margin")
    log.append(
        f"  ESR budget after stubs, planes, 180 mOhm F2 and wire pair: {(0.59-fixed_r)*1e3:.1f} mOhm for cell and protection"
    )
    usb = max(
        sweep("USB_IN", src, {"F1.1": 0.366}, "usb " + src, 0.040)
        for src in ["J1.2 J1.11", "J1.2", "J1.11"]
    )
    usb += sweep("VBUS", "F1.2", {"U2.13": 0.366}, "usb", 0.050)
    usb += max(
        sweep("GND", src, {"U2.8": 0.366}, "usb return " + src, 0.020) for src in ["J1.1", "J1.12"]
    )
    # 4.75 V on the board contacts, after cable drop. Reserve an extra 4 mV for planes.
    usb_pin = 4.75 - usb - 0.366 * 0.290 - 0.004
    require(usb_pin > 4.35, "charger undervoltage")
    log.append(
        f"  USB 366 mA worst single-pad round trip {1000*usb:.2f} mV, U2 IN {usb_pin:.3f} V incl. 0.290 Ohm F1 and 4 mV planes"
    )
    compact = REV in ("D2", "E1")
    actuator = "LRA" if compact else "ERM"
    sys = sweep(
        "SYS",
        "U2.10 U2.11",
        {"L1.1": 0.61, "U3.1": 0.23} if compact else {"L1.1": 0.61, "U8.1": 0.15, "U3.1": 0.08},
        "system",
        0.030,
    )
    sweep("SYS", "U2.10 U2.11", {"U5.5": 0.001}, "detector", 0.002)
    core = sweep("+3V3", "U3.5", {"U1.19": 0.03, "U7.1": 0.06, "Q3.2": 0.01}, "logic", 0.012)
    if compact:
        sweep("+3V3", "U3.5", {"U14.1": 0.10, "U1.19": 0.04}, "cue", 0.012)
        haptic = sweep("HAP_V", "U14.6", {"U8.10": 0.15}, "cue", 0.012)
        log.append(f"  U14 to U8 switched path at 150 mA {haptic*1000:.3f} mV excluding switch")
        motor = sweep("HPLUS", "U8.7", {"J4.1": 0.10}, "LRA", 0.010)
        motor += sweep("HMINUS", "J4.2", {"U8.9": 0.10}, "LRA", 0.010)
        epd = sweep("EPD_V", "U7.6", {"J3.16": 0.020, "L2.1": 0.24}, "panel", 0.035)
        gate = sweep("EPD_SW", "L2.2", {"Q5.3": 0.5}, "EPD pulse", 0.015)
        sense = sweep("RESE", "Q5.2", {"R48.1": 1.2, "J3.3": 0}, "EPD pulse", 0.015)
        pos = sweep("VGH", "D23.1", {"C37.1": 0.5}, "positive boost", 0.05)
        fly = sweep("EPD_SW", "C33.1", {"Q5.3": 1.2}, "transfer", 0.025)
        fly += sweep("PUMP", "D21.1", {"C33.2": 1.2}, "transfer", 0.025)
        fly += max(
            sweep("VGL", ref, {"D21.2": 1.2}, "transfer " + ref, 0.070)
            for ref in ("C35.1", "C42.1")
        )
        log.append(
            f"  Raw EPD switch and VGH copper at 500 mA {gate*1000:.2f} / {pos*1000:.2f} mV. At 1.2 A, sense {sense*1000:.2f} mV and flying-cap path {fly*1000:.2f} mV excl. ground."
        )
        channel = 0.0025
        order = (3, 4, 1)
    else:
        motor = sweep("VMOT", "U8.5", {"J4.1": 0.15}, "ERM", 0.015)
        motor += sweep("MOTOR_N", "J4.2", {"Q1.3": 0.15}, "ERM", 0.015)
        epd = sweep("EPD_V", "U7.6", {"J3.1": 0.06}, "panel", 0.012)
        channel = 0.0055
        order = (1, 4, 3)
    sw = sweep("SW", "L1.2", {"U9.7": 1.9}, "inductor pulse", 0.04)
    log.append(
        f"  SYS / core stub drops {sys*1e3:.2f} / {core*1e3:.2f} mV, {actuator} pair {motor*1e3:.2f} mV, paper {epd*1e3:.2f} mV"
    )
    log.append(f"  Switch node resistive drop at 1.9 A {sw*1e3:.2f} mV, ignores inductance")
    rail = sweep("VLED", "U9.2", {f"D{i}.2": 3 * channel for i in range(1, 11)}, "RGB white", 0.090)
    colour = max(
        sweep(f"L{i}" + letter, f"D{i+1}.{pin}", {f"U4.{i*3+j+1}": channel}, "RGB sinks", 0.005)
        for i in range(10)
        for j, (letter, pin) in enumerate(zip("RGB", order))
    )
    headroom = 4.53 - (3.5 if compact else 4) - 0.35 - rail - colour - 0.004
    require(headroom > 0.07, "RGB headroom")
    log.append(
        f"  RGB positive {rail*1e3:.2f} mV, cathode {colour*1e3:.2f} mV, sink margin {headroom*1000:.2f} mV"
    )


def main():
    table = [
        ["board", "test", "net", "source", "load", "mA", "mV", "net_heat_mW", "net_mm", "vias"]
    ]
    log = [
        f"Screen at {TEMP} C. Foil 30 / 15 um, width -30 um, plating 18 um, ideal pads.",
        "Plane impedances excluded from this model. Single-point ground is a screening approximation.",
    ]
    for board in BOARDS:
        report(board, table, log)
    log.append(
        f"PASS {len(table)-1} voltage taps. Require bench verification with actual harness and PTC temperature."
    )
    out = result_path("conduction.csv").parent
    with (out / "conduction.csv").open("w", encoding="utf8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(table)
    (out / "conduction.txt").write_text("\n".join(log) + "\n", encoding="utf8", newline="\n")
    print(*log, sep="\n")


if __name__ == "__main__":
    main()
