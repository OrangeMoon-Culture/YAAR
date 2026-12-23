"""Exercise 1.8 and 1.9 on a chain of four passes, including mixed groups."""

import argparse
import csv
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import tarfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/core"
OLD = "41bd0181345415266723263acc5617588832c19b"
PUBLISHED = "099f59432f9722fc8c031346a09f3381090a145a"
REPORT = ROOT / "verification/radio/group_light.csv"
FLAGS = ["-Wall", "-Wextra", "-Werror", "-O3"]


def run(*args):
    return subprocess.check_output(args, cwd=ROOT)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load_core(old: Path, rev: str):
    with tarfile.open(
        fileobj=io.BytesIO(run("git", "archive", "--format=tar", rev, "firmware/core"))
    ) as archive:
        archive.extractall(old, filter="data")
    return old / "firmware/core"


def generate(work: Path):
    previous = load_core(work / "old", OLD)
    source = SOURCE
    if (ROOT / "firmware/release.txt").read_text().strip() != "1.9.0":
        source = load_core(work / "released", PUBLISHED)

    def structure(p):
        return (p / "echo.h").read_text().split("enum ep_mode", 1)[1].split("extern const", 1)[0]

    require(structure(previous) == structure(source), "incompatible core layouts")
    shared = work / "original.so"
    run(
        "gcc",
        "-std=c11",
        *FLAGS,
        "-fPIC",
        "-shared",
        previous / "echo.c",
        previous / "lights.c",
        "-o",
        shared
    )
    objects = []
    for unit in ("echo", "lights"):
        objects.append(work / (unit + ".o"))
        run("gcc", "-std=c11", *FLAGS, "-c", source / (unit + ".c"), "-o", objects[-1])
    program = work / "group"
    run(
        "g++",
        "-std=c++17",
        *FLAGS,
        "-I",
        source,
        "engineering/shutter.cpp",
        *objects,
        "-ldl",
        "-o",
        program
    )
    return run(program, shared)


def validate(data):
    table = list(csv.DictReader(io.StringIO(data.decode("ascii"))))
    rows = {}
    for r in table:
        f = tuple(r[k] for k in ("origin", "hop1", "hop2", "hop3"))
        case = r["scenario"]
        x = {k: int(v) for k, v in list(r.items())[5:]}
        require(x["eligible"] + x["timeout"] == x["trials"] == 24000, "bad denominator")
        require(
            0 <= x["hits_all"] <= x["hits_one"] <= x["delivered"] <= x["eligible"], "accounting"
        )
        rows[(case, f)] = x
    require(len(rows) == 56, "missing run")
    for case in ("local", "local_stall"):
        before = rows[(case, ("1.8",) * 4)]
        after = rows[(case, ("1.9",) * 4)]
        print(case, "p95 span before and after", before["span_p95_ms"], after["span_p95_ms"])
        require(after["span_p95_ms"] < before["span_p95_ms"], "wider 4-device skew")
    for case in ("phone", "phone_edge", "phone_timeout"):
        r = rows[(case, ("1.9",) * 4)]
        print(case, r)
        require(r["no_overlap"] == 0 and r["hits_all"] == r["delivered"], "missed exposure")
        if case == "phone_edge":
            require(r["hits_all"] > r["wide_hits_all"], "no benefit from centering the burst")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        data = generate(Path(tmp))
    validate(data)
    REPORT.parent.mkdir(exist_ok=True, parents=True)
    if not args.check:
        REPORT.write_bytes(data)
    require(REPORT.read_bytes() == data, "stale photo results")
    print(
        "PASS 1,344,000 trials, mixed 1.8 and 1.9 chains, queue delays, BLE and phone timing assumptions"
    )
