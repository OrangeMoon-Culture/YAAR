"""Check linear-elastic study results, compare resolutions and screen stack."""
import argparse
import csv
import io
import re
import numpy as np
from mesh import ROOT, WORK, STUDY, source_hash, require


def pc(t, force=10.0, patch=8.0, a=33.95, b=35.20, E=1900.0, nu=0.35, order=127):
    """Navier plate, edges simply supported, centred square uniform load.
    Evaluated at centre; dimensions in mm. Out-of-regime results are flags,
    never extrapolated as physical predictions after contact.
    """
    m = np.arange(1, order + 1, 2)
    u = m[:, None] / a
    v = m[None, :] / b
    D = E * t**3 / 12 / (1 - nu**2)
    return (
        4
        * force
        / (np.pi**4 * a * b * D)
        * np.sum(np.sinc(patch * 0.5 * u) * np.sinc(patch * 0.5 * v) / (u * u + v * v) ** 2)
    )


def read_case(stem, model, mode, support, case, h):
    f = WORK / stem
    z = f.with_suffix(".npz")
    file = WORK / (stem + f"_{support}_{case}")
    dat = file.with_suffix(".dat")
    require(
        dat.stat().st_mtime_ns >= file.with_suffix(".inp").stat().st_mtime_ns,
        "stale " + file.name,
    )
    d = np.load(z)
    require(d["source"].item() == source_hash(), "regenerate input decks")
    log = file.with_suffix(".log").read_text()
    require(
        "Job finished" in log and "*ERROR" not in log and "*WARNING" not in log, "invalid result"
    )
    counts = re.findall(r"Using up to (\d+) cpu", log)
    require(
        counts and all(v == "1" for v in counts),
        ("single-threaded solve required", file.name, counts),
    )
    nodes = d["nodes"]
    el = d["el"]
    a, b = dat.read_text().split("total force")
    u = np.loadtxt(a.splitlines()[2:])
    require(np.array_equal(u[:, 0], np.arange(1, len(nodes))), "node numbering")
    c, b = b.split("stresses")
    react = np.array(c.splitlines()[2].split(), float)
    target = [0, 0, 10] if mode == "back" else [0, -20, 0]
    drift = np.linalg.norm(react - target)
    require(drift < 0.0001, ("unbalanced", file, react))
    require(abs(float(d["dv"])) < 0.01, "mesh volume error")
    s = np.loadtxt(b.splitlines()[2:])
    require(len(s) == 4 * len(el) and np.isfinite(s).all() and np.isfinite(u).all(), "field output")
    xx, yy, zz, xy, xz, yz = s.T[2:]
    vm = np.sqrt(
        0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (xx - zz) ** 2) + 3 * (xy**2 + xz**2 + yz**2)
    )
    q = {
        "model": model,
        "part": mode,
        "case": case,
        "support": support,
        "h_mm": h,
        "nodes": len(u),
        "tet10": len(el),
        "volume_diff_pct": float(d["dv"]) * 100,
        "unbalanced_N": drift,
        "peak_vm_MPa": float(vm.max()),
        "p999_vm_MPa": float(np.percentile(vm, 99.9)),
    }
    x, y, z = nodes[1:].T
    y = -y
    dy = -0.65 if model == "AK50" else 5.0
    H = 100 if model == "AK50" else 120
    mx = 19.45 if H == 100 else 18.15
    disp = -u[:, 3] if mode == "back" else u[:, 2]
    q["max_mm"] = float(disp.max())
    if mode == "back":
        # Expand footprints in x-y. Include nodes of neighbouring surface triangles.
        # Use the full maximum for the plate over the battery and the lip near the glass.
        for k, m in {
            "motor": np.hypot(x - mx, y - H + 38.4) < 6.05,
            "pack": (abs(x) < 23.3) & (abs(y - H + 17) < 14.3),
            "screen": (abs(x) < 16.80) & (abs(y - 34.0 - dy) < 19.7),
            "fold": (abs(x) < 6.5) & (abs(y - 11.0 - dy) < 4.8),
        }.items():
            require(m.any(), (stem, k))
            q[k + "_mm"] = max(0.0, float(disp[m].max()))
    return q, (nodes, d["tr"], disp, el, vm)


