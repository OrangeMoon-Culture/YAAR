"""Reproducible FA1 / FA2 build and release archive. All hard dimensions in mm."""
from __future__ import annotations
import argparse, csv, hashlib, io, json, os, tempfile, zipfile
import ezdxf
from ezdxf import bbox as dxfbox
from ezdxf import edgesmith, edgeminer
from sequence import *
from math import isfinite
import thickness

OUT = ROOT / "mechanical" / "prototype"
LOG = ROOT / "verification" / "enclosure.txt"
WORK = ROOT / ".work" / "mcad"
GUIDE = ROOT / "mechanical" / "assembly.md"


def fa2(u):
    return hasattr(u, "leads")


def design(u):
    return "FA2" if fa2(u) else "FA1"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def codehash(u):
    base = Path(__file__).resolve().parent
    files = [
        base / k
        for k in ("model.py", "form.py", "sequence.py", "fit.py", "thickness.py", "package.py")
    ]
    if fa2(u):
        from strands import outfile

        files += [base / "compact.py", base / "strands.py", outfile(u.model)]
    files += [u.b.path, ROOT / "hardware" / "source" / "parts.py"]
    return {f.name: digest(f.read_bytes().replace(b"\r\n", b"\n")) for f in files}


def aslist(u):
    return [i for i in u.items.values() if i.section != "graphics"]


def export_step(u, name):
    assembly = cq.Assembly(name=u.model + "_" + design(u))
    for item in aslist(u):
        assembly.add(item.shape, name=item.name, color=cq.Color(item.color))
    assembly.export(str(name), exportType="STEP", mode="default", unit="MM")


def check_step(u, path, details=False):
    actual = cq.Assembly.load(str(path), importType="STEP")
    require(actual.name == u.model + "_" + design(u), ("wrong assembly", actual.name))
    have = {part.name: part.toCompound() for part in actual.children}
    need = {i.name: i.shape for i in aslist(u)}
    require(have.keys() == need.keys(), ("STEP names", len(have), list(have)[:3]))
    err = vol = 0.0
    for key in sorted(have):
        a = have[key]
        b = need[key]
        require(len(a.Solids()) == len(b.Solids()) and a.isValid(), key + " step shape")
        delta = max(abs(l - r) for l, r in zip(bounds(a), bounds(b)))
        dv = abs(a.Volume() - b.Volume()) / b.Volume()
        if details and (delta > 0.001 or dv > 0.001):
            print(key, delta, dv)
        require(delta < 0.005 and dv < 0.001, (key, "STEP geometry", delta, dv))
        err = max(err, delta)
        vol = max(vol, dv)
    return f"PASS STEP reload {len(need)} named objects, maximum bounding error {err:.6f} mm, relative volume deviation {vol:.7f}"


def stock(item):
    return item.process.endswith("sheet") or item.process == "template"


def cutfile(item):
    w = item.limits[-1] - item.limits[-2]
    return f"{item.name}-{w:.2f}mm.dxf"


def cut(u, d):
    d.mkdir(parents=True, exist_ok=True)
    for p in aslist(u):
        if stock(p):
            x0, x1, y0, y1, z0, z1 = p.limits
            profile = cq.Workplane("XY").add(p.shape.translate((-x0, y1, -(z0 + z1) / 2))).section()
            cq.exporters.exportDXF(profile, str(d / cutfile(p)), doc_units=4)


def verify_cut(u, d):
    n = 0
    for p in aslist(u):
        if not stock(p):
            continue
        doc = ezdxf.readfile(d / cutfile(p))
        msp = doc.modelspace()
        require(doc.units == 4 and not doc.audit().has_errors, "DXF units or audit")
        require(set(e.dxftype() for e in msp) <= {"LINE", "ARC"}, "unexpected profile")
        ext = dxfbox.extents(msp)
        x0, x1, y0, y1, _, _ = p.limits
        require(
            max(
                abs(x - y)
                for x, y in zip([*ext.extmin, *ext.extmax], (0, 0, 0, x1 - x0, y1 - y0, 0))
            )
            < 0.001,
            "DXF extents",
        )
        edges = list(edgesmith.edges_from_entities_2d(msp, gap_tol=0.0001))
        deposit = edgeminer.Deposit(edges, gap_tol=0.0001)
        loops = edgeminer.find_all_simple_chains(deposit)
        require(
            len(loops) == (2 if p.name == "Spacer" else 1)
            and all(edgeminer.is_loop(c, gap_tol=0.0001) for c in loops),
            ("cut profile", p.name),
        )
        n += 1
    require(n == 5, "missing cut profiles")
    return "PASS 5 metric DXFs re-read, closed contours and matching extents"


