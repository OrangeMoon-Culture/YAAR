"""Compare the FE1 and experimental S1 port geometries without modifying calibration.
Run after flux.py field search. Use --select, then flux.py peak before checking.
"""
from pathlib import Path
from itertools import product
import numpy as np
import argparse, math, csv, io, json
from flux import BOARD, CORNERS, DIM, DIR, ROOT, SAMPLE, GUIDE, ORIGIN, verify, tasks
import s1

DEST = ROOT / "verification/E1"
PWM = 12.0 / 255.0
POSES = [(0.0, 0.0, 0.0)] + list(product([-0.25, 0.25], [-0.25, 0.25], [-1.5, 1.5]))
Y, Z = np.meshgrid((np.arange(200) - 99.5) / 20, (np.arange(160) - 79.5) / 20)
NOTCH = (
    (-4.65, -3.4),
    (-4.4, -3.65),
    (4.4, -3.65),
    (4.65, -3.4),
    (4.65, -0.35),
    (4.45, -0.15),
    (1.87, -0.15),
    (1.65, -0.37),
    (1.65, -1.13),
    (1.43, -1.35),
    (-1.43, -1.35),
    (-1.65, -1.13),
    (-1.65, -0.37),
    (-1.87, -0.15),
    (-4.45, -0.15),
    (-4.65, -0.35),
)


def read(stem):
    file = DIR / stem
    a = json.loads(file.with_suffix(".json").read_text())
    d = np.memmap(file.with_suffix(".bin"), mode="r", dtype="<f8").reshape(
        len(a["points"]) + 1, len(a["eyes"]), *DIM
    )
    return a, d


def clear(poly, pose):
    dy, dz, roll = pose
    a = np.deg2rad(roll)
    y = (Y - dy) * np.cos(a) + (Z - dz) * np.sin(a)
    z = (Z - dz) * np.cos(a) - (Y - dy) * np.sin(a)
    v = np.ones(Y.shape, dtype=bool)
    for i, (x0, y0) in enumerate(poly):
        x1, y1 = poly[i - 1]
        if y0 != y1:
            v ^= ((z > y1) != (z > y0)) & (y < x1 + (z - y1) * (x0 - x1) / (y0 - y1))
    return v


def shift(mask, step):
    # 2 extra pixels on all sides to expose/obscure borderline rays.
    if step == 0:
        return mask
    padded = np.pad(mask, 2, constant_values=True)
    views = [padded[j : j + 160, i : i + 200] for j, i in product(range(5), repeat=2)]
    return np.any(views, axis=0) if step > 0 else np.all(views, axis=0)


def design(shape=s1.STRIP):
    normal = np.stack([clear(shape, q) for q in POSES])
    # Check the fixture mark by reversing the strip towards the display.
    reverse = clear(shape, (0.0, 0.0, 180.0))
    probes = [
        normal[0],
        reverse,
        *normal,
        *[shift(m, 1) for m in normal],
        *[shift(m, -1) for m in normal],
    ]
    return np.asarray(probes, float).reshape(len(probes), -1)


STRIP = design()
ALT = design(NOTCH)


def values(a, d, probe=STRIP):
    total = d.sum(axis=(2, 3))
    verify(np.isfinite(total).all() and total.min() >= 0, "invalid light")
    data = (d.reshape(-1, 32000) @ probe.T).reshape(*total.shape, -1)
    verify(np.max(data - total[:, :, None]) < 1e-8, "masked power exceeds open")
    names = {
        "bare": total,
        "nom": data[:, :, 0],
        "reverse": data[:, :, 1],
        "posed": data[:, :, 2:11].max(axis=2),
        "high": data[:, :, 11:20].max(axis=2),
        "low": data[:, :, 20:29].min(axis=2),
    }
    p = data[:, :, 11:20].reshape(len(total), -1).argmax(axis=1)
    verify(np.all(names["high"] + 1e-8 >= names["posed"]), "edge screen")
    return names, p


def evaluate(i, stem, probe=STRIP):
    a, d = read(stem + str(i))
    verify(BOARD[i] == (a["board"], a["profile"]), "wrong input")
    v, w = values(a, d, probe)
    ambient = {k: r[0] for k, r in v.items()}
    scaled = {k: r[1:] * PWM for k, r in v.items()}
    return a, ambient, scaled, w[1:]


def select():
    focus = []
    for i in range(4):
        a, _, f, _ = evaluate(i, "candidate")
        verify(list(map(tuple, a["points"])) == SAMPLE, "coarse grid")
        top = np.argsort(-f["high"].max(axis=1))[:6]
        focus.append([a["points"][j] for j in top])
    return focus


