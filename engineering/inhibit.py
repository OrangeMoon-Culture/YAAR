"""U5/U12 joint loss-of-bias experiment. Timing is imposed, not a TLV803E model."""
from concurrent.futures import ThreadPoolExecutor
import csv
from itertools import product
from pathlib import Path
import spice
from spice import ROOT, check

OUT = ROOT / "verification"
if Path(spice.COMMAND).exists():
    spice.COMMAND = str(Path(spice.COMMAND).resolve())


def validate():
    from parts import BOARDS as original, component_map as original_map
    from slim import BOARDS, component_map

    text = (spice.MODEL / "inhibit.cir").read_text("utf8").splitlines()
    for names, parts in ((original, original_map), (BOARDS, component_map)):
        for name in names:
            d = parts(name)
            for n in [21, 25, 26, 27, 28, 29, 30, 51]:
                ref = f"R{n}"
                value = next(row for row in text if row.startswith(ref + " ")).split()[-1]
                if value == "{rt}":
                    value = "1.8k"
                check(spice.resistor_value(d[ref].value.split()[0]) == value, (name, ref))
            for ref, part in {
                "U5": "TI TPS3700DDCR",
                "U12": "TI TLV803EA30DBZR",
                "Q2": "AOS AO3400A",
            }.items():
                check(d[ref].part == part, ref)
            for ref, nets in {
                "U5": "SAFE_NTC GND HOT_IN COLD_IN SYS SAFE_NTC",
                "U12": "GND SAFE_NTC +3V3",
                "R51": "T_OK SAFE_NTC",
                "Q2": "T_OK GND CE_N",
                "Q3": "PG_N +3V3 T_BIAS",
                "C22": "SYS GND",
                "C44": "+3V3 GND",
            }.items():
                check([p.net for p in d[ref].pads] == nets.split(), (name, ref))


def cases():
    # VDD ramps linearly over fall/rise. Edges match the programmed VIT and VHYS.
    for rail, low, ntc, voff, heavy, timing, falling in product(
        (3.24, 3.38),
        (0, 0.65, 1.2, 1.69, 1.75, 2.60, 2.95, 3.00),
        ("7k", "10k", "16k"),
        (-0.030, 0.030),
        (0, 1),
        (0, 1),
        (1e-6, 0.002),
    ):
        trip = 3.08 * (0.98, 1.02)[timing]
        rising = trip * (1.009, 1.015)[timing]
        wait = (0.130, 0.270)[timing]
        # 50 us refers only to the specified large step. Add a much slower
        # hypothetical 5 ms propagation case to exercise short overdrives.
        latency = (0.000050, 0.005)[heavy]
        rise = (0.00115, 0.004)[heavy]
        hold = 0.66 + falling * (rail - trip) / (rail - low) + latency
        start = rise * rising / rail + wait
        retry = 0.70 + rise * (rising - low) / (rail - low) + wait
        cfg = dict(
            rail=rail,
            low=low,
            voff=voff,
            ntc=ntc,
            fall=falling,
            rise=rise,
            start=start,
            hold=hold,
            retry=retry,
            independent=1,
            guard=1,
            cap=("0.4u", "1.3u")[heavy],
            leakage=("1.15u", "-0.2u")[heavy],
            rt=("1782", "1818")[timing],
        )
        yield "candidate", cfg
        if rail == 3.38 and ntc == "10k" and heavy and timing and voff > 0:
            if low <= 0.65:
                yield "same_failed_supply", dict(cfg, independent=0)
            if low >= 2.95:
                yield "missing_U12", dict(cfg, guard=0)


def run():
    inputs = list(cases())
    with ThreadPoolExecutor(max_workers=6) as pool:
        measured = list(
            pool.map(spice.measurement, [(i, "inhibit", cfg) for i, (_, cfg) in enumerate(inputs)])
        )
    rows = [dict(group=g, **cfg, **m) for (g, cfg), (_, _, m) in zip(inputs, measured, strict=True)]
    main = [q for q in rows if q["group"] == "candidate"]
    lines = [
        "Joint inhibit | SYS held at 4.4 V, PGOOD low, no MCU or BQ TS assistance.",
        "U12 piecewise sink assumptions, 50 us / 5 ms propagation scenarios, 130 / 270 ms release.",
        "T_OK initially empty. VDD ramps, then collapses at 660 ms, returns at 700 ms.",
        "CE below 1.4 V counted as potentially permissive. No inference of actual cell current.",
        "                      rail_min_V   count    max_ms   gate_after_21ms_V   CE_min_after_21ms_V",
    ]
    for name in ("candidate", "same_failed_supply", "missing_U12"):
        for low in sorted({r["low"] for r in rows if r["group"] == name}):
            a = [r for r in rows if r["group"] == name and r["low"] == low]
            lines.append(
                f"{name:21} {low:10.2f} {len(a):7} {1e3*max(r['unsafetime'] for r in a):9.3f} {max(r['end_gate'] for r in a):19.4f} {min(r['inactive'] for r in a):21.4f}"
            )
    print(*lines, sep="\n")
    for r in main:
        check(r["running"] < 0.4 and r["active_gate"] >= 2.5 and r["next_on"] < 0.4, r)
        check(min(r[k] for k in ("inactive", "held", "start_off")) >= 1.4, r)
        check(r["end_gate"] < 0.40 and r["unsafetime"] < 0.020 and r["max_drain"] < 0.002, r)
    for name in ("same_failed_supply", "missing_U12"):
        check(all(r["unsafetime"] > 0.035 for r in rows if r["group"] == name), name)
    lines.append(f"Peak C23 discharge {1e3*max(r['max_drain'] for r in main):.3f} mA.")
    lines.append(
        f"PASS {len(main)} bias-loss cases, {len(rows)-len(main)} controls. Verify physical U5/U12/CE timing."
    )
    validate()
    (OUT / "inhibit.txt").write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")
    with (OUT / "inhibit.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(lines[-1])


if __name__ == "__main__":
    run()
