"""Exercise the E1 controller with source-specific optical feedback (WSL GCC)."""
from pathlib import Path
from itertools import product
from tempfile import TemporaryDirectory
import tarfile
import argparse
import csv
import hashlib
import io
import os
import statistics
import subprocess
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "verification/E1"
WORK = ROOT / ".work/test"
EXE = WORK / "return"
BASE = WORK / "return-112"
REV = "9f984e9231377879e0e3bbc3e225d08a47939bca"
PARTS = tuple(f"D{i}_ulx" for i in (*range(1, 11), 17, 18, 19, 20))
FIELDS = "id folded first_dark unlit mask_time mid_cap recover end_cap settled on_time at_12 peak rising pairs unstable raises stops starts writes mid_starts pwm_ms mid_pwm_ms initial_cap dropped exit_cap mid_cut after_cut min_rest off_delay".split()


def compile_exe(exe=EXE, extra=(), path=ROOT, window=None, rail=None):
    WORK.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            os.getenv("CC", "gcc"),
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            "-I" + str(path / "firmware/core"),
            "-iquote",
            str(path / "firmware/simulator"),
            "-iquote",
            "firmware/simulator",
            *extra,
            "engineering/return_trace.c",
            *[
                window
                if window and n == "daylight"
                else rail
                if rail and n == "ring"
                else path / "firmware/core" / (n + ".c")
                for n in ("echo", "lights", "daylight", "lamp_policy", "ring")
            ],
            path / "firmware/simulator/mock_ring.c",
            "firmware/simulator/lightbox.c",
            "-o",
            exe,
        ],
        cwd=ROOT,
        check=True,
    )


def baseline():
    # Extract only referenced project C sources, without checking out or
    # changing the working tree. No network access or prebuilt binaries.
    selected = [
        "firmware/core",
        "firmware/simulator/mock_ring.c",
        "firmware/simulator/mock_ring.h",
        "firmware/simulator/mock_window.h",
    ]
    buf = subprocess.check_output(["git", "archive", "--format=tar", REV, *selected], cwd=ROOT)
    with TemporaryDirectory() as td, tarfile.open(fileobj=io.BytesIO(buf), mode="r:") as arc:
        path = Path(td)
        for item in arc:
            if not (item.isfile() and item.name.endswith((".c", ".h"))):
                continue
            target = (path / item.name).resolve()
            assert target.is_relative_to(path) and target.parent.name in ("core", "simulator")
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(arc.extractfile(item).read())
        compile_exe(BASE, path=path)


def sources():
    with (OUT / "transfer-optical.csv").open(encoding="utf8", newline="") as f:
        cases = list(csv.DictReader(f))
    assert len(cases) == 424
    for r in cases:
        r["coef"] = tuple(int(r[k]) for k in PARTS)
        assert all(v >= 0 for v in r["coef"])
        r["model"] = 5 if r["board"] == "AK50E" else 6
    return cases


def worst(cases):
    return [
        max(
            (r for r in cases if (r["model"], r["profile"]) == (m, g)),
            key=lambda x: sum(x["coef"][:10]),
        )
        for m, g in product((5, 6), ("Daily", "Vault"))
    ]


def trial(
    r,
    kind="base",
    ambient=100,
    gain=100,
    mode=2,
    code=255,
    color=0,
    effect=2,
    offset=0,
    pct=100,
    period=40,
    floor=0,
    mask=0,
    reduced=0,
    duration=12000,
    debug=0,
):
    opt = dict(
        kind=kind,
        m=r["model"],
        profile=r["profile"],
        front=r["front_mm"],
        side=r["side_mm"],
        rho=r["rho"],
        seed=r["seed"],
        code=code,
        color=color,
        effect=effect,
        mode=mode,
        offset=offset,
        ambient=ambient,
        duration=duration,
        gain=gain,
        floor=floor,
        pct=pct,
        phase=offset * 971 % 12288,
        mask=mask,
        reduced=reduced,
        debug=debug,
        period=period,
    )
    return opt, r["coef"]


def results(seq, exe=EXE):
    cfg = list(seq)
    s = io.StringIO()
    for i, (row, v) in enumerate(cfg):
        print(i, row["m"], *list(row.values())[7:], *v, file=s)
    received = subprocess.run(
        [exe], text=True, input=s.getvalue(), stdout=subprocess.PIPE, check=True
    ).stdout.splitlines()
    assert len(received) == len(cfg)
    for i, (line, (opt, _)) in enumerate(zip(received, cfg, strict=True)):
        y = dict(zip(FIELDS, map(int, line.split(",")), strict=True))
        assert i == y.pop("id")
        for key in ("first_dark", "recover"):
            y[key] -= 1  # -1 if no event
        yield opt | y


