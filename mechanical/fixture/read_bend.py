"""Read C3D10 fixtures, screen contact travel and compare mesh refinements."""
from bend import *
from functools import lru_cache
import csv


@lru_cache(2)
def mesh(t, h):
    with np.load(DIR / (label(t, h) + ".npz")) as arc:
        require(arc["key"].item() == signature(t), "wrong mesh inputs")
        require(abs(arc["dv"].item()) < 0.01, "mesh volume")
        return {k: arc[k] for k in arc}


def read(t, h, case):
    path = DIR / (label(t, h) + "_" + case)
    paths = [path.with_suffix(ext) for ext in (".inp", ".log", ".dat", ".N")]
    d = mesh(t, h)
    for p in paths[1:3]:
        require(p.stat().st_mtime_ns >= paths[0].stat().st_mtime_ns, "old solution " + path.name)
    log = paths[1].read_text("ascii")
    require("Job finished" in log and not re.search(r"\*(WARNING|ERROR)", log), path.name)
    pos = d["points"]
    N = len(pos)
    with paths[2].open("r", encoding="ascii") as stream:
        require(stream.readline().isspace() and "displacements" in stream.readline(), path)
        stream.readline()
        u = np.loadtxt(stream, max_rows=N)
        require(
            u.shape == (N, 4) and np.all(u[:, 0] == np.arange(1, N + 1)) and np.isfinite(u).all(),
            "FE displacement",
        )
        require(stream.readline().isspace() and "total force" in stream.readline(), "force section")
        stream.readline()
        reaction = np.fromstring(stream.readline(), sep=" ")
    target = float(paths[3].read_text("ascii"))
    n = len(t.contacts)
    required = (n - 3) * 0.59 if case == "normal" else n * 1.2 + (3 if case == "cable" else 0)
    require(
        abs(target - required) < 1e-6 and np.linalg.norm(reaction + [0, 0, target]) < 1e-4,
        "reaction",
    )
    require(max(abs(u[d["supports"] - 1, 3])) < 1e-8, "moving constraints")
    # Plane of the seating shoulder after bending. At z=-GAP a positive slope
    # creates a positive lateral displacement. Include the translation as well.
    sites = []
    for i, p in t.contacts.items():
        k = d[f"P{i}"] - 1
        a = np.column_stack((pos[k, :2] - [p.x, -p.y], np.ones(len(k))))
        v, _, rank, _ = np.linalg.lstsq(a, u[k, 3], rcond=None)
        require(rank == 3 and max(abs(a @ v - u[k, 3])) < 0.003, "shoulder locally distorted")
        dx, dy = u[k, 1:3].mean(axis=0) + GAP * v[:2]
        sites.append((i, v[2], np.hypot(dx, dy), dx, dy))
    return np.array(sites), [
        t.name,
        case,
        h,
        len(pos),
        int(d["tetra"]),
        float(d["dv"]),
        target,
        reaction[2],
        min(u[:, 3]),
        max(u[:, 3]),
        max(t[2] for t in sites),
    ]


def evaluate(model, fine=True):
    t = Tool(model)
    samples = []
    for case in CASES:
        prev = None
        for h in (*DEFAULT, *([1.15] if fine and case != "normal" else [])):
            site, items = read(t, h, case)
            diff = abs(site[:, 1:3] - prev[:, 1:3]).max() if prev is not None else 0
            samples.append(items + [diff])
            prev = site
        print(
            model,
            case,
            "upper",
            *(
                f"{v:.5f}"
                for v in np.max(np.array([q[-4:-1] for q in samples if q[1] == case]), axis=0)
            ),
            "last change",
            round(diff, 5),
        )
        require(
            diff < 0.009 and max(site[:, 1]) < 0.09 and max(site[:, 2]) < 0.035,
            (model, case, "allowance"),
        )
    return samples


if __name__ == "__main__":
    opt = argparse.ArgumentParser()
    opt.add_argument("--quick", action="store_true")
    args = opt.parse_args()
    rows = [s for m in BOARDS for s in evaluate(m, not args.quick)]
    if not args.quick:
        with (REPORT / (REV + "-flexure.csv")).open("w", encoding="ascii", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(
                "head case mesh_mm nodes elements volume_delta force_N reaction_Z_N min_Z_mm max_Z_mm max_tip_XY_mm max_contact_delta_mm".split()
            )
            for row in rows:
                w.writerow([round(q, 7) if isinstance(q, float) else q for q in row])