def cases():
    for model in ("AK50", "EF47"):
        for mode, sizes in STUDY.items():
            for support in ("rim", "bolt") if mode == "back" else ("cut",):
                for case in ("lens", "bag") if mode == "back" else ("strap", "offset"):
                    for h in sizes:
                        yield f"{model}_{mode}_{round(100*h)}", model, mode, support, case, h


def table(data):
    buf = io.StringIO(newline="")
    keys = list(dict.fromkeys(k for r in data for k in r))
    csv_out = csv.DictWriter(buf, fieldnames=keys, lineterminator="\n")
    csv_out.writeheader()
    for row in data:
        csv_out.writerow(
            {k: format(v, ".7g") if isinstance(v, float) else v for k, v in row.items()}
        )
    return buf.getvalue()


def review(data):
    groups = {}
    require(len(data) == 36, "incomplete study")
    for q in data:
        key = (q["model"], q["case"], q["support"])
        groups.setdefault(key, []).append(q)
    lines = [
        "YAAR FA2  |  linear dry fits, not qualification or an impact/safety test",
        "Gmsh / CalculiX. C3D10 straight sided. PA12 study E=1500 MPa, nu=0.36.",
        "10 N over the display seat or a centred ~10 mm square over the battery. Nominal PC is separate.",
        "Rim or eight screw seats restrained in Z. Both models idealize chassis stiffness and engagement.",
        "Hanger: 20 N in plane on the inner top face, centred or right strip, cut held at Y=14.6.",
        f"PASS 36 solves, resolved reaction mismatch <= {max(q['unbalanced_N'] for q in data):.3g} N. Maximum |mesh volume/solid - 1| {max(abs(q['volume_diff_pct']) for q in data):.3f}%",
    ]
    for key, rows in groups.items():
        require(len(rows) == 3 and rows[-1]["h_mm"] == min(i["h_mm"] for i in rows), "resolution")
        a, b, c = [q["max_mm"] for q in rows]
        drift = abs(c - b) / c
        require(drift < 0.08, (key, "displacement sensitivity", drift))
        lines.append(
            "PASS %-5s %-6s %-4s max displacement (mm) %.4f / %.4f / %.4f; last change %.2f%%; fine VM peak %.2f MPa"
            % (key + (a, b, c, 100 * drift, rows[-1]["peak_vm_MPa"]))
        )
    lines.append(
        "Stress peaks at idealized supports are mesh-sensitive; no stress pass or fatigue rating inferred."
    )
    # Normalized square plate/unit point case: dimensionless coefficient at centre.
    require(abs(pc(1, 1, 0, 1, 1, 12, 0, 511) - 0.01160) < 0.000002, "plate coefficient")
    lens = pc(1.20)
    require(abs(lens - pc(1.2, order=255)) < 0.0001, "plate convergence")
    lines.extend(
        [
            "PASS PC plate check: normalized point-load coefficient 0.0116. Centred 8 x 8 patch / 10 N.",
            f"Simply supported, 33.95 x 35.20, E=1900 MPa nu=0.35 t>=1.20; estimated centre deflection {lens:.3f} mm.",
            "Sensitivity budget only. Subtract 0.24 mm assembly allowance and +0.05 mm thickness for the lens.",
        ]
    )
    for m in ("AK50", "EF47"):
        jobs = [r for r in data if r["model"] == m and r["part"] == "back"]
        lip = max(r["screen_mm"] for r in jobs)
        seat = max(r["max_mm"] for r in jobs if r["case"] == "lens")
        clearances = [
            ("pack", 1.30, max(r["max_mm"] for r in jobs)),
            ("motor", 0.61, max(r["motor_mm"] for r in jobs)),
            ("glass-lip", 0.82, lip),
            ("display-lens", 1.85 - 0.05, seat + lens),
        ]
        for part, initial, take in clearances:
            remain = initial - take - 0.24
            require(remain > 0.10, (m, part, remain))
            lines.append(
                f"PASS {m} {part} gap screen (mm) {initial:.3f} - {take:.3f} - 0.24 = {remain:.3f}"
            )
    lines.append(
        "Nominal, separate load cases. Verify tolerance stack, creep, fasteners, seams, material, cable dressing and contact with inert mock-ups."
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()
    data = [read_case(*c)[0] for c in cases()]
    report = review(data)
    if args.publish:
        for ext, body in (("txt", report), ("csv", table(data))):
            (ROOT / "verification" / ("structure." + ext)).write_text(body, "utf8", newline="\n")
    print(report, end="")
