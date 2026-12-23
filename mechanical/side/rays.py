"""Rebuild the surface screen and align with the actual guide cross section."""
from pathlib import Path
from itertools import product
from dataclasses import replace
import csv, subprocess, argparse
from guide import GUIDE
from flex import ROOT

OUT = ROOT / "verification/D2"
BIN = ROOT / ".work/test/rays"
EXE = Path(__file__).with_name("optics.cpp")
METRICS = "coupled front front45 front30 lost residual bounces clipped_pcb clipped_guard".split()


def build():
    BIN.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["g++", "-O3", "-Wall", "-Wextra", "-Werror", "-std=c++17", str(EXE), "-o", str(BIN)],
        check=True,
    )


def case(
    tag,
    g=GUIDE,
    samples=32768,
    n=1.491,
    glue=1.0,
    seat=1.46,
    scatter=0.01,
    decay=0.001,
    x=-0.50,
    y=0,
    z=-1.55,
    cone=65,
):
    conf = dict(
        group=tag,
        nrays=samples,
        half=g.span / 2,
        n=n,
        back=glue,
        seat=seat,
        scatter=scatter,
        attenuation=decay,
        x=x,
        y=y,
        z=z,
        half_angle=cone,
        angle=g.angle,
        aim=g.aim,
        port=g.port,
    )
    line = (*list(conf.values())[1:12], *[v for pt in g.points for v in pt])
    return conf, " ".join(map(str, line))


