"""Measure renderer duty cycles, then estimate current with explicit electrical hypotheses."""
import os
import subprocess
import tempfile
from pathlib import Path

from consumption import ROOT, PROFILES, table, current


def trace():
    with tempfile.TemporaryDirectory() as d:
        exe = Path(d) / "render"
        subprocess.run(
            [
                os.environ.get("CC", "cc"),
                "-std=c11",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Ifirmware/core",
                "firmware/core/echo.c",
                "firmware/core/lights.c",
                "engineering/energy_trace.c",
                "-o",
                str(exe),
            ],
            cwd=ROOT,
            check=True,
        )
        return {
            rev: subprocess.check_output([str(exe), rev], cwd=ROOT, text=True).splitlines()
            for rev in ("C2", "D2")
        }


def evaluate(rev, lines):
    result, values = [], {}
    for line in lines:
        name, profile, *data = line.split()
        adv, interval, window, step, ms, n, lit, blue, green, code_ms, updates, level = map(
            int, data
        )
        assert (adv, interval * 0.625, window * 0.625) == PROFILES[profile]
        assert ms == n * step and 0 <= lit <= ms and 0 <= updates <= n
        base = current(profile, rev)
        # EP_SYNC with solid effect is TX-only but still redrawn every 40 ms.
        if profile == "beacon" and step == 40:
            base += 0.3 * (1 / 40 - 1 / 1000)
        if profile == "radar" and step == 40:
            base += 0.3 * (1 / 40 - 1 / 70)
        led_ma = 5 if rev == "C2" else 73.5 / 37.4
        sink = code_ms / 255 / ms * led_ma
        # Conservative: keep the LED driver awake through brief zero-PWM slots.
        fixed = (6.5 + 0.03 + 0.04) if lit else 0
        boost = sink * 4.90 / (3.70 * 0.82)
        # 100 kHz, 32 octets per changed frame with ACK, plus software overhead.
        # 3 mA combined incremental TWIM, CPU and pull-ups during the transfer.
        twim = updates * 3.0 * 3.0 / ms
        # VF at low currents is unknown here. Use 0.6 / 0.8 mA through R36 / R37.
        indicators = (blue * 0.6 + green * 0.8) / ms
        total = base + fixed + boost + twim + indicators
        values[name] = total
        result.append(
            [
                rev,
                name,
                profile,
                level,
                *(
                    round(x, 4)
                    for x in (
                        lit / ms,
                        updates * 1000 / ms,
                        base,
                        indicators,
                        twim,
                        fixed,
                        sink,
                        boost,
                        total,
                        400 / total,
                    )
                ),
            ]
        )
    assert values["eco-still"] < values["eco-moving"] < values["looking"] < values["arrival"]
    assert values["quiet"] < values["reduced-heart"] < values["solid-max"]
    assert abs(values["pocket"] - current("beacon", rev)) < 1e-9
    assert abs(values["hand-idle"] - current("paused", rev)) < 1e-9
    return result, values


ITINERARY = {
    "fair": {
        "pocket": 60,
        "looking": 300,
        "eco-still": 60,
        "party": 84,
        "arrival": 6,
        "reduced-heart": 90,
    },
    "show": {"solid-max": 240, "party": 120, "looking": 240},
    "matinee": {"pocket": 60, "looking": 240, "quiet": 180, "reduced-heart": 120},
}


def itineraries(systems):
    rows = []
    for rev, values in systems.items():
        for day, segments in ITINERARY.items():
            assert sum(segments.values()) == 600
            base = sum(values[name] * minutes / 60 for name, minutes in segments.items())
            for extra in (0, 2, 8):
                total = base + 10 * extra
                rows.append(
                    [rev, day, extra, round(base, 2), round(total, 2), round(400 - total, 2)]
                )
    table(
        "day_budgets.csv", "rev,plan,extra_mA,scenes_mAh,total_10h_mAh,remaining_from_400_mAh", rows
    )


def run():
    lines = trace()
    rows, systems = [], {}
    for rev in ("C2", "D2"):
        result, systems[rev] = evaluate(rev, lines[rev])
        rows.extend(result)
        print(rev, {name: round(val, 3) for name, val in systems[rev].items()})
    itineraries(systems)
    assert systems["D2"]["solid-max"] < systems["C2"]["solid-max"]
    table(
        "load_scenes.csv",
        "rev,scene,profile,brightness,visible_fraction,updates_Hz,unlit_mA,indicators_mA,"
        "twim_mA,driver_mA,LED_sink_mA,boost_in_mA,total_pack_mA,hours_400mAh",
        rows,
    )


if __name__ == "__main__":
    run()
