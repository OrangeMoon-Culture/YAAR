"""Quantify the corner-reflection failure mode for the two FE1 light pipes.
Python + C++17 in WSL. No collection of lamp or ALS measurements.
"""
from dataclasses import replace
from pathlib import Path
from itertools import product
import sys, csv, io, argparse, subprocess, math, json

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mechanical/side"))
from guide import GUIDE
from rays import case

TMP = ROOT / ".work/test/corner"
OUT = ROOT / "verification/E1"
PROFILES = {"Daily": -5.75, "Vault": -10.95}
BOARDS = {"AK50E": (50, 100), "EF47E": (47, 120)}
TARGET = 0.35
RHO = (0.02, 0.12, 0.50, 0.85)


def verify(p, reason):
    if not p:
        raise ValueError(reason)


def led_rows(h):
    return (11.0, 30.0, h / 2 - 1.0, 11.0 + 3.0 * (h - 24) / 4.0, h - 13.0)


def validate_scene(key, profile):
    scene = json.loads(
        (ROOT / ".work/mcad/FE1" / profile / (key + ".json")).read_text(encoding="utf8")
    )
    w, h = BOARDS[key]
    verify((key, w, h) == (scene["model"], scene["w"], scene["h"]), "model mismatch")
    a = w / 2
    parts = scene["parts"]

    def check(name, *expect):
        ext = [f(c) for c in zip(*parts[name]["xyz"]) for f in (min, max)]
        verify(max(abs(x - s) for x, s in zip(ext, expect)) < 2e-5, (name, "envelope"))

    check("PCB", -a, a, -h, 0, -1.20, 0)
    check("SkyLens", -a - 5.87, -a - 5.37, -25.5, -15.6, -2.0, 5.90)
    check("U15", 0.625 - a, 2.975 - a, -23.95, -17.15, 0.0, 3.0)
    g = replace(GUIDE, tip=PROFILES[profile])
    frame = {tuple(p) for p in parts["Frame"]["xyz"]}
    for i, y in enumerate((*reversed(led_rows(h)), *led_rows(h)), 1):
        sign = 1 if i > 5 else -1
        x0 = sign * (a - 1.0)
        check(f"D{i}", x0 - 0.5, x0 + 0.5, -y - 1.25, -y + 1.25, -1.90, -1.20)
        vs = {tuple(p) for p in parts[f"Prism{i}"]["xyz"]}
        expected = [
            (sign * (a + v), -y + dy, z) for v, z in g.points for dy in (-g.span / 2, g.span / 2)
        ]
        verify(
            len(vs) == 14 and all(min(math.dist(x, v) for v in vs) < 1e-5 for x in expected),
            ("prism", i),
        )
        for v, dy in product((1.64, 4.61), (-2.4, 2.4)):
            q = tuple(round(c, 5) for c in (sign * (a + v), -y + dy, g.tip - 0.32))
            verify(q in frame, ("guard", i, q))
    print("PASS", key, profile, "guide tips, exits, board, LED rows and port envelopes.")


def build():
    TMP.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "g++",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            "-std=c++17",
            str(Path(__file__).with_name("corner.cpp")),
            "-o",
            str(TMP),
        ],
        check=True,
    )


