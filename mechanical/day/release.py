"""Generate, then independently reload, four FE1 fit-study archives. All units mm."""
import csv, json, io, argparse, tempfile, zipfile, ezdxf
from contextlib import chdir
from math import isfinite
from inspection import make, validate, ROOT, Path, cq, BOARDS, PROFILES, require, bounds
from shoes import toolset
from trap import SECTION, HALF
from package import digest, aslist, printfiles, scene
import thickness
from ezdxf import bbox as dxfbox
from ezdxf import edgesmith, edgeminer

OUT = ROOT / "mechanical/prototype"
LOG = ROOT / "verification/E1/enclosure.txt"
TEXT = ROOT / "mechanical/assembly-fe1.md"
WORK = ROOT / ".work/mcad/FE1"


def title(u):
    return u.model + "-FE1-" + u.profile


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def hashes(u):
    dirs = ROOT / "mechanical"
    files = [
        *(
            dirs / "day" / (stem + ".py")
            for stem in (
                "chassis",
                "webs",
                "trap",
                "support",
                "loads",
                "front",
                "plunger",
                "wiring",
                "housing",
                "sweep",
                "access",
                "build_order",
                "inspection",
                "release",
            )
        ),
        *(
            dirs / "side" / (stem + ".py")
            for stem in (
                "face",
                "layout",
                "guide",
                "flex",
                "reader",
                "review",
                "loom",
                "shoes",
                "fold",
            )
        ),
        TEXT,
        u.b.path,
    ]
    files.extend(
        dirs / "source" / (stem + ".py")
        for stem in ("form", "model", "package", "sequence", "thickness", "fit")
    )
    files.extend(
        ROOT / "hardware/source" / (stem + ".py")
        for stem in ("assembly", "cad", "slim", "parts", "verify", "family", "daylight")
    )
    return {p.relative_to(ROOT).as_posix(): digest(normalized(p)) for p in files}


def cutting(u):
    """Each entry has an XY wire profile and its specified stock thickness."""
    for p in aslist(u):
        if p.process in ("reference", "PA12", "TPU", "PMMA section", "black foam"):
            continue
        source = p.shape
        if p.name.startswith("Sky"):
            source = source.rotate((0, 0, 0), (0, 1, 0), 90)
        x, X, y, Y, z, Z = bounds(source)
        plane = cq.Workplane("XY").add(source.translate((-x, Y, -(Z + z) / 2))).section()
        yield f"cut/{p.name}-{Z-z:.2f}mm.dxf", plane, X - x, Y - y, Z - z, p.shape.Volume(), (
            4
            if u.daily and p.name == "Inlay"
            else int(p.name in ("Spacer", "LensBond", "SignalsBond1", "SignalsBond2", "SkyBond"))
        )
    low = min(q[0] for q in SECTION)
    zlow = min(q[1] for q in SECTION)
    sec = [(x - low, z - zlow) for x, z in SECTION]
    yield "cut/Shade-XZ-1.76mm-x2.dxf", cq.Workplane("XY").polyline(sec).close(), max(
        q[0] for q in sec
    ), max(q[1] for q in sec), 2 * HALF, u["Shade1"].Volume(), False
    GUIDE = u.guide
    profile = [(x - GUIDE.port, z - GUIDE.tip) for x, z in GUIDE.points]
    shape = cq.Workplane("XY").polyline(profile).close()
    yield "cut/Prism-XZ-4.40mm-x10.dxf", shape, GUIDE.right - GUIDE.port, GUIDE.top - GUIDE.tip, GUIDE.span, u[
        "Prism1"
    ].Volume(), False


