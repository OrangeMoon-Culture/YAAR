"""VLED input-current comparison in ngspice. Use with engineering/spice.py."""
import csv
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import spice

OUT = spice.ROOT / "verification"
MODES = {
    "previous": (0, 0.5, "50u", "100u", 4.75),
    "limited_lo": (1, 0.396, "100u", "200u", 5.15),
    "minimum_rail": (1, 0.396, "100u", "200u", 4.68),
    "limited_typ": (1, 0.500, "50u", "100u", 4.90),
    "limited_hi": (1, 0.6061, "20u", "50u", 5.15),
}


def cases():
    # Cell terminal before load, total series resistance to BAT (including F2),
    # short lead inductance, separate effective capacitor extremes, bright or white pulse.
    for mode, x in MODES.items():
        for cell, path, lead, k, cv, draw in product(
            [3.52, 3.70, 4.23],
            [0.25, 0.59, 1.05],
            ["0.1u", "0.6u"],
            [0, 1],
            ["8u", "29u"],
            [0.060, 0.165],
        ):
            yield mode, dict(
                mode=x[0],
                ilim=x[1],
                delay=x[2],
                ramp=x[3],
                target=x[4],
                cell=cell,
                path=path,
                lead=lead,
                cb=["9u", "29u"][k],
                cs=["14u", "40u"][k],
                cc=["9u", "29u"][k],
                cv=cv,
                draw=draw,
            )


def run():
    if Path(spice.COMMAND).exists():
        spice.COMMAND = str(Path(spice.COMMAND).resolve())
    spice.compare_model()
    checks = list(cases())
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(
            pool.map(
                spice.measurement, [(n, "precharge", cfg) for n, (_, cfg) in enumerate(checks)]
            )
        )
    table = []
    for (name, cfg), (_, _, v) in zip(checks, results):
        table.append(dict(variant=name, **cfg, **v))
    with (OUT / "precharge.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=table[0], lineterminator="\n")
        w.writeheader()
        w.writerows(table)
    lines = [
        f"ngspice | VLED cold-start and load screen | {len(table)} averaged-model scenarios",
        "Quasi-static fitted precharge slope and envelope assumptions. No vendor control-loop model.",
        "path = cell ESR + lead/contact + F2 + BAT routing, outside BQ. No USB supplement.",
        "variant         path   cases    max_A    min_SYS_V   min_core_V   max_t97.5_ms   min_white_V",
    ]
    for mode, path in product(MODES, [0.25, 0.59, 1.05]):
        group = [q for q in table if q["variant"] == mode and q["path"] == path]
        worst = lambda key: min(q[key] for q in group)
        high = lambda key: max(q[key] for q in group)
        lines.append(
            f"{mode:16s}{path:.2f} {len(group):7d}{high('cell_peak'):10.4f}"
            f"{worst('sys_floor'):13.4f}{worst('mcu_floor'):13.4f}"
            f"{high('start')*1e3:15.4f}{worst('white'):14.4f}"
        )
    valid = [q for q in table if q["mode"] and q["path"] <= 0.59]
    unsafe = [q for q in table if q["mode"] and q["path"] > 0.59]
    past = [q for q in table if not q["mode"] and q["path"] <= 0.59]
    print(*lines, sep="\n")

    def test(n, scenarios, metric):
        fails = [q for q in scenarios if not metric(q)]
        if fails:
            raise ValueError((n, len(fails), fails[0]))
        lines.append(f"PASS {n} x {len(scenarios)}")

    test(
        "current-limited / qualified path",
        valid,
        lambda q: q["cell_peak"] < 0.75
        and q["pass_drop"] < 0.16
        and q["sys_floor"] > 3.0
        and q["mcu_floor"] > 2.85
        and q["start"] < 0.0015
        and q["white"] > 4.53
        and abs(q["ready"] - q["target"]) < 0.075,
    )
    # Negative controls must detect the reason for the redesign and the need to qualify the pack.
    spice.check(max(q["cell_peak"] for q in past) > 1.1, "previous precharge")
    spice.check(min(q["sys_floor"] for q in unsafe) < 2.9, "high-ESR sensitivity")
    lines += [
        "PASS previous precharge exceeds 1.1 A in at least one case",
        "PASS high-resistance negative control catches SYS below 2.9 V",
        "The 0.59 ohm design acceptance limit requires measurement. 1.05 ohm is NOT qualified.",
    ]
    (OUT / "precharge.txt").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(*lines[-4:], sep="\n")


if __name__ == "__main__":
    run()