def shot(profile, N, scenes, seed=20261223, separate=False, **kw):
    g = replace(GUIDE, tip=PROFILES[profile])
    _, line = case("pocket", g, samples=N, **kw)
    request = [str(N) + " " + str(len(scenes)) + " " + line.split(" ", 1)[1]]
    for model, front, edge in scenes:
        w, h = BOARDS[model]
        request.append(" ".join(map(str, (w, front, edge, seed, *led_rows(h)))))
    result = subprocess.run(
        [str(TMP)] + (["--by-source"] if separate else []),
        input="\n".join(request) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    data = [list(map(float, r.split())) for r in result.stdout.splitlines()]
    verify(len(data) == 1 + len(scenes), "scene count")
    coupled, total, cone, blocked = data[0]
    verify(0 <= cone <= total <= coupled < 1, "optics")
    opt = dict(profile=profile, samples=N, enter=coupled, out=total, cone=cone, rim=blocked)
    rows = []
    for (model, front, edge), parts in zip(scenes, data[1:]):
        verify(
            len(parts) == (121 if separate else 9)
            and all(x >= 0 and math.isfinite(x) for x in parts),
            "bounce kernel",
        )
        for a in RHO:
            full = sum(v * a ** (i + 1) for i, v in enumerate(parts[:8]))
            row = dict(
                board=model,
                profile=profile,
                clear_front=front,
                clear_side=edge,
                reflectance=a,
                samples=N,
                seed=seed,
                lx_first=parts[0] * a,
                lx_second=parts[1] * a * a,
                lx_eighth=parts[7] * a**8,
                lx_full=full,
                lx_at_12=full * 12 / 255,
                duty_to_target=min(1.0, TARGET / full) if full > 0 else 1.0,
                survive8=parts[8] / (10 * total),
            )
            if separate:
                powers = [
                    sum(parts[9 + 8 * i + b] * a ** (b + 1) for b in range(8)) for i in range(14)
                ]
                verify(math.isclose(sum(powers[:10]), full, abs_tol=1e-8), "sum of lamps")
                row["sources"] = powers
            rows.append(row)
    return opt, rows


def run():
    scenes = list(product(BOARDS, (2.0, 5.0, 12.0, 25.0), (0.50, 2.0, 5.0, 10.0, 20.0, 40.0)))
    data = []
    opt = []
    for p in PROFILES:
        o, r = shot(p, 131072, scenes)
        data += r
        opt.append(o)
        print(o, flush=True)
        worst = max(r, key=lambda x: x["lx_full"])
        print(worst, flush=True)
        m, f, e = worst["board"], worst["clear_front"], worst["clear_side"]
        control = [(m, f, e), ("AK50E", 2.0, 0.50), ("EF47E", 12.0, 10.0)]
        fine, R = shot(p, 524288, control, 1748)
        change = abs(fine["out"] - o["out"])
        shift = abs(R[3]["lx_full"] / worst["lx_full"] - 1)
        o.update(delta=change, delta2=shift)
        print(fine, R[3], "delta", change, shift, flush=True)
        o["water"] = shot(p, 131072, [], glue=1.333)[0]["out"]
        o["glue"] = shot(p, 131072, [], glue=1.46)[0]["out"]
    return opt, data


def summary(opt, data):
    verify(len(opt) == 2 and len(data) == 384, "expected design grid")
    out = [
        "FE1 / diffuse external return | geometric sensitivity, not measured lux",
        "Ten 2 mA ideal full-white sources. Typical 0.12 cd each, half angle 65 deg. Guide n=1.491. Side plate n=1.584.",
        "Cosine-power LED + ALS, two infinite Lambertian planes, up to 8 intercepts, 131072 initial rays per diode.",
        "Clearances from the guide guard and side wall in mm. Nominal detector centre. Uniform PWM scaling for illustration.",
        "No PCB scatter, light leaks, spectral correction, status lamps, lens absorption, card image or digital quantisation.",
        "The sampled maximum is not an upper bound. Goal <=0.35 lx additional at the eye under a dimmed display.",
    ]
    for o in opt:
        key = o["profile"]
        group = [r for r in data if r["profile"] == key]
        verify(o["delta"] < 0.00025 and o["delta2"] < 0.04, "angular or bounce instability")
        verify(0.27 < o["out"] < 0.30 and o["cone"] > 0.12, "guide efficiency")
        verify(0 < o["glue"] < o["water"] < o["out"], "index-matching control")
        verify(max(x["survive8"] for x in group) < 0.02, "path convergence")
        out.append(
            f"{key}  entered {o['enter']:.4%}, out {o['out']:.4%} (within 30 deg {o['cone']:.4%}), rim loss {o['rim']:.4%}."
        )
        out.append(
            f"  Replace air at the bevel by water or adhesive, output {o['water']:.4%} or {o['glue']:.4%}."
        )
        for m in BOARDS:
            subset = [x for x in group if x["board"] == m]
            worst = max(subset, key=lambda x: x["lx_full"])
            verify(
                len(subset) == 96
                and 0 <= worst["lx_first"] <= worst["lx_full"]
                and worst["lx_second"] > worst["lx_full"] * 0.85,
                "corner peak",
            )
            out.append(
                f"  {m}: {worst['lx_full']:.5f} lx at front {worst['clear_front']:g} side {worst['clear_side']:g} rho={worst['reflectance']}. 1st {worst['lx_first']:.5f} / 2nd {worst['lx_second']:.5f} lx."
            )
            out.append(
                f"    Equivalent 12/255: {worst['lx_at_12']:.5f} lx. At goal {worst['duty_to_target']*255:.3f}/255."
            )
        peak = max(group, key=lambda r: r["lx_full"])
        verify(
            peak["lx_at_12"] > TARGET if key == "Daily" else peak["lx_at_12"] <= TARGET,
            "unexpected feedback regime",
        )
        out.append(
            f"  PASS alternate seed, 4x angular samples. Absolute out delta {o['delta']:.6f}, relative peak delta {o['delta2']:.4%}."
        )
        out.append(
            f"  Max through 8 bounces before albedo weighting {max(x['survive8'] for x in group):.4%} of output. Max 8th component {max(x['lx_eighth'] for x in group):.6f} lx."
        )
    out += [
        "PASS numerical controls and 384 finite grid points. Daily fails the return goal at 12/255.",
        "A white bag can keep a covered detector lit. Test the real control loop with white cloth, paper, LED PWM, both status banks and a dark reference.",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(data[0]), lineterminator="\n")
    writer.writeheader()
    for row in data:
        writer.writerow(
            {k: format(v, ".10g") if isinstance(v, float) else v for k, v in row.items()}
        )
    return {"pocket.csv": buf.getvalue(), "pocket.txt": "\n".join(out) + "\n"}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--publish", action="store_true")
    ap.add_argument(
        "--scene", action="store_true", help="also compare the four release.py preview exports"
    )
    flags = ap.parse_args()
    if flags.scene:
        for k, p in product(BOARDS, PROFILES):
            validate_scene(k, p)
    build()
    reports = summary(*run())
    for name, report in reports.items():
        path = OUT / name
        if flags.check:
            verify(path.read_text("utf-8") == report, "stale " + name)
        if flags.publish:
            path.write_text(report, encoding="utf-8", newline="\n")
    print(reports["pocket.txt"], end="")
