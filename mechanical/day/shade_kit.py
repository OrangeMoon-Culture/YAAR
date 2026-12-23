"""Build the S1 unpowered FE1 comparison insert. CAD Python, not firmware."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
import argparse
import s1
from inspection import make, optics, no_hit, penetrates, LIMIT, collisions, BOARDS, PROFILES
from chassis import *
from package import scene

DIR = ROOT / ".work/mcad/S1"


def yz(u, shape, span):
    return (
        cq.Workplane("YZ", origin=(-u.a - span[1], -u.ay, u.az))
        .polyline([(-y, z) for y, z in shape])
        .close()
        .extrude(span[1] - span[0])
        .val()
    )


def revise(u):
    if u.daily:
        u.guide = s1.prism(u.guide, u.profile)
        for i, (sign, y) in enumerate(u.emitter, 1):
            g = mirrored(
                sign, layout.xz([(u.a + x, z) for x, z in u.guide.points], y - 2.2, y + 2.2)
            )
            name = f"Prism{i}"
            u.items[name] = replace(u.items[name], shape=g)
    u.add("Strip", "optics", "baffle", yz(u, s1.STRIP, s1.FILM_V), "matte black 0.05 PSA")
    window = yz(u, s1.APERTURE, (-1, 1))
    ring = remove(yz(u, s1.BRIDGE, s1.MASK_V), window)
    u.add("ShadeGate", "board", "baffle", ring, "opaque 0.40 PET")
    for i, sign in enumerate((-1, 1), 1):
        a = layout.xz(
            [(-u.a - v, z) for v, z in s1.BOND],
            u.ay + sign * 4.02 - 0.05,
            u.ay + sign * 4.02 + 0.05,
        )
        u.add(f"ShadeTie{i}", "board", "baffle", a, "opaque 0.10 PSA")
    return u


def carrier_tool(u):
    def pad(v, V, y, Y, z, Z, r=0):
        return block(-u.a - V, -u.a - v, u.ay + y, u.ay + Y, z, Z, r)

    top = join(
        pad(2.50, 6.0, -7.55, 7.55, -2.30, 3.80, 0.42),
        pad(4.50, 22.50, -5.2, 5.2, -1.8, 3.3, 1.5),
        pad(0.08, 3.5, -3.60, 3.60, 0.58, 3.10),
        pad(-0.12, 0.30, -1.14, 1.14, 1.15, 2.75),
        pad(0, 3.5, -3.45, 3.45, -1.05, -0.15),
        *[pad(0.45, 3.5, k * 4.95 - 0.68, k * 4.95 + 0.68, -1.88, 2.32) for k in (-1, 1)],
        *[pad(0.12, 3.5, k * 6.62 - 0.54, k * 6.62 + 0.54, -1.95, 2.50) for k in (-1, 1)],
    )
    # Asymmetric grip through-hole marks the USB end.
    return remove(top, rod(-u.a - 17.8, u.ay + 2.0, 3.2, -2.5, 5.0))


def check_tool(u):
    from sequence import travel
    from build_order import install

    tool = carrier_tool(u)
    board = {k: v.shape for k, v in u.items.items() if v.section == "board"}
    require(tool.isValid() and len(tool.Solids()) == 1, "bad comb")
    no_hit(tool, *board.values())
    drive = travel({"tool": tool}, board, (-15, 0, 0), pitch=0.12)
    require(abs(tool.distance(u["U15"]) - 0.505) < 1e-5, "pilot overreaches")
    require(penetrates(tool.translate((0.10, 0, 0)), u["PCB"]) > LIMIT, "tool has no stop")
    for sign in (-1, 1):
        require(
            penetrates(tool.translate((0, sign * 0.25, 0)), u["ShadeGate"]) > LIMIT,
            "lateral gate control",
        )
        require(
            penetrates(tool.translate((0, 0, sign * 0.23)), u["ShadeGate"]) > LIMIT,
            "vertical gate control",
        )
    # Cold, preassembled module check. Actual soft clips need a separate test.
    gate = board["ShadeGate"]
    require(
        gate.distance(u["PCB"]) >= 0.339 and gate.distance(u["Carrier"]) > 1.23, "gate clearance"
    )
    require(abs(gate.distance(u["U15"]) - 0.305) < 1e-5, "sensor clearance")
    require(penetrates(gate.translate((0.36, 0, 0)), u["U15"]) > LIMIT, "gate depth control")
    require(penetrates(gate.translate((0, 0, -0.40)), u["PCB"]) > LIMIT, "gate height control")
    for j in (1, 2):
        p = u[f"ShadeTie{j}"]
        require(
            abs(p.Volume() - 0.068) < 1e-6
            and p.distance(gate) < 1e-6
            and p.distance(u[f"Shade{j}"]) < 1e-6,
            "unbonded end",
        )
    require(penetrates(u["Strip"].translate((0.02, 0, 0)), u["SkyLens"]) > LIMIT, "embedded film")
    fixed = {
        key: part.shape
        for key, part in u.items.items()
        if key != "Strip" and part.section != "graphics"
    }
    drive += travel({"strip": u["Strip"]}, fixed, (-5.0, 0, 0), pitch=0.05)
    # Rigid envelope of the strip while closing the back.
    fixed = {
        key: part.shape
        for key, part in u.items.items()
        if key not in ("Strip", "Back", "ScreenLens", "LensBond", "SkyLens", "SkyBond")
        and part.section != "graphics"
    }
    drive += travel({"strip": u["Strip"]}, fixed, (0, 0, 12), pitch=0.12)
    install(u)
    return f"PASS clip tool, exit and strip travel ({drive} narrow pairs). Pilot 0.505 mm to U15. Two-axis, depth and film negative controls."


from contextlib import chdir
import release
import io, json, zipfile, tempfile
from package import digest
from release import audit_dxf, normalized, hashes, thickness

ARCHIVE = ROOT / "mechanical/prototype/S1-Optics.zip"
NOTE = ROOT / "mechanical/assembly-s1.md"
EXTRA = ROOT / "mechanical/day"


def blank(poly):
    return cq.Workplane("XY").polyline(poly).close()


def sections(u):
    for label, poly, h, th, k in [
        ("Strip-YZ-0.05", s1.STRIP, (), 0.05, "Strip"),
        ("ShadeGate-YZ-0.40", s1.BRIDGE, s1.APERTURE, 0.40, "ShadeGate"),
        ("ShadeTie-VZ-0.10-x2", s1.BOND, (), 0.10, "ShadeTie1"),
        ("Daily-Prism-XZ-4.40-x10", u.guide.points, (), 4.4, "Prism1"),
    ]:
        lo, bottom = map(min, zip(*poly))
        mx, my = map(max, zip(*poly))
        lines = blank([(x - lo, y - bottom) for x, y in poly])
        if h:
            lines = lines.add(blank([(x - lo, y - bottom) for x, y in h]))
        yield f"cut/{label}.dxf", lines, mx - lo, my - bottom, th, u[k].Volume(), bool(h)


def header(u):
    hashes0 = hashes(u)
    for name in ("s1.py", "shade_kit.py"):
        f = EXTRA / name
        hashes0[f.relative_to(ROOT).as_posix()] = digest(normalized(f))
    base = ARCHIVE.with_name(f"{u.model}-FE1-{u.profile}.zip")
    hashes0[base.relative_to(ROOT).as_posix()] = digest(base.read_bytes())
    return hashes0


def payload(u, location, checking):
    log = []
    common = u.daily and u.model == "AK50E"
    name = u.model + "-" + u.profile
    path = Path("overlay-" + name + ".step")
    shapes = {
        p.name: p
        for p in u.items.values()
        if p.name.startswith(("Prism", "TabBond", "Sky", "Shade"))
        or p.name in {"Strip", "U15", "PCB", *[f"D{i}" for i in range(1, 11)]}
    }
    keep = {path.as_posix()}
    with chdir(location):
        if not checking:
            shell = cq.Assembly(name="S1-" + name)
            for k, p in shapes.items():
                shell.add(p.shape, name=k, color=cq.Color(p.color))
            shell.export(str(path), exportType="STEP", mode="default", unit="MM")
        asm = cq.Assembly.load(str(path), importType="STEP")
        require(asm.name == "S1-" + name and len(asm.children) == len(shapes), "STEP reference")
        seen = set()
        for node in asm.children:
            g = node.toCompound()
            ref = shapes[node.name].shape
            require(g.isValid() and len(g.Solids()) == len(ref.Solids()), "solid count")
            require(
                max(abs(a - b) for a, b in zip(bounds(g), bounds(ref))) < 0.003, "overlay position"
            )
            require(abs(g.Volume() / ref.Volume() - 1) < 0.0002, "overlay volume")
            seen.add(node.name)
        require(seen == set(shapes), "missing overlay")
        log.append(f"PASS {len(seen)} STEP overlay references, names, extents and volumes.")
        if common:
            cuts = list(sections(u))
            keep.update(c[0] for c in cuts)
            tool = carrier_tool(u).translate((u.a, u.ay, 0))
            bodies = {"tool/ClipComb": tool}
            for key in ("ShadeGate", "ShadeTie1", "Strip", "Prism1"):
                g = u[key]
                x, X, y, Y, z, Z = bounds(g)
                bodies["cut/" + key] = g.translate((-x, -y, -z))
            keep.update(n + ".step" for n in bodies)
            keep.add("tool/ClipComb.stl")
            if not checking:
                Path("cut").mkdir()
                Path("tool").mkdir()
                for fname, shape, *_ in cuts:
                    cq.exporters.exportDXF(shape, fname, doc_units=4)
                for fname, shape in bodies.items():
                    require(shape.exportStep(fname + ".step"), fname)
                require(tool.exportStl("tool/ClipComb.stl", 0.002, 0.08, relative=False), "fixture")
            for fname, shape in bodies.items():
                g = cq.importers.importStep(fname + ".step").val()
                require(g.isValid() and len(g.Solids()) == 1, "blank import")
                require(
                    abs(g.Volume() / shape.Volume() - 1) < 0.0002
                    and max(abs(a - b) for a, b in zip(bounds(g), bounds(shape))) < 0.003,
                    "blank mismatch",
                )
            thick, n = thickness.inspect(Path("tool/ClipComb.stl"), tool)
            require(thick > 0.80 and n > 1500, ("thin comb", thick, n))
            log.append(
                f"PASS {len(bodies)} component STEPs. Watertight tool, near-parallel wall {thick:.3f} mm at {n} samples."
            )
            log.append(audit_dxf(cuts))
    return keep, header(u), log


def build(work):
    q, location, checking = work
    u = revise(make(*q))
    log = []
    optics(u)
    errors, n, pairs, tested = collisions(u)
    require(not errors, errors)
    log.append(
        f"{u.model} {u.profile} PASS {n} solids/groups, {pairs} pairs, {tested} boolean checks."
    )
    for key, peers in [
        ("ShadeGate", ("PCB", "U15", "Carrier", "Back", "Shade1", "Shade2")),
        ("Strip", ("Frame", "Back", "SkyLens")),
    ]:
        log.append(key + " " + " ".join(f"{peer}={u[key].distance(u[peer]):.4f}" for peer in peers))
    log.append(check_tool(u))
    log += u.log[-2:]
    scene(u, DIR / u.profile)
    keep, sources, more = payload(u, location, checking)
    log += more
    print(*log, sep="\n", flush=True)
    return log, keep, sources


def metadata():
    text = """item,quantity,applies,construction,dimensions_mm,remarks
