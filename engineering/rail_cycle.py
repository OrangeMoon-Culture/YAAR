"""E1 passive discharge and PG-node screening. No active boost IC model."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import csv
import io
import math
import os
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "verification/E1"
TOOLS = ROOT / ".work/tools/sim/usr/bin/ngspice"
# 65 ms prior heart edge case, 411/431/631 ms observed with two clean bright pairs.
TIMES = (10, 65, 250, 411, 431, 631, 1000)
SPICE = os.getenv("SPICE", str(TOOLS) if TOOLS.is_file() and os.name != "nt" else "ngspice")
if Path(SPICE).is_file():
    SPICE = str(Path(SPICE).resolve())


def table(path):
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def verify_design():
    layout = {
        "R39": ("243K", "GND", "FB"),
        "R40": ("750K", "FB", "VLED"),
        "R45": ("47K", "LIGHT_EN", "LED_PG"),
        "R46": ("470K", "LED_PG", "GND"),
        "R15": ("100K", "LIGHT_EN", "GND"),
        "R44": ("20K", "BS_ILIM", "GND"),
        "C26": ("CL31B226KPHNNNE", "VLED", "GND"),
        "C28": ("CL10B104KB8NNNC", "VLED", "GND"),
        "C31": ("GRM1885C1H101JA01D", "VLED", "FB"),
    }
    for model in ("AK50E", "EF47E"):
        src = ROOT / "hardware/E1" / model
        mpn = {r["Ref"]: r["MPN"] for r in table(src / "assembly.csv")}
        pins = {
            (r["Ref"], int(r["Land"])): r["Net"]
            for r in table(src / "pins.csv")
            if r["Land"].isdigit()
        }
        for ref, (part, a, b) in layout.items():
            ending = "FR-07" + part + "L" if ref[0] == "R" else part
            assert mpn[ref].endswith(ending) and (pins[ref, 1], pins[ref, 2]) == (a, b), ref
        assert mpn["U9"].endswith("TPS61252DSGR") and mpn["U4"].endswith("LP5030RJVR")
        for ref, n, net in [
            ("U9", 2, "VLED"),
            ("U9", 3, "FB"),
            ("U9", 4, "BS_ILIM"),
            ("U9", 5, "LED_PG"),
            ("U9", 6, "LIGHT_EN"),
            ("U9", 8, "SYS"),
            ("U4", 40, "SYS"),
            ("U4", 43, "LIGHT_EN"),
            ("U1", 16, "LIGHT_EN"),
            ("U1", 36, "LED_PG"),
            ("TP14", 1, "VLED"),
            ("TP16", 1, "LED_PG"),
            ("TP3", 1, "GND"),
            ("TP7", 1, "SYS"),
        ]:
            assert pins[ref, n] == net, (ref, n)
        assert all(pins[f"D{i}", 2] == "VLED" for i in range(1, 11))
    c = [
        tuple(map(float, r.split()[3:]))
        for r in (OUT / "capacitance.txt").read_text().splitlines()
        if r.lstrip().startswith("VLED ")
    ]
    assert c == [(22.100, 9.059, 28.459)] * 2
    assert "4.695 / 4.904 / 5.119" in (OUT / "electrical.txt").read_text()
    measured = [
        r for r in table(OUT / "feedback.csv") if r["series"] == "settings" and r["mlx"] == "2000"
    ]
    assert len(measured) == 1 and int(measured[0]["shortest_off_ms"]) == 411
    return c[0]


def voltage(r1, r2, sign):
    return (1.2 + 0.018 * sign) * (1 + r1 / r2) * (1 + 0.01 * sign) + r1 * sign * 20e-9


def spice(deck):
    with TemporaryDirectory() as tmp:
        (Path(tmp) / "case.cir").write_text(deck, encoding="ascii")
        result = subprocess.run(
            [SPICE, "-b", "case.cir"],
            cwd=tmp,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=30,
        )
    vals = {
        k: float(v)
        for k, v in re.findall(r"^(at\d+|high|low)\s*=\s*([-+0-9e.]+)", result.stdout, re.M | re.I)
    }
    if result.returncode or not vals or "failed!" in result.stdout:
        raise RuntimeError(result.stdout[-1100:])
    return vals


def discharge(case):
    cap, sign, up, down, load, probe = case
    r1, r2 = 750000 * (1 + 0.01 * up), 243000 * (1 + 0.01 * down)
    vo = voltage(r1, r2, sign)
    r = 1 / (1 / (r1 + r2) + (0 if probe == 0 else 1e-6 / probe))
    vf = vo * r2 / (r1 + r2)
    # Treat the unpowered feedback pin as open. Represent all other discharge
    # as a fixed current only down to 50 mV, then a conductance. No assumed
    # active clamp or reverse energy path. 100 pF feed-forward included in SPICE.
    deck = f"""E1 passive LED rail; previous steady state at t=0
