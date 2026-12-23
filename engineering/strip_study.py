"""Illumination trade-offs on a common FE1 open-window reference scale. From repository root: python3 -m engineering.strip_study"""
from engineering.return_study import ROOT, OUT, WORK, PARTS, compile_exe, trial, to_csv
from itertools import product
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse, hashlib, csv, subprocess, io, statistics

EXE = WORK / "s1-controller"


def verify(ok, why):
    if not ok:
        raise ValueError(why)


def sources():
    with (OUT / "s1-transfer.csv").open(encoding="utf8", newline="") as src:
        data = list(csv.DictReader(src))
    for r in data:
        r["model"] = 5 if r["board"] == "AK50E" else 6
        r["coef"] = tuple(int(r[k]) for k in PARTS)
        verify(all(v >= 0 for v in r["coef"]), "negative transfer")
    verify(len(data) == 576, "S1 inputs")
    return data


def experiment(row, dim, end=740000, color=0, effect=2, offset=0, gain=100, floor=0, pct=100):
    f = int(row["sky_ppm"]) / 299849
    air = lambda x: round(x * f)
    t, coef = trial(
        row,
        ambient=air(dim),
        color=color,
        effect=effect,
        offset=offset,
        gain=gain,
        floor=floor,
        pct=pct,
    )
    return [t["m"], *list(t.values())[7:], *coef, air(1200000), air(end)]


def run(seq, exe=EXE):
    data = "".join(f"{i} " + " ".join(map(str, params)) + "\n" for i, params in enumerate(seq))
    p = subprocess.run([exe, "--plate"], input=data, text=True, capture_output=True)
    verify(p.returncode == 0, p.stderr[-500:])
    received = p.stdout.splitlines()
    verify(len(received) == len(seq), "line count")
    out = []
    for i, line in enumerate(received):
        ident, dark, cap, awake, full, level, shut, peak, low, starts = map(int, line.split(","))
        verify(i == ident and 0 <= cap <= 255 and 0 <= level <= 255, "output")
        out.append((dark - 1, cap, awake - 1, full - 1, level, shut, peak, low, starts))
    return out


def pinned():
    # Compare future versions with the archived launch build without checking it out.
    from tempfile import TemporaryDirectory
    import tarfile

    rev = "8cee2993676c86b38efadc46ec94875d402380c2"
    folder = "firmware"
    files = subprocess.check_output(
        [
            "git",
            "archive",
            "--format=tar",
            rev,
            folder + "/core",
            folder + "/simulator/mock_ring.h",
            folder + "/simulator/mock_ring.c",
            folder + "/simulator/mock_window.h",
        ],
        cwd=ROOT,
    )
    with TemporaryDirectory() as tmp, tarfile.open(fileobj=io.BytesIO(files), mode="r:") as arc:
        for item in arc:
            if not item.isfile() or not item.name.endswith((".c", ".h")):
                continue
            dest = (Path(tmp) / item.name).resolve()
            verify(dest.is_relative_to(Path(tmp).resolve()), "archive")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(arc.extractfile(item).read())
        compile_exe(EXE, path=Path(tmp))


def routes(job):
    kind, kit, pose, data = job
    sets = {
        "origin": (100, 740000, 100, 0),
        "lining": (550, 740000, 650, 0),
        "dusk": (1200, 740000, 100, 0),
        "theatre": (2000, 740000, 100, 0),
        "corridor": (100, 7000, 100, 0),
        "shade": (100, 10000, 100, 0),
        "warm": (100, 12000, 100, 0),
        "kiosk": (100, 500000, 100, 0),
        "constant": (100, 740000, 100, 900),
    }
    ambient, end, gain, floor = sets[kind]
    rows = [r for r in data if r["kit"] == kit and int(r["pose"]) == pose]
    verify(len(rows) == 48, "compare like for like")
    stim = list(product(rows, [0, 3, 4, 7], (0, 1, 2), (0, 225)))
    result = run([experiment(r, ambient, end, c, e, j, gain, floor) for r, c, e, j in stim])
    cols = list(zip(*result))
    n = len(result)
    return dict(
        series=kind,
        part=kit,
        pose=pose,
        sky_ppm=rows[0]["sky_ppm"],
        middle_mlx=ambient,
        exit_mlx=end,
        gain_pct=gain,
        additional_mlx=floor,
        n=n,
        folds=sum(t >= 0 for t in cols[0]),
        last_fold_ms=max(cols[0]),
        left_dark=sum(cols[5]),
        full=sum(x == 255 for x in cols[4]),
        lag_ms=max(cols[2]),
        last_full_ms=max(cols[3]),
        high_mlx=max(cols[6]),
        low_mlx=max(cols[7]),
        starts=max(cols[8]),
        records_sha256=hashlib.sha256(str(result).encode("ascii")).hexdigest(),
    )


