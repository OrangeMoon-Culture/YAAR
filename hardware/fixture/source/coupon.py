"""CAL1 reversible cold test coupons. No vias, connectors, power, device or debugger."""
from check_head import *
import cad as design
import board
import schematic as sch
from board import a
from itertools import combinations
from shapely.geometry import Point

HOME = BASE / "coupon"
SMALL = 0.42
GROUPS = ((1, 3, 5), (2, 4, 6), (7, 12, 14), (8, 10, 15, 16), (9, 11, 13, 17))
CODE = {n: i for i, row in enumerate(GROUPS, 1) for n in row}


class Coupon:
    def __init__(self, m):
        self.badge = b = ReadBoard(m)
        self.w, self.h = b.w, b.h
        self.name = m + "-CAL1"
        self.folder = HOME / self.name
        self.folder.mkdir(exist_ok=True, parents=True)
        self.N = 17 if m.endswith("D") else 16
        self.cs = {}
        self.site = {}
        for i in range(1, self.N + 1):
            p = b.lands[f"TP{i}.1"]
            self.site[i] = complex(p.x, p.y)
            for side in (0, 1):
                ref = ("B" if side else "A") + str(i)
                dia = SMALL if side else p.w
                net = "BANK" + str(CODE[i]) if side else "ALL"
                pkg = f"TP_ENIG_{round(dia*100)}"
                self.cs[ref] = Part(
                    ref,
                    "WITNESS",
                    "Bare ENIG",
                    pkg,
                    "CAL1",
                    self.w - p.x if side else p.x,
                    p.y,
                    (dia, dia, 0),
                    [Pad(1, 0, 0, dia, dia, net, "TIP", shape="circle", paste=False)],
                    side=side,
                    note="Flip on long axis. No external power or debugger.",
                )

    def traces(self):
        # Plan on the visible test face with the USB mark down. Convert to KiCad F coordinates once.
        p = self.site

        def path(bank, *pts):
            for u, v in zip(pts, pts[1:]):
                yield f"BANK{bank}", (self.w - u.real, u.imag), (self.w - v.real, v.imag)

        # Bank 1 is the back flood. All narrow traces are on the back.
        yield from path(2, p[2], p[2] - 1.3, p[4] - 1.3, p[6])
        yield from path(2, p[4], p[4] - 1.3)
        yield from path(3, p[14], p[7], p[7] + 4j, p[12])
        yield from path(4, p[16], p[8] - 2j, p[8])
        yield from path(4, p[8] - 2j, p[15], p[10])
        yield from path(5, p[11], p[11] + 2.2j, p[13], p[9])
        if 17 in p:
            yield from path(5, p[17], p[11] - 2j, p[11])


def schematic(d):
    name = d.name
    syms = {c.pkg: c for c in d.cs.values()}
    # Both C2 coupon diameters exist in the common external library, including for D2.
    for dia in (1.10, 1.25):
        pkg = f"TP_ENIG_{round(dia*100)}"
        if pkg not in syms:
            syms[pkg] = Part(
                "A1",
                "WITNESS",
                "Bare ENIG",
                pkg,
                "CAL1",
                0,
                0,
                (dia, dia, 0),
                [Pad(1, 0, 0, dia, dia, "ALL", "TIP", shape="circle", paste=False)],
            )
    write(
        HOME / "library/YAAR.kicad_sym",
        "\n".join(
            [
                '(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor")',
                *[sch.make_symbol(syms[k], "") for k in sorted(syms)],
                ")",
            ]
        ),
    )
    for pkg, c in syms.items():
        write(HOME / "library/YAAR.pretty" / (pkg + ".kicad_mod"), board.footprint(c))
    write(HOME / "library/YAAR.pretty/MOUNT21.kicad_mod", board.footprint(board.fixing(1, 0, 0)))
    out = [
        '(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0")',
        f'(uuid "{uid(name,"sch")}") (paper "A4")',
        f'(title_block (title "YAAR   /   {name}   •   Passive coupon") (rev "CAL1") (company "OrangeMoon Culture")',
        '(comment 1 "Do not attach a debugger or power supply"))',
        "(lib_symbols",
        *[sch.make_symbol(syms[k], "YAAR:") for k in sorted(syms)],
        ")",
    ]

    def txt(x, y, text, h=1.47, bold=False):
        out.append(
            f'(text {q(text)} (exclude_from_sim no) (at {sch.g(x,y)} 0) {sch.fx(h,False,"left",bold)} (uuid "{uid(name,"txt",x,y)}"))'
        )

    txt(11, 14, name, 3.6, True)
    txt(92, 14, "TWO-SIDED TEST   /   NO EXTERNAL POWER", 2.2, True)
    txt(
        11,
        23,
        "A     1:1 full-size targets                 Measure continuity between all fitted probe tails. Start with A3.",
        1.64,
        True,
    )
    txt(
        11,
        68,
        "B     Small targets      /      flip left to right. Verify each bank and isolation between banks.",
        1.64,
        True,
    )
    for i in range(1, d.N + 1):
        out.append(
            sch.make_instance(
                d.cs["A" + str(i)], name, 26 + 34 * ((i - 1) % 6), 32 + (i - 1) // 6 * 12
            )
        )
    for j, bank in enumerate(GROUPS, 1):
        txt(11, 69 + 11 * j, "0" + str(j), 1.58, True)
        for k, i in enumerate(bank):
            if i <= d.N:
                out.append(sch.make_instance(d.cs["B" + str(i)], name, 43 + k * 40, 69 + 11 * j))
    txt(11, 136, "Before either face, test the empty fixture for bridges.", 1.46)
    txt(11, 142, "Inspect tip marks optically. Conductivity cannot prove centring.", 1.46)
    txt(11, 148, "Isolated dry-circuit meter only. No target, no power, no SWD.", 1.46, True)
    out += ['(sheet_instances (path "/" (page "1")))', ")"]
    write(d.folder / (name + ".kicad_sch"), "\n".join(out))


