"""ngspice study of E1 open-drain traces, damping and capacitive load.

Not IBIS. Pin I-V, switching slew, probe load and field-derived L/C require
qualification. Absolute transients outside the model are possible.
"""
import csv
import math
import hashlib
import itertools
import re
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import spice
from spice import check

OUT = spice.ROOT / "verification/E1"
spice.TEMP = spice.TEMP / "E1"
BOARDS = ("AK50E", "EF47E")
MAIN = ("host", "als", "accel", "gauge", "rtc", "driver")
HAP = ("host", "als")
PARAMS = "rail pull damp rd slew lscale cscale extra offset leak".split()


@lru_cache(None)
def board(model, bus):
    data = (OUT / f"{model}-{bus}.inc").read_text("utf8")
    pcb = spice.ROOT / f"hardware/E1/{model}/{model}.kicad_pcb"
    digest = hashlib.sha256(pcb.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    check(data.startswith(f"* {model} {bus} / PCB LF SHA256 {digest}\n"), "regenerate day_bus.py")
    ports = HAP if bus.startswith("HAP_") else MAIN
    for port in ports:
        check(f" {port}=" in data, "missing tap")
    return data, ports


@lru_cache(None)
def network(model, bus, src):
    data, ports = board(model, bus)
    outputs = ports if bus.endswith("SDA") else ("host",)
    check(src in outputs, "illegal SCL source")
    ref = "ret" if src == "als" else "0"
    lines = [
        data,
        f"Bactive active 0 V=V({src},{ref})",
        "Bmonitor drain 0 V={V(ctl)*V(active)/rd}",
        f"Bsink {src} {ref} I=V(drain)",
    ]
    for port in ports[2:]:
        lines += [
            f".meas tran dip_{port} MIN v({port})",
            f".meas tran top_{port} MAX v({port})",
            f".meas tran low_{port} MAX v({port}) FROM=1u TO=5u",
            f".meas tran high_{port} MIN v({port}) FROM=7.5u TO=10u",
        ]
    return "\n".join(lines)


def cases():
    # 3.38 V maximum operation, low-side 2.85 V (2.70 V private rail).
    # Fast surrogate, 80 ohm controller and 133.4 ohm slave are sensitivity
    # levels, never guarantees extrapolated from an IOL test point.
    for m, bus in itertools.product(BOARDS, ("SDA", "SCL", "HAP_SDA", "HAP_SCL")):
        _, ports = board(m, bus)
        hap = ports == HAP
        pull = 2200 if hap else 1690
        for src in ports if bus.endswith("SDA") else ("host",):
            hi = 80 if src == "host" else 133.4
            fast = [3.38, round(pull * 0.99, 3), 0.99, 12, "3n", 1.4, 0.7, "0.1p", "-5m", "-8u"]
            for drive, load, bias, floor in itertools.product(
                range(3), range(2), (-1, 1), range(2)
            ):
                rail = 3.38 if not floor else 2.7 if hap else 2.85
                r, slew = (12, "3n") if drive == 0 else (hi, "10n") if drive == 1 else (hi, "75n")
                cfg = [
                    rail,
                    round(pull * (1 + 0.01 * bias), 3),
                    0.99 if not drive else 1.01,
                    r,
                    slew,
                    1.4 if not load else 0.65,
                    0.7 if not load else 1,
                    ".1p" if not load else "20p",
                    f"{5*bias}m",
                    f"{8*bias}u",
                ]
                yield m, bus, src, "target", dict(zip(PARAMS, cfg))
            yield m, bus, src, "bridged", dict(zip(PARAMS, fast), damp=0.00002)
            yield m, bus, src, "overload", dict(zip(PARAMS, fast), extra="600p", cscale=1)
            yield m, bus, src, "weak", dict(zip(PARAMS, fast), rd=330)

            # Independent adverse polarities, loaded fast edge and long stub.
            for heavy, rail_low in itertools.product((0, 1), repeat=2):
                base = dict(zip(PARAMS, fast))
                base.update(offset="5m" if src == "als" else "-5m", leak="-8u")
                if rail_low:
                    base.update(rail=2.7 if hap else 2.85)
                if heavy:
                    base.update(extra="20p", cscale=1)
                yield m, bus, src, "target", base
                yield m, bus, src, "target", dict(base, rd=hi, damp=1.01, slew="75n")
                yield m, bus, src, "target", dict(
                    base,
                    rd=hi,
                    damp=1.01,
                    offset="5m",
                    leak="8u",
                    pull=round(pull * 1.01, 3),
                    slew="10n",
                )


def measure(item):
    i, case = item
    m, bus, src, tag, cfg = case
    _, _, v = spice.measurement((i, "day_bus", cfg), interconnect=network(m, bus, src))
    check(
        abs(v["source_v"] - v["driver_i"] * cfg["rd"]) < 2e-5
        and abs(v["driver_i"] + v["supply"] + float(cfg["leak"][:-1]) * 1e-6) < 0.1e-6,
        "source monitor",
    )
    check(abs(v["source_v"] - v["low_" + src]) < 0.015, (i, "active endpoint mismatch"))

    def select(prefix):
        return [q for k, q in v.items() if k.startswith(prefix + "_")]

    r = dict(
        low=max(select("low")),
        high=min(select("high")),
        dip=min(select("dip")),
        peak=max(select("top")),
        rise_ns=max(select("tr")) * 1e9,
        fall_ns=max(select("tf")) * 1e9,
        t_low_us=v["lowtime"] * 1e6,
        t_high_us=10.5 - 1e6 * max(v["setup"], v["setup_host"]),
        sink_mA=v["driver_i"] * 1e3,
        als_low=v["low_als"],
        als_dip=v["dip_als"],
    )
    check(all(math.isfinite(q) for q in r.values()), i)
    failures = []
    rail = cfg["rail"]
    for flag, passed in (
        ("VOL", r["low"] <= 0.34),
        ("VIH", r["high"] >= 0.70 * rail),
        ("ring", r["dip"] >= -0.25 and r["peak"] <= min(3.6, rail + 0.25)),
        ("edge", max(r["rise_ns"], r["fall_ns"]) <= 300.0),
        ("hold", r["t_low_us"] >= 4.7 and r["t_high_us"] >= 4.0),
        ("sink", r["sink_mA"] <= 3.0),
    ):
        if not passed:
            failures.append(flag)
    return dict(
        case=i,
        model=m,
        bus=bus,
        source="lra" if src == "als" and bus.startswith("HAP") else src,
        test=tag,
        **{k: cfg[k] for k in PARAMS},
        **{k: round(q, 7) for k, q in r.items()},
        faults=" ".join(failures) or "none",
    )


def sweep():
    plan = list(cases())
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(measure, enumerate(plan)))
        valid = [q for q in rows if q["test"] == "target"]
        print(f"{len(rows)} runs, {len(valid)} target", flush=True)
        worst = {
            min(valid, key=lambda r: r[key])["case"] for key in ("dip", "t_low_us", "t_high_us")
        }
        worst.update(
            max(valid, key=lambda r: r[key])["case"]
            for key in ("peak", "low", "fall_ns", "rise_ns", "sink_mA")
        )
        for bus in ("SDA", "SCL", "HAP_SDA", "HAP_SCL"):
            data = [r for r in valid if r["bus"] == bus]
            worst.update(
                [
                    min(data, key=lambda r: r["dip"])["case"],
                    max(data, key=lambda r: r["rise_ns"])["case"],
                ]
            )
        tests = []
        for i in sorted(worst):
            m, bus, src, tag, cfg = plan[i]
            tests.append((len(rows) + i, (m, bus, src, tag, dict(cfg, step="0.25n"))))
        fine = list(pool.map(measure, tests))
    return rows, fine


