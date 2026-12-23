"""Bound the charger return-voltage shift and screen USB load-shedding choices.

No semiconductor macromodels. Comparison of battery current under fixed loads
is an engineering sensitivity study. The physical source may be weaker yet.
"""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import csv
import spice
from parts import component_map

OUT = spice.ROOT / "verification"
CASES = (("cool_edge", "22k", 0, 0.404), ("cold", "26.7k", 0, 0.404), ("normal", "10k", 1, 0.400), ("hot", "4.25k", 0, 0.396))
SOURCES = (0.060, 0.090, 0.277, 0.366)
LOADS = (0.020, 0.137)


def configs():
    for (condition, ntc, enable, trip), cell, source, path, k, threshold, hold in product(
        CASES, (3.52, 3.80, 4.23), SOURCES, (0.25, 0.59), (0, 1), (0.020, 0.040), LOADS
    ):
        yield condition, dict(
            ntc=ntc,
            cell=cell,
            source=source,
            path=path,
            trip=trip,
            enabled=enable,
            threshold=threshold,
            rail=[3.24, 3.36][k],
            ca=["9u", "29u"][k],
            cb=["14u", "40u"][k],
            cc=["9u", "29u"][k],
            cd=[".4u", "1.27u"][k],
            hold=hold,
        )
    for source, cd in product((0.060, 0.090), ("10n", "40n")):
        yield "small_C23", dict(
            ntc="22k",
            cell=3.52,
            source=source,
            path=0.59,
            trip=0.404,
            enabled=0,
            threshold=0.040,
            rail=3.24,
            ca="9u",
            cb="14u",
            cc="9u",
            cd=cd,
            hold=0.137,
        )


def main():
    if Path(spice.COMMAND).exists():
        spice.COMMAND = str(Path(spice.COMMAND).resolve())
    spice.compare_model()
    # Check the values used by this additional model against the assembly.
    cir = (spice.MODEL / "supplement.cir").read_text("utf8").splitlines()
    for model in ("AK50", "EF47"):
        d = component_map(model)
        for k in [*range(25, 31), 51]:
            name = "R" + str(k)
            wire = next(row for row in cir if row.startswith(name + " ")).split()[-1]
            spice.check(wire == spice.resistor_value(d[name].value.split()[0]), name)
        spice.check(d["C23"].value.startswith("1u "), "C23")
    cases = list(configs())
    with ThreadPoolExecutor(max_workers=5) as pool:
        data = list(
            pool.map(spice.measurement, [(n, "supplement", q) for n, (_, q) in enumerate(cases)])
        )
    rows = [dict(condition=c, **q, **v) for (c, q), (_, _, v) in zip(cases, data)]
    with (OUT / "supplement.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    main = [q for q in rows if q["condition"] != "small_C23"]
    normal = [q for q in main if q["enabled"]]
    disabled = [q for q in main if not q["enabled"]]
    negative = [q for q in rows if q["condition"] == "small_C23"]
    lines = [
        f"ngspice | USB supplement model | {len(main)} cases + {len(negative)} low-C23 negative controls",
        "Already connected and settled. 55 mA base, 610 mA cold pulse, 20 or 137 mA steady light input.",
        "Positive pack current = discharge. The 60 mA source is a deliberate input-starvation stress.",
        "C23 state preset to blocked for hot/cold, enabled for normal. U12 held released, no internal TS or time delay model.",
    ]

    def report(k, unit, group=main):
        bucket = [q[k] for q in group]
        lines.append(f"  {k:<16} {min(bucket):.5f} .. {max(bucket):.5f} {unit}")

    for k in ("sys_floor", "core_floor", "pass_max", "gnd_lo", "gnd_hi"):
        report(k, "V")
    for k in ("pack_max", "pack_min"):
        report(k, "A")
    lines.append("Cold/hot with forced load demand")
    report("gate_hi", "V", disabled)
    report("charge_max", "A", disabled)
    lines.append("22 kOhm boundary case, actual C23")
    report("gate_hi", "V", [q for q in disabled if q["condition"] == "cool_edge"])
    lines.append("22 kOhm with undersized delay capacitor comparison")
    report("gate_hi", "V", negative)
    lines.append("Nominal temperature, cell 3.52 and 3.80 V, modelled steady interval")
    lines.append("  source_mA   light_mA    battery_mA_min   battery_mA_max")
    for source, hold in product(SOURCES, LOADS):
        group = [
            q["steady"] * 1000
            for q in normal
            if q["cell"] < 4 and q["source"] == source and q["hold"] == hold
        ]
        lines.append(
            f"  {1000*source:9.0f}    {1000*hold:7.0f}   {min(group):15.3f}  {max(group):15.3f}"
        )
        if source == 0.090:
            spice.check(
                max(group) < -12 if hold == 0.020 else min(group) > 99, "weak USB separation"
            )
        if source >= 0.277:
            spice.check(max(group) < 0, "headroom on higher source")
        if source == 0.060:
            spice.check(min(group) > 0, "include the failure to recharge")
    for src in SOURCES:
        group = [q for q in main if q["source"] == src]
        slow = sum(q["restore"] <= 4.15 for q in group)
        lines.append(
            f"{1000*src:.0f} mA | SYS <=4.15 V at 5 ms after unloading: {slow}/{len(group)}"
        )
        if src == 0.060:
            spice.check(slow > 0, "weak-source recovery not challenged")
        else:
            spice.check(slow == 0, "slow on supported source")
        report("restore", "V at 5 ms", group)
        report("after_15ms", "V at 15 ms", group)
    print(*lines, sep="\n")
    for q in main:
        spice.check(
            q["core_floor"] > 2.85
            and q["sys_floor"] > 3
            and q["pass_max"] < 0.16
            and q["after_15ms"] > 4.15,
            q,
        )
        spice.check(q["pack_max"] < 0.70 and q["pack_min"] > -0.225 and q["coincidence"] < 1e-7, q)
        spice.check(q["gnd_hi"] < 0.030 and q["gnd_lo"] > -0.060, q)
        if not q["enabled"]:
            spice.check(q["gate_hi"] < 0.20 and q["charge_max"] < 1e-7, q)
        else:
            spice.check(q["gate_lo"] > 2.5, q)
    spice.check(any(q["gate_hi"] > 0.45 for q in negative), "missing low-C23 counterexample")
    lines.append(
        "PASS supported windows. 60 mA misses some 5 ms deadlines. No physical charge-rate or temperature guarantee."
    )
    (OUT / "supplement.txt").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(lines[-1])


if __name__ == "__main__":
    main()
