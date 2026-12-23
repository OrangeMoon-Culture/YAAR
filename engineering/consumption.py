"""Unplugged charge estimates, not battery-life measurements or guaranteed maxima.

The radio model assumes the minimum selected controller interval + uniform
0..10 ms link-layer delay.  Scan tails and event durations are hypotheses.
The profiles are compared with compiled firmware by engineering/energy_trace.c.
"""
from pathlib import Path
import csv
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "verification"
sys.path.insert(0, str(ROOT / "hardware" / "source"))
import parts
import slim

# adv ms, scan interval ms, RX window ms
PROFILES = {
    "beacon": (640, 0, 0),
    "rest": (480, 1000, 20),
    "economy": (320, 400, 25),
    "radar": (180, 267.5, 66.875),
    "focus": (100, 100, 72.5),
    "team": (120, 212.5, 98.75),
    "sync": (160, 401.875, 66.875),
    "paused": (0, 0, 0),
}
# Typical scenario / stress alternative in uA, see docs/07. Never sum datasheet
# limits from unlike test conditions and call the result a guaranteed corner.
CHIPS = {
    "E73-2G4M08S1C": (5, 20, "assumed: System ON, retained RAM, LFRC, WDT, GPIO"),
    "BQ24074": (4.3, 6.5, "sleep, battery only, no VBUS"),
    "SGM2210-3.3": (36.3, 61, "IQ + EN; extrapolated VIN headroom"),
    "SGM2210-3.0": (36.3, 61, "IQ + EN; extrapolated VIN headroom"),
    "LP5030": (0.2, 1, "EN low"),
    "TPS3700": (6, 13, "5 V reference, assumed near battery voltage"),
    "LIS2DW12": (1, 4, "12.5 Hz LP1 / LP4 sensitivity"),
    "TPS22919": (0.002, 0.8, "EN low"),
    "DRV2605L": (0, 0, "switched HAP_V off, powered leakage charged to U14"),
    "TPS22917": (0.010, 0.25, "off, VOUT at ground; 25 C typ / up to 105 C"),
    "TPS61252": (0.85, 3.5, "EN low"),
    "MAX17048": (4, 40, "hibernate / active (23 typ, 40 max in active mode)"),
    "RV-3032-C7": (0.16, 0.21, "3 V, no backup, CLKOUT unloaded"),
    "TLV803EA30": (0.25, 1, "3.3 V, reset released"),
    "TLV803EA26": (0.25, 1, "3.3 V, reset released"),
}
FAMILIES = {"C2": parts, "D2": slim}


def budget(rev):
    group = FAMILIES[rev]
    result = []
    for board in group.BOARDS:
        cm = group.component_map(board)
        rows = [[ref, c.value, *CHIPS[c.value]] for ref, c in cm.items() if ref.startswith("U")]
        assert len(rows) == (14 if rev == 'D2' else 13) and cm["R21"].value == "47k 1%"
        assert cm["R4"].value == "1M 1%" and cm["R5"].value == "470k 1%"
        assert cm["R14"].value == ("14k7 1%" if rev == "C2" else "37k4 1%")
        rows.sort(key=lambda row: int(row[0][1:]))
        rows.extend(
            [
                ["R4+R5", "ADC", 3700 / 1470, 4230 / (1470 * 0.99), "divider, 3.70 / 4.23 V"],
                [
                    "R21",
                    "CE_N",
                    3700 / 332,
                    4230 / (47 * 0.99 + 200),
                    "assumed CE pull-down 285k / 200k; possible overlap with BQ sleep spec",
                ],
                ["PCB", "parasitics", 5, 25, "allocation: FET/TVS leakage, pads, pack protector"],
            ]
        )
        assert not result or result == rows, "size-specific draw needs a separate model"
        result = rows
    return result


def current(name, rev, stress=False):
    """mA, inactive LEDs and no incoming traffic work."""
    a, i, w = PROFILES[name]
    awake_ms = (
        1000 if name in ("beacon", "paused") else 40 if name in ("sync", "team", "focus") else 70
    )
    fixed = sum(row[2 + int(stress)] for row in budget(rev)) / 1000
    # Charge per loop body + calibration, occasional bus access and timers.
    processing = (1.2 if stress else 0.3) / awake_ms + (0.025 if stress else 0.005)
    scan = (w + 0.25) / i if w else 0
    adv = 6.4 * 2.35 / (a + 5) if a else 0
    return fixed + processing + (6.26 * scan + adv) * (1.20 if stress else 1)


def table(path, header, rows):
    with (OUT / path).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header.split(","))
        w.writerows(rows)


def publish():
    OUT.mkdir(parents=True, exist_ok=True)
    base, power = [], []
    for rev in FAMILIES:
        for ref, val, nominal, alt, note in budget(rev):
            base.append([rev, ref, val, round(nominal, 4), round(alt, 4), note])
        for name, params in PROFILES.items():
            typ, sensitivity = current(name, rev), current(name, rev, True)
            assert sensitivity > typ > 0
            power.append(
                [
                    rev,
                    name,
                    *params,
                    round(typ, 4),
                    round(sensitivity, 4),
                    round(400 / typ, 1),
                    round(400 / sensitivity, 1),
                ]
            )
        assert current("paused", rev) < current("beacon", rev) < current("rest", rev)
        assert current("rest", rev) < current("economy", rev) < current("radar", rev)
        assert current("radar", rev) < 2 < current("focus", rev)
    assert (
        current("beacon", "C2") < 0.15 < current("beacon", "C2", True)
    ), "re-evaluate 150 uA sensitivity"
    assert abs(current("paused", "C2") - current("paused", "D2") - 0.03629) < 1e-8
    table("standby.csv", "rev,ref,value,typ_scenario_uA,alternative_uA,assumption", base)
    table(
        "radio_power.csv",
        "rev,profile,adv_ms,scan_ms,window_ms,unlit_mA,"
        "alternative_mA,hours_400mAh_unlit,hours_400mAh_alternative",
        power,
    )
    return power


if __name__ == "__main__":
    for row in publish():
        print(*row)