R40 led fb {r1}
R39 fb 0 {r2}
C31 led fb 100p IC={vo-vf}
Cbank led 0 {cap}u IC={vo}
Boff led 0 I={load}u*min(1,max(0,V(led)/0.05))
{f'Rscope led 0 {probe}meg' if probe else '* unprobed'}
.options reltol=1e-6 abstol=1e-13
.tran 250u 1.001 0 250u uic
"""
    deck += "".join(f".meas tran at{t} find V(led) at={t}m\n" for t in TIMES) + ".end\n"
    data = spice(deck)
    rows = []
    for t in TIMES:
        bias = load * 1e-6 * r
        estimate = (vo + bias) * math.exp(-t * 1000 / (r * cap)) - bias
        actual = data[f"at{t}"]
        assert -0.001 < actual <= vo + 0.0001
        if estimate >= 0.05:
            assert abs(estimate - actual) < 0.0002, (case, estimate, actual)
        else:
            assert actual < 0.051
        rows.append(
            dict(
                cap_uF=cap,
                sign=sign,
                R40_pct=up,
                R39_pct=down,
                extra_uA=load,
                scope_Mohm=probe,
                time_ms=t,
                start_V=f"{vo:.5f}",
                remaining_V=f"{max(0,actual):.5f}",
                charged_pct=f"{max(0,100*actual/vo):.3f}",
                refill_uJ=f"{.5*cap*(vo*vo-actual*actual):.3f}",
            )
        )
    return rows


def pg(case):
    pf, scale, sink = case
    r1, r2 = 47000 * (1 + scale * 0.01), 470000 * (1 - scale * 0.01)
    rpar = 1 / (1 / r1 + 1 / r2)

    def level(v):
        return (v / r1 - sink * 1e-6) * rpar

    assert level(0.4) < 0.855 and level(2.45) > 1.995
    # Independent adverse corners. Falling edge EN rail 3.36 to 0.4 V,
    # rising edge 0 to 2.45 V. PG open drain floating throughout.
    deck = f"""E1 passive PG falling and rising, no switching model
