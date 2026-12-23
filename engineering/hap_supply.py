"""D2 rail ramp, charging, rapid discharge and off-domain I2C sensitivity.
These are not measured production limits for CT or QOD. Test every prototype.
"""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import csv
import re
import spice
from spice import check
from raw_panel import BOARDS, REV, OUT, component_map
from capacitance import scan

# Piecewise design envelopes, not device guarantees or predictions.
DRIVE = ((3.19, 0.07), (3.36, 2.10), (3.38, 0.07))
RAMP = (("160u", "180u"), ("288u", "360u"), ("500u", "900u"))
CORE = spice.ROOT / "firmware/core"


def millis(header, name):
    body = (CORE / header).read_text("utf8")
    return int(re.search(rf"^#define\s+{name}\s+(\d+)u$", body, re.M)[1])


GATE_MS = millis("haptics.h", "Y_LRA_RAMP_MS")
DISCHARGE_MS = 20


def verify():
    # Static timeline in the deck. The 4 mA draw starts 2.5 ms from ON even
    # though the MCU does not request activity before its 3 ms wait expires.
    netlist = (spice.ROOT / "hardware/spice/hap_supply.cir").read_text("utf8")
    check(GATE_MS == 3 and "3m .004" in netlist, "requalify the power-up wait")
    check(
        "6.011m 1)" in netlist and f"off FIND V(vdd) AT={6.011 + DISCHARGE_MS:.3f}m" in netlist,
        "measure 20 ms after QOD",
    )
    check(millis("haptics.h", "Y_LRA_COOL_MS") >= DISCHARGE_MS + 1, "discharge before retry")
    check(
        millis("haptics.h", "Y_LRA_CUTOFF_MS") + 10 < millis("controls.h", "Y_MOTOR_LEASE_MS"),
        "cutoff margin",
    )
    for board in BOARDS:
        d = component_map(board)
        p = lambda ref: [x.net for x in d[ref].pads]
        check(p("U14") == ["+3V3", "GND", "HAPTIC", "HAP_CT", "HAP_V", "HAP_V"], "U14")
        check(d["U14"].part == "TI TPS22917DBVR", "switch variant")
        check(d["C47"].value == "180p 50V C0G" and p("C47") == ["HAP_CT", "+3V3"], "CT datum")
        check(d["R17"].value == "100k 1%" and p("R17") == ["HAPTIC", "GND"], "ON bias")
        check(p("U8")[4::5] == ["HAP_V", "HAP_V"], "EN and VDD must switch together")
        check(p("TP17") == ["HAP_V"], "missing ramp test point")
        for ref, pin, net in [("R52", 22, "HAP_SCL"), ("R53", 17, "HAP_SDA")]:
            check(d[ref].value == "2k2 1%" and p(ref) == [net, "HAP_V"], ref)
            members = {c for c in d if net in p(c)}
            if REV == "E1":
                rs = "R57" if pin == 22 else "R56"
                driven = "U8" if pin == 22 else "R63"
                check(members == {rs, driven, ref}, "private I2C trunk")
                for name, ic, terminal in [(rs, "U1", pin)] + (
                    [] if pin == 22 else [("R63", "U8", 3)]
                ):
                    branch = p(ic)[terminal - 1]
                    check(d[name].value == "68 1%" and p(name) == [branch, net], "damping " + name)
                    check({c for c in d if branch in p(c)} == {ic, name}, "private stub")
            else:
                check(p("U1")[pin - 1] == net, "private I2C pin")
                check(members == {"U1", "U8", ref}, "private I2C sharing")
        values = scan(board)[0]
        for name, lower, upper in [("+3V3", 14, 42), ("HAP_V", 3, 7.5), ("VREG_H", 0.55, 1.3)]:
            cap = [v for v in values.values() if v[0] == name]
            check(lower <= sum(v[2] for v in cap) <= sum(v[3] for v in cap) <= upper, name)
    # U14.6 -> U8.10 conductor only. 200 mOhm switch + 40 mOhm routing budget.
    drops = re.findall(
        r"U14 to U8 switched path at 150 mA ([0-9.]+) mV",
        (OUT / "conduction.txt").read_text("utf8"),
    )
    check(len(drops) == len(BOARDS) and max(map(float, drops)) < 6, "path resistance")


def cases():
    for (vo, rs), (rise, delay), core, local, ron, rqod in product(
        DRIVE, RAMP, ("14u", "42u"), ("3u", "8.8u"), (0.1, 0.24), (75, 150, 330)
    ):
        yield "normal", dict(
            vo=vo,
            rs=rs,
            core=core,
            local=local,
            ron=ron,
            rqod=rqod,
            rise=rise,
            delay=delay,
            pull="1e12",
            active=0.096,
        )
    for vo, rs in DRIVE:
        for name, x in (
            ("slow", dict(rise="1.1m")),
            ("abrupt", dict(rise="30u")),
            ("late", dict(delay="2.9m")),
            ("open_qod", dict(rqod="100meg")),
            ("pull_to_core", dict(pull="11k")),
            ("excess_run", dict(active=0.32)),
        ):
            cfg = dict(
                vo=vo,
                rs=rs,
                core="14u",
                local="8.8u",
                ron=0.24,
                rqod=330,
                rise="288u",
                delay="360u",
                pull="1e12",
                active=0.096,
            )
            yield name, dict(cfg, **x)