def write_table(head):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(head.split())

    def add(*args):
        verify(len(args) == len(head.split()), "columns")
        writer.writerow([f"{x:.8f}" if isinstance(x, (np.floating, float)) else x for x in args])

    return stream, add


def plan(report):
    file = DEST / "pocket.csv"
    with file.open(encoding="utf8") as f:
        data = [r for r in csv.DictReader(f) if float(r["reflectance"]) == 0.85]
    err = 0
    for i, (m, p) in enumerate(BOARD):
        a, d = read(f"ref{i}")
        for j, q in enumerate(a["points"]):
            (row,) = [
                r
                for r in data
                if [r["board"], r["profile"], float(r["clear_front"]), float(r["clear_side"])]
                == [m, p, *q]
            ]
            expected = float(row["lx_full"])
            err = max(err, abs(float(d[j + 1].sum()) - expected))
    verify(len(data) == 96 and err < 1e-6, "original external model")
    report.append(f"PASS open window vs 96 FE1 reference scenes, max lux difference {err:.9f}.")
    dest, add = write_table(
        "board profile family angle_deg aim_mm cut_mm nrays nsites eyes forward cone30 rim hit_unmasked hit_strip hit_strip_shift"
    )
    count = 0
    for args, kw in tasks("search"):
        i, stem, pts, n, seed, eyes, g = args
        a, d = read(stem + str(i))
        verify(
            dict(kw) == a["params"]
            and len(a["points"]) == len(pts)
            and a["samples"] == n
            and a["seed"] == seed
            and a["guide"] == vars(g),
            "design metadata",
        )
        f = d[1:].reshape(-1, 32000)
        nominal = np.max(f @ STRIP[0]) * PWM
        high = np.max(f @ STRIP[11:20].T) * PWM
        name = stem[: next(j for j, v in enumerate(stem) if v.isdigit())]
        add(
            *BOARD[i],
            name,
            g.angle,
            g.aim,
            a["cut"],
            n,
            len(pts),
            len(eyes),
            *a["prism"],
            f.sum(axis=1).max() * PWM,
            nominal,
            high,
        )
        count += 1
    report.append(
        f"PASS {count} pilot rows in five families. Different grids and ray counts, for ranking only within a family."
    )
    return dest.getvalue()


def field(report):
    dest, add = write_table(
        "board profile build front_mm side_mm rho rays seed open_high nom_centre nom_high flip_high shift_high exposed_high eye_idx strip_idx"
    )
    for i, (m, p) in enumerate(BOARD):
        for stem in ["stock", "candidate"] + (["short"] if p == "Daily" else []):
            a, am, f, w = evaluate(i, stem, ALT if stem == "short" else STRIP)
            verify(
                list(map(tuple, a["points"])) == SAMPLE and list(map(tuple, a["eyes"])) == CORNERS,
                "scene",
            )
            if stem == "candidate":
                verify(a["guide"] == vars(s1.prism(GUIDE, p)), "candidate")
                verify(
                    float(f["high"].max()) < 0.35 and (am["low"] / am["bare"]).min() > 0.65,
                    "S1 objective",
                )
                verify(f["reverse"].max() > 1.14 * f["nom"].max(), "flipped film")
                verify(0.10 < a["prism"][1] <= a["prism"][0], "front cone")
            for j, point in enumerate(a["points"]):
                add(
                    m,
                    p,
                    stem,
                    *point,
                    a["rho"],
                    a["samples"],
                    a["seed"],
                    f["bare"][j].max(),
                    f["nom"][j, 0],
                    f["nom"][j].max(),
                    f["reverse"][j].max(),
                    f["posed"][j].max(),
                    f["high"][j].max(),
                    *divmod(int(w[j]), 9),
                )
            report.append(
                f"{m} {p} {stem} forward={a['prism'][0]:.4%} cone30={a['prism'][1]:.4%}, "
                f"open={f['bare'].max():.5f} centre={f['nom'][:,0].max():.5f} reversed={f['reverse'].max():.5f} "
                f"posed={f['posed'].max():.5f} extra={f['high'].max():.5f} lx. "
                f"Sky centre={am['nom'][0]:.4%}, relative={am['nom'][0]/am['bare'][0]:.4%} min relative={(am['low']/am['bare']).min():.4%}."
            )
    return dest.getvalue()