def main():
    # Regression for a previous testbench fault. Descriptive comments must
    # never select a different sender or silently eat the .param assignment.
    check(
        spice.params("* tx=0\n.param tx=0\n", {"tx": 2}) == "* tx=0\n.param tx=2\n",
        "directive substitution",
    )
    for data in ("* rd=5\n", ".param rd=0\n.param rd=2\n"):
        try:
            spice.params(data, {"rd": 2})
        except ValueError:
            pass
        else:
            raise AssertionError("ambiguous input was accepted")
    rows, fine = sweep()
    valid = [r for r in rows if r["test"] == "target"]
    check(len(valid) == 720 and len(rows) == 780, "case count")
    check(all(v["faults"] == "none" for v in valid + fine), "target fault")
    lines = [
        "E1 / distributed bus sensitivity / ngspice 36 / engineering screen",
        "Two PCBs, 1 nominal 100 kbit/s bit, SCL host drive, SDA all possible sources.",
        "Private bus far node labelled als in the common circuit means U8 in HAP runs.",
        "Board-derived spans. L 0.65 nH/mm + 1 nH/via times 0.65 or 1.4. C allowances x0.7 or x1.",
        "0.1 or 20 pF extra at far node. +/−5 mV offset, +/−8 uA leakage, 1% resistors.",
        "12..133.4 ohm resistive switches, command transitions 3..75 ns. No I/O clamps or coupled fields.",
        "Not IBIS. Low and high plateaus sampled at all ports. Edge times only at host and U15 or U8.",
        "The 30/70% windows below assume a 5 us driven half-cycle, not actual TWIM timing.",
        "Required: 0.34 V settled low, 70% VDD high, −0.25..min(VDD+0.25,3.6) V, 300 ns edges, 3 mA static sink.",
        "High-window estimate >=4.0 us and low interval >=4.7 us. These are single-bit screens only.",
        "PASS 720/720 target sweeps, over 20 board / signal / driver combinations.",
    ]
    for condition, flag in (("bridged", "ring"), ("overload", "edge"), ("weak", "VOL")):
        bad = [x for x in rows if x["test"] == condition]
        check(len(bad) == 20 and all(flag in q["faults"].split() for q in bad), condition)
        lines.append(f"PASS 20/20 {condition} controls detected ({flag}).")
    for m in BOARDS:
        for bus in ("SDA", "SCL", "HAP_SDA", "HAP_SCL"):
            group = [r for r in valid if r["model"] == m and r["bus"] == bus]

            def peak(k):
                return max(v[k] for v in group)

            def low(k):
                return min(v[k] for v in group)

            lines.append(
                f"{m} {bus:7} {len(group):3}   VOL {peak('low'):.4f} V   swing {low('dip'):.4f}..{peak('peak'):.4f} V   "
                f"rise {peak('rise_ns'):.2f} ns   fall {peak('fall_ns'):.2f} ns   "
                f"low/high {low('t_low_us'):.3f}/{low('t_high_us'):.3f} us min"
            )
    lines.append(f"{len(fine)} selected extrema rerun at 0.25 ns instead of 1 ns.")
    for k, limit in [
        ("low", 0.003),
        ("dip", 0.005),
        ("peak", 0.005),
        ("rise_ns", 1.0),
        ("fall_ns", 1.0),
        ("t_low_us", 0.003),
        ("t_high_us", 0.003),
    ]:
        delta = max(abs(r[k] - rows[r["case"] - len(rows)][k]) for r in fine)
        check(delta < limit, (k, delta))
        lines.append(f"   {k:12} absolute change <= {delta:.7f}")
    lines.append(
        "Measure every populated board with low-capacitance probes. Verify pin limits, timing, noise and ACK on real parts."
    )
    (OUT / "day_bus.txt").write_text("\n".join(lines) + "\n", "utf8", newline="\n")
    with (OUT / "day_bus.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, [*rows[0], "step_ns", "repeat_of"], lineterminator="\n")
        w.writeheader()
        for r in rows + fine:
            i = r["case"] - len(rows)
            w.writerow(dict(r, step_ns=0.25 if i >= 0 else 1, repeat_of=i if i >= 0 else ""))
    print(*lines, sep="\n")


if __name__ == "__main__":
    main()