Vin en 0 PWL(0 3.36 100u 3.36 100.001u 0.4 300u 0.4 300.001u 0 500u 0 500.001u 2.45)
R45 en pg {r1}
R46 pg 0 {r2}
Cpin pg 0 {pf}p
Itest pg 0 {sink}u
.options reltol=1e-6 abstol=1e-13
.tran 100n 700u
.meas tran low when V(pg)=0.855 fall=1
.meas tran high when V(pg)=1.995 rise=1
.end
"""
    values = spice(deck)
    fall = values["low"] * 1e6 - 100
    rise = values["high"] * 1e6 - 500
    assert 0 < fall < 100 and 0 < rise < 100
    for v0, v1, target, dt in [(3.36, 0.4, 0.855, fall), (0, 2.45, 1.995, rise)]:
        expected = rpar * pf * 1e-6 * math.log((level(v0) - level(v1)) / (target - level(v1)))
        assert abs(expected - dt) < 0.01, (case, dt, expected)
    return fall, rise


def run(check):
    caps = verify_design()
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = [
            r
            for group in pool.map(
                discharge, product(caps, (-1, 1), (-1, 1), (-1, 1), (0, 3.5, 25, 100), (0, 1, 10))
            )
            for r in group
        ]
        timing = list(pool.map(pg, product((12, 70, 200, 600), (-1, 1), (-1.5, 1.5))))
    assert len(rows) == 2016 and len(timing) == 16
    notes = [
        "E1 passive rails only. Driven EN, shared ground, no active IC model, LEDs, board leakage or oscilloscope calibration.",
        "PASS AK50E and EF47E: pins, part values, U9 boost, U4 sink, feedback, EN, PG and test points.",
        "PASS 288 ngspice discharges x 7 times checked against RC and 50 mV knee. 100 pF feed-forward in SPICE only.",
        "Off-current sensitivities 0 / 3.5 / 25 / 100 uA. 3.5 uA from TPS61252 sheet as a scenario.",
        "Scope 0 means absent. 1 / 10 megohm DC loading. Ideal C held fixed through each transient.",
        "Initial voltages take component tolerances, line/load and 20 nA FB sensitivity. Signs per row.",
    ]
    for t in (65, 411, 631, 1000):
        for load in (0, 3.5, 25, 100):
            group = [
                r
                for r in rows
                if r["extra_uA"] == load and r["time_ms"] == t and not r["scope_Mohm"]
            ]
            assert len(group) == 24
            levels = [float(r["remaining_V"]) for r in group]
            pct = [float(r["charged_pct"]) for r in group]
            notes.append(
                f" {t:4} ms {load:5.1f} uA: {min(levels):.3f}..{max(levels):.3f} V ({min(pct):.1f}..{max(pct):.1f}% of starting V)."
            )
    for scope in (10, 1):
        group = [r for r in rows if r["time_ms"] == 411 and r["scope_Mohm"] == scope]
        free = [r for r in rows if r["time_ms"] == 411 and not r["scope_Mohm"]]
        assert all(
            all(a[k] == b[k] for k in ("extra_uA", "R40_pct", "R39_pct", "cap_uF", "sign"))
            for a, b in zip(group, free, strict=True)
        )
        delta = [
            float(b["remaining_V"]) - float(a["remaining_V"])
            for a, b in zip(group, free, strict=True)
        ]
        assert min(delta) >= -0.00001
        notes.append(
            f" Largest simulated TP14 loading error at 411 ms, {scope} Mohm: {max(delta)*1000:.1f} mV lower."
        )
    headroom = 0.5 * min(caps) * (5.5**2 - 5.119**2)
    notes += [
        "PASS 16 PG networks vs exponential. R45/R46 +/-1%, driven EN, +/-1.5 uA and 12 to 600 pF.",
        f" Passive time to 0.855 V low <= {max(f for f,_ in timing):.2f} us; to 1.995 V high <= {max(h for _,h in timing):.2f} us.",
        " 2.85 V input-threshold scenario; PG low drive, enable latency and reset depend on real devices.",
        "PG can be low with a charged output. It does not establish a cold start. The 411 ms restart is prebiased.",
        f"9.059 uF at 5.119 V: {headroom:.2f} uJ to 5.5 V. Energy sensitivity, not an overshoot estimate.",
        "EVT OPEN: correlate R45.1 (EN), TP14 (VLED), TP16 (PG), TP7 (SYS), OUTx and input current.",
        "Measure overshoot, inrush, ground bounce, actual PG timing, LP5030 reset and any flash before target data.",
        "No powered validation, boost stability, cell safety or production sign-off.",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    for name, s in [
        ("rail-cycle.csv", buf.getvalue()),
        ("rail-cycle.txt", "\n".join(notes) + "\n"),
    ]:
        path = OUT / name
        if check:
            assert path.read_bytes() == s.encode("ascii"), name
        else:
            path.write_bytes(s.encode("ascii"))
    print(*notes, sep="\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    run(p.parse_args().check)