def solve(jobs):
    jobs = list(jobs)
    data = "\n".join(j[1] for j in jobs) + "\n"
    p = subprocess.run([str(BIN)], input=data, text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError((p.returncode, p.stderr, p.stdout[-400:]))
    out = p.stdout.splitlines()
    assert len(out) == len(jobs)
    rows = []
    for (conf, _), line in zip(jobs, out):
        readings = dict(zip(METRICS, map(float, line.split())))
        assert (
            0
            <= readings["front30"]
            <= readings["front45"]
            <= readings["front"]
            <= readings["coupled"]
            <= 1
        )
        rows.append(dict(conf, **readings))
    return rows


def search():
    jobs = []
    for port, angle, aim in product(
        (0.45, 0.55, 0.65), (37, 39, 41, 43, 45, 47, 49), (2.70, 2.95, 3.20, 3.45, 3.70)
    ):
        g = replace(GUIDE, angle=angle, aim=aim, port=port)
        if g.bevel[1] > -2.70:
            continue
        for x, y, z in ((-0.50, 0, -1.55), (-0.75, 1.0, -1.80), (-0.75, 1.0, -1.30)):
            jobs.append(case("trial", g, samples=8192, x=x, y=y, z=z))
    data = solve(jobs)
    ranked = []
    for i in range(0, len(jobs), 3):
        parts = data[i : i + 3]
        score = lambda r: 0.4 * r["front"] + 0.6 * r["front30"]
        worst = min(map(score, parts))
        r = parts[0]
        ranked.append(
            (
                0.55 * score(r) + 0.45 * worst,
                r["port"],
                r["angle"],
                r["aim"],
                r["coupled"],
                r["front"],
                r["front30"],
                worst,
            )
        )
    return sorted(ranked, reverse=True)


def sweep():
    yield case("reference", samples=262144)
    yield case("reference x4", samples=1048576)
    yield case("grease or adhesive on bevel", glue=1.46, samples=262144)
    yield case("water on bevel", glue=1.333, samples=262144)
    yield case("air on mounting land", seat=1.0, samples=262144)
    yield case("loss sensitivity", scatter=0.04, decay=0.01, samples=262144)
    yield case("unmodified 45", g=replace(GUIDE, angle=45.0), samples=262144)
    for pos, tilt, aim, x, y, z, cone, n in product(
        (-0.05, 0.05),
        (-1.0, 1.0),
        (-0.12, 0.12),
        (-0.75, -0.25),
        (-1.0, 0.0, 1.0),
        (-1.8, -1.3),
        (60.0, 70.0),
        (1.48, 1.51),
    ):
        yield case(
            "corner",
            g=replace(GUIDE, port=GUIDE.port + pos, angle=GUIDE.angle + tilt, aim=GUIDE.aim + aim),
            n=n,
            x=x,
            y=y,
            z=z,
            cone=cone,
        )
    yield case("no alignment", z=1.20, x=0, y=2.8, samples=65536)


def report():
    from math import asin, degrees

    ranked = search()
    data = solve(sweep())
    subset = [r for r in data if r["group"] == "corner"]
    weak = min(subset, key=lambda r: r["front30"])
    data += solve(
        [
            case(
                "weak x4",
                g=replace(GUIDE, angle=weak["angle"], aim=weak["aim"], port=weak["port"]),
                n=weak["n"],
                cone=weak["half_angle"],
                x=weak["x"],
                y=weak["y"],
                z=weak["z"],
                samples=weak["nrays"] * 4,
            )
        ]
    )
    critical = degrees(asin(1 / 1.48))
    tolerant = [r for r in ranked if 90 - r[2] - 1 - critical >= 3.0]
    chosen = tolerant[0]
    principal = 90 - GUIDE.angle
    lines = [
        "FD2 guide. Fractions of modeled hemispherical power. Specular flat ends. No absolute brightness claim.",
        "All sidewalls in air except adhesive on underside of the small inner ledge (conservative full ledge).",
        "PCB x<=0 at z=-1.20 absorbs off-axis light. Front stop conservatively extended to a rectangular throat at z=-10.57.",
        f"Nominal rejected by PCB {data[0]['clipped_pcb']:.5f}, by exit guard {data[0]['clipped_guard']:.5f}.",
        "Generalized cosine at a point, unpolarized Fresnel transport, PMMA n=1.491 nominal.",
        "Half-angle 65 degrees nominal, 1% loss per reflection, bulk attenuation 0.001/mm. Assumed.",
        "Reference incidence %.3f deg on bevel, critical %.3f deg. Worst axis margin at 1.48, +1 deg: %.3f deg."
        % (principal, degrees(asin(1 / 1.491)), principal - 1 - degrees(asin(1 / 1.48))),
        f"{len(ranked)} guide profiles x 3 source locations x 8192 rays. No significance inferred for near ties.",
        "Trial score, port X, slope deg, axis X, coupled, front, cone30, min weighted score",
        *["  " + " ".join(f"{v:.5f}" for v in row) for row in ranked[:6]],
        f"Best with >=3 deg design allowance at n=1.48, +1 degree bevel error (rank {ranked.index(chosen)+1} before filter):",
        "  " + " ".join(f"{v:.5f}" for v in chosen),
        f"Trade {1-chosen[0]/ranked[0][0]:.2%} on the composite score for extra axis margin. Keep reflecting facets in air.",
    ]
    assert chosen[1:4] == (GUIDE.port, GUIDE.angle, GUIDE.aim), tolerant[:4]
    assert chosen[0] >= 0.96 * ranked[0][0]
    assert data[0]["clipped_pcb"] > 0.2 and data[0]["clipped_guard"] > 0.001
    assert all(
        0 <= r["clipped_pcb"] <= 1 and r["clipped_pcb"] + r["coupled"] <= 1.000001 for r in data
    )
    assert data[2]["front30"] < 0.05 * data[0]["front30"]
    assert data[-2]["front"] < 0.03
    for r in data:
        if r["group"] == "corner":
            continue
        lines.append(
            f'{r["group"]:<32} capture {r["coupled"]:.5f} output {r["front"]:.5f} 45deg {r["front45"]:.5f} 30deg {r["front30"]:.5f}'
        )
    lines.append(
        f"{len(subset)} corners, {sum(r['nrays'] for r in data)} rays excluding trials. Range:"
    )
    for key in METRICS:
        v = [r[key] for r in subset]
        lines.append(f"  {key:<12} {min(v):.6f} .. {max(v):.6f}")
    conv = max(
        abs(a[k] - b[k]) for a, b in [(data[0], data[1]), (weak, data[-1])] for k in METRICS[:4]
    )
    assert conv < 0.0025 and max(r["residual"] for r in data) < 0.01
    lines.append(
        f"PASS worst absolute change in the four reported fractions using 4x rays: {conv:.6f}."
    )
    lines.append(
        "Test emitter extent, lens patterns, bevel finish, contamination, adhesive, pressure and actual colours physically."
    )
    print(*lines, sep="\n")
    with (OUT / "lightguide.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    (OUT / "lightguide.txt").write_text("\n".join(lines) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    build()
    report()
