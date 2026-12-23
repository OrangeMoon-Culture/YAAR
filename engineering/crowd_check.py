"""Re-run the published 1.10/1.11 capacity comparison with production C and NOR mount."""
import argparse
import csv
import io
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
OLD = "f5b856b4a7045b082299a1757a8a16ae1ccf0383"
PUBLISHED = "eb94997e616bb35c5d2f719b3cbe575041b0ae9d"
REPORT = ROOT / "verification/radio"
COLUMNS = {
    "last": "both_last,auto,peer_grant,records,last_kind,touch_ms,beacon_ms,confirm_a,confirm_b,echo_a,echo_b",
    "venue": "ambient_per_half_hour,match_divisor,policy,auto,records,walk,topic,touch,team,anchor,mark,timer,first_filtered_cohort,first_full_cohort,touch_final_2h,log_words_32B,sector_erases",
}


def cmd(*args):
    return subprocess.check_output(args, cwd=ROOT)


def snapshot(dst, rev):
    with tarfile.open(
        fileobj=io.BytesIO(cmd("git", "archive", "--format=tar", rev, "firmware/core"))
    ) as f:
        f.extractall(dst, filter="data")
    return dst / "firmware/core"


def build(tmp, old, source, task):
    exe = tmp / "run"
    cmd(
        os.environ.get("CC", "gcc"),
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-Wpedantic",
        "-I",
        source,
        *(["-DLEGACY"] if old else []),
        source / "echo.c",
        source / "nvm.c",
        f"engineering/crowd_{task}.c",
        "-o",
        exe,
    )
    return [list(map(int, row)) for row in csv.reader(cmd(exe).decode().splitlines())]


def validate(task, old, new):
    if task == "last":
        assert len(old) == len(new) == 8
        for a, b in zip(old, new, strict=True):
            assert a[:3] == b[:3] and a[3:] == [1536, 1, 0, 150, 0, 0, 0, 0]
            if b[2]:
                assert b[3:] == [1536, 2, 5250, 0, 1, 1, 1, 1]
            else:
                assert b[3:] == [1535, 1, 0, 0, 0, 0, 0, 0]
        return
    assert (len(old), len(new)) == (28, 112)
    cases = {}
    for row in old + new:
        assert len(row) == 17
        (
            n,
            divisor,
            rule,
            auto,
            count,
            walk,
            topic,
            touch,
            team,
            anchor,
            mark,
            timer,
            _,
            _,
            late,
            writes,
            erases,
        ) = row
        assert 0 <= count == sum(row[5:12]) <= 1536 and writes >= count + 1 and erases == 0
        assert topic <= 20 * n // divisor and walk <= 20 * n and team <= 10 and anchor <= 60
        assert late <= 4 and touch <= 20 and mark <= 10 and timer <= 5
        if rule and not auto:
            assert (late, touch, mark, timer) == (4, 20, 10, 5)
        if rule == 3:
            assert count == (15 if auto else 35)
        cases[n, divisor, rule, auto] = row
    for a in old:
        b = cases[tuple(a[:4])]
        assert b[7] >= a[7] and b[14] >= a[14]
    assert [cases[245, 12, p, 0][7] for p in range(4)] == [6, 20, 20, 20]
    assert [cases[245, 12, p, 0][4] for p in range(4)] == [1536, 1488, 513, 35]


def run(check):
    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        old = snapshot(tmp / "old", OLD)
        published = snapshot(tmp / "published", PUBLISHED)
        for name, columns in COLUMNS.items():
            baseline = build(tmp, True, old, name)
            live = build(tmp, False, published, name)
            validate(name, baseline, live)
            path = REPORT / f"crowd-{name}.csv"
            lines = ["firmware," + columns]
            for ref, rows in (("1.10.0", baseline), ("1.11.0", live)):
                for row in rows:
                    lines.append(",".join([ref, *map(str, row)]))
            data = ("\n".join(lines) + "\n").encode()
            if check:
                if path.read_bytes() != data:
                    raise SystemExit(f"report drift: {path}")
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            print("PASS", name, len(lines) - 1, "1.10 + 1.11 replays")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    run(parser.parse_args().check)