def audit_dxf(cuts):
    for path, _, dx, dy, t, volume, hole in cuts:
        doc = ezdxf.readfile(path)
        msp = doc.modelspace()
        require(doc.units == 4 and not doc.audit().has_errors, path)
        ext = dxfbox.extents(msp)
        actual = (*ext.extmin, *ext.extmax)
        require(
            max(abs(a - b) for a, b in zip(actual, (0, 0, 0, dx, dy, 0))) < 1e-4,
            ("dimensions", path, actual),
        )
        if len(msp) == 1 and msp[0].dxftype() == "CIRCLE":
            require("CoinAdhesive" in path, path)
        else:
            require(set(e.dxftype() for e in msp) <= {"LINE", "ARC", "CIRCLE"}, path)
            circles = sum(e.dxftype() == "CIRCLE" for e in msp)
            edges = list(
                edgesmith.edges_from_entities_2d(
                    [e for e in msp if e.dxftype() != "CIRCLE"], gap_tol=1e-4
                )
            )
            loops = edgeminer.find_all_simple_chains(edgeminer.Deposit(edges, gap_tol=1e-4))
            require(
                len(loops) + circles == 1 + int(hole)
                and all(edgeminer.is_loop(c, gap_tol=1e-4) for c in loops),
                ("loops", path),
            )
        stock = cq.importers.importDXF(path, tol=0.0001).wires().toPending().extrude(t).val()
        require(
            stock.isValid()
            and len(stock.Solids()) == 1
            and abs(stock.Volume() / volume - 1) < 0.0001,
            ("cut volume", path, stock.Volume(), volume),
        )
    return f"PASS {len(cuts)} DXFs incl. XZ prism. Metric extents, closed profiles and volume after independent DXF import."


def make_step(u, parts, tools):
    assembly = cq.Assembly(name=title(u))
    for item in aslist(u):
        assembly.add(item.shape, name=item.name, color=cq.Color(item.color))
    assembly.export(title(u) + ".step", exportType="STEP", mode="default", unit="MM")
    for path, g in {**parts, **tools}.items():
        require(g.exportStep(path), path)


def audit_step(u, parts, tools):
    assembly = cq.Assembly.load(title(u) + ".step", importType="STEP")
    require(assembly.name == title(u), "step title")
    got = {p.name: p.toCompound() for p in assembly.children}
    want = {p.name: p.shape for p in aslist(u)}
    require(set(want) == set(got) and len(want) == len(assembly.children), "STEP items")
    for path, g in {**parts, **tools}.items():
        got[path] = cq.importers.importStep(path).val()
        want[path] = g
    de = dv = 0.0
    for name in want:
        g = got[name]
        p = want[name]
        require(g.isValid() and len(g.Solids()) == len(p.Solids()), ("STEP geometry", name))
        diff = max(abs(a - b) for a, b in zip(bounds(g), bounds(p)))
        vol = abs(g.Volume() / p.Volume() - 1.0)
        require(diff < 0.005 and vol < 0.001, (name, diff, vol))
        de = max(de, diff)
        dv = max(dv, vol)
    return f"PASS {len(assembly.children)} named assembly bodies, {len(parts)} untapped STEP blanks, {len(tools)} tools; max extent delta {de:.6f} mm, relative volume error {dv:.7f}."


def stages(u):
    steps = {path.replace(".stl", ".step"): g for path, g in printfiles(u).items()}
    tools = {f"tool/{key}.step": shape for key, shape in toolset(u).items()}
    return steps, tools, list(cutting(u))


def export(u, geometry):
    steps, tools, cuts = geometry
    for name in ("print", "tool", "cut"):
        Path(name).mkdir(exist_ok=True)
    make_step(u, steps, tools)
    for path, g in printfiles(u).items():
        require(g.exportStl(path, 0.002, 0.08, relative=False), path)
    for path, shape, *_ in cuts:
        cq.exporters.exportDXF(shape, path, doc_units=4)


def verify(u, geometry):
    steps, tools, cuts = geometry
    lines = [audit_step(u, steps, tools), audit_dxf(cuts)]
    for path, g in printfiles(u).items():
        t, n = thickness.inspect(Path(path), g)
        require(n > 2000 and isfinite(t) and t >= 0.80, (path, t, n))
        lines.append(
            f"PASS {path} watertight, minimum near-parallel wall {t:.3f} mm with {n} accepted rays."
        )
    return lines