def scene(u, d):
    """Tessellation for the exploded-view renderer; includes cosmetic pad markers."""
    d.mkdir(parents=True, exist_ok=True)
    out = {}
    for p in u.items.values():
        v, f = p.shape.tessellate(0.004, 0.16)
        out[p.name] = {
            "category": p.section,
            "mat": p.material,
            "color": p.color,
            "alpha": p.alpha,
            "xyz": [[round(x, 5) for x in v0.toTuple()] for v0 in v],
            "tri": f,
        }
    (d / (u.model + ".json")).write_text(
        json.dumps(dict(model=u.model, w=u.w, h=u.h, dy=u.dy, parts=out), separators=(",", ":")),
        "utf8",
    )


def cutlist(u):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        ["model", "item", "qty", "process or purchase", "x_mm", "y_mm", "z_mm", "notes"]
    )

    def emit(name, count, method, size, notes=""):
        writer.writerow([u.model, name, count, method, *["%.3f" % v for v in size], notes])

    for i in aslist(u):
        if i.process == "reference":
            continue
        b = i.limits
        size = [b[j + 1] - b[j] for j in (0, 2, 4)]
        method = i.process
        if i.name == "Inlay":
            method = "non-metallic template"
        notes = {
            "Frame": "pilot bores; tap M1.6 and M2 according to assembly.md",
            "Carrier": "pilot bores; tap M2 for screen only",
            "Diffuser": "frosted PC",
            "Spacer": "match thickness to measured insert",
            "ScreenLens": "clear PC; 0.15 perimeter adhesive not included",
            "Cover": "clear PC; polish edges",
        }.get(i.name, "")
        emit(i.name, 1, method, size, notes)
    board = "3.5" if fa2(u) else "4"
    case = 16 if fa2(u) else 18
    for name, qty, method, d, l, h in [
        ("BoardFix", 4, f"M1.6 x {board}", 3.3, float(board), 1.18),
        ("ModuleFix", 4, "M2 x 5", 3.9, 5, 1.42),
        ("CaseFix", len(u.fix), f"M2 x {case}", 3.9, case, 1.45),
        ("Pivot", 2, "M2 x 7", 3.9, 7, 1.18),
    ]:
        emit(
            name,
            qty,
            method,
            (d, d, l + h),
            "nonconductive; length under head %.2f; head height <= %.2f" % (l, h),
        )
    emit("Washer", 2, "polymer", (4.1, 4.1, 0.3), "bore 2.2; verify holding torque")
    emit("Pass", 1, "reference", (u.w, u.h, 5), "replace with measured pass")
    emit(
        "C1",
        1,
        "assembled PCB",
        (u.w, u.h, 1.20),
        "see separate C1 fabrication package; includes SMT; ERM counted below",
    )
    emit(
        "PackMax",
        1,
        "protected battery pack",
        (45, 27, 6.20),
        "max in service including NTCs, protection and insulation; custom loom",
    )
    emit("PackPad", 1, "removable adhesive", (42, 24, 0.25), "battery supplier approval required")
    emit(
        "Motor", 1, "310-103", (10.4, 10.4, 3.24), "incl. adhesive; already referenced in C1 at J4"
    )
    emit(
        "EPD",
        1,
        "Waveshare V2 12955",
        (33, 48, 1.60),
        "dimensions of module PCB only; verify holes and stack",
    )
    for name, (length, radius, bend) in u.paths.items():
        emit(
            name,
            1,
            "main bundle path only",
            (radius * 2, radius * 2, length),
            "Z column is routing length; NOT a cut length; bend %.3f" % bend,
        )
    if fa2(u):
        from strands import SIGNAL, lengths, RADIUS, SH_FREE, PH_FREE

        for idx, (net, length) in enumerate(zip(SIGNAL, lengths(u.leads)), 1):
            emit(
                f"Strand{idx}",
                1,
                f"{net} J3.{idx} to V2 P1.{idx}",
                (2 * RADIUS, 2 * RADIUS, length + SH_FREE + PH_FREE),
                "Z column: nominal path between housing exits, NOT a cut length; see assembly.md",
            )
    return stream.getvalue().encode("utf-8-sig")


def printfiles(u):
    return {
        f"print/{i.name}.stl": u.blanks.get(i.name, i.shape)
        for i in aslist(u)
        if i.process in ("PA12", "TPU")
    }


def title(u):
    return u.model + "-" + design(u)


def metadata(u):
    card = GUIDE.with_name("assembly-fa2.md") if fa2(u) else GUIDE
    return {"parts.csv": cutlist(u), "assembly.md": card.read_bytes().replace(b"\r\n", b"\n")}