Strip,1,comparison only - omit on first trial,opaque matte PSA,9.30 x 2.25 x 0.05,adhesive side towards SkyLens
Prism1,10,Daily,dry PMMA,4.40 extruded,replace all ten stock Daily prisms
Original FE1 Prism,10,Vault,FE1 Vault,unchanged,no modification
ShadeGate,1,optional,opaque insulating PET,7.94 x 2.92 x 0.40,short bevel towards USB and EPD
ShadeTie1,2,optional,opaque insulating double-sided PSA,0.34 x 2.0 x 0.10,ends only
ClipComb,1,optional,insulating fitting aid,see STEP,remove before closing
"""
    return {"assembly.md": normalized(NOTE), "parts.csv": text.encode("utf8")}


def main(args):
    with tempfile.TemporaryDirectory() as td:
        location = Path(td)
        manifest = {}
        if args.check:
            with zipfile.ZipFile(ARCHIVE) as src:
                require(len(set(src.namelist())) == len(src.namelist()), "duplicate file")
                require(sum(f.file_size for f in src.infolist()) < 30 * 2**20, "large archive")
                manifest = json.loads(src.read("manifest.json"))
                require(
                    set(manifest["sha256"]) | {"manifest.json"} == set(src.namelist()), "members"
                )
                for name, h in manifest["sha256"].items():
                    data = src.read(name)
                    p = (location / name).resolve()
                    require(
                        p.is_relative_to(location.resolve()) and digest(data) == h, "corrupt file"
                    )
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(data)
        files = set()
        sources = {}
        lines = [
            "S1 optical bench kit | inert comparison parts, no electronics clearance for powering."
        ]
        with ProcessPoolExecutor(args.j) as pool:
            for log, names, origin in pool.map(
                build, [(q, location, args.check) for q in product(BOARDS, PROFILES)]
            ):
                lines += log
                require(not files & names, "duplicate output")
                files.update(names)
                sources.update(origin)
        for name, buf in metadata().items():
            if args.check:
                require((location / name).read_bytes() == buf, "stale " + name)
            else:
                (location / name).write_bytes(buf)
            files.add(name)
        header = {
            "family": "FE1 E1 S1",
            "units": "mm",
            "input_sha256": sources,
            "sha256": {k: digest((location / k).read_bytes()) for k in files},
        }
        if args.check:
            require(manifest == header, "source, geometry or input mismatch")
        else:
            (location / "manifest.json").write_text(
                json.dumps(header, sort_keys=True, indent=2) + "\n", "utf8", newline="\n"
            )
            blob = io.BytesIO()
            with zipfile.ZipFile(blob, "w") as dest:
                for name in sorted(files | {"manifest.json"}):
                    z = zipfile.ZipInfo(name, (2026, 12, 23, 0, 0, 0))
                    z.compress_type = zipfile.ZIP_DEFLATED
                    dest.writestr(z, (location / name).read_bytes(), compresslevel=8)
            ARCHIVE.write_bytes(blob.getvalue())
        lines.append(f"PASS {len(files)+1} files, SHA256 {digest(ARCHIVE.read_bytes())}")
        text = "\n".join(lines) + "\n"
        log = ROOT / "verification/E1/s1-fit.txt"
        if args.check:
            require(log.read_text("utf8") == text, "stale report")
        else:
            log.write_text(text, "utf8", newline="\n")
        print(lines[-1])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("--check", action="store_true")
    main(ap.parse_args())
