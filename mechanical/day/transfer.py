"""Source-separated FE1 optical return for simulation. All sources are 2 mA references.
Run bounce.py --check --scene first to verify the exported 3-D solid geometry.
"""
import argparse, csv, math
from itertools import product
from bounce import ROOT, OUT, PROFILES, BOARDS, RHO, build, shot, verify, led_rows
from concurrent.futures import ThreadPoolExecutor

REFS = [f"D{i}" for i in (*range(1, 11), 17, 18, 19, 20)]
FLAGS = ["LSURCK", "LVBC/D", "LZGCK", "LSYCK"]
PREFIX = ["set", "board", "profile", "front_mm", "side_mm", "rho", "rays", "seed"]
DATA = OUT / "transfer-optical.csv"
REPORT = OUT / "transfer-optical.txt"


def readcsv(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def verify_pads(model):
    folder = ROOT / "hardware" / "E1" / model
    w, h = BOARDS[model]
    body = {p["Ref"]: p for p in readcsv(folder / "assembly.csv")}
    nodes = {(p["Ref"], p["Pin"]): p["Net"] for p in readcsv(folder / "pins.csv")}
    for i, ref in enumerate(REFS):
        light = body[ref]
        if i < 10:
            mpn = "APFA2507LQBDSEEZGKC"
            x = 1 if i < 5 else w - 1
            y = led_rows(h)[4 - i if i < 5 else i - 5]
            for c, color in enumerate(("RED", "GREEN", "BLUE")):
                net = f"L{i}{color[0]}"
                verify(nodes["U4", f"OUT{3*i+c}"] == nodes[ref, "K_" + color] == net, (ref, net))
        else:
            mpn = "APHD1608" + FLAGS[i - 10]
            x = [w - 9.5, w - 13, 13, 9.5][i - 10]
            y = h - 6
            verify(nodes[ref, "K"] == ["CHG_N", "LED_BLUE", "LED_GREEN", "LED_AMBER"][i - 10], ref)
        verify(
            (light["MPN"], light["Side"], float(light["Body_X"]), float(light["Body_Y"]))
            == ("Kingbright " + mpn, "B", x, y),
            ref,
        )


def format_row(group, t):
    values = t["sources"]
    verify(
        len(values) == len(REFS) and all(math.isfinite(x) and x >= 0 for x in values),
        "source columns",
    )
    return ",".join(
        [
            group,
            t["board"],
            t["profile"],
            *[
                f"{t[k]:.12g}"
                for k in ("clear_front", "clear_side", "reflectance", "samples", "seed")
            ],
            *[str(round(1e6 * v)) for v in values],
        ]
    )


def key(row):
    return (
        row["board"],
        row["profile"],
        float(row["clear_front"]),
        float(row["clear_side"]),
        float(row["reflectance"]),
    )


def screen(spec):
    m, p = spec

    def data(n, fronts, sides, seed=20261223, sep=True):
        scenes = list(product((m,), fronts, sides))
        return shot(p, n, scenes, seed, separate=sep)[1]

    base = data(131072, [2, 5, 12, 25], [0.5, 2, 5, 10, 20, 40])
    # Each coarse result serves solely to select stress points on a second grid.
    near = data(16384, range(1, 13), range(4, 18), 21175, False)
    focus = sorted(near, key=lambda r: r["lx_full"], reverse=True)[:5]
    ordered = [(m, r["clear_front"], r["clear_side"]) for r in focus]
    confirm = []
    for seed in (98369, 176257):
        values = shot(p, 524288, ordered, seed, separate=True)[1]
        confirm.append([r for r in values if r["reflectance"] == 0.85])
    verify(len(confirm[1]) == 5, "candidate albedo")
    peak = max(sum(confirm, []), key=lambda t: t["lx_full"])
    error = max(abs(r["lx_full"] / s["lx_full"] - 1) for r, s in zip(*confirm))
    verify(error < 0.085, "resampling")
    return base, sum(confirm, []), peak, error


def run():
    for m in BOARDS:
        verify_pads(m)
    reference = {key(x): float(x["lx_full"]) for x in readcsv(OUT / "pocket.csv")}
    verify(len(reference) == 384, "earlier grid")
    out = [",".join([*PREFIX, *[ref + "_ulx" for ref in REFS]])]
    notes = [
        "E1 / FE1 optical transfer to the ALS. Sensitivity analysis only. Each column is in micro-lux at full reference output.",
        "D1..D10: each diode R/G/B at 2 mA/ch, scale by 1:10:1 and actual LP5030 register codes. Charging / blue / green / amber: 2 mA each.",
        "Indicator references at 100 deg full angle, 45 / 65 / 180 / 20 mcd. Pinhole radius 1.2, emitter z=-1.85, through 0.75 mm plate. No inner leakage.",
        "PASS both placement lists and all channel nets. PASS 384 grid sums against all-on model.",
        "672 extra search points (rho=.85) at 16384 rays select top five per model and front, each repeated at 524288 with two scattering seeds.",
        "Maxima below are over samples. Status values include the coarser base grid. Noise on distant emitters can dominate their small contribution.",
    ]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for base, stress, peak, error in pool.map(screen, product(BOARDS, PROFILES)):
            for r in base:
                verify(
                    abs(sum(r["sources"][:10]) - reference.pop(key(r))) < 1e-7, "independent total"
                )
                out.append(format_row("grid", r))
            out.extend(format_row("focus", r) for r in stress)
            names = peak["board"] + " " + peak["profile"]
            near = sum(peak["sources"][3:5]) / peak["lx_full"]
            flag = [max(r["sources"][i] for r in base + stress) for i in range(10, 14)]
            notes.append(
                f"  {names}: peak {peak['lx_full']:.5f} lx at {peak['clear_front']:g} / {peak['clear_side']:g} mm, D4+D5 {near:.2%}, maximum same-point seed change {error:.2%}."
            )
            notes.append(
                "    Status maxima in m-lx " + " / ".join(f"{x*1e3:.3f}" for x in flag) + "."
            )
    verify(not reference and len(out) == 425, "coverage")
    notes.append(
        "Position averages, not a characterization of spectrum, bins, bleed, cloth or actual status currents. No safety judgement."
    )
    return ((DATA, "\n".join(out) + "\n"), (REPORT, "\n".join(notes) + "\n"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    opt = parser.parse_args()
    build()
    for path, body in run():
        if opt.check:
            verify(path.read_text("utf8") == body, "stale " + path.name)
        else:
            path.write_text(body, "utf8", newline="\n")
    print(body, end="")
