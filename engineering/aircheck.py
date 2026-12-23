"""Reproduce the 1.8.0 timing study. Needs g++, gcc, git and local 1.7.0 history."""

import argparse
import csv
from io import BytesIO, StringIO
import tarfile
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
BASELINE = "313619ce8e7263538c13d2062eb41d66e3398dc1"
REPORT = ROOT / "verification/radio"
CANDIDATE = "41bd0181345415266723263acc5617588832c19b"
BUILD = ROOT
FLAGS = ["-Wall", "-Wextra", "-Werror", "-O3"]
ENV = {**os.environ, "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS", "6")}


def run(*args):
    return subprocess.check_output(args, cwd=ROOT if args[0] == "git" else BUILD, env=ENV)


def require(test, why):
    if not test:
        raise ValueError(why)


def rows(data):
    return list(csv.DictReader(StringIO(data.decode("ascii"))))


def table(fields, records):
    s = StringIO(newline="")
    csv_out = csv.DictWriter(s, fields, lineterminator="\n")
    csv_out.writeheader()
    csv_out.writerows(records)
    return s.getvalue().encode("ascii")


def index(row):
    return row["mode"], row["adv_ms"], row["case"]


def analyze(all_runs):
    # Same initial phases for the 429 normal-radar candidates. Deadlines and
    # background cases contribute equally. Weights are scenarios, not adoption data.
    points = {}
    for r in all_runs:
        points.setdefault(int(r["interval_ticks"]), {})[index(r)] = r
    require(len(points) == 429 and all(len(m) == 36 for m in points.values()), "sweep missing rows")
    base = points[320]
    weights = {"640": 0.38, "180": 0.36, "320": 0.10, "480": 0.06, "160": 0.10, "100": 0}
    summary = []
    for interval, tests in points.items():
        gains, delay, margin, late, repeats = [], [], [], [], []
        for k, a in base.items():
            b = tests[k]

            def change(column):
                return float(b[column]) - float(a[column])

            w = weights[k[1]]
            for s in (1, 2, 3, 5, 10, 20, 30):
                delta = change(f"pct_{s}s")
                margin.append(delta)
                if s >= 5:
                    late.append(delta)
                if s <= 10:
                    gains.append(w * delta)
            repeats.append(change("pct_3by6s"))
            delay.append(w * change("mean_capped_s"))
        avg = sum(gains) / 30
        wait = sum(delay) / 6
        keep = min(margin) >= -4 and min(late) >= -3 and min(repeats) >= -6 and wait < 0
        summary.append(
            {
                "interval_ticks": interval,
                "window_ticks": next(iter(tests.values()))["window_ticks"],
                "gain_pp": round(avg, 5),
                "worst_pp": round(min(margin), 5),
                "late_pp": round(min(late), 5),
                "repeat_pp": round(min(repeats), 5),
                "delta_wait_s": round(wait, 6),
                "inside_design_screen": int(keep),
            }
        )
    accepted = [s for s in summary if s["inside_design_screen"]]
    best = max(accepted, key=lambda r: r["gain_pp"])
    require(
        best["interval_ticks"] == 428 and best["window_ticks"] == "107", "reassess selected radar"
    )
    return table(summary[0], summary)


