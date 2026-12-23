"""Solve actual copper zones, via barrels and routed stubs in the same DC network.

Use beside copper.py (independent plane tests) and conduction.py (ideal planes).
Here each return via connects to all dedicated inner ground layers. All scenarios are
engineering screens. They do not include battery chemistry, plane inductance or AC.
"""
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
import csv
import math
import argparse

import numpy as np
from scipy import ndimage, sparse
import pyamg
import sexpdata
from family import REV, report, ROOT, BOARDS, component_map
from verify import project, children, attr, loc, require
from conduction import Network, RHO, FOIL, PLATING
from board import LAYERS, ROUTING, GAPS, FOILS
from topology import grid as quantize
from copper import copper, grid as raster

# Copper centre locations in the nominal stack. For the barrel screen expand
# their end-to-end span to the entire 1.20 mm. Exclude optional ground fill
# on the D2 signal layer from the credited return path.
Z = [0.0]
for i, gap in enumerate(GAPS):
    Z.append(round(Z[-1] + gap + (FOILS[i] + FOILS[i + 1]) / 2, 7))
PLANES = {"GND": (1, 4, 6) if REV in ("D2", "E1") else (1, 4), "SYS": (2,), "+3V3": (3,)}
ROUTE = {LAYERS.index(z): k for k, z in enumerate(ROUTING)}
PANEL_RETURN = "J3.17" if REV in ("D2", "E1") else "J3.2"
MOTOR_RETURN = "U8.8" if REV in ("D2", "E1") else "Q1.2"
MOTOR_SUPPLY = "U14.1" if REV in ("D2", "E1") else "U8.1"
SCENARIOS = {
    "GND": [
        ("pack", "J2.4", {"U2.17": 0.7}),
        (
            "charge-left",
            "J1.1",
            {
                "J2.4": 0.223,
                "U2.8": 0.005,
                "U1.21": 0.080,
                "U4.47": 0.010,
                PANEL_RETURN: 0.048,
                "U5.2": 0,
                "U12.1": 0,
                "U13.1": 0,
                "R28.2": 0,
                "U3.2": 0,
            },
        ),
        (
            "charge-right",
            "J1.12",
            {
                "J2.4": 0.223,
                "U2.8": 0.005,
                "U1.21": 0.080,
                "U4.47": 0.010,
                PANEL_RETURN: 0.048,
                "U5.2": 0,
                "U12.1": 0,
                "U13.1": 0,
                "R28.2": 0,
                "U3.2": 0,
            },
        ),
        ("usb-left", "J1.1", {"U2.8": 0.366}),
        ("usb-right", "J1.12", {"U2.8": 0.366}),
        (
            "cold",
            "J2.4",
            {"U9.9": 0.61, "U1.21": 0.040, "U4.47": 0.015, "U5.2": 0, "U2.8": 0, "R28.2": 0},
        ),
        ("white", "J2.4", {"U4.47": 0.175, "U9.9": 0.210, "U1.21": 0.040}),
        ("paper", "J2.4", {PANEL_RETURN: 0.060, "U1.21": 0.030, "U5.2": 0.010}),
        ("stack", "U2.17", {"U9.9": 0.610, MOTOR_RETURN: 0.150, "U1.21": 0.080}),
    ],
    "SYS": [
        ("detect", "U2.10", {"U5.5": 0.001, "U3.1": 0.100, "U4.40": 0.015}),
        ("cold", "U2.10", {"L1.1": 0.610, "U3.1": 0.040, "U4.40": 0.015}),
        ("white", "U2.10", {"L1.1": 0.375, "U4.40": 0.010, "U3.1": 0.040}),
        (
            "stack",
            "U2.10",
            {"L1.1": 0.610, "U3.1": 0.230}
            if REV in ("D2", "E1")
            else {"L1.1": 0.610, MOTOR_SUPPLY: 0.150, "U3.1": 0.080},
        ),
    ],
    "+3V3": [
        ("interlock", "U3.5", {"U12.3": 0, "U13.3": 0, "Q3.2": 0.01, "U1.19": 0.03, "U7.1": 0.06}),
        ("paper", "U3.5", {"U1.19": 0.030, "U7.1": 0.060, "Q3.2": 0.010}),
    ],
}