def no_crossing():
    """Ablate only the one-pair hallway retry. Never modify production files."""
    target = WORK / "return-no-retry"
    s = (ROOT / "firmware/core/daylight.c").read_text(encoding="utf8")
    anchor = "w->crossing = qualified &&"
    assert s.count(anchor) == 1
    with TemporaryDirectory() as td:
        path = Path(td) / "hold.c"
        path.write_text(s.replace(anchor, "w->crossing = false && qualified &&"), encoding="utf8")
        compile_exe(target, window=path)
    return target


def constant_gap():
    target = WORK / "return-no-jitter"
    text = (ROOT / "firmware/core/ring.c").read_text(encoding="utf8")
    anchor = "now-r->lit>(unsigned)keep"
    assert text.count(anchor) == 1
    with TemporaryDirectory() as td:
        path = Path(td) / "rail.c"
        path.write_text(text.replace(anchor, "now-r->lit>250u"), encoding="utf8")
        compile_exe(target, rail=path)
    return target


def aggregate(rows):
    buf = io.StringIO()
    csv.DictWriter(buf, list(rows[0]), lineterminator="\n").writerows(rows)
    k = rows[0]
    assert all(
        (r["kind"], r["mode"], r["mask"], r["gain"], r["ambient"], r["floor"])
        == (k["kind"], k["mode"], k["mask"], k["gain"], k["ambient"], k["floor"])
        for r in rows
    )
    return dict(
        series=k["kind"],
        mode=k["mode"],
        mask=k["mask"],
        mlx=k["ambient"],
        gain_pct=k["gain"],
        floor_mlx=k["floor"],
        n=len(rows),
        folds=sum(r["first_dark"] >= 0 for r in rows),
        last_fold_ms=max(r["first_dark"] for r in rows),
        back_full=sum(r["exit_cap"] == 255 for r in rows),
        last_full_ms=max(r["recover"] for r in rows),
        extra_mid=sum(r["mid_starts"] > 1 for r in rows),
        starts_max=max(r["starts"] for r in rows),
        shortest_off_ms=min((r["min_rest"] for r in rows if r["min_rest"]), default=0),
        last_off_ms=max(r["off_delay"] for r in rows),
        peak_mlx=max(r["peak"] for r in rows),
        at_12_mlx=max(r["at_12"] for r in rows),
        pwm_ms_mid_median=int(statistics.median(r["mid_pwm_ms"] for r in rows)),
        records_sha256=hashlib.sha256(buf.getvalue().encode("ascii")).hexdigest(),
    )


def to_csv(rows):
    assert rows
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def presets(check):
    """Same four peak scenes for native and browser regressions. No scene supplied by GATT."""
    data = [
        "/* Generated by engineering/return_study.py. Physical D1..10, D17..20, micro-lux. */",
        "static const uint32_t optics_peaks[4][LB_SOURCES] = {",
    ]
    for r in worst(sources()):
        data.append(
            f'    /* {r["board"]} {r["profile"]}, {r["front_mm"]}/{r["side_mm"]} mm, seed {r["seed"]} */'
        )
        data.append("    {" + ", ".join(map(str, r["coef"])) + "},")
    data.append("};")
    target = ROOT / "firmware/simulator/returns.h"
    content = ("\n".join(data) + "\n").encode("ascii")
    if check:
        assert target.read_bytes() == content, target
    else:
        target.write_bytes(content)


