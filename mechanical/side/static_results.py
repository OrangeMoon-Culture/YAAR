"""Reaction, mesh sensitivity and deflection budgets for FD2 dry fits."""
from functools import lru_cache
import importlib.util
import re
from static_mesh import (
    ROOT,
    DIR,
    MODELS,
    SIZES,
    CASES,
    cases,
    source_hash,
    label,
    require,
    np,
    argparse,
)

base = importlib.util.spec_from_file_location("fa2_tables", ROOT / "mechanical/analysis/review.py")
prior = importlib.util.module_from_spec(base)
base.loader.exec_module(prior)


@lru_cache(4)
def read_mesh(name, part):
    with np.load(DIR / (name + ".npz")) as d:
        require(d["source"].item() == source_hash(part), "stale mesh " + name)
        require(abs(float(d["dv"])) < 0.01, "mesh volume diff")
        return d["nodes"][1:], len(d["el"]), float(d["dv"])


def read(model, part, h, support, case, fields=False):
    stem = label(model, part, h)
    path = DIR / f"{stem}_{support}_{case}"
    nodes, T, vol = read_mesh(stem, part)
    for ext in (".log", ".dat"):
        require(
            path.with_suffix(ext).stat().st_mtime_ns >= path.with_suffix(".inp").stat().st_mtime_ns,
            "stale analysis " + path.name,
        )
    log = path.with_suffix(".log").read_text()
    require("Job finished" in log and "*ERROR" not in log and "*WARNING" not in log, "failed solve")
    require(set(re.findall(r"Using up to (\d+) cpu", log)) == {"1"}, "serial solve only")
    ds, rest = path.with_suffix(".dat").read_text().split("total force")
    disp = np.loadtxt(ds.splitlines()[2:])
    require(np.array_equal(disp[:, 0], np.arange(1, len(nodes) + 1)), "displacement IDs")
    require(np.isfinite(disp).all(), "displacement")
    reactions, stress = rest.split("stresses")
    total = np.array(reactions.splitlines()[2].split(), float)
    expected = {
        "back": (0, 0, 10),
        "hanger": (0, -20, 0),
        "motor": (0, 0, 1 if case == "normal" else -1),
    }
    err = float(np.linalg.norm(total - expected[part]))
    require(err < 1e-4, (path, "reaction balance", err))
    stress = np.loadtxt(stress.splitlines()[2:])
    require(stress.shape == (T * 4, 8) and np.isfinite(stress).all(), "stress field")
    check = np.arange(T * 4)
    require(
        np.array_equal(stress[:, 0], check // 4 + 1)
        and np.array_equal(stress[:, 1], check % 4 + 1),
        "stress IDs",
    )
    xx, yy, zz, xy, xz, yz = stress[:, 2:].T
    vm = np.sqrt(
        0.5 * ((xx - yy) ** 2 + (xx - zz) ** 2 + (yy - zz) ** 2) + 3 * (xy * xy + xz * xz + yz * yz)
    )
    d = disp[:, 1:]
    x, y, z = nodes.T
    y = -y
    if part == "back":
        field = -d[:, 2]
    else:
        field = np.linalg.norm(d, axis=1)
    q = dict(
        model=model,
        part=part,
        case=case,
        support=support,
        h_mm=h,
        nodes=len(nodes),
        tet10=T,
        volume_diff_pct=vol * 100,
        unbalanced_N=err,
        peak_vm_MPa=float(vm.max()),
        p999_vm_MPa=float(np.percentile(vm, 99.9)),
        max_mm=float(field.max()),
    )
    if part == "back":
        a, H = (25.0, 114.0) if model == "AK50D" else (23.5, 134.0)
        for key, mask in {
            "cell": (abs(x - 5) < 15.0) & (abs(y - H + 50.3) < 24.0),
            "bracket": (x < -a + 12.1) & (abs(y - 61.2) < 10.1),
            "window": (abs(x + 2.7) < 21) & (abs(y - 23) < 18.0),
            "wires": (x < -6.0) & (abs(y - H + 41) < 11.0),
            "fold": (x > 11.0) & (x < 22.0) & (abs(y - 23) < 9.0),
        }.items():
            require(mask.any(), (path, key))
            q[key + "_mm"] = max(0.0, float(field[mask].max()))
        q["lateral_mm"] = float(np.linalg.norm(d[:, :2], axis=1).max())
    if fields:
        with np.load(DIR / (stem + ".npz")) as f:
            return q, nodes, f["tr"] - 1, field, d
    return q


def report(jobs):
    outlines = {}
    for item in jobs:
        key = tuple(item[k] for k in ("model", "part", "case", "support"))
        outlines.setdefault(key, []).append(item)
    require(len(jobs) == 60 and len(outlines) == 20, "case count")
    lines = [
        "YAAR / D2 / FD2   Linear dry-assembly study, no safety or strength rating.",
        "Gmsh C3D10 straight sides, CalculiX static. PA12 E=1500 MPa, nu=0.36. Individual loads.",
        "Back: -10 N over lens seat, ~10 mm square above pack or actuator. Z held at screw collars or rim.",
        "Hanger: +20 N in plane, upper inside face or right third, cut at 16.50 fixed.",
        "Bracket: -1 N over adhesive or +1 N on outboard segment. Screw collars clamped. No resonance model.",
        f"PASS {len(jobs)} jobs. Maximum force error {max(i['unbalanced_N'] for i in jobs):.3g} N, mesh volume error {max(abs(i['volume_diff_pct']) for i in jobs):.3f}%.",
    ]
    for (model, part, case, support), group in outlines.items():
        require([g["h_mm"] for g in group] == SIZES[part], "wrong resolutions")
        values = [v["max_mm"] for v in group]
        delta = abs(values[-2] / values[-1] - 1.0)
        require(delta < 0.08, (model, case, support, "mesh sensitivity", delta))
        lines.append(
            f"PASS {model} {part:6} {support:4} {case:6}  max displacement (mm) "
            + " / ".join(f"{x:.4f}" for x in values)
            + f"  last change {delta:.2%}. Fine peak VM {group[-1]['peak_vm_MPa']:.2f} MPa."
        )
    pc = prior.pc
    require(abs(pc(1, 1, 0, 1, 1, 12, 0, 511) - 0.01160) < 2e-6, "Navier series coefficient")
    lens = pc(1.20, a=34.02, b=34.02)
    require(abs(lens - pc(1.20, a=34.02, b=34.02, order=255)) < 1.0e-4, "plate series")
    lines.extend(
        [
            "Peaks near ideal constraints are mesh-sensitive. No fatigue, slip, preload or impact claims.",
            "PASS square plate reference point coefficient 0.0116. Assume PC 1.20 over 34.02 square, simply supported.",
            f"PC E=1900 MPa nu=.35, 8 x 8 patch 10 N, estimated centre displacement {lens:.3f} mm.",
            "Sensitivity budgets only. Subtract 0.24 mm throughout for assembly scatter. Separate load cases, linear superposition screen.",
        ]
    )
    for model in MODELS:
        lid = [j for j in jobs if j["model"] == model and j["part"] == "back"]
        mount = [j for j in jobs if j["model"] == model and j["part"] == "motor"]
        peak = lambda k: max(d[k + "_mm"] for d in lid)
        bracket = max(d["max_mm"] for d in mount)
        window = max(d["max_mm"] for d in lid if d["case"] == "lens")
        # Lateral allowances use max XY across all lid nodes. Only Z gaps are reduced
        # by Z deflection. Include bracket displacement in the motor screen.
        for name, gap, take in (
            ("cell overhead", 0.90, peak("cell")),
            ("wires overhead", 1.10, peak("wires")),
            ("cell to bezel XY", 0.57 if model == "AK50D" else 1.0, peak("lateral")),
            ("bracket roof", 0.75, peak("bracket") + bracket),
            ("mount feet XY", 0.48, peak("lateral")),
            ("glass to bezel", 0.85, peak("window")),
            ("lens to glass", 2.03 - 0.05, window + lens),
        ):
            remaining = gap - take - 0.24
            require(remaining > 0.10, (model, name, gap, take, remaining))
            lines.append(
                f"PASS {model} {name} (mm) {gap:.3f} - {take:.3f} - 0.24 = {remaining:.3f}."
            )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true")
    out = ap.parse_args()
    jobs = [read(*x) for x in cases()]
    text = report(jobs)
    if out.publish:
        for ext, data in (("txt", text), ("csv", prior.table(jobs))):
            (ROOT / "verification/D2" / ("structure." + ext)).write_text(data, "utf8", newline="\n")
    print(text, end="")
