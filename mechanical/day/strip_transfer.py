"""Separate the 14 lamp paths including finite film edges. Run under Linux."""
from flux import (
    CORNERS,
    BOARD,
    BOARDS,
    DIR,
    EXE,
    build,
    case,
    GUIDE,
    PROFILES,
    ROOT,
    led_rows,
    verify,
)
from s1 import prism, STRIP
from transfer import REFS, verify_pads
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import subprocess, json, csv, io, math, argparse
from itertools import product

OUT = ROOT / "verification/E1/s1-transfer.csv"
POSES = [
    (0, 0.0, 0.0, 0.0),
    (6, -0.25, -0.25, -1.5),
    (6, 0.25, -0.25, 1.5),
    (3, -0.25, 0.25, -1.5),
    (3, 0.25, 0.25, 1.5),
    (0, 0.0, 0.0, 180.0),
]


def origin(pose):
    i, y, z, roll = pose
    a = math.radians(roll)
    c, s = math.cos(a), math.sin(a)
    return " ".join(
        map(
            str,
            (*CORNERS[i], *(v for Y, Z in STRIP for v in (y + c * Y - s * Z, z + s * Y + c * Z))),
        )
    )


def launch(q):
    i, kit, albedo = q
    m, p = BOARD[i]
    verify_pads(m)
    w, h = BOARDS[m]
    pts = json.loads((DIR / "peak.json").read_text())[i]
    n, seed = (524288, 3889) if albedo == 0.85 else (131072, 3889)
    guide = replace(GUIDE, tip=PROFILES[p])
    if kit == "S1":
        guide = prism(guide, p)
    _, line = case("s1", guide, samples=n)
    lines = [
        f"{len(POSES)} {albedo}",
        *map(origin, POSES),
        f"{n} {len(pts)} " + line.split(" ", 1)[1],
    ]
    for a, b in pts:
        lines.append(" ".join(map(str, (w, a, b, seed, *led_rows(h)))))
    cut = guide.tip - PROFILES[p]
    result = subprocess.run(
        [EXE, str(cut), "--channels"],
        input="\n".join(lines) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    rows = [list(map(float, t.split())) for t in result.stdout.splitlines()]
    verify(
        len(rows) == (1 + len(pts)) * len(POSES)
        and all(len(t) == 28 and min(t) >= 0 for t in rows),
        "bad channels",
    )
    sky = rows[: len(POSES)]
    verify(abs(sky[0][0] - 0.299847) < 0.0001 and abs(sky[0][14] - 0.221771) < 0.0001, "sky")
    for t in rows:
        verify(all(x + 1e-8 >= y for x, y in zip(t[:14], t[14:])), "mask gain")
    codes = [("bare", 0)] if kit == "FE1" else [("guide", 0), ("strip", 14)]
    output = []
    for j, (a, b) in enumerate(pts):
        for index, pose in enumerate(POSES):
            r = rows[(j + 1) * len(POSES) + index]
            for label, off in codes:
                if off == 0 and index not in (0, 1, 3):
                    continue
                k = r[off : off + 14]
                output.append(
                    [
                        m,
                        p,
                        label,
                        a,
                        b,
                        n,
                        seed,
                        albedo,
                        index,
                        *pose,
                        round(sky[index][off] * 1e6),
                        *(round(x * 1e6) for x in k),
                    ]
                )
    return output


def run(threads):
    build()
    jobs = product(range(4), ("FE1", "S1"), (0.85, 0.95))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(
        [
            "board",
            "profile",
            "kit",
            "front_mm",
            "side_mm",
            "rays",
            "seed",
            "rho",
            "pose",
            "eye",
            "dy",
            "dz",
            "deg",
            "sky_ppm",
            *(k + "_ulx" for k in REFS),
        ]
    )
    with ThreadPoolExecutor(threads) as pool:
        for rows in pool.map(launch, jobs):
            w.writerows(rows)
    return buf.getvalue()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("-j", type=int, default=4)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    out = run(args.j)
    if args.check:
        verify(OUT.read_text("utf8") == out, "coefficient drift")
    else:
        OUT.write_text(out, "utf8", newline="\n")
    print("PASS finite film, 14 sources and open-reference checks", len(out.splitlines()) - 1)
