"""Build unpowered PF1 workshop packs; audit the files actually shipped."""
import json, tempfile, zipfile, ezdxf, os
from contextlib import chdir
from pathlib import Path
from fit import *
from ezdxf import bbox

OUTPUT = HERE.parent / "prototype" / "PF1"
THROUGH = "01-thru-PEEK-8.dxf"
BACK = "02-counterbore-B-only.dxf"
BOTTOM = "03-jig-through-PEEK-4.55.dxf"
BLINDMAP = "04-jig-blind-F-only.dxf"
PINNAMES = "pogo-centres.csv"


def make_csv(rows):
    s = io.StringIO(newline="")
    obj = csv.writer(s, lineterminator="\n")
    obj.writerows(rows)
    return s.getvalue().encode("utf-8-sig")


def mach(t):
    return {
        "nest.step": t.base(),
        "solder.step": solder(t),
        "pin-long.step": guide(0, 0, PILOT, -ZBASE + 0.3, LONG),
        "pin-short.step": guide(0, 0, SHORT, -ZBASE + 0.3, LOW),
        "end-stop.step": guide(0, 0, STOP, -ZBASE + 0.3, 4.3),
        "stop-ring.step": sleeve(0, 0, 8, 3.45, 0, STOPS),
    }


def cuts(t, parts):
    sheets = [
        (THROUGH, parts["nest.step"], -2),
        (BOTTOM, parts["solder.step"], 0.7),
        (BACK, cq.Compound.makeCompound([rod(x, y, CB_DIAM, 0, 1) for x, y in t.posts]), 0.5),
        (
            BLINDMAP,
            cq.Compound.makeCompound([rod(p.x, p.y, BLIND, 0, 1) for p in t.contacts.values()]),
            0.5,
        ),
    ]
    for fn, p, z in sheets:
        plane = cq.Workplane("XY").add(p.translate((0, 0, -z))).section()
        cq.exporters.exportDXF(plane, fn, doc_units=4)


def verify_dxf(t, parts):
    dims = {THROUGH: (-WIDTH, -t.h - 5, WIDTH + t.w, 10), BOTTOM: (0.1, 0.1 - t.h, t.w - 0.1, -0.1)}
    bits = {
        BACK: sorted((x, y, CB_DIAM) for x, y in t.posts),
        BLINDMAP: sorted((p.x, p.y, BLIND) for p in t.contacts.values()),
    }
    area = {}
    for path in (*dims, *bits):
        doc = ezdxf.readfile(path)
        require(doc.units == 4 and not doc.audit().has_errors, path)
        f = doc.modelspace()
        if path in dims:
            ext = bbox.extents(f)
            result = [*tuple(ext.extmin)[:2], *tuple(ext.extmax)[:2]]
            require(
                max(abs(x - y) for x, y in zip(result, dims[path])) < 1e-4,
                ("DXF extent", result, path),
            )
        else:
            actual = sorted(
                (c.dxf.center.x, -c.dxf.center.y, 2 * c.dxf.radius)
                for c in f
                if c.dxftype() == "CIRCLE"
            )
            require(
                len(actual) == len(bits[path]) == len(f)
                and all(math.dist(a, b) < 1e-4 for a, b in zip(actual, bits[path])),
                ("DXF special steps", path),
            )
        solids = cq.importers.importDXF(path, tol=0.0001).wires().toPending().extrude(1).val()
        require(solids.isValid(), path)
        area[path] = solids.Volume()
    base_prediction = (
        area[THROUGH] * ZBASE - (area[BACK] - len(t.posts) * pi * 3.5**2 / 4) * CB_DEPTH
    )
    jig_prediction = area[BOTTOM] * BUSH - area[BLINDMAP] * (BUSH - DUT_T)
    for k, v in (("nest.step", base_prediction), ("solder.step", jig_prediction)):
        require(abs(parts[k].Volume() - v) < 0.002, (k, parts[k].Volume(), v))
    return "4 DXFs, exact counterbore and blind positions, extruded volume agreement"


def verify_steps(parts):
    count = 0
    for filename, p in parts.items():
        expected = list(p.solids.values()) if isinstance(p, Carrier) else [p]
        got = cq.importers.importStep(filename).val()
        require(
            got.isValid() and len(got.Solids()) == len(expected), ("STEP solid count", filename)
        )
        volumes = sorted(g.Volume() for g in got.Solids())
        need = sorted(s.Volume() for s in expected)
        require(max(abs(a - b) for a, b in zip(volumes, need)) < 0.002, ("STEP volumes", filename))

        def census(shapes):
            return sorted(tuple(round(u, 4) for u in bounds(obj)) for obj in shapes)

        require(census(got.Solids()) == census(expected), ("STEP placements", filename))
        count += len(volumes)
    return f"{len(parts)} STEP files / {count} solid positions and volumes"


def sha(v):
    return hashlib.sha256(v).hexdigest()


