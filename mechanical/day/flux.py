"""External light return through the FE1 port in 50 um bins.
Run with Linux/WSL, GCC C++17. The review stage consumes the data on Windows.
"""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from dataclasses import replace, asdict
from pathlib import Path
import subprocess, argparse, json, sys, math
from bounce import case, GUIDE, PROFILES, BOARDS, led_rows, ROOT, verify
import s1

DIR = ROOT / ".work/test/fe1-aperture"
EXE = DIR / "pupil"
DIM = (160, 200)
BOARD = list(product(BOARDS, PROFILES))
ORIGIN = [(-0.625, 20.55, 1.95)]
CORNERS = ORIGIN + list(product((-0.775, -0.475), (20.1, 21.0), (1.50, 2.40)))
BASIC = list(product((2, 5, 12, 25), (0.5, 2, 5, 10, 20, 40)))
SAMPLE = sorted(
    set(
        BASIC
        + list(product(range(1, 14), range(3, 20)))
        + list(product((4, 6, 10, 16, 20, 30), (1, 2, 23, 30, 50)))
    )
)
CHECK = list(product((4, 5, 6, 7, 8, 10), (6, 8, 10, 12, 14, 16, 18, 21))) + [(2, 0.5), (25, 40)]


def build():
    DIR.mkdir(parents=True, exist_ok=True)
    verify(sys.byteorder == "little", "bin order")
    subprocess.run(
        [
            "g++",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            "-std=c++17",
            Path(__file__).with_name("aperture.cpp"),
            "-o",
            EXE,
        ],
        check=True,
    )


def record(k, preset, points, n, seed, eyes, g=None, rho=0.85, **kw):
    m, p = BOARD[k]
    w, h = BOARDS[m]
    g = g or replace(GUIDE, tip=PROFILES[p])
    cut = g.tip - PROFILES[p]
    verify(0 <= cut <= 2 and 0 < rho <= 1, "bad cut or albedo")
    _, line = case("pocket", g, samples=n, **kw)
    request = [
        f"{len(eyes)} {rho}",
        *(" ".join(map(str, q)) for q in eyes),
        f"{n} {len(points)} " + line.split(" ", 1)[1],
    ]
    for a, gap in points:
        request.append(" ".join(map(str, (w, a, gap, seed, *led_rows(h)))))
    stem = DIR / f"{preset}{k}"
    path = stem.with_suffix(".bin")
    with path.open("wb") as out:
        res = subprocess.run(
            [EXE, str(cut)],
            input="\n".join(request) + "\n",
            text=True,
            stdout=out,
            stderr=subprocess.PIPE,
            check=True,
        )
    expected = (len(points) + 1) * len(eyes) * 8 * DIM[0] * DIM[1]
    verify(path.stat().st_size == expected, "bad raster count")
    opt = list(map(float, res.stderr.split()))
    verify(len(opt) == 3 and 0 <= opt[1] <= opt[0] <= 1 and 0 <= opt[2] <= 1, "guide fractions")
    stem.with_suffix(".json").write_text(
        json.dumps(
            dict(
                board=m,
                profile=p,
                points=points,
                samples=n,
                seed=seed,
                eyes=eyes,
                guide=asdict(g),
                cut=cut,
                rho=rho,
                params=kw,
                prism=opt,
            )
        ),
        encoding="ascii",
    )
    print(preset, m, p, len(points), len(eyes), n, flush=True)


def variations(g):
    yield "confirm", g, {}
    yield "repeat", g, {}
    for k in (-1, 1):
        side = "low" if k < 0 else "high"
        yield "tilt-" + side, replace(g, angle=g.angle + k), {}
        yield "aim-" + side, replace(g, aim=g.aim + 0.1 * k), {}
        yield "cone-" + side, g, dict(cone=65 + 5 * k)
        yield "position-" + side, g, dict(x=-0.5 + 0.1 * k, z=-1.55 + 0.15 * k, y=0.15 * k)
    yield "wear", g, dict(scatter=0.05)
    yield "wet", g, dict(glue=1.46)
    yield "bright", g, dict(rho=0.95)


def tasks(group):
    for i, (_, p) in enumerate(BOARD):
        spec = s1.prism(GUIDE, p)
        orig = replace(GUIDE, tip=PROFILES[p])
        if group == "field":
            yield (i, "ref", BASIC, 131072, 20261223, ORIGIN), {}
            yield (i, "stock", SAMPLE, 49152, 87203, CORNERS), {}
            yield (i, "candidate", SAMPLE, 65536, 915317, CORNERS, spec), {}
            if i % 2 == 0:
                yield (
                    i,
                    "short",
                    SAMPLE,
                    49152,
                    87203,
                    CORNERS,
                    replace(orig, tip=orig.tip + 0.80),
                ), {}
        elif group == "peak":
            hot = json.loads((DIR / "peak.json").read_text())[i]
            verify(len(hot) == 6 and all(tuple(s) in SAMPLE for s in hot), "selection")
            for name, g, kw in variations(spec):
                n = 524288 if name in ("confirm", "repeat") else 131072
                seed = 734105 if name == "repeat" else 3889
                yield (i, name, hot, n, seed, CORNERS, g), kw
        elif group == "search" and i < 2:
            for j in range(7):
                pts = list(
                    product(
                        (3, 4, 5, 6, 7, 9),
                        (5, 7, 9, 11, 13, 16) if i == 0 else (6, 9, 11, 13, 15, 17),
                    )
                )
                yield (
                    i,
                    f"cut{j}-",
                    pts,
                    49152,
                    192045,
                    ORIGIN,
                    replace(orig, tip=orig.tip + j / 4),
                ), {}
            for j in range(36, 55):
                yield (i, f"tilt{j}-", CHECK, 49152, 13264, ORIGIN, replace(orig, angle=j)), {}
            pts = list(product((3, 5, 7, 10), (6, 8, 10, 13) if i == 0 else (9, 12, 14, 17)))
            for n, t in product(range(43, 61), range(20, 39, 2)):
                g = replace(orig, angle=n, aim=t / 10)
                try:
                    _ = g.points
                except ValueError:
                    continue
                yield (i, f"target{n}x{t}-", pts, 12288, 52604, ORIGIN, g), {}
            if i == 0:
                for n, t, q in product(range(46, 57), [22, 25, 27, 30, 32, 34], [25, 50, 75, 100]):
                    g = replace(orig, angle=n, aim=t / 10, tip=orig.tip + q / 100)
                    try:
                        _ = g.points
                    except ValueError:
                        continue
                    yield (i, f"joint{n}x{t}x{q}-", CHECK, 24576, 20698, ORIGIN, g), {}
        if group == "search" and i % 2 == 0:
            for n, t, q in product([53, 54, 55, 56], [30, 32], [50, 75]):
                g = replace(orig, angle=n, aim=t / 10, tip=orig.tip + q / 100)
                yield (i, f"opt{n}x{t}x{q}-", CHECK, 65536, 54673, CORNERS, g), {}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("groups", nargs="+", choices=["field", "peak", "search"])
    parser.add_argument("-j", type=int, default=4)
    args = parser.parse_args()
    build()

    def invoke(arg):
        data, kw = arg
        record(*data, **kw)

    with ThreadPoolExecutor(args.j) as pool:
        for group in args.groups:
            list(pool.map(invoke, tasks(group)))
