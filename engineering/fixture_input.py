"""DC burden, simple settling estimates and shifts of both thermistor windows."""
from pathlib import Path
from itertools import product
import math
import csv
import numpy as np
from electrical import R, ntc_temp, window, pack_window, ROOT
from parts import component_map as c2
from slim import component_map as d2

REPORT = ROOT / "verification/fixture"
TYPES = {"1M": (1e6, 100), "10M": (1e7, 20), "1G": (1e9, 600)}
RAILS = {1, 7, 8, 13, 14, 17}
HI = {6, 11, 12}
LEAK = 20e9
PROBE_R = {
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
}


def must(ok, value):
    if not ok:
        raise AssertionError(value)


def div(*rs):
    return 1 / sum(1 / x for x in rs)


def unit(x):
    y = x.strip().upper()
    for k, w in (("M", 1e6), ("K", 1e3), ("R", 1)):
        if k in y:
            return round(float(y.replace(k, ".")) * w)
    raise ValueError(x)


def boards():
    for name in ("AK50", "EF47", "AK50D", "EF47D"):
        parts = (c2 if name[-1] != "D" else d2)(name)
        path = ROOT / "hardware" / "fixture" / (name + "-PF1") / "BOM.csv"
        with path.open(encoding="utf-8-sig") as f:
            components = {
                k: v["Value"]
                for v in csv.DictReader(f)
                for k in v["Refs"].split()
                if k.startswith("R")
            }
        expected = {n: v for n, v in PROBE_R.items() if n != 17 or name.endswith("D")}
        must(
            {int(k[1:]): unit(v) for k, v in components.items() if int(k[1:]) < 20} == expected,
            name,
        )
        for i in [1, 4, 5, 23, 25, 26, 27, 28, 29, 30, 41, 43, 45, 46, 51]:
            must(unit(parts["R" + str(i)].value.split()[0]) == round(R(i)), (name, i))


def circuit(t):
    # Quiescent HIGH / nominal 25 deg C. Logic outputs low are separately
    # screened by ngspice. Supply output impedance 2 ohms is an assumption.
    if t in RAILS:
        return {1: 3.3, 7: 4.4, 8: 4.2, 13: 5.0, 14: 4.90, 17: 3.0}[t], 2
    if t == 5:
        return 3.3, R(1)
    if t == 6:
        return 4.2 * R(5) / (R(4) + R(5)), div(R(4), R(5))
    if t == 9:
        return 3.3, R(23)
    if t == 10:
        return 3.3 * R(30) / (R(30) + R(29) + R(51)), div(R(30), R(29) + R(51))
    if t == 11:
        path = R(26) + R(27) + R(28)
        return 3.3 * div(1e4, path) / (R(25) + div(1e4, path)), div(1e4, R(25), path)
    if t == 12:
        return 0.750, 1e4
    if t == 15:
        return 3.3, R(41) + R(43)
    if t == 16:
        return 3.3 * R(46) / (R(45) + R(46)), div(R(45), R(46))
    raise ValueError(t)


def steady():
    for i, series in PROBE_R.items():
        v, rd = circuit(i)
        for mode, (meter, cin) in TYPES.items():
            im = div(LEAK, series + meter)
            actual = v * im / (im + rd)
            seen = actual * meter / (meter + series)
            loss = 100 * (1 - actual / v)
            delta = 100 * (1 - seen / v)
            # Elmore delay of extra path only. Does not include any charge
            # already stored in the badge or the meter sampling/integration time.
            delay = (8 * rd + cin * (rd + series)) * 1e-6
            ok = mode == ("1G" if i in HI else "10M")
            if ok:
                must(
                    loss < (0.05 if i in HI else 1.0) and delta < (0.2 if i in HI else 2.0),
                    (i, mode, loss, delta),
                )
            yield dict(
                pin=i,
                case=mode,
                input_pF=cin,
                use="DC" if ok and i in HI else "slow_scope" if ok else "comparison",
                nominal_V=v,
                source_R=rd,
                node_V=actual,
                seen_V=seen,
                node_drop_pct=loss,
                uncorrected_drop_pct=delta,
                extra_delay_us=delay,
            )