def batches(data, jobs=5):
    runs = [
        (k, m, p, data)
        for k in (
            "origin",
            "lining",
            "dusk",
            "theatre",
            "corridor",
            "shade",
            "warm",
            "kiosk",
            "constant",
        )
        for m, p in (
            ("bare", 0),
            ("guide", 0),
            ("strip", 0),
            ("strip", 1),
            ("strip", 3),
            ("strip", 5),
        )
    ]
    with ThreadPoolExecutor(jobs) as pool:
        return list(pool.map(routes, runs))


def validate(data, runs):
    with (OUT / "s1-peaks.csv").open("r", encoding="ascii", newline="") as src:
        field = {
            (x["board"], x["profile"], x["front_mm"], x["side_mm"], float(x["rho"])): x
            for x in csv.DictReader(src)
            if x["trial"] in ("confirm", "bright")
        }
    delta = 0
    count = 0
    for r in data:
        if r["kit"] != "strip":
            continue
        p = field[r["board"], r["profile"], r["front_mm"], r["side_mm"], float(r["rho"])]
        lux = sum(r["coef"][:10]) * 12 / 255e6
        if r["pose"] == "0":
            delta = max(delta, abs(float(p["centre"]) - lux))
            count += 1
        if r["pose"] != "5":
            verify(lux <= float(p["exposed_high"]) + 1e-6, "edge leakage screen")
    verify(delta < 0.004 and count == 48, "finite film consistency")
    by = {(r["series"], r["part"], r["pose"]): r for r in runs}
    n = sum(r["n"] for r in runs)
    verify(n == 62208, "trial count")
    for r in runs:
        k, pose = r["part"], r["pose"]
        if r["series"] in ("origin", "lining"):
            verify(r["folds"] == r["n"] == r["full"] and r["last_fold_ms"] < 12000, "pack failed")
        if r["series"] == "theatre":
            verify(not r["folds"], "2 lx theatre")
        if r["series"] == "warm":
            verify(not r["left_dark"], "exit threshold")
        if k == "strip" and pose > 0:
            continue
        expect = k == "strip"
        if r["series"] == "dusk":
            verify(r["folds"] == expect * r["n"], "faint hall")
        if r["series"] == "corridor":
            verify(r["left_dark"] == expect * r["n"], "dim exit")
        if r["series"] == "constant":
            verify(r["folds"] == 0, "floor counterexample")
    return delta, n


def report(data, runs):
    delta, n = validate(data, runs)
    lines = [
        "S1 with E1 firmware 1.13.0 at 8cee299. No automatic calibration, hardware or measurement.",
        f"PASS {len(data)} separated optical scenes. Nominal finite-strip vs raster delta <= {delta:.6f} lx at code 12 across 48 checks.",
        "Figures in the route description refer to the centred open FE1 port, not to room illumination.",
        "Scale the external term by actual modelled sky throughput / 299849 ppm. Isotropic exterior assumption.",
        "Start at 1200 lx reference, use 12 s middle, then 12 s destination, unreflected light at first and last locations.",
        "Ambient times refer to illuminance immediately before integration, not to a sensor register value.",
        "Three transfer options: bare FE1, S1 guide open window, S1 guide plus film. Vault retains the stock guide.",
        "Strip pose 0 centred, 1 and 3 displaced per CSV input, 5 reversed. Ignore internal leakage except for constant test.",
        f"PASS {n} routes. Each row includes 4 board/case pairs x 6 gap pairs x 2 cloth albedos x 4 colours x 3 effects x 2 offsets.",
        "Using 0.85 and 0.95 cloth only. Colours 0/3/4/7, offsets 0/225 ms. Static scale, no battery or charging.",
        "fold = entered folded state in middle. left-dark = still folded at end. full = ended at cap 255, not a command to light.",
        "lag ms is first nonzero cap after exit, not necessarily an actual wake event. Negative = absent.",
        "series       part/pose        n  folds  left-dark  full  last fold ms  first cap ms(max)",
    ]
    for r in runs:
        lines.append(
            f"{r['series']:12} {r['part']+'/'+str(r['pose']):12} {r['n']:5d} {r['folds']:6d} {r['left_dark']:10d} {r['full']:5d} {r['last_fold_ms']:13d} {r['lag_ms']:18d}"
        )
    lines += [
        "Reproduced failures in the nominal film: 1.2 lx fold, no wake at 7 lx, reduced cap at 500 lx.",
        "The open guide preserved the opposite outcomes. Both open and shaded nominal variants missed 0.10 lx + 0.90 lx PWM-dependent floor.",
        "Leave the port open by default. No claim of ambient accuracy or real-world shutdown.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("-j", type=int, default=5)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    pinned()
    data = sources()
    runs = batches(data, args.j)
    note = report(data, runs)
    for ext, buf in [("txt", note), ("csv", to_csv(runs))]:
        path = OUT / ("s1-loop." + ext)
        if args.check:
            verify(path.read_text("utf8") == buf, "stale " + path.name)
        else:
            path.write_text(buf, "utf8", newline="\n")
    print(note.splitlines()[1], note.splitlines()[8])