if REV in ("D2", "E1"):
    SCENARIOS["GND"] += [
        ("epd-pulse", "J2.4", {"R48.2": 0.24, "J3.17": 0.02, "U1.21": 0.03, "U5.2": 0.01}),
        ("pump-return", "R48.2", {"C35.2": 1.2, "J3.17": 0}),
        ("pump-local", "R48.2", {"C42.2": 1.2, "J3.17": 0}),
        ("lra", "J2.4", {"U8.8": 0.10, "U1.21": 0.04}),
    ]
    SCENARIOS["SYS"] += [
        ("epd-pulse", "U2.10", {"U3.1": 0.30}),
        ("lra", "U2.10", {"U3.1": 0.14}),
    ]
    SCENARIOS["+3V3"].append(("lra", "U3.5", {"U14.1": 0.10, "U1.19": 0.04}))
    SCENARIOS["+3V3"].append(("stack", "U3.5", {"U14.1": 0.15, "U1.19": 0.08}))
    SCENARIOS["+3V3"].append(("epd-pulse", "U3.5", {"U1.19": 0.03, "U7.1": 0.26, "Q3.2": 0.01}))


if REV == "E1":
    # ACK while the host is holding SCL low. Stress each pull-up at 3 mA
    # (higher than the static 1k5 current), ALS at 1 mA and core at 40 mA.
    SCENARIOS["+3V3"].append(
        ("als", "U3.5", {"U1.19": 0.040, "U15.2": 0.001, "R2.2": 0.003, "R3.2": 0.003})
    )
    SCENARIOS["GND"].append(
        ("als", "J2.4", {"U1.21": 0.043, "U15.3": 0.004, "U3.2": 0})
    )
    # Observe the sensor during other operations without crediting the
    # optional ground pour on In5 as a parallel return.
    for label, _, loads in SCENARIOS["GND"]:
        if label in ("cold", "white", "epd-pulse", "lra", "stack"):
            loads.update({"U15.3": 0, "U3.2": 0})
    for label, _, loads in SCENARIOS["+3V3"]:
        loads.setdefault("U15.2", 0)


def bar_resistance(low, high, diameter):
    return RHO * (Z[high] - Z[low]) / Z[-1] * 1.20 / (math.pi * diameter * PLATING)