def peaks(report):
    dest, add = write_table(
        "board profile trial front_mm side_mm rho rays seed forward cone30 rim unmasked_high centre flip_high shift_high exposed_high eye_idx strip_idx"
    )
    verify(select() == json.loads((DIR / "peak.json").read_text()), "wrong selection")
    results = [{} for _ in BOARD]
    for args, kw in tasks("peak"):
        i, name, pts, n, seed, eyes, g = args
        a, am, f, w = evaluate(i, name)
        rho = kw.pop("rho", 0.85)
        verify(
            a["params"] == kw
            and a["guide"] == vars(g)
            and a["samples"] == n
            and a["seed"] == seed
            and a["rho"] == rho
            and a["points"] == pts,
            "trial",
        )
        for j, point in enumerate(pts):
            add(
                *BOARD[i],
                name,
                *point,
                rho,
                n,
                seed,
                *a["prism"],
                f["bare"][j].max(),
                f["nom"][j, 0],
                f["reverse"][j].max(),
                f["posed"][j].max(),
                f["high"][j].max(),
                *divmod(int(w[j]), 9),
            )
        results[i][name] = float(f["high"].max())
        if name == "wet":
            verify(a["prism"][0] < 0.004, "bond control")
    for board, v in zip(BOARD, results):
        top = max(v["confirm"], v["repeat"])
        verify(top < 0.35 and abs(v["confirm"] - v["repeat"]) < 0.015, "rerun disagreement")
        report.append(
            " ".join(board)
            + ": "
            + ", ".join(f"{k} {value:.5f}" for k, value in v.items())
            + " lx."
        )
    verify(
        sum(r["bright"] > 0.35 for r in results) == 3 and results[0]["tilt-low"] > 0.35,
        "sensitivity controls",
    )
    return dest.getvalue()


def report():
    rows = [
        "S1 external reflection screening, not an ALS reading or firmware result.",
        "FE1 cloth corner, PMMA and 8 interactions. Ten RGB lamps each at equal code 12 of 255, 2 mA intensity reference.",
        "No status lamps, electrical limits, interior scatter, adhesive reflections, spectral effects or fabric texture.",
        "Bin pitch 0.05 mm at strip mid-plane, v=5.895. Mask assumed black. Values include neither gain nor calibration.",
        "Open = guide being tested with no film. Centre = nominal eye and strip. Reversed = strip turned 180 degrees.",
        "Posed = worst of nine eyes x nine strip placements per site. Extra exposes up to two more pixels along each axis.",
        "Min relative sky also obscures two extra pixels. This probes discretisation, cut and thickness, not a tolerance guarantee.",
        "Stock uses FE1 guides and tests the straight strip. Short = 0.8 mm shorter Daily with 3.3 mm notch. Candidate = S1.",
        "Uniform sky at 1048576 directions per eye. Cosine-power 55 degree half response as in the direct mesh screen.",
        "The optional bridge is checked separately on the mesh. There is no inferred lux contribution from internal light.",
        "Poses (mm, mm, degrees): " + str(POSES),
        "Detector locations (v,Y,Z) mm: " + str(CORNERS),
    ]
    a = plan(rows)
    rows.extend(
        ["", "Field. 269 gap pairs, 9 eyes each. One-way 0.85 albedo stress threshold 0.35 lx."]
    )
    b = field(rows)
    rows.extend(
        [
            "",
            "Peaks. Six locations per case. Repeats use two scatter seeds and 524288 incident directions.",
            "Other probes use 131072, varying one group at a time. Low/high means minus/plus.",
            "Tilt 1 deg, aim 0.10 mm, cone 5 deg, position (0.10,0.15,0.15) mm in guide coordinates.",
            "Wear scatter 0.05. Wet interface n=1.46. Bright means 0.95 diffuse cloth.",
        ]
    )
    c = peaks(rows)
    rows.extend(
        [
            "Known failures reproduced: brighter cloth and one shifted Daily bevel exceed the optical screening level.",
            "Do not extrapolate to actual heating, leakage, exposure, lux, EMI or darkness detection.",
        ]
    )
    return {"pilot.csv": a, "field.csv": b, "peaks.csv": c, "window.txt": "\n".join(rows) + "\n"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    g = parser.add_mutually_exclusive_group()
    g.add_argument("--select", action="store_true")
    g.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.select:
        (DIR / "peak.json").write_text(json.dumps(select()), "ascii")
    else:
        for name, payload in report().items():
            target = DEST / ("s1-" + name)
            if args.check:
                verify(target.read_text("utf8") == payload, "stale " + name)
            else:
                target.write_text(payload, "utf8", newline="\n")
            print(name, len(payload.splitlines()))
