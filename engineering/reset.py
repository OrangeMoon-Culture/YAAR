"""Independent nRESET hold / pin load checks, both families."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import csv
import spice
from spice import ROOT, check
from parts import BOARDS, component_map
import slim

if Path(spice.COMMAND).exists():
    spice.COMMAND = str(Path(spice.COMMAND).resolve())


def confirm():
    for models, parts in ((BOARDS, component_map), (slim.BOARDS, slim.component_map)):
        for model in models:
            d = parts(model)
            check(d["U13"].part == "TI TLV803EA26DBZR", model)
            check([p.net for p in d["U13"].pads] == ["GND", "RESET_N", "+3V3"], model)
            check(d["R1"].value == "47k 1%" and d["C45"].value.startswith("100n "), model)
            check(d["U1"].pads[25].number == "26" and d["U1"].pads[25].net == "RESET_N", model)
            check(d["TP5"].pads[0].net == "RESET_N", model)


def cases():
    for vin, dip_v, late, pull, worst in product(
        (2.85, 3.38), (0.5, 1.74, 2.35, 2.57), (0, 1), ("11k", "16k", "1e10"), (0, 1)
    ):
        down = 2.64 * (0.98, 1.02)[late]
        up = down * (1.009, 1.015)[late]
        rise = (0.0005, 0.005)[worst]
        fall = (1e-6, 0.002)[worst]
        wait = (0.130, 0.270)[late]
        lag = (0.00005, 0.005)[worst]
        cfg = dict(
            vin=vin,
            dip_v=dip_v,
            slew=rise,
            fall=fall,
            pull=pull,
            cpin=("25p", "200p")[worst],
            rt=(47470, 46530)[worst],
            release=rise * up / vin + wait,
            recovery=0.45 + rise * (up - dip_v) / (vin - dip_v) + wait,
            present=1,
            ron=(150, 600)[worst],
        )
        cfg["assert"] = 0.4 + fall * (vin - down) / (vin - dip_v) + lag
        yield "reset", cfg
        if late and worst and dip_v == 2.57:
            yield "U13_missing", dict(cfg, present=0)


def run():
    confirm()
    plan = list(cases())
    with ThreadPoolExecutor(max_workers=6) as pool:
        samples = list(
            pool.map(spice.measurement, [(i, "reset", cfg) for i, (_, cfg) in enumerate(plan)])
        )
    rows = [
        dict(group=group, **cfg, **m) for (group, cfg), (_, _, m) in zip(plan, samples, strict=True)
    ]
    good = [r for r in rows if r["present"]]
    for q in good:
        check(q["boot_low"] < 1e-5 and q["held"] < 1e-5, q)
        check(q["draw"] < 0.00050 and q["offvol"] < 0.30, q)
        check(min(q["running"], q["restored"]) > 0.60, q)
        check(q["release"] <= q["ready"] < q["release"] + 25e-6, q)
    controls = [r for r in rows if not r["present"]]
    check(
        all(q["ready"] < 0.01 and q["held"] > 0.1 for q in controls),
        "missing open drain not detected",
    )
    log = [
        "U13 | 2.64 V TLV803EA26, 47k external. nRESET pin enabled is a programming requirement.",
        "Piecewise Ron 150/600 ohm scenarios. Pull 11k, 16k or absent. 1.35 uA leakage, 25/200 pF.",
        "0.5 or 5 ms rise. Supply dip after 400 ms. 1 us/2 ms fall. 50 us/5 ms assumed assertion lag.",
        "VIT- = 2.5872..2.6928 V. VIT+ <= 2.7332 V. 130..270 ms delay after each rising edge.",
        f"U13 held nRESET <= {max(q['offvol'] for q in good):.4f} V at first plateau, external + internal pull <= {1e6*max(q['draw'] for q in good):.2f} uA.",
        f"First 1.6 V crossing: {1e3*min(q['ready'] for q in good):.3f}..{1e3*max(q['ready'] for q in good):.3f} ms. Steady high headroom >= {min(min(q['running'],q['restored']) for q in good):.3f} V.",
        "Rapid dips may reach the MCU before RESET asserts. Internal BOR, flash integrity, rail slew, and reset pulse timing require hardware checks.",
        f"PASS {len(good)} timing/load screens, {len(controls)} missing U13 controls.",
    ]
    out = ROOT / "verification"
    with (out / "reset.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (out / "reset.txt").write_text("\n".join(log) + "\n", encoding="utf8", newline="\n")
    print(*log, sep="\n")


if __name__ == "__main__":
    run()
