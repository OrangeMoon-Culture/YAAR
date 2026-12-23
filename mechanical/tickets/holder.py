"""T6 non-load-bearing ticket jacket.  +Y up the strap, +Z towards viewer.
Dimensions in mm.  One machined or de-powdered PA12 part, no screws/springs.
A separate reversible paper insert and an elastic for transit are not structural.
"""
from pathlib import Path
import argparse, sys, math, io, zipfile, tempfile, itertools, hashlib
import cadquery as cq
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mechanical/source"))
from thickness import inspect
from form import bounds

OUT = ROOT / "mechanical/prototype/YAAR-T6.zip"
REPORT = ROOT / "verification/tickets.txt"
WORK = ROOT / ".work/mcad/T6"
HERE = Path(__file__).resolve()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def block(x, X, y, Y, z, Z):
    return cq.Solid.makeBox(X - x, Y - y, Z - z, cq.Vector(x, y, z))


def body():
    # Cross-section at operating height: 4.7 stock / 1.25 rib /
    # 1.35 shutter / 1.5 outer lip. Slot mouths open upwards.
    s = block(-23.5, 23.5, -2, 58, -1.6, 8.8)
    s = s.cut(
        block(-21.85, 21.85, 0, 60, 0, 4.70),
        block(-21.85, 21.85, 0, 60, 5.95, 7.30),
        block(-17.45, 17.45, 3.4, 60, 4.0, 9.0),
    ).clean()
    # Do not make the 17.45 inner cut extend through the backing plate.
    # Two guide bridges support threading a loose web end before attachment.
    for y in (7, 41):
        guide = block(-11.25, 11.25, y, y + 8, -6.65, -1.55).cut(
            block(-9.35, 9.35, y - 1, y + 9, -4.95, -1)
        )
        s = s.fuse(guide).clean()
    # Recess for a completely removable textile keeper over the open edge.
    # Keep either side usable for a right- or left-handed presenter.
    for x in (-16.65, 16.65):
        s = s.cut(
            block(x - 4.05, x + 4.05, 57.35, 59, -2, 9), block(x - 4.05, x + 4.05, -3, -1.45, -2, 9)
        ).clean()
    # Radius only the outside corners before rounding all sharp lips.
    planar = []
    for e in s.Edges():
        b = e.BoundingBox()
        p = e.Center()
        if b.zlen > 10 and abs(abs(p.x) - 23.50) < 0.001:
            planar.append(e)
    require(len(planar) == 4, ("corner count", len(planar)))
    s = s.Solids()[0].fillet(1.30, planar).clean()
    s = s.Solids()[0].fillet(0.19, s.Edges()).clean()
    require(s.isValid() and len(s.Solids()) == 1, "invalid moulding")
    return s.Solids()[0]


def leaf(w=42, h=56, th=0.44, z=2.35, offset=0, dy=0.52):
    return block(offset - w / 2, offset + w / 2, dy, dy + h, z - th / 2, z + th / 2)


def strap():
    return block(-8, 8, -8, 65, -4.425, -2.125)


def band(x=-16.65):
    # Schematic taut loop, conservative straight segments, including air
    # gaps for the edge rounds. Never assume friction or an actual tension.
    return (
        block(x - 3, x + 3, -2.25, 58.15, -2.4, 9.60)
        .cut(block(x - 4, x + 4, -1.48, 57.38, -1.63, 8.83))
        .Solids()[0]
    )


def assembly(s):
    a = cq.Assembly(name="T6")
    a.add(s, name="T6_Housing", color=cq.Color("#263C40"))
    a.add(strap(), name="Twin_webbing_gauge", color=cq.Color("#397479"))
    a.add(band(), name="Keeper_transit_only", color=cq.Color("#EF7945"))
    for i in range(7):
        a.add(
            leaf(z=0.8 + i * 0.51),
            name="Last" if not i else "Token" + str(i),
            color=cq.Color("#F3DDBA" if i else "#57555B"),
        )
    a.add(leaf(z=6.625), name="Pause", color=cq.Color("#D8EEF0"))
    return a


def stl(s, path):
    import trimesh as tm

    require(s.exportStl(str(path), 0.012, 0.18, relative=False), "STL")
    # OCCT can collapse two vertices at a fillet pole when storing float32.
    # A repeated vertex contributes no area. Never patch holes or delete a
    # finite facet to pass the independent reload.
    mesh = tm.load_mesh(str(path))
    f = np.sort(mesh.faces, axis=1)
    ok = (np.diff(f, axis=1) > 0).all(axis=1)
    if not ok.all():
        require(not np.any(mesh.area_faces[~ok]), "nonzero area")
        mesh.update_faces(ok)
        mesh.export(str(path))
    return int((~ok).sum())