def generate(work):
    def cxx(tool, label=None, *args):
        exe = work / (label or tool)
        run("g++", "-std=c++17", *FLAGS, "-fopenmp", f"engineering/{tool}.cpp", *args, "-o", exe)
        return exe

    def pair(base=False):
        src = "firmware/core"
        label = "baseline" if base else "live"
        if base:
            for file in ("echo.c", "echo.h"):
                (work / file).write_bytes(run("git", "show", f"{BASELINE}:firmware/core/{file}"))
            src = work
        obj = work / (label + ".o")
        run("gcc", "-std=c11", *FLAGS, "-I", src, "-c", Path(src) / "echo.c", "-o", obj)
        return cxx("paired", label, "-I", src, obj, *(["-DAIR_BASELINE"] if base else []))

    rank = rows(run(cxx("window_search")))
    require(len(rank) == 5003, "circle search coverage")
    highest = []
    for name, ref, chosen in [
        ("radar", 320, 428),
        ("economy", 640, 1132),
        ("rest", 1600, 2004),
        ("team", 224, 340),
        ("sync", 480, 643),
    ]:
        group = [r for r in rank if r["listener"] == name]
        group.sort(key=lambda v: -float(v["score"]))
        for n, v in enumerate(group, 1):
            if n <= 10 or int(v["interval_ticks"]) in (ref, chosen):
                highest.append({"rank": n, **v})
    corridor = cxx("corridor")
    radar = analyze(rows(run(corridor, "--sweep")))
    independent = run(corridor)
    lines = rows(independent)
    require(len(lines) == 240, "independent validation")
    for a, b in zip(lines[::2], lines[1::2]):
        require(index(a) == index(b) and b["n"] == "65536", "branch or sample mismatch")
        if a["mode"] == "radar" and a["adv_ms"] == "180" and a["case"] == "line":
            require(float(b["pct_1s"]) - float(a["pct_1s"]) > 8, "missed short encounter")
    live = pair()
    sweep = run(live, "--search")
    result = run(live)
    checks = rows(result)
    old = rows(run(pair(True)))
    require(
        len(old) == 28 and old == checks[::2], "archived 1.7.0 C core differs from control path"
    )
    for a, b in zip(checks[::2], checks[1::2]):
        if a["scenario"] in ("one_armed", "weak", "walk"):
            require(
                float(b["asymmetric_touch_pct"]) == float(b["mutual_15s_pct"]) == 0, "false touch"
            )
        if a["scenario"] in ("auto", "manual") and a["others"] == "245":
            require(float(b["mutual_15s_pct"]) > float(a["mutual_15s_pct"]) + 6, "reliability")
            require(float(b["asymmetric_touch_pct"]) < 6, "asymmetry")
    meter = work / "segment"
    run(
        "gcc",
        "-std=c11",
        *FLAGS,
        "-Ifirmware/core",
        "-iquote",
        "firmware/simulator",
        "engineering/receipt_trace.c",
        "firmware/simulator/mock_ring.c",
        *[f"firmware/core/{x}.c" for x in ["echo", "lights", "lamp_policy", "ring"]],
        "-o",
        meter,
    )
    power = run(meter)
    require(len(rows(power)) == 256, "charge coverage")
    return {
        "circle.csv": table(highest[0], highest),
        "radar.csv": radar,
        "independent.csv": independent,
        "replies.csv": sweep,
        "paired.csv": result,
        "receipt.csv": power,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as root:
        if (ROOT / "firmware/release.txt").read_text().strip() != "1.8.0":
            # Use the historical C implementation when a later protocol changes its timing.
            BUILD = Path(root) / "v180"
            archive = run(
                "git",
                "archive",
                "--format=tar",
                CANDIDATE,
                "firmware/core",
                "firmware/simulator/mock_ring.c",
                "firmware/simulator/mock_ring.h",
                "engineering/paired.cpp",
                "engineering/corridor.cpp",
                "engineering/receipt_trace.c",
                "engineering/window_search.cpp",
            )
            with tarfile.open(fileobj=BytesIO(archive)) as files:
                files.extractall(BUILD, filter="data")
        outputs = generate(Path(root))
    REPORT.mkdir(parents=True, exist_ok=True)
    for title, data in outputs.items():
        path = REPORT / title
        if not args.check:
            path.write_bytes(data)
        require(path.read_bytes() == data, title + " is stale")
    print("PASS 5003 phase screens, 429 radar choices, 120 independent contrasts")
    print("PASS 48 TX options, 28 actual C core pairs, 1.7.0 from git matches all controls")
    print("PASS 256 register traces with motor exclusion and current caps")