def payload(u):
    return {
        title(u) + ".step",
        *printfiles(u),
        *metadata(u),
        *["cut/" + cutfile(i) for i in aslist(u) if stock(i)],
    }


def pack_archive(u):
    export_step(u, title(u) + ".step")
    cut(u, Path("cut"))
    Path("print").mkdir(exist_ok=True)
    for name, s in printfiles(u).items():
        require(s.exportStl(name, 0.002, 0.08, relative=False), name)
    files = metadata(u)
    for name in sorted(payload(u) - files.keys()):
        files[name] = Path(name).read_bytes()
    manifest = {
        "name": title(u),
        "pcb": "C1",
        "units": "mm",
        "status": "fit study; prototype only",
        "input_sha256": codehash(u),
        "sha256": {n: digest(v) for n, v in files.items()},
    }
    files["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=8) as z:
        for name, value in sorted(files.items()):
            z.writestr(name, value)
    return buf.getvalue()


def inspect_archive(u, buf):
    lines = []
    expected = payload(u)
    with zipfile.ZipFile(io.BytesIO(buf)) as z:
        names = z.namelist()
        require(
            set(names) == expected | {"manifest.json"} and len(names) == len(expected) + 1,
            "unexpected or duplicate members",
        )
        require(sum(e.file_size for e in z.infolist()) < 60 * 2**20, "oversize archive")
        manifest = json.loads(z.read("manifest.json"))
        require(
            manifest["name"] == title(u) and manifest["units"] == "mm" and manifest["pcb"] == "C1",
            "target",
        )
        require(manifest["input_sha256"] == codehash(u), "outdated design source")
        require(manifest["sha256"].keys() == expected, "manifest coverage")
        for name in sorted(expected):
            data = z.read(name)
            require(digest(data) == manifest["sha256"][name], name + " hash")
            path = Path(name)
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        for name, data in metadata(u).items():
            require(z.read(name) == data, name + " stale")
    lines.append(
        f"PASS {len(expected)+1} package entries, PCB, source and payload hashes verified; archive SHA256 "
        + digest(buf)
    )
    lines.append(check_step(u, title(u) + ".step"))
    lines.append(verify_cut(u, Path("cut")))
    prints = printfiles(u)
    require(len(prints) == 7, "missing prints")
    for path, geom in prints.items():
        t, n = thickness.inspect(Path(path), geom)
        require(n > 2000 and isfinite(t) and t >= 0.80, (path, "wall", t, n))
        lines.append(
            f"PASS {path} one closed positive body; sampled minimum near-parallel wall {t:.3f} from {n} accepted rays"
        )
    return lines


def job(arg):
    from contextlib import chdir

    m, check, gen, name = arg
    if name == "FA2":
        from compact import make_compact

        u = make_compact(m)
    else:
        u = make(m)
    archive = OUT / (title(u) + ".zip")
    lines = [title(u), *verify_assembly(u), *assembly_order(u)]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        if check:
            buf = archive.read_bytes()
        else:
            (path / "out").mkdir()
            with chdir(path / "out"):
                buf = pack_archive(u)
        (path / "in").mkdir()
        with chdir(path / "in"):
            lines += inspect_archive(u, buf)
    if gen:
        scene(u, WORK / name if fa2(u) else WORK)
    return lines, archive, buf


def main():
    from concurrent.futures import ProcessPoolExecutor

    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--check", action="store_true", help="audit the existing two archives without changing them"
    )
    ap.add_argument(
        "--scene", action="store_true", help="also tessellate the reference scenes for rendering"
    )
    ap.add_argument("-j", "--jobs", type=int, choices=(1, 2), default=2)
    ap.add_argument("--design", choices=["FA1", "FA2"], default="FA1")
    opt = ap.parse_args()
    log = LOG.with_name("enclosure-fa2.txt") if opt.design == "FA2" else LOG
    with ProcessPoolExecutor(max_workers=opt.jobs) as pool:
        results = list(pool.map(job, [(m, opt.check, opt.scene, opt.design) for m in BOARDS]))
    # Nothing under prototype or verification is written until both checks succeed.
    header = [
        f"YAAR / {opt.design} / C1     CAD interference and fabrication file review    mm",
        "Nominal geometry with simplified parts. Does not qualify retention, vibration, bending, wear, RF or cell safety.",
    ]
    report = "\n\n".join(["\n".join(header)] + ["\n".join(r[0]) for r in results]) + "\n"
    if not opt.check:
        OUT.mkdir(exist_ok=True, parents=True)
        for _, target, data in results:
            target.write_bytes(data)
        log.parent.mkdir(exist_ok=True, parents=True)
        log.write_text(report, "utf8", newline="\n")
    print(report, end="")


if __name__ == "__main__":
    main()