def layout(d):
    with patch.object(design, "BASE", HOME):
        design.aux(d.name)
    schematic(d)
    name = d.name
    w, h = d.w, d.h
    board.N = 2
    board.FOILS = (0.035, 0.035)
    board.GAPS = (1.11,)
    board.LAYERS = ("F.Cu", "B.Cu")
    nets = {"ALL": 1, **{"BANK" + str(i): i + 1 for i in range(1, 6)}}
    out = [
        '(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")',
        '(general (thickness 1.2) (legacy_teardrops no))(paper "A4")',
        f'(title_block(title "YAAR   /   {name}")(rev "CAL1")(comment 1 "Continuity test only"))',
        board.stack(),
        '(net 0 "")',
    ]
    out.extend(f"(net {i} {q(n)})" for n, i in nets.items())
    out.extend(board.footprint(c, name, nets) for c in d.cs.values())
    out.extend(board.outline_graphics(d.badge.model))
    for i, (net, u, v) in enumerate(d.traces()):
        out.append(
            f'(segment (start {a(*u)})(end {a(*v)}) (width .30) (layer "B.Cu") '
            f'(net {nets[net]})(uuid "{uid(name,"seg",i)}"))'
        )

    def text(x, y, t, h, side):
        flag = "(justify mirror)" if side == "B" else ""
        if side == "B":
            x = w - x
        out.append(
            f'(gr_text {q(t)} (at {a(x,y)} 0) (layer "{side}.SilkS") (uuid "{uid(name,"txt",side,x,y)}") '
            f"(effects (font (size {xy(h,h)}) (thickness {num(max(.13,h/6.7))})) {flag}))"
        )

    frame = (
        "(polygon (pts " + "".join(f"(xy {a(*p)})" for p in ((0, 0), (w, 0), (w, h), (0, h))) + "))"
    )
    for side, net in (("F", "ALL"), ("B", "BANK1")):
        out.append(
            f'(zone (net {nets[net]}) (net_name "{net}") (layer "{side}.Cu") (uuid "{uid(name,side,"zone")}") '
            f"(hatch edge 0.5) (connect_pads yes (clearance .3)) (min_thickness 0.2) "
            f"(fill yes (thermal_gap 0.3)(thermal_bridge_width 0.3)) {frame})"
        )
        for x, y, z, size in [
            (w / 2, 5.1, "YAAR    /    " + REV, 1.23),
            (w / 2, 24.0, "A" if side == "F" else "B", 5.0),
            (w / 2, 31.3, name, 2.07),
            (w / 2, 37, "ALL SHORTED" if side == "F" else "5 BANKS", 1.62),
            (w / 2, 41, "NO POWER   /   NO SWD", 1.25),
            (w / 2, h - 4, "USB  v", 1.30),
        ]:
            text(x, y, z, size, side)
        if side == "B":
            for j, b in enumerate(GROUPS):
                text(
                    w - 16,
                    h * 0.5 - 2 + j * 3,
                    "G" + str(j + 1) + "    " + "  ".join(str(i) for i in b if i <= d.N),
                    0.98,
                    side,
                )
        for i, z in d.site.items():
            dx, dy = (-2.95, 0) if i <= 5 else (0, 2.1)
            if i == 13:
                dx, dy = 0, -2.1
            text(z.real + dx, z.imag + dy, ("A" if side == "F" else "B") + str(i), 0.85, side)
    write(d.folder / (name + ".kicad_pcb"), "\n".join(out + [")"]))


