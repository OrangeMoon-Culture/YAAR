"""Build, or independently reopen and check, the two prototype packages.

No external files are accepted through a manifest. Each member is read by
an explicit allow-list. No output archive is published until BOTH pass.
"""
from __future__ import annotations
import argparse, hashlib, io, json, os, subprocess, tempfile, zipfile
from pathlib import Path
from pypdf import PdfReader
import assembly, cad, cam, verify
from family import REV, report as report_path
from verify import BOARDS, ROOT, WORK, project, require

PACK = ROOT / "hardware" / "prototype"
PDF = ROOT / "output" / "pdf"
REPORT = report_path("cam.txt")
TABLES = {"assembly.csv", "placement.csv", "BOM.csv", "pins.csv", "via_fill.csv"}
DOC = "READ-FIRST.txt"
MANIFEST = "sha256.json"
SLIM = REV in ("D2", "E1")


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def hashes(files):
    return {k: sha(v) for k, v in sorted(files.items())}


def inputs(model):
    d = project(model)
    return {
        model + ".kicad_" + ext: normalized(d / (model + ".kicad_" + ext))
        for ext in ("pcb", "sch", "pro")
    }


def names(m):
    prefix = f"{m}-{REV}"
    return (
        prefix + ".zip",
        prefix + "-VIPPO.zip",
        prefix + "-assembly.pdf",
        prefix + "-schematic.pdf",
    )


def fab_files(m):
    return {m + "-" + role + ".gbr" for role in cam.FUNCTIONS} | {
        m + "-job.gbrjob",
        m + "-PTH.drl",
        m + "-NPTH.drl",
        "via_fill.csv",
        DOC,
    }


def notes(m):
    w, h = BOARDS[m]
    if SLIM:
        notice = (
            "D2   /   SGM2210 + dual supervisors, APFA side LEDs, APHD1608 indicators, raw glass and differential LRA.\n"
            "D2 专用。两列侧灯分别朝板外，灯号按装配图。禁用 C2 电子件、固件和开孔图替代。"
        )
        layers, label, places = 8, "八", 148
        order = (
            "In3 3V3 / In4 GND / In5 信号与地 / In6 GND / B。\n"
            "介质厚度设计值 77 / 200 / 77 / 294 / 77 / 200 / 77 um。"
        )
        wiring = (
            "- J3 for GDEY0154D67 bare display. FH12 bottom contact. Tail from right, pin 1 at USB end.\n"
            "  Verify FPC length, width, stiffener, contact, curvature and solder joints before fitting.\n"
            "  Disconnect power and verify discharge on all HV nodes before handling.\n"
            "- J4 for C08-00A LRA. Both leads are driven. Neither may be grounded.\n"
            "- U14 active high TPS22917DBVR only. Confirm mark 1IAF and 180 pF C47 to VIN. Scope TP17 before motor.\n"
            "- Verify D1-D10 optical direction outwards. D21-D23 cathodes follow assembly drawing.\n"
            "  Confirm L2 height, J3 toe solder volume and EP coverage on the first articles."
        )
    if REV == "E1":
        notice = (
            "E1   /   Side view light sensor, transverse pack, raw glass and differential LRA.\n"
            "E1 专用。禁止跨版换用开孔图、线束或固件。感光器朝左，电池座朝右，双排侧灯朝板外。"
        )
        places = 160
        wiring += (
            "\n- U15 VEML7700-TR faces left on F, pin 1 toward antenna. Keep the window clean. No top-view part."
            "\n- J2 mates from the right on F. Pin 1 PACK+ is nearest USB. Check both NTC returns to pin 4."
            "\n- TP17 is on B. Use only the E1 jig definition. Confirm wire clearance before fitting a dummy pouch."
        )
    elif not SLIM:
        notice = "C2   /   SGM2210 LDOs, dual supervisors and revised thermal guard.\n需按 C2 全包备料、生产。禁用旧版稳压器、温控电阻或钢网。"
        layers, label, places = 6, "六", 125
        order = "In3 信号与 3V3 / In4 GND / B。"
        wiring = "- J3 requires the complete 3.3 V display module, not the bare panel."
    copper = "/".join(["35", *(["18"] * (layers - 2)), "35"])
    note = f"""YAAR  /  {m}  /  REV {REV}  /  Prototype for process review
Engineering sample only. Not qualified for production or battery operation.
{notice}

成板 {w:g} x {h:g} mm，外形取 Edge_Cuts 中心线，四角 R3。天线端朝上，USB-C 口朝下。
{label}层 FR4，成板 1.20 mm，外层 35 um，内层 18 um，沉金，黑油白字。
F / In1 GND / In2 SYS / {order}工厂回传实际叠层和阻焊能力。
0.15 mm 线宽线距。四个 2.10 mm 固定孔和两个 0.65 mm 定位孔不镀铜。
J1 四个金属化长槽，G85。两份公制钻孔文件分开导入，禁止整体镜像或缩放。
普通 0.50/0.25 mm 通孔双面盖油。八个散热焊盘内孔须树脂填实、磨平并电镀盖铜。
U2 两孔，U4 四孔，U9 两孔。逐孔按 via_fill.csv 与 CAM 叠加核对后报价和确认，缺表停工。
两类坐标均以 F 面左上为原点。Board Y 向下为正，Plot Y 向上为正。X 均向右。
F、B 钢网按 0.10 mm 评审。不得全局缩孔、开窗或合并散热焊盘分窗。最窄阻焊桥 0.10 mm。
天线净空不得加铜、金属标贴、工艺边残留或金属紧固件。分板后复核 USB 和两个侧键。
外层压缩包另含电测网表、原理图、装配图、物料表和坐标表。请保留对应版本。

Fabrication hold points
- Finished {w:g} x {h:g} mm, R3 at profile centreline. {layers}-layer FR4, 1.20 mm finished.
- ENIG, black mask, white legend. Cu {copper} um. Return stack for approval.
- Both drill files required, absolute metric. J1 has 4 plated G85 slots, 2 unplated pegs.
- VIPPO mandatory at 8 listed vias only (U2 x2, U4 x4, U9 x2). Resin fill, planarize,
  plate over. Stop if via_fill.csv is absent or inconsistent. Tent remaining vias both sides.
- Viewed from F, antenna up. Top left origin, X right, board Y down, plot Y up.
- Do not mirror B. Minimum trace / space 0.15 mm. Min mask dam 0.10 mm.
- Review 100 um stencils on both sides. Retain paste window definitions.
- Confirm all exceptions with design owner before fabrication.

Assembly references in the outer archive
- assembly.csv gives body centres, land datum and first land in F projection for {places} placements.
  Verify feeder orientation and nozzle offset. J1 also needs all 4 plated shield joints soldered.
- placement.csv includes test lands and J4. Do NOT feed it directly to the placement machine.
- U12: TLV803EA30DBZR (330A, charge). U13: TLV803EA26DBZR (326A, CPU). Pin 1 ground. Never fit the R pinout. Do not substitute non-RCP LDOs.
- J4 receives motor wires only. TP1..{17 if SLIM else 16} are test points. Keep F1 and F2 distinct.
- J2 is for the custom protected 1S pack with two independent NTCs only.
  Check polarity and wiring unpowered. Use a limited supply and battery emulator for bring-up.
{wiring}
"""
    return note.encode("utf8")


