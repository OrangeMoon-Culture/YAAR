"""Marginal energy above hand-idle. Electrical assumptions from docs/07.
Compile actual BLE state machine, renderer, driver and host register model.
"""
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
import os
import subprocess
from consumption import ROOT, PROFILES, table, current
from scenes import trace, evaluate


def run():
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / "invite"
        subprocess.run(
            [
                os.environ.get("CC", "gcc"),
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O3",
                "-Ifirmware/core",
                "-iquote",
                "firmware/simulator",
                "engineering/invitation.c",
                "firmware/simulator/mock_ring.c",
                *(f"firmware/core/{x}.c" for x in ("echo", "lights", "ring", "lamp_policy")),
                "-o",
                exe,
            ],
            cwd=ROOT,
            check=True,
        )
        rows = subprocess.check_output([exe], text=True, cwd=ROOT).splitlines()

    # Extra radio above off. Fast post-contact advertising with ordinary scanning.
    adv = PROFILES["focus"][0]

    def radio(profile):
        _, interval, window = PROFILES[profile]
        return 6.26 * (window + 0.25) / interval + 6.4 * 2.35 / (adv + 5)

    groups = defaultdict(list)
    for rev, scene, level, h, *data in csv.reader(rows):
        phase, total, loops, burst, tail, green, blue, starts, writes, rail, pwm, pulses, ms = map(
            int, data
        )
        assert phase % 100 == 0 and burst + tail <= total and not (scene == "cancelled" and tail)
        assert 0 <= ms <= pulses * 110 and total >= rail >= 0
        assert tail in (0, 5700) and starts == 1 + bool(pulses)
        extra_radio = radio("focus") * burst + radio("radar") * tail
        leds = (
            rail * 6.57
            + (5 if rev == "C2" else 73.5 / 37.4) * pwm / 255 * 4.90 / (3.70 * 0.82)
            + 9 * writes
        )
        fixed = leds + 0.8 * green + 0.6 * blue
        iterations = loops - total / 1000
        nominal = (fixed + extra_radio + 0.3 * iterations + 80 * ms) / 3600
        alt = (fixed + extra_radio * 1.2 + 1.2 * iterations + 180 * 110 * pulses) / 3600
        assert alt > nominal > 0
        groups[rev, scene, level, h].append(
            [
                total,
                burst,
                tail,
                starts,
                writes,
                rail,
                pwm,
                pulses,
                ms,
                extra_radio / 3600,
                leds / 3600,
                nominal,
                alt,
            ]
        )
    assert len(groups) == 48
    reports = []
    for key, values in groups.items():
        assert len(values) == 30
        report = [*key, *[round(mean(v), 5) for v in zip(*values)]]
        reports.append(report)
        if key[2:] == ("90", "1"):
            print(*key[:2], "increment uAh", *report[-2:])
    table(
        "invitation.csv",
        "rev,scene,brightness,haptic,duration_ms,burst_ms,receipt_ms,starts,writes,rail_ms,pwm_ms,pulses,motor_ms,radio_uAh,lights_uAh,increment_uAh,stress_uAh",
        reports,
    )
    idle = trace()
    days = []
    for rev in ("C2", "D2"):
        _, values = evaluate(rev, idle[rev])
        ordinary = values["looking"] * 10
        for n in (0, 10, 30, 60, 120, 240):
            for level in ("24", "90", "255"):
                row = [rev, n, level]
                distribution = {"together": 0.6, "late": 0.1, "unanswered": 0.2, "cancelled": 0.1}
                for alt in (False, True):
                    # Fixed mix. Includes no GATT, display change, press debounce, inrush,
                    # memory housekeeping, extra wake-ups, motion or agenda prompts.
                    uah = sum(
                        p * mean(r[-1 if alt else -2] for r in groups[rev, s, level, "1"])
                        for s, p in distribution.items()
                    )
                    row += [
                        round(uah, 4),
                        round(current("paused", rev, alt) * 10 + n * uah / 1000, 4),
                    ]
                row += [round(ordinary, 4), round(ordinary - row[4], 4)]
                if n == 30 and level == "90":
                    print(*row)
                if n == 0:
                    assert row[4] < row[6] < ordinary
                days.append(row)
    table(
        "hand-day.csv",
        "rev,attempts,brightness,per_tap_uAh,mAh,stress_per_tap_uAh,stress_mAh,quiet_radar_mAh,quiet_radar_minus_hand_mAh",
        days,
    )


if __name__ == "__main__":
    run()