def limits():
    # Re-evaluate the same threshold corners as electrical.py with incremental
    # measurement conductances at both TP11 (comparator) and TP12 (BQ TS).
    a, b, c, d, e, f, g, h, i, j, k = np.array(list(product((-1.0, 1.0), repeat=11))).T
    v = 3.19 + 0.19 * a
    offset = 0.03 * k
    r25, r26, r27, r28 = [R(n) * (1 + 0.002 * x) for n, x in enumerate([b, c, d, e], 25)]
    ih = 25e-9 * f
    ic = 15e-9 * g
    for event, ref in (
        ("hot_stop", 0.3935 + 0.0065 * h),
        ("hot_restart", 0.400 + 0.004 * h),
        ("cold_stop", 0.400 + 0.004 * h),
        ("cold_restart", 0.3935 + 0.0065 * h),
    ):
        cold = ref if event.startswith("cold") else (ref - r27 * ic) / (1 + r27 / r28)
        hot = cold + r27 * (cold / r28 + ic)
        node = hot + r26 * (cold / r28 + ic + ih)
        current = (v - node) / r25 - cold / r28 - ic - ih
        base = ntc_temp((node - offset) / current, 1 + 0.01 * i, 1 + 0.01 * j)
        lo, hi = dict(window())[event]
        must(abs(min(base) - lo) + abs(max(base) - hi) < 1e-6, event)
        for mode, (meter, _) in TYPES.items():
            load = div(LEAK, meter + 0.99 * PROBE_R[11])
            measured = ntc_temp(
                (node - offset) / (current - node / load), 1 + 0.01 * i, 1 + 0.01 * j
            )
            yield 11, event, mode, len(base), max(abs(measured - base)), min(measured), max(
                measured
            )
    x, y, z, r, s = np.array(list(product((-1.0, 1.0), repeat=5))).T
    for event, ref in (("hot", 0.3 + 0.03 * x), ("cold", 2.1 + 0.10 * x)):
        current = 75e-6 + 3e-6 * y
        base = ntc_temp((ref - 0.03 * r) / current, 1 + 0.01 * z, 1 + 0.01 * s)
        bounds = [b for k, beta, b in pack_window() if k == event]
        must(
            abs(min(base) - min(a for a, b in bounds)) + abs(max(base) - max(b for a, b in bounds))
            < 1e-6,
            event,
        )
        for mode, (meter, _) in TYPES.items():
            load = div(LEAK, meter + 0.99 * PROBE_R[12])
            measured = ntc_temp(
                (ref - 0.03 * r) / (current - ref / load), 1 + 0.01 * z, 1 + 0.01 * s
            )
            yield 12, event, mode, len(base), max(abs(measured - base)), min(measured), max(
                measured
            )


def output():
    boards()
    data = list(steady())
    results = list(limits())
    with (REPORT / "burden.csv").open("w", encoding="ascii", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(data[0])
        w.writerows(
            [[round(n, 9) if isinstance(n, float) else n for n in row.values()] for row in data]
        )
    with (REPORT / "loaded_ntc.csv").open("w", encoding="ascii", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            ["pin", "event", "instrument", "corners", "max_absolute_shift_C", "min_C", "max_C"]
        )
        w.writerows([[*row[:4], *[round(q, 7) for q in row[4:]]] for row in results])
    proper = max(q[4] for q in results if q[2] == "1G")
    must(proper < 0.003, "NTC shift")
    lines = [
        "Resistive only, 20 Gohm fixture surface to ground. 1 Gohm or greater on P6/11/12 for DC only.",
        f"Probe-induced temperature window shifts: {sum(q[3] for q in results)} cases, selected worst {proper:.6f} C",
    ]
    for row in data:
        if row["pin"] == 6:
            lines.append(
                f'ADC node {row["case"]}: battery equivalent loss {row["node_drop_pct"]*42:.3f} mV at 4.2 V, raw port {row["seen_V"]:.5f} V'
            )
    lines.append(
        "Excludes bias current, surface contamination, calibration and thermal effects. No cell qualification."
    )
    (REPORT / "burden.txt").write_text("\n".join(lines) + "\n", "ascii")
    print(*lines, sep="\n")


if __name__ == "__main__":
    output()