def tables(t, sites):
    data = [
        [
            "P",
            "net",
            "DUT X",
            "DUT Y",
            "diameter",
            "datum gain",
            "max dXY",
            "min tip edge",
            "nearest body",
            "radial clearance",
        ]
    ]
    data.extend([[round(k, 5) if isinstance(k, float) else k for k in row] for row in sites])
    return {
        PINNAMES: make_csv(data),
        "parts.csv": make_csv(
            [
                ["Part", "Qty", "Size, mm", "Notes"],
                ["Nonconductive PEEK base", 1, "8.00", "01 then 02"],
                ["PEEK solder pallet", 1, "4.55", "03 then 04. Not for reflow."],
                ["Long locating pin", 2, "2.020 x 21.20", "PEEK, select with head and DUT"],
                ["Check pin", 2, "1.750 x 10.15", "PEEK"],
                ["USB end stop", 2, "3.00 x 12", "PEEK"],
                ["Hard stop", 8, "8 OD, 3.45 ID, 6.78 high", "Unfilled PEEK, match heights"],
                ["M3 x 20 socket cap", 8, "0.50 pitch, head 5.5 x 3", "Fit from below"],
                ["M3 form A washer", 8, "7 x 3.2 x .5", "Top"],
                [
                    "M3 knurled thumb nut",
                    8,
                    "9 OD x 5.5, through thread",
                    "Top. Hold screw from below.",
                ],
                [t.name, 1, "2.00 PCB", "Use the matching PF1 PCB BOM. No P6 P11 P12 by default."],
                [t.board.model + " " + REV, 1, "1.20 PCB", "DUT only. No battery or display."],
            ]
        ),
        "readme.md": (
            f"# {t.name} · {REV}\n\n" + (HERE / "assembly.md").read_text("utf8")
        ).encode(),
    }


def sources(t):
    files = [
        t.board.path,
        t.lid.path,
        *HERE.glob("*.py"),
        HERE / "assembly.md",
        ROOT / "hardware" / "fixture" / "source" / "layout.py",
        REPORT / (REV + "-board.csv"),
        REPORT / (REV + "-flexure.csv"),
    ]
    return {
        k.relative_to(ROOT).as_posix(): sha(k.read_bytes().replace(b"\r\n", b"\n"))
        for k in sorted(files)
    }


def evaluate(m, check):
    t = Nest(m)
    lines, sites = tolerances(t)
    table = tables(t, sites)
    # Service is exactly a subset of instrument, which exercises all tips.
    assemblies = {
        "service.step": Carrier(t, "service"),
        "all-probes.step": Carrier(t, "instrument"),
        "solder-setup.step": Carrier(t, "solder"),
    }
    for k in assemblies.values():
        lines.append(k.audit())
    lines.append(spaces(assemblies["all-probes.step"]))
    parts = mach(t)
    original = sources(t)
    product = OUTPUT / (t.name + ".zip")
    with tempfile.TemporaryDirectory() as td, chdir(td):
        names = set(table) | set(parts) | set(assemblies) | {THROUGH, BOTTOM, BACK, BLINDMAP}
        if not check:
            for path, a in assemblies.items():
                a.scene().export(path, exportType="STEP", mode="default", unit="MM")
            for path, obj in parts.items():
                require(obj.exportStep(path), path)
            cuts(t, parts)
            for path, data in table.items():
                Path(path).write_bytes(data)
            manifest = {
                "inputs": original,
                "files": {k: sha(Path(k).read_bytes()) for k in sorted(names)},
            }
            Path("manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
            with zipfile.ZipFile("candidate.zip", "w") as z:
                for key in sorted(names | {"manifest.json"}):
                    z.writestr(
                        zipfile.ZipInfo(key),
                        Path(key).read_bytes(),
                        compress_type=zipfile.ZIP_DEFLATED,
                    )
        payload = product.read_bytes() if check else Path("candidate.zip").read_bytes()
        with zipfile.ZipFile(io.BytesIO(payload)) as z:
            require(
                len(z.namelist()) == len(names) + 1
                and set(z.namelist()) == names | {"manifest.json"},
                t.name,
            )
            manifest = json.loads(z.read("manifest.json"))
            require(manifest["inputs"] == original, "stale files " + t.name)
            require(set(manifest["files"]) == names, t.name)
            for path in names:
                data = z.read(path)
                require(sha(data) == manifest["files"][path], path)
                if path in table:
                    require(data == table[path], path)
                Path(path).write_bytes(data)
        lines.append(verify_dxf(t, parts))
        lines.append(verify_steps({**parts, **assemblies}))
        require(sources(t) == original, "modified inputs")
        if not check:
            product.write_bytes(payload)
    return [t.name + " / " + sha(payload)] + ["PASS  " + l for l in lines]


if __name__ == "__main__":
    opt = argparse.ArgumentParser()
    opt.add_argument("--check", action="store_true")
    args = opt.parse_args()
    OUTPUT.mkdir(exist_ok=True, parents=True)
    rows = []
    for m in BOARDS:
        lines = evaluate(m, args.check)
        print(*lines, sep="\n", flush=True)
        rows += lines + [""]
    rows.append(
        "Nominal CAD, tolerance screen, linear FE and simulated defects only. No physical qualification."
    )
    write(REPORT / (REV + "-nest.txt"), "\n".join(rows))