def verify(d, generate=False):
    if generate:
        layout(d)
    b, info = cad(d, generate, "CAL1", (d.w, d.h))
    for i, pt in d.site.items():
        pos = (pt.real, pt.imag)
        p = b.lands[f"A{i}.1"]
        r = b.lands[f"B{i}.1"]
        face = d.badge.lands[f"TP{i}.1"]
        require(p.rect() == face.rect() and p.net == "ALL" and p.shape == r.shape == "circle", p)
        require(
            p.side == "F"
            and r.side == "B"
            and r.net == "BANK" + str(CODE[i])
            and math.dist((b.w - r.x, r.y), pos) < 0.00001
            and r.w == r.h == SMALL,
            r,
        )
    require(
        not b.paste
        and len(b.holes) == 4
        and sorted((p.x, p.y, p.dr) for p in b.holes)
        == sorted((p.x, p.y, p.dr) for p in d.badge.holes if p.w == 2.10),
        "holes",
    )
    return b, info


def coupon_cam(d, b, path):
    g = readplots(b, path, "CAL1", 1.20)
    edge = cam.outline(g["Edge_Cuts"], b.w, b.h)
    gaps = [
        cam.inspect_mask(b, s, g[s + "_Mask"], g[s + "_Silkscreen"], g[s + "_Paste"])
        for s in ("F", "B")
    ]
    with patch.multiple(cam, COPPER=("F", "B"), BOTTOM=1, NC=0, LIVE=6):
        p, n = [cam.holes(path / (b.model + f"-{v}PTH.drl"), not v) for v in ("", "N")]
        require(
            not p
            and not list(children(b.tree, "via"))
            and len(n) == 4
            and Counter(n) == Counter((i.x, i.y, 2.1, 2.1) for i in b.holes),
            "inter-side insulation",
        )
        nIPC = cam.ipc(b, path / (d.name + ".d356"))
        nets, islands, gap = cam.connectivity(b, [g["F_Cu"], g["B_Cu"]], p, n, edge)
        require(nets == islands == 6 and nIPC == d.N * 2 + 4, "independent copper and IPC")
    return [
        f"Two-sided X2: 1 common and 5 grouped copper islands, {nIPC} IPC records",
        f"4 NPTH, empty PTH, no vias or paste, solder mask clearance {min(gaps):.4f} mm, disjoint gap >= {min(gap,.30):.4f} mm",
    ]


def matrix(d, check):
    # Every service pin must have another fitted peer even on the small side.
    rows = []
    report = []
    for setup in ("service", "full"):
        fitted = set(d.site) - (DNP if setup == "service" else set())
        bank = [sorted(fitted.intersection(ids)) for ids in GROUPS]
        require(all(len(ids) >= 2 for ids in bank), bank)
        # Raw tail-to-tail graph only. Empty fixture isolate, A continuity,
        # B within-group contacts and between-group isolation.
        comb = list(combinations(sorted(fitted), 2))
        hidden = [(a, b) for a, b in comb if CODE[a] == CODE[b]]
        require(min(abs(d.site[a] - d.site[b]) for a, b in hidden) >= 3.99, "neighbouring risk")
        plan = [("A", 3, i, "LOW") for i in sorted(fitted) if i != 3]
        plan.extend(("B", ids[0], i, "LOW") for ids in bank for i in ids[1:])
        plan.extend(("B", a[0], b[0], "ISO") for a, b in combinations(bank, 2))
        plan.extend(("EMPTY", a, b, "ISO") for a, b in comb)
        require(len(plan) == len(set(plan)), "plan duplication")
        misses = []

        def detects(op, fault):
            for step, a, b, want in plan:
                if op == "open":
                    match = (a == fault or b == fault) and want == "LOW" and step != "EMPTY"
                elif op == "bridge":
                    match = step == "EMPTY" and fault == (a, b)
                elif op == "Bbridge":
                    match = (
                        step == "B"
                        and want == "ISO"
                        and {CODE[a], CODE[b]} == {CODE[i] for i in fault}
                    )
                else:
                    raise ValueError(op)
                if match:
                    return True
            return False

        require(
            all(detects("open", i) for i in fitted) and all(detects("bridge", q) for q in comb),
            "missed cold fault",
        )
        require(set(k for k in comb if not detects("Bbridge", k)) == set(hidden), "bank limitation")
        report.append(
            f"{setup}: {len(fitted)} opens, {len(comb)} empty bridges covered. B alone blind to {len(hidden)} within-bank bridges"
        )
        rows.extend([[setup, step, f"P{a}", f"P{b}", want] for step, a, b, want in plan])
    with io.StringIO(newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["configuration", "face", "tail a", "tail b", "expected"])
        w.writerows(sorted(rows, key=lambda r: (r[0], ["EMPTY", "A", "B"].index(r[1]))))
        data = f.getvalue().encode("utf-8-sig")
    target = d.folder / "dry-test.csv"
    if check:
        require(target.read_bytes() == data, "stale dry test")
    else:
        target.write_bytes(data)
    return report