def parts(u):
    stream = io.StringIO(newline="")
    out = csv.writer(stream, lineterminator="\n")
    out.writerow(
        ["model", "variant", "item", "qty", "material or part", "x_mm", "y_mm", "z_mm", "note"]
    )

    def emit(name, count, process, dims, note=""):
        out.writerow([u.model, u.profile, name, count, process, *[f"{v:.3f}" for v in dims], note])

    for item in aslist(u):
        if item.process == "reference":
            continue
        a = item.limits
        size = [a[i + 1] - a[i] for i in (0, 2, 4)]
        method = item.process
        if item.name == "Barrier":
            method = "dielectric laminate incl. rear adhesive"
        note = {
            "Frame": "use untapped blank in print; tap as specified in assembly.md",
            "SkyLens": "vertical window, file X along Z. Remove protection films",
            "SkyBond": "black ring. Keep aperture and prism facets dry",
            "Back": "clearance bores with bearing face at Z7.72",
            "Carrier": "PA12 with U1 underside relief and two longitudinal ribs. Check driver access.",
            "HapticBracket": "clearance only; seat at Z5.48",
            "Inlay": "only non-metallic",
            "Spacer": "trim thickness to suit measured card",
            "Cover": "clear PC; no cracking after cut",
            "LensBond": "perimeter bond only",
            "Barrier": "total 0.25 e.g. 0.20 PC + 0.05 PSA on board side",
            "CoinAdhesive": "total thickness; do not double stock adhesive",
        }.get(item.name, "")
        if item.name in ("Shade1", "Shade2"):
            note = "Opaque insulating compliant clip, common XZ section. Verify fit to measured board. No glue on sensor."
        if item.name.startswith("Prism"):
            note = "polished, individual. Use common XZ section. Do not bond bevel."
        if item.name.startswith("BatteryPad"):
            note = "cell-maker approved release system only. Inert dummy first."
        if item.name.startswith("GlassBond"):
            note = "closed-cell compliance and restraint require approval"
        emit(item.name, 1, method, size, note)
    emit("BoardFix", 4, "M1.6 x 3", (3.30, 3.30, 1.18), "head envelope")
    emit("BackFix", len(u.fix), f"M2 x {u.backlen}", (3.90, 3.90, 1.32), "head envelope")
    emit("CoinFix", 2, f"M2 x {u.coinlen}", (3.92, 3.92, 1.30), "head envelope")
    emit("Pivot", 2, f"M2 x {u.pivlen}", (3.9, 3.9, 1.18), "head envelope; tune clutch on coupons")
    emit("Washer", 2, "friction washer", (4.1, 4.1, 0.30), "ID 2.20")
    emit("E1 PCB", 1, u.model, (u.w, u.h, 1.20), "160 SMT; no battery or screen included")
    if not u.daily:
        emit("Pass", 1, "dummy acrylic gauge", (u.w, u.ca, 5.0), "verify actual insert before use")
    emit(
        "Battery",
        1,
        "protected pack dummy",
        (45.0, 27.0, 6.2),
        "service maximum incl. insulation and swelling allowance",
    )
    emit(
        "J2Mate",
        1,
        "JST SHR-04V-S",
        (5.0, 5.0, 2.8),
        "no protrusions. Recheck mate and latch before crimp.",
    )
    emit("J2 contacts", 4, "SSH-003T-P0.2-H", (), "verify selected wire and crimp")
    emit(
        "Coin", 1, "C08-00A", (8.1, 8.1, 2.75), "J4; bounding cylinder, adhesive counted separately"
    )
    emit(
        "Glass + ribbon",
        1,
        "GDEY0154D67",
        (37.32, 31.80, 1.10),
        "glass only. Check individual FPC measurements.",
    )
    for pin, (name, (length, radius, bend)) in enumerate(u.paths.items(), 1):
        if name.startswith("Pack"):
            net = u.b.lands["J2." + name[-1]].net
            method = "J2." + name[-1] + " " + net + " 30 AWG"
        else:
            net = u.b.lands["J4." + name[-1]].net
            method = "J4." + name[-1] + " " + net + " stock motor lead"
        emit(
            name,
            1,
            method,
            (2 * radius, 2 * radius, length),
            f"Z represents model path length, bend radius {bend:.3f}. NOT a cut length",
        )
    for name, g in toolset(u).items():
        b = bounds(g)
        emit(
            name,
            1,
            "removable fixture",
            [b[i + 1] - b[i] for i in (0, 2, 4)],
            "nominal. Adapt to measured stock.",
        )
    return stream.getvalue().encode("utf-8-sig")


