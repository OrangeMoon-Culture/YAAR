"""Marginal charge of a day of reminders or 100 manual checks. See docs/10 and docs/11."""
import csv
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HEADER = (
    "model,brightness,lights,haptics,wakes,boost_starts,led_writes,rail_ms,lit_ms,"
    "pulse_count,motor_ms,pwm_ms,peak_codes,led_path_mAh,at_80mA_mAh,at_180mA_110ms_mAh"
)


def trace(solo):
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "trace"
        subprocess.run(
            [os.getenv("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
             "-Ifirmware/core", "-iquote", "firmware/simulator", "engineering/agenda_trace.c",
             "firmware/simulator/mock_ring.c", "firmware/core/echo.c",
             "firmware/core/lights.c", "firmware/core/lamp_policy.c", "firmware/core/ring.c",
             "-o", exe], cwd=ROOT, check=True
        )
        return subprocess.check_output([exe, 'solo'] if solo else [exe], cwd=ROOT, text=True).splitlines()


def run(solo=False):
    data = []
    members = ["AK50", "EF47", "AK50D", "EF47D"]
    for line in trace(solo):
        values = list(map(int, line.split(",")))
        model, br, lights, pulse, n, starts, frames, rail, lit, bumps, ms, codes, peak = values
        assert 0 <= lit == rail and 0 <= peak <= 12 * br + 15
        assert bumps == (200 if solo else 15) * pulse and starts == (100 if solo else 10) * lights
        current = 5 if model <= 2 else 73.5 / 37.4
        led = (6.57 * rail + current * codes / 255 * 4.90 / (3.70 * .82) + frames * 9) / 3600000
        # Nominal and sensitivity assumptions, not measured motor current.
        ordinary = led + (.3 * n + ms * 80) / 3600000
        stressed = led + (1.2 * n + 110 * bumps * 180) / 3600000
        if not lights:
            assert led == 0
        assert ordinary < stressed
        name = members[model-1]
        row = [name, *values[1:], *(f"{v:.5f}" for v in (led, ordinary, stressed))]
        data.append(row)
        if model % 2 and br == 90:
            print(name, lights, pulse, *row[-3:])
    assert len(data) == 36
    for i in (0,18):
        assert [r[1:] for r in data[i:i+9]] == [r[1:] for r in data[i+9:i+18]]
    name = "solo" if solo else "agenda"
    with (ROOT / f"verification/{name}-cost.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(HEADER.split(","))
        writer.writerows(data)


if __name__ == "__main__":
    run()
    run(solo=True)