def sweep(s, report):
    spans = np.diff(np.array(bounds(s)).reshape(3, 2), axis=1).ravel()
    require(np.allclose(spans, (47, 60, 15.45), atol=0.001), "envelope")
    report.append(
        f"PASS 47.00 x 60.00 x 15.45 mm incl. bridges, {s.Volume()/1000:.3f} cm3 before process variation"
    )

    def empty(name, q):
        # Continuous axis-aligned union from seated position to outside.
        require(s.distance(q) > 0.001 and s.intersect(q).Volume() < 0.0001, ("blocked", name))
        report.append(f"PASS {name}, swept gauge to solid minimum {s.distance(q):.3f} mm")

    # Expanded bounds enclose every allowed straight pull. Material tolerance
    # and pose variations are checked below inside these same boxes.
    stock = block(-21.52, 21.52, 0.30, 120, 0.38, 4.32)
    spare = block(-21.52, 21.52, 0.30, 120, 6.265, 6.985)
    empty("stock", stock)
    empty("pause leaf", spare)
    empty("strap through both guides", block(-8.65, 8.65, -10, 70, -4.59, -1.96))
    require(math.isclose(stock.distance(spare), 6.265 - 4.32, abs_tol=1e-4), "layer separation")
    for x in (-16.65, 16.65):
        cover = band(x)
        require(cover.intersect(s).Volume() < 1e-5 and cover.distance(strap()) > 4, "keeper")
        for z in (2.35, 6.625):
            paper = leaf(z=z)
            require(paper.distance(cover) > 0.5, "keeper seated")
            require(
                paper.translate((0, 3, 0)).intersect(cover).Volume() > 1,
                "keeper fails to block exit",
            )
    report.append(
        "PASS either transit band blocks 3 mm upward motion of both gauges. Ideal taut loop only"
    )
    # Account for 0.10 mm process uncertainty on each machined wall and a
    # 0.19 mm inside edge radius. Tilt is a small allowance, not free rotation.
    grid = itertools.product(
        (41.6, 42.4),
        (55.65, 56.35),
        (-0.1, 0.1),
        (-0.1, 0.1),
        (-0.15, 0.15),
        (-0.03, 0.03),
        (-0.25, 0.25),
        (-0.025, 0.025),
        (-0.02, 0.02),
        (0, 1),
    )
    n = 0
    sight = [1e6, 1e6, 1e6]
    for w, h, ex, ez, dx, dz, yaw, pitch, roll, front in grid:
        # Exact cuboid projection for Rz Rx Ry. Pivot at midplane.
        a, b, c = np.radians([yaw, pitch, roll])
        ca, cb, cc = np.cos((a, b, c))
        sa, sb, sc = np.sin((a, b, c))
        r = (
            np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]])
            @ np.array([[1, 0, 0], [0, cb, -sb], [0, sb, cb]])
            @ np.array([[cc, 0, sc], [0, 1, 0], [-sc, 0, cc]])
        )
        t = 0.60 if front else 3.80
        px, py, pz = (abs(r) @ np.array([w, h, t])) / 2
        low = 0.52 + h / 2 - py
        top = 0.52 + h / 2 + py
        room = 21.85 + ex
        half = (0.675 if front else 2.35) + ez
        margin = (
            room - 0.19 - abs(dx) - px,
            half - 0.19 - abs(dz) - pz,
            low - 0.1 - 0.19,
            57.35 - 0.1 - top,
        )
        require(min(margin) > 0, ("slot allowances", margin))
        require(
            px + abs(dx) < 21.52 and pz + abs(dz) < (0.36 if front else 1.97) and low > 0.30,
            "sweep",
        )
        # Drop the centring assumption when testing rail retention and
        # outer legibility. Essential foreground is within X = +/-12.5 and
        # 3..49 from the upper cut. Allow individual pieces to touch a
        # neighbouring rail even though the feed gauge itself is centred.
        half_x = abs(r[0, 0]) * w / 2
        float_x = room - half_x
        drift = abs(r[0, 1]) * h / 2 + abs(r[0, 2]) * t / 2
        coverage = half_x - float_x - 17.55 - drift
        shift = float_x + 0.30 + drift
        # A 12.5 mm half-width allows the centre message to be read 15
        # degrees off axis, even on the last thin layer against the back.
        x_margin = 17.35 - 12.5 - shift - 9.0 * math.tan(math.radians(15))
        # Last text baseline incl. descent at y=49 from upper cut.
        y_drift = (abs(r[1, 0]) * w + abs(r[1, 2]) * t + (1 - r[1, 1]) * h) / 2
        y_margin = h - 49 - 0.35 - 3.50 - 0.10 - y_drift - 9.0 * math.tan(math.radians(15))
        require(
            min(coverage, x_margin, y_margin) > 0,
            ("retention or sight line", coverage, x_margin, y_margin),
        )
        sight = [min(a, b) for a, b in zip(sight, (coverage, x_margin, y_margin))]
        n += 1
    report.append(
        f"PASS {n} rigid tolerance corners; overlap >= {sight[0]:.3f}, centred 25 mm label +/-15 deg margins X {sight[1]:.3f}, Y {sight[2]:.3f} mm"
    )
    for name, q in [
        ("wide ticket", leaf(w=44.50)),
        ("overpack", leaf(th=5.1)),
        ("thick shutter", leaf(z=6.625, th=1.7)),
        ("thick strap", block(-8, 8, 0, 55, -5.15, -1.8)),
        ("skew start", leaf().rotate((0, 28, 0), (0, 28, 1), 4.0)),
        ("undershot stop", leaf(dy=-0.45)),
    ]:
        require(s.intersect(q).Volume() > 0.01, ("missed control", name))
    report.append(
        "PASS rejects wide ticket, overpack, thick shutter, thick strap, 4 degree skew, forced past seat"
    )
    report.append(
        "OPEN physical withdrawal, friction, delamination, visibility, strap slip, elastic retention, wear, powder removal and snag testing."
    )