def ancillary(u):
    return {"parts.csv": parts(u), "assembly.md": normalized(TEXT)}


def names(u, geometry):
    steps, tools, cuts = geometry
    return {
        title(u) + ".step",
        *printfiles(u),
        *ancillary(u),
        *steps,
        *tools,
        *[r[0] for r in cuts],
    }


def pack(u, geometry):
    export(u, geometry)
    payload = ancillary(u)
    for path in names(u, geometry) - payload.keys():
        payload[path] = Path(path).read_bytes()
    header = {
        "name": title(u),
        "units": "mm",
        "pcb": "E1",
        "status": "inert prototype study only",
        "input_sha256": hashes(u),
        "sha256": {k: digest(v) for k, v in payload.items()},
    }
    payload["manifest.json"] = (json.dumps(header, sort_keys=True, indent=2) + "\n").encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=8) as f:
        for k, data in sorted(payload.items()):
            tag = zipfile.ZipInfo(k, (2026, 12, 23, 0, 0, 0))
            tag.compress_type = zipfile.ZIP_DEFLATED
            f.writestr(tag, data, compresslevel=8)
    return buf.getvalue()


def unpack(u, geometry, buf):
    expected = names(u, geometry)
    with zipfile.ZipFile(io.BytesIO(buf)) as f:
        require(
            len(f.namelist()) == len(expected) + 1
            and set(f.namelist()) == expected | {"manifest.json"},
            "unexpected members",
        )
        require(sum(i.file_size for i in f.infolist()) < 80 * 2**20, "oversize")
        header = json.loads(f.read("manifest.json"))
        require(
            header["name"] == title(u) and header["units"] == "mm" and header["pcb"] == "E1",
            "identity",
        )
        require(
            header["input_sha256"] == hashes(u) and set(header["sha256"]) == expected,
            "stale source",
        )
        for path in sorted(expected):
            data = f.read(path)
            require(digest(data) == header["sha256"][path], "stale " + path)
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        for path, data in ancillary(u).items():
            require(f.read(path) == data, "stale " + path)
    return [
        f"PASS {len(expected)+1} members, PCB, CAD source and data hashes. Archive SHA256 {digest(buf)}.",
        *verify(u, geometry),
    ]


def job(args):
    model, profile, check, preview = args
    u = make(model, profile)
    start = hashes(u)
    archive = OUT / (title(u) + ".zip")
    geometry = stages(u)
    print(title(u), "archive", flush=True)
    with tempfile.TemporaryDirectory() as d:
        if check:
            buf = archive.read_bytes()
        else:
            new = Path(d) / "new"
            new.mkdir()
            with chdir(new):
                buf = pack(u, geometry)
        audit = Path(d) / "audit"
        audit.mkdir()
        with chdir(audit):
            log = unpack(u, geometry, buf)
    if preview:
        scene(u, WORK / profile)
    print(title(u), "assembly", flush=True)
    lines = [title(u), *validate(u), *log]
    require(hashes(u) == start, "design source changed during verification")
    return lines, archive, buf


def main():
    from concurrent.futures import ProcessPoolExecutor

    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--check", action="store_true", help="reload published ZIPs instead of replacing"
    )
    ap.add_argument("--preview", action="store_true", help="also export visualization scene")
    ap.add_argument("-j", choices=[1, 2, 3, 4], default=2, type=int)
    opt = ap.parse_args()
    args = [(model, profile, opt.check, opt.preview) for model in BOARDS for profile in PROFILES]
    with ProcessPoolExecutor(max_workers=opt.j) as pool:
        results = list(pool.map(job, args))
    report = [
        "YAAR E1 / FE1 | CAD/FIT STUDY ONLY. Nominal mm. No physical or safety qualification."
    ]
    for lines, archive, buf in results:
        report += ["", *lines]
    text = "\n".join(report) + "\n"
    if opt.check:
        require(normalized(LOG).decode("utf-8") == text, "published report differs")
    else:
        OUT.mkdir(exist_ok=True, parents=True)
        for _, archive, buf in results:
            archive.write_bytes(buf)
        LOG.write_text(text, "utf8", newline="\n")
    print(text, end="")


if __name__ == "__main__":
    main()
