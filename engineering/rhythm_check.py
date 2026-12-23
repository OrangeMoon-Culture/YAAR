"""Compare the published and new phase controllers on the same synthetic journeys."""

import argparse
import csv
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
OLD = "099f59432f9722fc8c031346a09f3381090a145a"
PUBLISHED = "f5b856b4a7045b082299a1757a8a16ae1ccf0383"
CURRENT = ROOT / "firmware/core"
REPORT = ROOT / "verification/radio"
FLAGS = ["-Wall", "-Wextra", "-Werror", "-O3"]
ENV = {**os.environ, "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS", "6")}


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, env=ENV)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def make_lib(work, src, name, *extra):
    output = work / (name + ".so")
    run(
        "gcc",
        "-std=c11",
        *FLAGS,
        "-fPIC",
        "-shared",
        "-Wl,-Bsymbolic",
        "-I",
        src,
        *extra,
        src / "echo.c",
        "engineering/rhythm_port.c",
        "-o",
        output,
    )
    return output


def make(work):
    with tarfile.open(
        fileobj=io.BytesIO(
            run("git", "archive", "--format=tar", OLD, "firmware/core", "firmware/simulator")
        )
    ) as files:
        files.extractall(work, filter="data")
    old = make_lib(work, work / "firmware/core", "old", "-DLEGACY")
    prod = make_lib(work, CURRENT, "live")
    # Sweep only: replace constants in a temporary copy. The comparison also
    # compiles the untouched production source and replays a fresh fixed dataset.
    text = (CURRENT / "echo.c").read_text()
    for flag, value in {
        "SYNC_RATE": 500,
        "SYNC_AIR_MS": 25,
        "SYNC_COMPAT_MS": 171,
        "SYNC_ROUND_MS": 683,
        "SYNC_SLOT_MS": 125,
    }.items():
        require(f"#define {flag} {value}u" in text, "sweep constants mismatch " + flag)
    for name, field in [("SYNC_RATE", "rate"), ("SYNC_AIR_MS", "hold"), ("SYNC_COMPAT_MS", "back")]:
        text, number = re.subn(
            "#define " + name + r" \d+u",
            f"extern _Thread_local unsigned {field}_choice;\n#define {name} {field}_choice",
            text,
        )
        require(number == 1, "control missing " + name)
    (work / "echo.c").write_text(text)
    varied = make_lib(work, work, "sweep", "-DTUNABLE", "-I", CURRENT)
    binary = work / "rhythm"
    run(
        "g++",
        "-std=c++17",
        *FLAGS,
        "-fopenmp",
        "-I",
        CURRENT,
        "engineering/rhythm.cpp",
        "-ldl",
        "-o",
        binary,
    )
    return (binary, old, prod, varied)


def history(work, simulation, count):
    _, old, live, varied = simulation
    parts = []
    for width in (4, 8, 16, 32, 64):
        header, edits = re.subn(
            r"#define EP_SYNC_SPANS \d+u",
            f"#define EP_SYNC_SPANS {width}u",
            (CURRENT / "cadence.h").read_text(),
        )
        require(edits == 1, "history width")
        (work / "cadence.h").write_text(header)
        exe = work / "history"
        run(
            "g++",
            "-std=c++17",
            *FLAGS,
            "-fopenmp",
            "-I",
            work,
            "engineering/rhythm.cpp",
            "-ldl",
            "-o",
            exe,
        )
        part = run(exe, old, live, varied, "7", str(count))
        parts.append(part if not parts else part.split(b"\n", 1)[1])
    return b"".join(parts)


def registers(work):
    data = b"firmware,revision,usb,colour,brightness,style,min,max,avg,levels,lit,starts,writes\n"
    for name, core in [("1.9", work / "firmware/core"), ("release", CURRENT)]:
        sim = core.parent / "simulator"
        output = work / "strip"
        run(
            "gcc",
            "-std=c11",
            *FLAGS,
            "-I",
            core,
            "-iquote",
            sim,
            *(core / f"{n}.c" for n in ("echo", "lights", "ring", "lamp_policy")),
            sim / "mock_ring.c",
            "engineering/rhythm_light.c",
            "-o",
            output,
        )
        data += run(output, name)
    return data


