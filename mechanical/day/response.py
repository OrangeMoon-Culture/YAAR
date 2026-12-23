"""Reaction, mesh sensitivity and deflection budgets for FE1 dry fits."""
from functools import lru_cache
from support import ALT, stamp
import importlib.util
import re
from loads import (
    PROFILES,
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
def read_mesh(name, part, option):
    with np.load((ALT if option else DIR) / (name + ".npz")) as d:
        require(
            d["source"].item() == (stamp() if option else source_hash(part)), "stale mesh " + name
        )
        require(abs(float(d["dv"])) < 0.01, "mesh volume diff")
        return d["nodes"][1:], len(d["el"]), float(d["dv"])


def read(model, part, h, support, case, fields=False, option=""):
    stem = label(model, option or part, h)
    path = (ALT if option else DIR) / f"{stem}_{support}_{case}"
    nodes, T, vol = read_mesh(stem, part, option)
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
        "tray": (0, 0, 0.5),
        "Bare": (0, 0, 0.5),
        **{
            name: ((0, -20, 0) if case in ("strap", "offset") else (0, 0, -10))
            for name in (*PROFILES, "Plain")
        },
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
        part=option or part,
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
    a, H = (25.0, 100.0) if model == "AK50E" else (23.5, 120.0)
    if part == "back":
        for key, mask in {
            "cell": (abs(x) < 23.0) & (abs(y - H + 45.0) < 14.2),
            "bracket": (x < -a + 10.5) & (abs(y - H + 22.0) < 9.0),
            "window": (abs(x + 2.70) < 21) & (abs(y - 23) < 18.0),
            "wires": (x > -0.5) & (abs(y - H + 25.0) < 8.0),
            "fold": (x > 11.0) & (x < 22.0) & (abs(y - 23.0) < 9.0),
        }.items():
            require(mask.any(), (path, key))
            q[key + "_mm"] = max(0.0, float(field[mask].max()))
        q["lateral_mm"] = float(np.linalg.norm(d[:, :2], axis=1).max())
    if part in ("Bare", "tray"):
        for key, mask in {
            "module": (abs(x) < 7) & (abs(y - 9.3) < 9.5),
            "sensor": (abs(x + a - 1.8) < 1.8) & (abs(y - 20.55) < 4.0),
            "supply": (abs(x + 9) < 6.0) & (abs(y - 23.8) < 5.0),
            "lower": (abs(x - 7.2) < 4) & (abs(y - 35.9) < 3.90),
        }.items():
            require(mask.any(), (part, key))
            q[key + "_mm"] = float(field[mask].max())
        q["gf30_ideal_mm"] = q["max_mm"] * float(support if option else 1500) / 6300
    if part in (*PROFILES, "Plain"):
        # Positive Z toward the component side. Use the whole rib contact
        # plane around each tall component and a separate all-part maximum.
        patch = (
            (abs(x + a - 16.5) < 2.25)
            & (abs(y - H + 36.8) < 3.0)
            & (abs(z + (3.15 if part == "Plain" else 3.50)) < 1e-5)
        )
        require(patch.any(), (path, "no sampling near U14"))
        q["regulator_mm"] = max(0.0, float(d[patch, 2].max()))
        # Pad area plus 2.5 mm lateral halo for the nine parts closest to the bed.
        low = (
            ((abs(x - 14.4) < 4.0) & (y > 9.0) & (y < 32.0))
            | ((abs(x + a - 15.0) < 5.2) & (abs(y - H + 31.0) < 5.2))
            | ((abs(x + a - 32.1) < 4.0) & (abs(y - H + 24.3) < 4.6))
        )
        require(low.any(), "low parts")
        q["tight_mm"] = max(0.0, float(d[low, 2].max()))
        q["inward_mm"] = max(0.0, float(d[:, 2].max()))
    if fields:
        with np.load((ALT if option else DIR) / (stem + ".npz")) as f:
            return q, nodes, f["tr"] - 1, field, d
    return q


def options():
    return [
        read(m, "tray", h, mod, case, option=variant)
        for m in MODELS
        for variant in ("base", "plus")
        for mod in ("1500", "2500")
        for case in CASES["tray"]
        for h in SIZES["tray"]
    ]


def report(jobs):
    groups = {}
    for job in jobs:
        topic = tuple(job[k] for k in ("model", "part", "support", "case"))
        groups.setdefault(topic, []).append(job)
    require(len(jobs) == 176 and len(groups) == 64, "case count")
    t = [
        "YAAR / E1 / FE1   Linear dry-assembly study. No safety, strength or load rating.",
        "Gmsh straight-sided tetrahedra, CalculiX C3D10. Individual loads. PA12 E=1500 MPa nu=0.36.",
        "Rear -10 N on screen ledge or ~10 mm square over pack, motor or leads. Z held on collars / rim.",
        "Front +20 N in plane centred or offset inside slot; +10 N on bed above U14 or at mid-board. Fixed case collars.",
        "Tray -0.50 N on plate/near L2. Motor -1 N across disk or +1 N outboard sector. Fixed collars.",
        "Bare / Plain: coarse original carrier / Daily bed. Negative controls excluded from pass budgets.",
        "tray and base are the same rib-only control. plus (additional relief and longitudinal webs) in PA12 is selected.",
        "For base/plus labels the support column denotes elastic modulus in MPa, both using the bolt boundary.",
        f"PASS {len(jobs)} reactions, max error {max(j['unbalanced_N'] for j in jobs):.3g} N. Absolute mesh volume error <= {max(abs(j['volume_diff_pct']) for j in jobs):.4f}%.",
    ]
    for (model, part, support, case), g in groups.items():
        require([j["h_mm"] for j in g] == SIZES.get(part, SIZES["tray"]), "missing mesh")
        if part in ("Bare", "Plain"):
            continue
        v = [j["max_mm"] for j in g]
        delta = abs(v[-2] / v[-1] - 1)
        require(delta < 0.08, (model, part, support, case, delta))
        t.append(
            f"PASS {model} {part:5} {support:4} {case:6}  max displacement (mm) "
            + " / ".join(f"{d:.4f}" for d in v)
            + f"  last change {delta:.2%}. Fine peak VM {g[-1]['peak_vm_MPa']:.2f} MPa."
        )
    pc = prior.pc
    require(abs(pc(1, 1, 0, 1, 1, 12, 0, 511) - 0.01160) < 2e-6, "Navier reference")
    lens = pc(1.20, a=34.02, b=34.02)
    require(abs(lens - pc(1.20, a=34.02, b=34.02, order=255)) < 1.0e-4, "plate series")
    t.extend(
        [
            "Stress peaks at ideal constraints are mesh-sensitive. No impact, slip, preload, creep, fatigue, joints or resonance model.",
            f"PASS 0.0116 Navier reference. PC E=1900 MPa nu=.35, 1.20 over 34.02 square, simply supported. Centre displacement {lens:.3f} mm at 10 N over 8 x 8.",
            "All clearances in mm. Subtract 0.24 mm for assumed assembly scatter. Use worst nodes over three resolutions.",
        ]
    )
    for model in MODELS:

        def peak(part, key="max", case=None):
            return max(
                j[key + "_mm"]
                for j in jobs
                if j["model"] == model and j["part"] == part and (case is None or j["case"] == case)
            )

        require(
            peak("Plain", "regulator") + 0.24 > 0.50 and peak("Bare", "module") + 0.24 > 0.45,
            "flat control must fail",
        )
        t.extend(
            [
                f"HOLD {model} original plate U14 local +Z {peak('Plain','regulator'):.4f}, original tray near U1 {peak('Bare','module'):.4f}. Both fail after allowances.",
                f"Comparison only: unreinforced ideal 6300 MPa GF30 at same nu, estimated max {peak('Bare','gf30_ideal'):.4f} vs PA12 {peak('Bare'):.4f} on same coarse mesh.",
            ]
        )

        def carrier(k, v="plus", mod="1500"):
            return max(
                j[k + "_mm"]
                for j in jobs
                if j["model"] == model and j["part"] == v and j["support"] == mod
            )

        require(abs(carrier("module", "base") - peak("tray", "module")) < 1e-6, "tray rerun")
        base = carrier("module", "base")
        require(0.45 - 0.24 - base < 0.10, "PA12 without relief should fail")
        for v in ("base", "plus"):
            for mode in ("1500", "2500"):
                dx = carrier("module", v, mode)
                require(abs(dx * int(mode) - carrier("module", v) * 1500) < 0.01, "linear ratio")
                reserved = (0.45 if v == "base" else 0.60) - 0.24 - dx
                status = "HOLD" if reserved < 0.10 else "COMPARISON"
                t.append(
                    f"{status} {model} {v} E={mode} U1 peak {dx:.5f} mm, remaining {reserved:.5f} mm."
                )
        budget = [
            ("pack overhead", 0.90, peak("back", "cell")),
            ("lead overhead", 1.10, peak("back", "wires")),
            ("bezel to pack lateral", 0.87 if model == "AK50E" else 1.0, peak("back", "lateral")),
            ("motor to roof", 0.75, peak("back", "bracket") + peak("motor")),
            ("motor feet lateral", 0.73, peak("back", "lateral") + peak("motor")),
            ("glass to rear", 0.85, peak("back", "window")),
            ("lens to glass", 2.03 - 0.05, peak("back", "max", "lens") + lens),
            ("plus tray near U1", 0.60, carrier("module")),
            ("plus tray near U15", 0.45, carrier("sensor")),
            ("plus tray at L2 upper lip", 0.70, carrier("lower")),
            ("plus tray elsewhere", 0.66, carrier("max")),
        ]
        for p in PROFILES:
            budget.extend(
                [
                    (p + " under U14", 0.85, peak(p, "regulator")),
                    (p + " near C15, side caps and Q4", 0.70, peak(p, "tight")),
                    (p + " all other positions", 0.85, peak(p, "inward")),
                ]
            )
        for name, gap, take in budget:
            remain = gap - take - 0.24
            require(remain > 0.10, (model, name, gap, take, remain))
            t.append(f"PASS {model} {name} (mm) {gap:.3f} - {take:.3f} - 0.24 = {remain:.3f}.")
    return "\n".join(t) + "\n"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--publish", action="store_true")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    jobs = [read(*k) for k in cases()] + options()
    r = report(jobs)
    for ext, data in [("txt", r), ("csv", prior.table(jobs))]:
        path = ROOT / "verification/E1" / ("structure." + ext)
        if args.check:
            require(path.read_text("utf8") == data, "stale " + ext)
        elif args.publish:
            path.write_text(data, "utf8", newline="\n")
    print(r, end="")
