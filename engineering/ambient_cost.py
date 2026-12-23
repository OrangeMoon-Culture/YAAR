"""E1 exposure, leakage and marginal current on a synthetic one-minute route."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import os
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "verification/E1"
FIELDS = (
    "model scenario mode code leak_mlx shift_ms polls sensor_ms transfers writes pairs "
    "illuminated inconsistent saturated starts frames pwm_ms peak rail_ms dark_ms bag_lit_ms "
    "folded_ms final_ms bright_pwm_ms darkroom_pwm_ms bag_pwm_ms final_pwm_ms final_cap"
).split()


def collect():
    with TemporaryDirectory() as work:
        exe = Path(work) / "ambient"
        files = ["engineering/ambient_trace.c", "firmware/simulator/mock_ring.c"]
        files += [
            f"firmware/core/{n}.c" for n in ("daylight", "echo", "lights", "lamp_policy", "ring")
        ]
        subprocess.run(
            [
                os.getenv("CC", "cc"),
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                "-Ifirmware/core",
                "-iquote",
                "firmware/simulator",
                *files,
                "-o",
                exe,
            ],
            cwd=ROOT,
            check=True,
        )
        data = subprocess.check_output([exe], cwd=ROOT, text=True).splitlines()
    assert len(data) == 1200
    for line in data:
        cells = line.split(",")
        item = dict(
            zip(FIELDS, [int(v) if i != 1 else v for i, v in enumerate(cells)], strict=True)
        )
        yield item


def estimate(r):
    t = 60000.0
    # Pack side on the existing nominal LED path. No estimate of average device load.
    rail = 6.57 * r["rail_ms"]
    light = (73.5 / 37.4) * r["pwm_ms"] / 255 * 4.90 / (3.70 * 0.82)
    frames = 9 * r["frames"]
    # Sensor 3V3 only. 45 uA active at 100 ms, assume the same at 25 ms.
    on = r["sensor_ms"]
    uA = (45 * on + 0.5 * (t - on)) / t
    # 9 clocks per byte: writes address, reg, lo, hi; reads first write
    # address and reg, then read address, lo, hi. Add 100 us per transaction.
    bus = (r["transfers"] * 45 - r["writes"] * 9) * 0.01 + r["transfers"] * 0.1
    # Sensitivity cases include CPU and bus dynamic loads, not idle baseline.
    case = [(uA / 1000 + i * bus / t) * 3.3 / (3.7 * eff) for i, eff in ((3, 0.90), (8, 0.72))]
    led = (rail + light + frames) / t
    return uA, bus, led, *case


def run(check):
    data = list(collect())
    assert len(data) == 2 * 600
    for i in range(600):
        a, b = data[i], data[i + 600]
        assert (a["model"], b["model"]) == (5, 6)
        assert all(a[k] == b[k] for k in FIELDS if k != "model")
    rows = [
        ",".join(
            FIELDS
            + [
                "sensor_uA",
                "window_bus_ms",
                "lamp_mA",
                "window_3mA_90pct_mA",
                "window_8mA_72pct_mA",
            ]
        )
    ]
    box = []
    wrong = []
    for r in data:
        assert r["peak"] <= 3060 and r["illuminated"] <= r["pairs"]
        assert r["saturated"] == 0 and r["sensor_ms"] <= 30000
        if r["scenario"] in ("idle", "sleep") or r["mode"] == 0:
            assert r["transfers"] == 5 and not r["sensor_ms"]
        if r["scenario"] == "solid" and r["mode"] == 2:
            if r["leak_mlx"] <= 850:
                assert r["starts"] == 2 and r["folded_ms"] > 12400 and r["bag_lit_ms"] <= 2600
                assert r["final_cap"] == 255
                box.append(r)
            else:
                assert not r["folded_ms"] and r["bag_lit_ms"] == 15000 and r["starts"] == 2
                assert r["final_cap"] == 255
                wrong.append(r)
        rows.append(",".join([str(r[k]) for k in FIELDS] + [f"{v:.5f}" for v in estimate(r)]))
    assert len(box) == 240 and len(wrong) == 160
    # Stored energy only. The pack draw including inrush, soft-start and
    # controller overhead must be integrated on real boards. Separate from led.
    cap = (REPORT / "capacitance.txt").read_text(encoding="ascii")
    c = [
        list(map(float, t.split()[3:])) for t in cap.splitlines() if t.lstrip().startswith("VLED ")
    ]
    assert c == [[22.100, 9.059, 28.459]] * 2
    assert "4.695 / 4.904 / 5.119" in (REPORT / "electrical.txt").read_text(encoding="ascii")
    nominal = 0.5 * c[0][0] * 4.904**2
    high = 0.5 * c[0][2] * 5.119**2
    notes = [
        "PASS 1200 deterministic 60 s laps. AK50E = EF47E for identical optical stimuli and register mock.",
        "Four 15 s phases: window 740 / 2 / 0.1 / 740 nominal lx. Boundaries shifted by 0 to 548 ms.",
        "No calibrated lid, pack, radio or irradiance model. Non-PWM logic, RF, haptic and display costs excluded.",
        "The bench holds a fixed leak at all nonzero outputs, not a measured transfer function.",
        "PASS 240 solid cover cases through 850 mlx of additional leakage folded and reopened.",
        f"  Light after bag entry {min(r['bag_lit_ms'] for r in box)}..{max(r['bag_lit_ms'] for r in box)} ms.",
        "EXPECTED LIMIT: 160 cases at 900 / 1000 / 2000 / 12000 mlx failed to fold, lit for all 15 s.",
        "  0.1 lx external stimulus. Target <=0.35 lx incremental at the window needs prototype verification.",
        "All 400 solid cover laps: one initial start, one after re-entry into 740 lx, each from a clean pair.",
        f"  One extra fill from 0 V: stored {nominal:.1f} uJ nominal / {high:.1f} uJ high-C high-V case.",
        f"  At assumed 55% transfer, high case {high/0.55:.1f} uJ (~{high/0.55/3.7/60:.2f} uA averaged over a minute at 3.7 V).",
        "  Excludes startup losses, residual charge and converter dynamics. Separate from lamp estimate below.",
        "Samples are taken at the simulated end of integration, thus no exact phase or flicker guarantee.",
        "Nominal pack-side estimates in mA, solid cyan at user code 142, no leakage, median over phase offsets.",
    ]
    for mode in range(3):
        group = [
            r
            for r in data
            if r["model"] == 5
            and r["scenario"] == "solid"
            and r["mode"] == mode
            and r["code"] == 142
            and not r["leak_mlx"]
        ]
        typical = [statistics.median(estimate(r)[i] for r in group) for i in range(5)]
        notes.append(
            f"  {['manual','adaptive','cover'][mode]}: lamp {typical[2]:.4f}, window {typical[3]:.4f} / {typical[4]:.4f}. Sensor on 3V3 alone {typical[0]:.2f} uA."
        )
    notes += [
        "Adaptive has no clean exposure after the last dark-room dim in a solid effect, so it stays dim.",
        "Cover returns to the selected ceiling after a fold or a deliberate clean interval in a sustained rise.",
        "No whole-device runtime prediction. Compare each variant to a controlled physical lap.",
    ]
    for name, out in [("ambient.csv", rows), ("ambient.txt", notes)]:
        path = REPORT / name
        contents = ("\n".join(out) + "\n").encode("ascii")
        if check:
            assert path.read_bytes() == contents, name
        else:
            path.write_bytes(contents)
    print(*notes, sep="\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    run(p.parse_args().check)
