"""Unclamped PF1 signal integrity envelope. No assertion about any physical cable."""
from fixture_ng import measure, check, DST, ROOT
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import csv
import math

BASE = """YAAR PF1 single-ended edge screen
* Duty cycle shortened to exercise both edges in the observation interval.
.param supply=3.38 rsrc=35 damp=47 z=90 td=.32n slew=4n
.param lf=35n cf=10p cin=8p pull=0
VDD vdd 0 {supply}
Vsig drive 0 DC 0 PULSE(0 {supply} 5n {slew} {slew} 56n 200n)
Vbias bias 0 {supply*pull}
Rseries host damper {damp}
Cj host 0 3p
Lpf damper half {lf*.55}
Cpf half 0 {cf*.5}
Rtip half needle .45
Lspring needle pad {lf*.45}
Cdut pad 0 {cf*.5}
Rbias pad bias 11k
* Ideal lossless cable and no clamps: intentionally show reflections.
Twire host 0 end 0 Z0={z} TD={td}
{connect}
.option method=gear reltol=0.00002
.tran .025n 145n 0 .025n
.meas tran low MIN v(pad) FROM=0 TO=145n
.meas tran high MAX v(pad) FROM=0 TO=145n
.meas tran cable_low MIN v(end) FROM=0 TO=145n
.meas tran cable_high MAX v(end) FROM=0 TO=145n
.meas tran steady_high MIN v({sense}) FROM=50n TO=60n
.meas tran steady_low MAX v({sense}) FROM=116n TO=145n
.meas tran rise TRIG v({sense}) VAL=1.014 RISE=1 TARG v({sense}) VAL=2.366 RISE=1
.end
"""


def job(q):
    direction, span, slew, rd, z, lf, cf, cc, damp = q
    host = direction != "return"
    code = BASE.replace(
        "{connect}",
        "Rsource drive end {rsrc}\nCin pad 0 {cin}\nHOLD"
        if host
        else "Rsource drive pad {rsrc}\nCin end 0 {cin}\nHOLD",
    )
    code = code.replace("HOLD", "Rdebug end 0 1meg").replace("{sense}", "pad" if host else "end")
    c = dict(
        rsrc=rd,
        z=z,
        td=f"{span}n",
        slew=f"{slew}n",
        lf=f"{lf}n",
        cf=f"{cf}p",
        cin=f"{cc}p",
        pull=int(direction != "clock"),
        damp=damp,
    )
    _, _, _, v = measure(("swd", direction, c, code))
    exc = max(0, v["high"] - 3.38, -v["low"], v["cable_high"] - 3.38, -v["cable_low"])
    ok = v["steady_high"] > 2.366 and v["steady_low"] < 1.014 and exc <= 0.20
    return dict(
        direction=direction,
        one_way_ns=span,
        slew_ns=slew,
        source_R=rd,
        Z0=z,
        inductance_nH=lf,
        cap_pF=cf,
        input_pF=cc,
        damping=damp,
        exc_V=round(exc, 5),
        rise_ns=round(v["rise"] * 1e9, 5),
        **{k: v[k] for k in v if k != "rise"},
        envelope="OK" if ok else "HOLD",
    )


def jobs():
    for q in product(
        ("clock", "out", "return"),
        (0.25, 1.8),
        (1, 4, 8),
        (20, 90),
        (65, 110),
        (20, 65),
        (5, 16),
        (5, 18),
        (47,),
    ):
        yield q
    for q in product(
        ("clock", "out", "return"),
        (0.15, 0.25, 0.40, 0.55, 0.65, 1.8),
        (1, 4, 8),
        (20, 55, 90),
        (65, 110),
        (20, 65),
        (5, 16),
        (5, 18),
        (217.8, 222.2),
    ):
        yield q


def main():
    for family in ("AK50", "EF47", "AK50D", "EF47D"):
        path = ROOT / "hardware" / "fixture" / (family + "-PF1") / "BOM.csv"
        with path.open(encoding="utf-8-sig") as f:
            parts = {k: v["Value"] for v in csv.DictReader(f) for k in v["Refs"].split()}
        check(parts["R21"] == parts["R22"] == "220R", "PF1 damping")
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(job, jobs()))
    DST.mkdir(exist_ok=True, parents=True)
    with (DST / "swd.csv").open("w", encoding="ascii", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    lines = [
        "Unclamped lossless line. +/-0.20 V project screen, not an IC specification.",
        "SWDIO both directions, SWCLK out, 3.38 V. Excursion includes cable and DUT ends.",
    ]
    for old in (True, False):
        for delay in (0.25, 1.8) if old else (0.15, 0.25, 0.4, 0.55, 0.65, 1.8):
            group = [r for r in rows if r["one_way_ns"] == delay and (r["damping"] == 47) == old]
            held = [r for r in group if r["envelope"] == "HOLD"]
            spec = "47R rejected" if old else "220R +/-1%"
            lines.append(
                f"{spec:14s} delay {delay:.2f} ns: held {len(held):3d}/{len(group)}, worst excursion {max(q['exc_V'] for q in group):.3f} V, 30-70% rise max {max(q['rise_ns'] for q in group):.3f} ns"
            )
            if old or delay > 1:
                check(held, "missing adverse control")
            else:
                check(not held and max(q["rise_ns"] for q in group) < 12, ("step screen", held[:2]))
    lines += [
        "Accept only a verified short path. A 100 kHz clock alone does not bound edge rate.",
        "Check waveforms at the actual device, local return, timing, VTref and drive turnarounds.",
    ]
    print(*lines, sep="\n")
    (DST / "swd.txt").write_text("\n".join(lines) + "\n", "ascii")


if __name__ == "__main__":
    main()