class Mesh:
    def __init__(self, model, board, net):
        self.model = model
        self.net = net
        trace = Network(model, board, net, split_planes=True)
        self.flows = []
        self.surfaces = {}
        self.nodes = {}
        self.fixed = {}

        def node(key):
            if key not in self.nodes:
                self.nodes[key] = len(self.nodes)
            return self.nodes[key]

        self.contacts = {z: [] for z in PLANES[net]}

        # At a nominal via the drill lies within a disk of radius 0.125 mm.
        # Use a single contact node per layer over the drill and a narrow rim.
        def insert(x, y, width, height, pad=None):
            previous = None
            for z in sorted(set(PLANES[net]) | set(ROUTE)):
                if pad:
                    if z not in PLANES[net] and z not in [0, len(LAYERS) - 1]:
                        continue
                    key = ("slot", x, y, z) if z else trace.root(pad)
                elif z in ROUTE:
                    key = trace.root((quantize(x), quantize(y), ROUTE[z]))
                else:
                    key = ("via", x, y, z)
                idx = node(key)
                if z in PLANES[net]:
                    self.contacts[z].append((x, y, width, height, idx))
                if previous is not None:
                    lo, p = previous
                    self.flows.append((p, idx, bar_resistance(lo, z, min(width, height))))
                previous = z, idx

        for c in component_map(model).values():
            for p in c.absolute():
                if p.net != net:
                    continue
                key = c.ref + "." + p.number
                self.fixed[key] = node(trace.root(key))
                if p.drill:
                    insert(p.x, p.y, *p.drill, pad=key)
        for pair, res in trace.edges.items():
            a, b = map(trace.root, pair)
            if a != b:
                self.flows.append((node(a), node(b), res))
        vias = []
        for v in children(board, "via"):
            if attr(v, "net") != net:
                continue
            x, y = loc(v)
            size = float(attr(v, "drill"))
            require(abs(size - 0.25) < 1e-6, "update barrel model for a new drill")
            insert(x, y, size, size)
            vias.append((x, y))
        for z in PLANES[net]:
            name, geo, taps = copper(model, board, "In" + str(z) + ".Cu")
            require(name == net and taps == vias, "net/layer mismatch")
            self.surfaces[z] = geo
        if net == "+3V3":
            # Do not double-count tracks already merged into the driven zone.
            require(
                not any(
                    attr(t, "net") == net and attr(t, "layer") == "In3.Cu"
                    for t in children(board, "segment")
                ),
                "zone track",
            )
        # Parallel output pins are deliberately NOT shorted by the plane solver:
        # model all of the SYS current through just one lead of the power-path IC.
        self.ref = self.fixed[SCENARIOS[net][0][1]]

    def sheet(self, z, pitch, start):
        active = raster(self.surfaces[z], self.model, pitch)
        labels, _ = ndimage.label(active)
        biggest = np.bincount(labels.ravel())[1:].argmax() + 1
        active = labels == biggest
        indices = np.full(active.shape, -1, dtype=np.int32)
        for x, y, w, h, idx in self.contacts[z]:
            r = min(w, h) * 0.5
            rx, ry = w * 0.5 - r, h * 0.5 - r
            iy, ix = round(y / pitch), round(x / pitch)
            k = math.ceil(max(w, h) / pitch) + 1
            rows = slice(max(0, iy - k), iy + k + 1)
            cols = slice(max(0, ix - k), ix + k + 1)
            cells = indices[rows, cols]
            Y, X = np.ogrid[
                rows.start : rows.start + cells.shape[0], cols.start : cols.start + cells.shape[1]
            ]
            d2 = (
                np.maximum(0, abs(X * pitch - x) - rx) ** 2
                + np.maximum(0, abs(Y * pitch - y) - ry) ** 2
            )
            chosen = (d2 <= (r + 0.0225) ** 2) & active[rows, cols]
            require(chosen.any() and (cells[chosen] == -1).all(), ("open/overlap", z, x, y))
            cells[chosen] = idx
        free = active & (indices < 0)
        stop = start + int(free.sum())
        indices[free] = np.arange(start, stop, dtype=np.int32)
        parts = []
        for u, v in [(indices[:-1, :], indices[1:, :]), (indices[:, :-1], indices[:, 1:])]:
            keep = (u >= 0) & (v >= 0) & (u != v)
            parts.append((u[keep], v[keep]))
        return parts, stop

    def matrix(self, pitch):
        n = len(self.nodes)
        chunks = []
        for z in self.surfaces:
            sheet, n = self.sheet(z, pitch, n)
            chunks.extend(sheet)
        source, dest, ohms = zip(*self.flows)
        x = np.concatenate([np.array(source, dtype=np.int32)] + [p[0] for p in chunks])
        y = np.concatenate([np.array(dest, dtype=np.int32)] + [p[1] for p in chunks])
        del chunks, sheet
        conductance = np.full(x.size, FOIL[1] / RHO, dtype=float)
        conductance[: len(ohms)] = 1 / np.asarray(ohms)
        m = sparse.csr_matrix((conductance, (x, y)), shape=(n, n))
        del x, y, conductance
        m = m + m.T
        diagonal = np.asarray(m.sum(axis=1)).ravel()
        require((diagonal > 0).all(), "node without conductance")
        diagonal[self.ref] += 1e3  # arbitrary reference for the balanced injections
        a = (sparse.diags(diagonal) - m).tocsr()
        return a

    def solve(self, pitch):
        a = self.matrix(pitch)
        n = a.shape[0]
        print(self.model, self.net, pitch, n, "nodes", flush=True)
        solver = pyamg.ruge_stuben_solver(a)
        for label, supply, loads in SCENARIOS[self.net]:
            rhs = np.zeros(n)
            root = self.fixed[supply]
            for pin, amps in loads.items():
                rhs[self.fixed[pin]] += amps
            rhs[root] -= sum(loads.values())
            require(abs(sum(rhs[: len(self.nodes)])) < 1e-9, "unbalanced")
            voltage = solver.solve(rhs, tol=1e-9, maxiter=100, accel="cg")
            residual = np.linalg.norm(a @ voltage - rhs) / np.linalg.norm(rhs)
            require(np.isfinite(voltage).all() and residual < 1e-6, ("solver", residual))
            drops = {pin: (voltage[self.fixed[pin]] - voltage[root]) * 1000 for pin in loads}
            dissipation = sum(drops[pin] * i for pin, i in loads.items())
            require(abs(dissipation - 1000 * voltage.dot(a @ voltage)) < 1e-6, "power balance")
            require(
                min(drops.values()) >= -1e-6 and max(drops.values()) < 35, ("drop", label, drops)
            )
            print(" ", label, {k: round(float(v), 4) for k, v in drops.items()}, flush=True)
            for pin, drop in drops.items():
                yield label, pin, [
                    self.model,
                    self.net,
                    pitch,
                    n,
                    label,
                    supply,
                    pin,
                    round(loads[pin] * 1000),
                    round(drop, 5),
                    round(dissipation, 6),
                    f"{residual:.3g}",
                ]


