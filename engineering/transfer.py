"""Bound D2 panel and haptic supply demands. ngspice sensitivity, not controller validation."""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import csv
import re
import spice
from spice import check
from slim import BOARDS, component_map

OUT = spice.ROOT / "verification/D2"
SOURCES = {
    "battery": dict(maxin=0, after=0, fallat="1.01m"),
    "default": dict(maxin=0.09, after=0.09, fallat="1.01m"),
    "weak_lost": dict(maxin=0.06, after=0, fallat="1.02m"),
    "unplugged_early": dict(maxin=0.366, after=0, fallat=".98m"),
    "unplugged_loaded": dict(maxin=0.366, after=0, fallat="1.013m"),
    "derated": dict(maxin=0.366, after=0.06, fallat="1.04m"),
}
DEMANDS = {
    "glass_packet": dict(e=0.260, h=0, width="40u"),
    "glass_long": dict(e=0.260, h=0, width="2m"),
    "haptic": dict(e=0, h=0.100, width="2m"),
}
LEVELS = {"glass": (3.62, 3.8, 4.23), "haptic": (3.4, 3.6, 4.23)}
CORNERS = (
    dict(path=0.25, lead="100n", rf=0.12, wake=".5u", gap=0.02, dropout=0.80),
    dict(path=0.59, lead=".3u", rf=0.52, wake="2u", gap=0.04, dropout=1.25),
    dict(path=0.59, lead="1u", rf=0.52, wake="12u", gap=0.04, dropout=1.25),
)


def cases():
    for demand, load in DEMANDS.items():
        motor = demand == "haptic"
        for cell, source, corner, k in product(
            LEVELS[demand.split("_")[0]], SOURCES, range(3), range(2)
        ):
            cfg = dict(
                cell=cell,
                **SOURCES[source],
                **CORNERS[corner],
                **load,
                cbat=("10u", "29u")[k],
                csys=("13u", "34u")[k],
                ccore=("14u", "42u")[k],
                cglass=("5.5u", "13.5u")[k],
            )
            if motor:
                cfg.update(cglass="10p", rf=1e6, rh=0.24, ch=("3u", "7.5u")[k])
            yield (demand, source, corner, k, "normal"), cfg
            if (
                corner == 1
                and cell == 3.62
                and demand == "glass_long"
                and source in ("battery", "unplugged_loaded")
            ):
                # Intentionally high burden or insufficient cell. Never command a board to do this.
                for name, fault in (
                    ("low_cell", dict(cell=3.40)),
                    ("contact", dict(path=1.05)),
                    ("flex", dict(rf=1.3)),
                    ("overlap", dict(h=0.10, width="100u")),
                    ("overlap_long", dict(h=0.10, width="240u")),
                ):
                    if fault.get("h"):
                        fault.update(rh=0.24, ch=("3u", "7.5u")[k])
                    yield (demand, source, corner, k, name), dict(cfg, **fault)


def acceptable(demand, m):
    if m["logic"] < 2.85 or m["syslo"] < 2.7 or m["passpk"] > 0.3001 or m["packpk"] > 0.75:
        return False
    if demand == "haptic":
        return m["haplo"] >= 2.70 and m["hmin"] >= 0.1 and m["hrev"] <= 0.20
    # Panel logic, high and low levels, and rail differential in both directions.
    return (
        m["panel"] >= 2.80
        and m["maxdrop"] <= 0.35
        and m["reverse"] >= -0.2
        and min(m["busyh"], m["gpioh"], m["gpiol"]) >= 0.09
    )


def evaluate(item):
    i, (tag, cfg) = item
    _, _, m = spice.measurement((i, "transfer", cfg))
    keep = (
        "syslo",
        "logic",
        "panel",
        "batlo",
        "maxdrop",
        "reverse",
        "busyh",
        "gpioh",
        "gpiol",
        "passpk",
        "packpk",
        "haplo",
        "hmin",
        "hrev",
    )
    requested = 0.04 + cfg["e"] + cfg["h"]
    voltage = acceptable(tag[0], m)
    return dict(
        zip(("demand", "source", "corner", "caps", "type"), tag),
        cell=cfg["cell"],
        **{key: m[key] for key in keep},
        request_A=round(requested, 4),
        voltage_ok=int(voltage),
        accepted=int(voltage and requested <= 0.300001),
    )