def export(path, shape):
    cq.exporters.export(shape, str(path / "T6.step"), exportType="STEP")
    assembly(shape).export(
        str(path / "T6_reference.step"), exportType="STEP", mode="default", unit="MM"
    )
    stl(shape, path / "T6.stl")


def topology(path, expected, report):
    wall, n = inspect(path / "T6.stl", expected)
    require(wall >= 1.20, ("opposing walls", wall))
    report.append(
        f"PASS T6.stl closed, oriented positive volume; {n} nearly opposing wall samples, minimum {wall:.3f} mm"
    )
    single = cq.importers.importStep(str(path / "T6.step")).val()

    def compare(name, a, b):
        require(len(a.Solids()) == len(b.Solids()) == 1 and a.isValid(), name + " topology")
        require(
            abs(a.Volume() / b.Volume() - 1) < 2.0e-5
            and np.allclose(bounds(a), bounds(b), atol=0.001),
            name + " metrics",
        )

    compare("T6.step", single, expected)
    actual = cq.Assembly.load(str(path / "T6_reference.step"), importType="STEP")
    have = {part.name: part.toCompound() for part in actual.children}
    need = {part.name: part.toCompound() for part in assembly(expected).children}
    require(
        actual.name == "T6" and have.keys() == need.keys() and len(have) == 11, "stack components"
    )
    for k, q in have.items():
        compare(k, q, need[k])
    require(
        all(
            left.intersect(right).Volume() < 0.0001
            for left, right in itertools.combinations(have.values(), 2)
        ),
        "reference interference",
    )
    report.append(
        "PASS individual STEP and 11 reference members reread, names, volumes and bounds agree. 55 interference pairs clean."
    )
    sweep(single, report)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def shipping():
    return {
        "README.md": (HERE.parent / "assembly.md").read_bytes().replace(b"\r\n", b"\n"),
        "trade.pdf": (ROOT / "output/pdf/YAAR-T6-swap.pdf").read_bytes(),
        "gift.pdf": (ROOT / "output/pdf/YAAR-T6-give.pdf").read_bytes(),
        "generator.sha256": (
            digest(HERE.read_bytes().replace(b"\r\n", b"\n")) + "  mechanical/tickets/holder.py\n"
        ).encode(),
    }


def build(path, s):
    export(path, s)
    src = shipping()
    for name in ("T6.stl", "T6.step", "T6_reference.step"):
        src[name] = (path / name).read_bytes()
    src["contents.sha256"] = "".join(
        f"{digest(data)}  {key}\n" for key, data in sorted(src.items())
    ).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in sorted(src.items()):
            z.writestr(
                zipfile.ZipInfo(name, (2026, 12, 23, 0, 0, 0)),
                data,
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )
    return out.getvalue()


def verify(path, archive, s):
    notes = ["T6 engineering sample, millimetres, unbuilt. No structural or wearable claim."]
    reference = shipping()
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        members = {"T6.stl", "T6.step", "T6_reference.step", "contents.sha256", *reference}
        require(len(z.namelist()) == len(members) and set(z.namelist()) == members, "archive names")
        inventory = "".join(
            f"{digest(z.read(k))}  {k}\n" for k in sorted(members - {"contents.sha256"})
        )
        require(inventory == z.read("contents.sha256").decode(), "archive checksums")
        for k, v in reference.items():
            require(v == z.read(k), "stale " + k)
        for name in ("T6.stl", "T6.step", "T6_reference.step"):
            (path / name).write_bytes(z.read(name))
    topology(path, s, notes)
    notes.append("PASS 8 members, both public prints + readme + generator SHA-256 checked.")
    notes.append(digest(archive) + "  " + OUT.name)
    return "\n".join(notes) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument(
        "--preview", action="store_true", help="also stage the released STL for Blender"
    )
    args = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    s = body()
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        archive = OUT.read_bytes() if args.check else build(d, s)
        with tempfile.TemporaryDirectory() as t:
            report = verify(Path(t), archive, s)
            if args.preview:
                (WORK / "T6.stl").write_bytes((Path(t) / "T6.stl").read_bytes())
    if not args.check:
        OUT.write_bytes(archive)
        REPORT.write_bytes(report.encode())
    else:
        require(digest(archive) in REPORT.read_text("utf8"), "archived report")
    print(report, end="")


if __name__ == "__main__":
    main()