def validate(file, rows, n):
    sizes = {
        "rhythm": 293,
        "slew": 300,
        "relay": 216,
        "acquire": 252,
        "timing": 300,
        "gate": 1200,
        "jitter": 96,
        "history": 180,
        "strips": 1536,
    }
    require(len(rows) == sizes[file], f"matrix size {file} got {len(rows)}")
    if file == "strips":
        for row in rows:
            if row["firmware"] != "release":
                continue
            lo, hi, dim = map(int, (row["min"], row["max"], row["brightness"]))
            require(hi <= 12 * dim and (row["usb"] == "0" or hi <= 300), "PWM cap")
            require(row["starts"] == "1" and hi > 0, "rail cycle")
            require((hi == lo) == (row["style"] == "solid"), "effect lost")
            require(int(row["lit"]) == (45 if row["style"] == "heart" else 50), "dark gap")
        return
    for row in rows:
        require(int(row["trials"]) == n, "incomplete trial")
        require(
            0 <= int(row["p50_ms"]) <= int(row["p95_ms"]) <= int(row["max_ms"]) < 2000,
            "phase range",
        )
        require(0 <= int(row["held_p50_ms"]) <= int(row["held_p95_ms"]) < 2000, "held phase range")
        if row["firmware"] in ("1.9", "even_1.9", "odd_1.9", "even", "odd"):
            continue
        require(float(row["step_count"]) == 0 and 0 <= int(row["max_hops"]) <= 5, "step or depth")
        if row["scene"] == "leave" and int(row["at_ms"]) >= 15700:
            require(float(row["ghost_pct"]) == 0, "immortal reference")
    if file != "rhythm" or n < 512:
        return
    index = {(r["scene"], r["firmware"], int(r["at_ms"])): r for r in rows}

    def held(scene, version, t):
        return float(index[scene, version, t]["held_together_pct"])

    for s, t, limit in (
        ("floor", 6000, 95),
        ("wall", 6000, 89),
        ("queue", 6000, 95),
        ("blocked", 6000, 90),
        ("hall", 20000, 95),
        ("split", 28000, 95),
    ):
        rate = held(s, "release", t)
        require(rate >= limit and rate > held(s, "1.9", t), "held coverage " + s)
    require(held("wall", "late_root", 6000) > held("wall", "late_rank_only", 6000) + 20, "greeting")
    require(float(index["leave", "1.9", 15700]["ghost_pct"]) > 95, "legacy control")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--quick", type=int)
    args = parser.parse_args()
    if args.quick is not None and args.quick < 1:
        parser.error("--quick requires positive trial count")
    with TemporaryDirectory() as tmp:
        if (ROOT / "firmware/release.txt").read_text().strip() != "1.10.0":
            snapshot = Path(tmp) / "published"
            with tarfile.open(
                fileobj=io.BytesIO(
                    run(
                        "git",
                        "archive",
                        "--format=tar",
                        PUBLISHED,
                        "firmware/core",
                        "firmware/simulator",
                    )
                )
            ) as files:
                files.extractall(snapshot, filter="data")
            CURRENT = snapshot / "firmware/core"
        simulation = make(Path(tmp))
        outputs = {}
        for i, (file, n) in enumerate(
            [
                ("rhythm", 4096),
                ("slew", 768),
                ("relay", 512),
                ("acquire", 1024),
                ("timing", 768),
                ("gate", 512),
                ("jitter", 2048),
                ("history", 1536),
                ("strips", 0),
            ]
        ):
            count = args.quick or n
            if file == "history":
                data = history(Path(tmp), simulation, count)
            else:
                data = run(*simulation, str(i), str(count)) if n else registers(Path(tmp))
            rows = list(csv.DictReader(io.StringIO(data.decode("ascii"))))
            validate(file, rows, count)
            print(file, len(rows), "passed", flush=True)
            path = (ROOT / ".work/test" if args.quick else REPORT) / (file + ".csv")
            outputs[path] = data
        for path, data in outputs.items():
            path.parent.mkdir(exist_ok=True, parents=True)
            if not args.check:
                path.write_bytes(data)
            require(path.read_bytes() == data, "stale " + path.name)