def verify_components():
    for board in BOARDS:
        cm = component_map(board)
        for ref, model in [
            ("U2", "BQ24074"),
            ("U3", "SGM2210-3.3"),
            ("U7", "TPS22919"),
            ("U8", "DRV2605L"),
            ("U13", "TLV803EA26"),
            ("U14", "TPS22917"),
        ]:
            check(cm[ref].value == model, (board, ref))
    text = (OUT / "paper.txt").read_text("utf8")
    peak = float(re.search(r"Packets: max source peak ([0-9.]+) mA", text)[1])
    check(peak <= 260, "panel current exceeds transfer envelope")
    text = (OUT / "capacitance.txt").read_text("utf8")
    for rail, lower, upper in [
        ("BAT", 10, 29),
        ("SYS", 13, 34),
        ("+3V3", 14, 42),
        ("EPD_V", 5.5, 13.5),
        ("HAP_V", 3, 7.5),
    ]:
        entries = [
            line.split() for line in text.splitlines() if line.strip().startswith(rail + " ")
        ]
        check(
            len(entries) == 2
            and all(float(t[-2]) >= lower and float(t[-1]) <= upper for t in entries),
            rail,
        )


def run():
    verify_components()
    scenarios = list(cases())
    with ThreadPoolExecutor(8) as pool:
        rows = list(pool.map(evaluate, enumerate(scenarios)))
        normal = [i for i, r in enumerate(rows) if r["type"] == "normal"]
        neg = [i for i, r in enumerate(rows) if r["type"] != "normal"]
        check(len(normal) == 324 and len(neg) == 20, "incomplete scenarios")
        report = [
            "YAAR D2 / forced DC draws at the panel and haptic rail. No feedback or lithium qualification.",
            "Input 40 mA logic plus 15 mA SYS. Glass 260 mA for 40 us / 2 ms. LRA driver 100 mA for 2 ms.",
            "Totals include pressure controls. Check only panel-related columns for glass cases.",
            "Assume <=0.59 ohm battery path and <=0.52 ohm from the regulator output to glass.",
            "Monitor C2 separately. Its ERM regulator and complete module are different.",
        ]
        extrema = set()
        for demand in DEMANDS:
            ids = [i for i in normal if rows[i]["demand"] == demand]
            metrics = ["syslo", "logic", "packpk", "passpk"]
            if demand != "haptic":
                metrics += ["panel", "maxdrop", "reverse", "busyh", "gpioh", "gpiol"]
            else:
                metrics += ["haplo", "hmin", "hrev"]
            scores = []
            for key in metrics:
                pick = max if key in ("maxdrop", "hrev", "packpk", "passpk") else min
                index = pick(ids, key=lambda j: rows[j][key])
                extrema.add(index)
                scores.append(f"{key}={rows[index][key]:.5f}")
            report.append(
                demand
                + " "
                + str(sum(rows[i]["accepted"] for i in ids))
                + "/"
                + str(len(ids))
                + " [V,A] "
                + ", ".join(scores)
            )
        fine = [
            (i + 1000, (scenarios[i][0], dict(scenarios[i][1], step="75n")))
            for i in sorted(extrema)
        ]
        change = 0
        for i, y in zip(sorted(extrema), pool.map(evaluate, fine)):
            check(y["accepted"] == rows[i]["accepted"], "step-sensitive decision")
            for k in ("syslo", "panel", "logic", "maxdrop", "packpk", "passpk", "haplo", "hrev"):
                if y["demand"] == "haptic" and k in ("panel", "maxdrop"):
                    continue
                change = max(change, abs(y[k] - rows[i][k]))
        report.append(
            f"{len(fine)} limiting cases at 75 ns vs 300 ns; maximum absolute metric change {change:.6f} V or A."
        )
    failures = [i for i in normal if not rows[i]["accepted"]]
    misses = [i for i in neg if rows[i]["accepted"]]
    masked = sum(rows[i]["voltage_ok"] for i in neg if rows[i]["type"].startswith("overlap"))
    report.append(
        f"Overlapping 400 mA requests: {masked}/8 had no simulated voltage violation but exceed 300 mA and must be blocked upstream."
    )
    report.append(
        f"{len(normal)-len(failures)}/{len(normal)} target cases, {len(neg)-len(misses)}/{len(neg)} controls rejected."
    )
    print(*report, sep="\n")
    if failures or misses:
        for indices in (failures, misses):
            for i in indices[:2]:
                print(i, rows[i])
        raise RuntimeError("Review supply assumptions")
    check(change <= 0.003, "refine timestep")
    with (OUT / "transfer.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (OUT / "transfer.txt").write_text("\n".join(report) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    run()