def compress(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for key, data in sorted(files.items()):
            z.writestr(
                zipfile.ZipInfo(key), data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )
    return buf.getvalue()


def unpack(data, keys):
    require(len(data) < 32 * 1024**2, "unexpected archive size")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        require(len(z.namelist()) == len(keys) and set(z.namelist()) == keys, "archive member list")
        require(sum(i.file_size for i in z.infolist()) < 64 * 1024**2, "oversized members")
        return {k: z.read(k) for k in sorted(keys)}


def check_table_data(m, placed, d):
    cad.components(m, d)
    assembly.table(
        d / "assembly.csv",
        "Ref MPN Side Datum_X Datum_Y KiCad_deg Body_X Body_Y Pin_1_X Pin_1_Y Pin_1_net Process",
        placed,
    )
    saved = {k: normalized(project(m) / k) for k in TABLES}
    for k in TABLES - {"via_fill.csv"}:
        require(saved[k] == normalized(d / k), "stale " + m + " " + k)
    return saved


def export(m, cli, d, tables):
    from drawing import render

    _, fab, ass, sch = names(m)

    def k(*args):
        result = subprocess.run(
            [cli, *map(str, args)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        require(not result.returncode, result.stdout.decode("utf8", "replace")[-2000:])

    pcb = project(m) / (m + ".kicad_pcb")
    k(
        "pcb",
        "export",
        "gerbers",
        "--output",
        d,
        "--layers",
        cam.LAYERS,
        "--use-drill-file-origin",
        "--no-protel-ext",
        "--precision",
        "6",
        "--subtract-soldermask",
        "--check-zones",
        pcb,
    )
    k(
        "pcb",
        "export",
        "drill",
        "--drill-origin",
        "plot",
        "--excellon-separate-th",
        "--excellon-oval-format",
        "alternate",
        "--output",
        d,
        pcb,
    )
    k("pcb", "export", "ipcd356", "-o", d / (m + ".d356"), pcb)
    k(
        "sch",
        "export",
        "pdf",
        "--exclude-pdf-property-popups",
        "-o",
        d / sch,
        pcb.with_suffix(".kicad_sch"),
    )
    render(m, d / ass)
    fabdata = {DOC: notes(m), "via_fill.csv": tables["via_fill.csv"]}
    for name in fab_files(m) - fabdata.keys():
        fabdata[name] = (d / name).read_bytes()
    outer = {
        **tables,
        **{n: (d / n).read_bytes() for n in [m + ".d356", sch, ass]},
        DOC: notes(m),
        fab: compress(fabdata),
    }
    manifest = {
        "project": m,
        "revision": REV,
        "source_lf": hashes(inputs(m)),
        "files": hashes(outer),
        "fab": hashes(fabdata),
    }
    outer[MANIFEST] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    return compress(outer)


def pdf_check(data, model, sizes, keys):
    reader = PdfReader(io.BytesIO(data))
    require(len(reader.pages) == len(keys) == len(sizes), "PDF pages")
    for page, (w, h), need in zip(reader.pages, sizes, keys):
        x = page.mediabox.width * 25.4 / 72
        y = page.mediabox.height * 25.4 / 72
        require(
            abs(x - w) < 0.1 and abs(y - h) < 0.1 and not page.get("/Rotate", 0),
            "PDF page geometry",
        )
        text = page.extract_text()
        for s in (model, REV, *need):
            require(s in text, ("PDF content", s))


def examine(m, data, tables, d, mutations):
    archive, fab, ass, sch = names(m)
    payload = unpack(data, TABLES | {m + ".d356", DOC, MANIFEST, ass, sch, fab})
    manifest = json.loads(payload.pop(MANIFEST))
    artwork = unpack(payload[fab], fab_files(m))
    require(
        manifest
        == {
            "project": m,
            "revision": REV,
            "source_lf": hashes(inputs(m)),
            "files": hashes(payload),
            "fab": hashes(artwork),
        },
        "source / archive hash mismatch",
    )
    require(all(payload[n] == tables[n] for n in TABLES), "outdated assembly data")
    require(
        artwork[DOC] == payload[DOC] == notes(m)
        and artwork["via_fill.csv"] == tables["via_fill.csv"],
        "fabrication instructions",
    )
    pdf_check(
        payload[ass],
        m,
        [(297, 420), (297, 420), (210, 297)],
        [["元件面装配图", "TP16", "J4", "U11"], ["发光面装配图", "D20", "D10"], ["外形与线束核对", "50 mm", "NTC2"]],
    )
    need = [
        "BQ24074",
        "E73-2G4M08S1C",
        "TPS61252",
        "RV-3032",
        "TLV803EA30",
        "TLV803EA26",
        "SGM2210-3.3",
    ]
    if SLIM:
        need.extend(["DRV2605L", "GDEY0154D67", "RESE"])
    if REV == "E1":
        need.append("VEML7700")
    pdf_check(payload[sch], m, [(841, 594) if SLIM else (594, 420)], [need])
    for n, content in artwork.items():
        (d / n).write_bytes(content)
    (d / (m + ".d356")).write_bytes(payload[m + ".d356"])
    reports = [
        f"{archive} SHA256 {sha(data)}",
        f"{fab} SHA256 {sha(payload[fab])}",
        f"PCB (LF) SHA256 {manifest['source_lf'][m+'.kicad_pcb']}",
        f"PASS source hashes, archive members, BOM / assembly / placement / pin lists, A{1 if SLIM else 2} schematic and A3/A4 maps",
    ]
    reports.extend(cam.audit(assembly.ReadBoard(m), d, d / "via_fill.csv", mutations))
    return reports, {PDF / ass: payload[ass], PDF / sch: payload[sch]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kicad", default=os.environ.get("KICAD_CLI", "kicad-cli"))
    parser.add_argument(
        "--check", action="store_true", help="validate the published ZIPs without rebuilding"
    )
    parser.add_argument(
        "--faults", action="store_true", help="also inject and reject six faults per board"
    )
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    before = {m: hashes(inputs(m)) for m in BOARDS}
    _, pick, _ = assembly.run()
    publish = {}
    report = [
        f"YAAR {REV} / audit of files read back from the actual nested prototypes",
        "All dimensions mm. Numerical geometry checks, not a fab yield guarantee.",
    ]
    first = None
    for m in BOARDS:
        nets, lines = verify.validate(m, args.kicad)
        require(first is None or nets == first, "variant nets")
        first = nets
        dest = PACK / names(m)[0]
        with tempfile.TemporaryDirectory(dir=WORK) as work:
            tables = check_table_data(m, pick[m], Path(work))
            data = dest.read_bytes() if args.check else export(m, args.kicad, Path(work), tables)
        with tempfile.TemporaryDirectory(dir=WORK) as work:
            checks, pdfs = examine(m, data, tables, Path(work), args.faults or not args.check)
            report.extend(["", lines[0], *checks])
            print(*checks, sep="\n", flush=True)
            if args.check:
                for name, blob in pdfs.items():
                    require(name.read_bytes() == blob, "published PDF differs: " + name.name)
            publish.update({dest: data, **pdfs})
    require(before == {m: hashes(inputs(m)) for m in BOARDS}, "CAD files changed during export")
    if not args.check:
        publish[REPORT] = ("\n".join(report) + "\n").encode()
        for name, blob in publish.items():
            name.parent.mkdir(parents=True, exist_ok=True)
            name.write_bytes(blob)
    else:
        saved = REPORT.read_text("utf8").splitlines()
        if not args.faults:
            saved = [line for line in saved if not line.startswith("PASS rejected:")]
        # Allow a new KiCad patch level to re-run the native checks.
        substantive = lambda seq: [s for s in seq if " /   KiCad " not in s]
        require(substantive(saved) == substantive(report), "verification report mismatch")
    print("PASS both archives independently reopened and checked.")


if __name__ == "__main__":
    main()