def run(check=False):
    presets(check)
    compile_exe()
    baseline()
    ablate = no_crossing()
    gap = constant_gap()
    src = sources()
    peak = worst(src)
    ledger, samples = [], []
    table = {}

    def batch(name, seq, exe=EXE):
        values = list(results(seq, exe))
        summary = aggregate(values)
        assert name == summary["series"]
        ledger.append(summary)
        key = name, summary["mlx"], summary["gain_pct"], summary["mask"], summary["floor_mlx"]
        assert key not in table
        table[key] = summary
        for q in ("first_dark", "recover", "mid_starts", "starts", "at_12", "peak"):
            row = max(values, key=lambda v: v[q])
            samples.append(dict(stat=q, **row))
        return values

    # Mechanical samples with distinct coefficients. Exercise all colours and effects.
    for a in (100, 550, 2000):
        group = batch(
            "grid",
            (
                trial(r, "grid", ambient=a, color=c, effect=e, offset=(c * 13 + e * 37) % 570)
                for r, c, e in product(src, range(8), range(3))
            ),
        )
        assert all((v["first_dark"] >= 0) == (a != 2000) and v["exit_cap"] == 255 for v in group)
        assert all(v["starts"] == 2 for v in group)
        print("grid", a, aggregate(group)["n"], flush=True)
    for a, g in product((100, 550, 2000), (100, 300, 650)):
        for name, exe, mask in (
            ("1.12", BASE, 0),
            ("1.12", BASE, 1),
            ("1.12", BASE, 2),
            ("1.13", EXE, 0),
        ):
            group = batch(
                name,
                (
                    trial(r, name, ambient=a, gain=g, offset=o, color=c, effect=e, mask=mask)
                    for r, o, c, e in product(peak, (0, 93, 375), range(8), range(3))
                ),
                exe,
            )
            if name == "1.13":
                assert all((v["first_dark"] >= 0) == (a != 2000) for v in group)
                assert all(v["exit_cap"] == 255 and v["starts"] == 2 for v in group)
    print("peak comparisons", flush=True)
    # An unchanged mode is compared field-by-field including traffic, PWM and timing.
    for a, mode in product((100, 2000), (0, 1)):
        name = "identity" + str(mode)
        seq = [
            trial(r, name, ambient=a, gain=650, mode=mode, offset=o, color=c, effect=e)
            for r, o, c, e in product(peak, (0, 93, 375), range(8), range(3))
        ]
        assert batch(name, seq) == list(results(seq, BASE))
    # Explore light level transitions and oscillator uncertainty at three phase extremes.
    for a, g in product((100, 550, 2000, 8000, 30000, 120000, 230000, 650000), (100, 650)):
        for name, exe in (("instant", ablate), ("doorway", EXE)):
            group = batch(
                name,
                (
                    trial(r, name, ambient=a, gain=g, offset=o, pct=p, effect=e)
                    for r, o, p, e in product(peak, range(0, 670, 33), (70, 100, 130), range(3))
                ),
                exe,
            )
            assert all((v["first_dark"] >= 0) == (a < 1000) and v["exit_cap"] == 255 for v in group)
            if name == "doorway" and (a != 8000 or g == 100):
                assert not any(v["mid_starts"] > 1 for v in group)
    print("doorways", flush=True)
    for a, g in product((100, 550, 2000, 5000, 30000), (100, 650, 1600)):
        group = batch(
            "linger",
            (
                trial(
                    r,
                    "linger",
                    ambient=a,
                    gain=g,
                    offset=o,
                    pct=p,
                    color=c,
                    effect=e,
                    duration=65000,
                )
                for r, o, p, c, e in product(peak, (0, 70), (70, 100, 130), (0, 3), range(3))
            ),
        )
        assert all(v["exit_cap"] == 255 and v["starts"] <= 3 for v in group)
    for a in (100, 2000):
        for name, exe in (("250ms", gap), ("settings", EXE)):
            group = batch(
                name,
                (
                    trial(
                        r,
                        name,
                        ambient=a,
                        gain=650,
                        offset=137,
                        pct=p,
                        color=c,
                        effect=e,
                        code=k,
                        period=h,
                        reduced=j,
                    )
                    for r, p, c, e, k, h, j in product(
                        peak,
                        (70, 130),
                        (0, 3),
                        range(3),
                        (1, 12, 24, 36, 80, 88, 142, 255),
                        (19, 40, 65),
                        (0, 1),
                    )
                ),
                exe,
            )
        assert all((v["first_dark"] >= 0) == (a < 1000) and v["exit_cap"] == 255 for v in group)
        assert all(v["starts"] == 2 and v["min_rest"] >= 400 for v in group)
    for a, f in product((100, 550), (0, 100, 350, 600, 850, 900, 1000, 12000)):
        group = batch(
            "fixed",
            (
                trial(r, "fixed", ambient=a, offset=o, color=c, effect=e, floor=f)
                for r, o, c, e in product(peak, (0, 93, 375), range(8), range(3))
            ),
        )
        assert all(v["exit_cap"] == 255 for v in group)
    print("boundaries", flush=True)
    n = sum(v["n"] for v in ledger)
    assert n == 82224
    text = [
        f"PASS {n} reported laps (+1152 paired historical runs for manual/adaptive equivalence).",
        f"Release 1.12 comparator git {REV}, rebuilt from source with this harness.",
        "Timing starts near UINT32_MAX. Open 740 lx, then a designated stimulus, then open 740 lx.",
        "External stimuli at the photodiode; reference photometry, 29 kHz PWM and exposure are models.",
        "No I2C duration, ADC tolerances, garbling, calibration, internal scatter, RF traffic or hardware.",
        "Counts and maxima are over sampled cases. No probabilities, guarantees or battery-life estimates.",
        "",
        "Grid: 424 optical rows x 8 colours x 3 effects. Readings and timing are controller outputs.",
    ]
    for a in (100, 550, 2000):
        v = table["grid", a, 100, 0, 0]
        text.append(
            f" {a:>4} mlx: {v['folds']}/{v['n']} folded (latest {v['last_fold_ms']} ms); "
            f"{v['back_full']} recovered 255 by {v['last_full_ms']} ms. Max at cap 12: {v['at_12_mlx']} mlx."
        )
    text += [
        "",
        "Peaks: four boards/fronts x eight colours x three effects x shifts 0/93/375 ms.",
        "Gain scales the ten edge emitters only. Counterfactual masks in 1.12 affect optical feedback only.",
        "Mask 0 original, 1 blank top two rows at <=36, 2 quarter there. The new code always uses mask 0.",
        "mlx gain% | 1.12 folds: 0  1  2 | 1.13 folds | back to full old/new | cap 12 peak mlx old/new",
    ]
    for a, g in product((100, 550, 2000), (100, 300, 650)):
        old, b, q = [table["1.12", a, g, k, 0] for k in range(3)]
        new = table["1.13", a, g, 0, 0]
        text.append(
            f"{a:4} {g:4} | {old['folds']:3} {b['folds']:3} {q['folds']:3} | {new['folds']:3} | "
            f"{old['back_full']:3}/{new['back_full']:3} | {old['at_12_mlx']:4}/{new['at_12_mlx']:3}"
        )
    text += [
        "",
        "PASS 1152 paired manual and adaptive results identical, including frame counts and power-on time.",
        "Doorway: mixed-pair descent retry disabled / enabled. Extra mid-scene starts in 1512 laps per row.",
    ]
    for a in (8000, 30000, 120000, 230000):
        x, y = [
            sum(table[tag, a, g, 0, 0]["extra_mid"] for g in (100, 650))
            for tag in ("instant", "doorway")
        ]
        assert y <= x
        text.append(f" {a:6} mlx: {x}/{y}.")
    text += [
        "The remaining 8 lx restarts occur with 6.5x return. A second invalid pair still clamps immediately.",
        "65 s dwell, 1/6.5/16x, 2160 runs: no more than three starts including the initial start.",
        "Brightness 1..255 (8 choices), reduced motion toggle, 19/40/65 ms ticks, 70/130% integration.",
    ]
    for a in (100, 2000):
        x, y = [table[tag, a, 650, 0, 0] for tag in ("250ms", "settings")]
        text.append(
            f" {a:4} mlx: max starts {x['starts_max']} -> {y['starts_max']}, "
            f"shortest off {x['shortest_off_ms']} -> {y['shortest_off_ms']} ms. {y['n']} laps each."
        )
    text += [
        "",
        "LIMIT: 0.1 lx + fixed 0.9 lx while emitting: zero folds. At fixed 12 lx some pulses allow a clean dip.",
    ]
    for a in (100, 550):
        levels = (0, 100, 350, 600, 850, 900, 1000, 12000)
        count = " ".join(f"{f}={table['fixed',a,100,0,f]['folds']}" for f in levels)
        text.append(f" {a:4} mlx, extra mlx=folds out of 288: {count}")
    assert not table["fixed", 100, 100, 0, 900]["folds"]
    text += [
        "Timing -1 means no event. 'Full' is cap 255, distinct from instant brightness in a fading pattern.",
        "feedback.csv groups raw records by shared parameters. feedback-samples.csv keeps a witness for each maximum.",
    ]
    for filename, body in [
        ("feedback.csv", to_csv(ledger)),
        ("feedback-samples.csv", to_csv(samples)),
        ("feedback.txt", "\n".join(text) + "\n"),
    ]:
        path = OUT / filename
        if check:
            assert path.read_bytes() == body.encode("ascii"), filename
        else:
            path.write_bytes(body.encode("ascii"))
    print(*text, sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    run(parser.parse_args().check)