def summary(fine):
    lines = [
        "Mixed grid DC screen. 60 C, 30/15 um outer/inner, 18 um through plating.",
        "Battery and USB via currents, shared return paths and both GND layers."
        if REV == "C2"
        else "Three GND planes. White is the higher C2 stress envelope. Booster and haptic pulses are sizing cases.",
        "Source at a single pad. Excludes connectors except the stated NTC allowance, switch and LDO losses.",
    ]
    for board in BOARDS:

        def ground(case, pin):
            return fine[board, "GND", case, pin]

        def sys(case, pin):
            return fine[board, "SYS", case, pin]

        lines.append(board)
        for side in ("left", "right"):
            case = "charge-" + side
            shifts = [ground(case, "J2.4") - ground(case, pin) for pin in ("U2.8", "U5.2", "R28.2")]
            delta = max(abs(v) for v in shifts) + 0.223 * 80
            line = abs(ground(case, "U5.2") - ground(case, "R28.2"))
            rail = (
                abs(ground(case, "U3.2") - ground(case, "U5.2"))
                + fine[board, "+3V3", "paper", "Q3.2"]
            )
            require(delta < 30 and line < 1 and rail < 10, (case, delta, line, rail))
            limit = (30 - max(abs(v) for v in shifts)) / 0.223
            lines.append(
                f"  {side} USB return: charge offsets at TS/TPS3700/ladder {shifts[0]:.3f}/{shifts[1]:.3f}/{shifts[2]:.3f} mV"
            )
            lines.append(
                f"    NTC offset incl. 80 mOhm lead <= {delta:.2f} mV. Lead ceiling {limit:.1f} mOhm at 223 mA."
            )
            monitor = abs(ground(case, "U12.1") - ground(case, "U5.2"))
            offset = monitor + abs(
                fine[board, "+3V3", "interlock", "U12.3"] - fine[board, "+3V3", "interlock", "Q3.2"]
            )
            require(offset < 5, ("supervisor", offset))
            power_at_cpu = abs(ground(case, "U13.1") - ground(case, "U1.21")) + abs(
                fine[board, "+3V3", "interlock", "U13.3"] - fine[board, "+3V3", "interlock", "U1.19"]
            )
            require(power_at_cpu < 5, ("CPU reset threshold budget", power_at_cpu))
            lines.append(f"    U13 vs U1 rail and ground delta <= {power_at_cpu:.3f} mV, 5 mV allowance.")
            lines.append(
                f"    U12 vs Q3 source incl U5 ground error <= {offset:.3f} mV under 100 mA test rail and this USB return."
            )
            lines.append(
                f"    Detector vs divider ground {line:.3f} mV. Rail+ground screen {rail:.3f} mV."
            )
        if REV == "E1":
            cases = ["als", "cold", "white", "epd-pulse", "lra", "stack"]
            delta = max(abs(ground(k, "U15.3") - ground(k, "U1.21")) for k in cases)
            ground_to_ldo = max(abs(ground(k, "U15.3") - ground(k, "U3.2")) for k in cases)
            vdd = max(fine[board, "+3V3", k, "U15.2"] for k, _, _ in SCENARIOS["+3V3"])
            require(delta < 5 and vdd + ground_to_ldo < 10, ("ALS copper budget", delta, vdd, ground_to_ldo))
            lines.append(
                f"  ALS vs MCU ground <= {delta:.3f} mV. U15 supply incl U3 reference <= {vdd + ground_to_ldo:.3f} mV loss."
            )
            lines.append(
                "    Sum of separate rail and ground maxima. 1 mA ALS / 3 mA per bus pull-up stress and passive probes under load."
            )
        detector = sys("detect", "U5.5")
        require(detector < 10, ("SYS to U5", detector))
        lines.append(f"  SYS to U5 with 116 mA distributed load {detector:.3f} mV.")
        pack = ground("pack", "U2.17")
        cold = sys("cold", "L1.1") + ground("cold", "U9.9")
        white = sys("white", "L1.1") + ground("white", "U9.9")
        usb = max(ground("usb-" + a, "U2.8") for a in ("left", "right"))
        require(
            cold / 0.665 < 15 and white / 0.425 < 15 and pack < 6 and usb < 6,
            ("path", pack, cold, white, usb),
        )
        lines.append(
            f"  J2 return at 700 mA: {pack:.3f} mV. Single USB return at 366 mA <= {usb:.3f} mV."
        )
        lines.append(f"  U2.10 to L1.1 plus U9.9 to J2.4: {cold:.3f} mV cold, {white:.3f} mV white")
        lines.append(
            f"    Equivalent screen {cold/.665:.3f} and {white/.425:.3f} mOhm vs 15 mOhm path allowance."
        )
        hot = ground("cold", "U5.2") + 0.665 * 80
        lines.append(
            f"    No-USB 665 mA discharge: pack negative could sit {hot:.2f} mV below detector ground."
        )
        lines.append(
            "    The 30 mV allowance applies to charging. Measure supplement/recovery transients separately."
        )
        lines.append(
            f"  U3.5 to U7.1 and {PANEL_RETURN} return: {fine[board,'+3V3','paper','U7.1']+ground('paper',PANEL_RETURN):.3f} mV before FET, EPD_V and cable."
        )
        if REV in ("D2", "E1"):
            panel = fine[board, "+3V3", "epd-pulse", "U7.1"] + max(
                ground("epd-pulse", i) for i in ["R48.2", "J3.17"]
            )
            lra = (
                sys("lra", "U3.1")
                + fine[board, "+3V3", "lra", MOTOR_SUPPLY]
                + ground("lra", MOTOR_RETURN)
            )
            require(panel < 15 and lra < 10, ("D2 path", panel, lra))
            lines.append(
                f"  260 mA panel input path without U7 and the switched rail: {panel:.3f} mV."
            )
            fly = max(ground("pump-return", "C35.2"), ground("pump-local", "C42.2"))
            rese = max(ground(t, "J3.17") for t in ("pump-local", "pump-return"))
            require(fly < 25 and rese < 15, ("D2 pulse return", fly, rese))
            lines.append(
                f"  Separate 1.2 A local charge-transfer paths: return <= {fly:.3f} mV, R48 reference to VSS <= {rese:.3f} mV."
            )
            lines.append(
                f"  U2 to U3 and U3 to U14 + J2 return for 100 mA haptics and 40 mA logic: {lra:.3f} mV."
            )
    lines.append(
        "PASS two mesh resolutions, all contacts and cases, residual and power balance checks."
    )
    return lines


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--one", choices=BOARDS)
    cli.add_argument("--net", choices=PLANES)
    cli.add_argument("--coarse", action="store_true")
    args = cli.parse_args()
    rows = []
    fine = {}
    for model in BOARDS:
        if args.one and model != args.one:
            continue
        pcb = sexpdata.loads((project(model) / (model + ".kicad_pcb")).read_text("utf8"))
        for net in PLANES:
            if args.net and net != args.net:
                continue
            mesh = Mesh(model, pcb, net)
            prev = {}
            for pitch in [0.10] if args.coarse else [0.10, 0.05]:
                for label, pin, row in mesh.solve(pitch):
                    rows.append(row)
                    drop = row[8]
                    if (label, pin) in prev:
                        change = abs(drop - prev[label, pin])
                        require(change <= max(0.4, 0.15 * drop), ("grid", label, pin, change))
                    prev[label, pin] = drop
                    fine[model, net, label, pin] = drop
    if args.net or args.one or args.coarse:
        return
    out = report("pdn.txt").parent
    lines = summary(fine)
    print(*lines, sep="\n")
    (out / "pdn.txt").write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")
    with (out / "pdn.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "variant",
                "net",
                "pitch_mm",
                "unknowns",
                "case",
                "source",
                "load",
                "mA",
                "mV",
                "total_mW",
                "residual",
            ]
        )
        writer.writerows(rows)


if __name__ == "__main__":
    main()