def evaluate(item):
    i, (tag, cfg) = item
    _, _, v = spice.measurement((i, "hap_supply", cfg))
    start = 1e3 * v["t90"] - 0.50
    rise = 1e6 * (v["t90"] - v["t10"])
    rates = [800 * v["bias"] / rise, 0.001 / (v["t2"] - v["t1"]), 0.0002 / (v["t2"] - v["t18"])]
    check(0 < v["t10"] < v["t1"] < v["t18"] < v["t2"] < v["t90"], ("crossings", i))
    limits = {
        "slope": min(rates) > 3.6,
        "ready": start <= GATE_MS - 1,
        "draw": v["request_max"] <= 0.300,
        "logic": v["rail_min"] >= 2.85,
        "motor": v["vdd_min"] >= 2.70,
        "discharge": v["off"] < 0.050,
        "backfeed": abs(v["bleed"]) < 2e-6 and v["injection"] < 0.20,
    }
    return dict(
        control=tag,
        **{k: x for k, x in cfg.items() if k != "step"},
        slope_10_90_kVs=rates[0],
        slope_1_2_kVs=rates[1],
        slope_18_2_kVs=rates[2],
        rise_us=rise,
        on_ms=start,
        min_core_V=v["rail_min"],
        min_driver_V=v["vdd_min"],
        pk_request_A=v["request_max"],
        pk_ramp_A=v["inrush"],
        ramp_uC=1e6 * v["ramp_charge"],
        off_mV=v["off"] * 1e3,
        leak_uA=1e6 * v["bleed"],
        scl_delta_mV=1e3 * v["injection"],
        rejects=" ".join(k for k, ok in limits.items() if not ok),
    )


def run():
    verify()
    jobs = list(cases())
    with ThreadPoolExecutor(5) as pool:
        data = list(pool.map(evaluate, enumerate(jobs)))
        nominal = [i for i, x in enumerate(data) if x["control"] == "normal"]
        neg = [x for x in data if x["control"] != "normal"]
        errors = [x for x in data if (x["control"] == "normal") == bool(x["rejects"])]
        check(not errors, (len(errors), errors[:2]))
        lines = [
            f"{REV} switched DRV2605L. Behavioral slopes, no silicon or battery qualification.",
            f"{len(nominal)} parameter cases. Commanded 160/288/500 us 10-90%, 180..900 us dead time; 75..330 ohm QOD.",
            "Peak includes 40 mA base. C14+15 plus up to all of C13 charged as a lump. REG decay inside the chip unknown.",
        ]
        worst = set()
        limits = {
            "slope_10_90_kVs": min,
            "slope_1_2_kVs": min,
            "slope_18_2_kVs": min,
            "rise_us": max,
            "on_ms": max,
            "min_core_V": min,
            "min_driver_V": min,
            "pk_request_A": max,
            "pk_ramp_A": max,
            "ramp_uC": max,
            "off_mV": max,
            "scl_delta_mV": max,
        }
        for k, pick in limits.items():
            j = pick(nominal, key=lambda i: data[i][k])
            worst.add(j)
            lines.append(f"{k:20} {pick.__name__} {data[j][k]:.6f}   case {j}")
        change = {}
        repeat = [(i + 1000, (jobs[i][0], dict(jobs[i][1], step="150n"))) for i in sorted(worst)]
        for i, row in zip(sorted(worst), pool.map(evaluate, repeat)):
            check(not row["rejects"], ("refined", i))
            for k in limits:
                rel = abs(data[i][k] - row[k]) / max(0.05, abs(row[k]))
                change[k] = max(change.get(k, 0), rel)
        print("Refinements", change, flush=True)
        check(max(change.values()) < 0.025, "timestep")
        lines.extend(
            [
                f"{len(worst)} extrema recomputed with 150 vs 600 ns steps. Max normalized difference {100*max(change.values()):.4f}% (floor .05 in listed units).",
                f"PASS {len(nominal)} within model assumptions, {len(neg)} negative controls detected.",
            ]
        )
        for x in neg[:6]:
            lines.append(x["control"] + ": " + x["rejects"])
        lines.append(
            "Scope TP17 at U8, REG, ON and driver outputs. Check every re-enable after dips and fast restarts. No guarantee on POR."
        )
    print(*lines, sep="\n")
    with (OUT / "hap_supply.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=["id", *data[0]], lineterminator="\n")
        w.writeheader()
        for i, row in enumerate(data):
            w.writerow(
                dict(id=i, **{k: f"{v:.8g}" if isinstance(v, float) else v for k, v in row.items()})
            )
    (OUT / "hap_supply.txt").write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    run()