def sources_cal(d):
    inputs = [
        d.badge.path,
        *d.folder.glob("*.kicad_*"),
        *d.folder.glob("*lib-table"),
        *HOME.glob("library/**/*.kicad_*"),
        d.folder / "dry-test.csv",
    ]
    return {
        f.relative_to(ROOT).as_posix(): digest(f.read_bytes().replace(b"\r\n", b"\n"))
        for f in inputs
        if f.suffix != ".kicad_prl" and not f.name.startswith("~")
    }


def build(m, gen, check):
    d = Coupon(m)
    b, a = verify(d, gen)
    report = [a, *matrix(d, check)]
    target = HOME / "cam" / (d.name + ".zip")
    target.parent.mkdir(exist_ok=True, parents=True)
    sources = sources_cal(d)
    with tempfile.TemporaryDirectory(dir=WORK) as td:
        path = Path(td)
        members = (
            {d.name + "-" + k + ".gbr" for k in PLOT}
            | {d.name + k for k in ["-PTH.drl", "-NPTH.drl", "-job.gbrjob", ".d356"]}
            | {"READ-FIRST.txt"}
        )
        if not check:
            export(d, path)
            note = f"""YAAR {d.name} / PF1 UNPOWERED CHECK PLATE
1.20 +/- 0.08 mm 2-layer FR4, 35 um copper each, ENIG, mask both sides.
No parts, no plated through holes. No through vias. Empty PTH and paste are intentional.
Use the NPTH file. Match four 2.100 +/-0.020 holes and verify finished target centres.
No external power, USB, emulator or debugger. Low energy continuity meter only.
Dry-test sequence and checks are in hardware/fixture/README.md.
A is common on all contacts. Flip left-right for B, five grouped banks.
Inspect small 0.42 mm test marks optically. Do not use for production grading.
"""
            (path / "READ-FIRST.txt").write_bytes(note.encode())
            require({p.name for p in path.iterdir()} == members, "unexpected output")
            info = {
                "inputs": sources,
                "files": {k: digest((path / k).read_bytes()) for k in members},
            }
            (path / "manifest.json").write_bytes(
                (json.dumps(info, sort_keys=True, indent=2) + "\n").encode()
            )
            with zipfile.ZipFile(path / "tmp.zip", "w") as z:
                for key in sorted(members | {"manifest.json"}):
                    z.writestr(
                        zipfile.ZipInfo(key),
                        (path / key).read_bytes(),
                        compress_type=zipfile.ZIP_DEFLATED,
                    )
        payload = (target if check else path / "tmp.zip").read_bytes()
        with zipfile.ZipFile(io.BytesIO(payload)) as z:
            meta = json.loads(z.read("manifest.json"))
            require(
                meta["inputs"] == sources and set(meta["files"]) == members,
                "stale source or missing member",
            )
            require(
                Counter(z.namelist()) == Counter(members | {"manifest.json"}), "archive contents"
            )
            for k in members:
                data = z.read(k)
                require(digest(data) == meta["files"][k], k)
                (path / k).write_bytes(data)
        report.extend(coupon_cam(d, b, path))
        if not check:
            target.write_bytes(payload)
    return [d.name + " / " + digest(payload), *["PASS  " + r for r in report], ""]


if __name__ == "__main__":
    options = argparse.ArgumentParser()
    group = options.add_mutually_exclusive_group()
    group.add_argument("--generate", action="store_true")
    group.add_argument("--check", action="store_true")
    args = options.parse_args()
    WORK.mkdir(exist_ok=True, parents=True)
    result = []
    for m in BOARDS:
        rows = build(m, args.generate, args.check)
        result += rows
        print(*rows, sep="\n")
    write(REPORT / (REV + "-coupon.txt"), "\n".join(result))
