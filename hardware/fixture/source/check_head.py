"""PF1 independent wiring spec, KiCad, read-back of actual plots and negative tests."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from unittest.mock import patch
from shapely import Polygon, LineString
from layout import *
from make import generate, netname
import assembly, cam, verify
from verify import ch, attr, children
from cad import write

PLOT = {
    **{"F_Cu": "Copper,L1,Top", "B_Cu": "Copper,L2,Bot"},
    **{k: v for k, v in cam.FUNCTIONS.items() if not k.endswith("_Cu")},
}
LAYERS = ",".join(k.replace("_", ".") for k in PLOT)
SAFE = set(range(1, 18)) - {2, 3, 4, 6, 11, 12}
INSTRUMENT = {
    1: 1000,
    5: 10000,
    6: 1000000,
    7: 1000,
    8: 1000,
    9: 100000,
    10: 100000,
    11: 1000000,
    12: 1000000,
    13: 1000,
    14: 1000,
    15: 100000,
    16: 100000,
    17: 1000,
}
RVALUES = {"1K": 1000, "10K": 10000, "1M": 1000000, "100K": 100000, "220R": 220, "330R": 330}
NC_PINS = (6, 8, 9)
TAPS = {1: "+3V3", 2: "DIO", 3: "GND", 4: "CLK", 5: "GND", 10: "NRST"}
WORK = ROOT / ".work" / "pf1"


def cli(*args):
    result = subprocess.run(
        [os.environ.get("KICAD_CLI", "kicad-cli"), *map(str, args)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    require(not result.returncode, (args, result.stdout.decode("utf8", "replace")[-700:]))
    return result.stdout


def cad(d, save=False, version="PF1", dimensions=None):
    n = d.name
    f = d.folder
    pcb = f / (n + ".kicad_pcb")
    sch = f / (n + ".kicad_sch")
    erc, drc, net = [WORK / (n + s) for s in ("-erc.json", "-drc.json", ".xml")]
    cli("sch", "erc", "--format", "json", "-o", erc, sch)
    cli("sch", "export", "netlist", "--format", "kicadxml", "-o", net, sch)
    cli(
        "pcb",
        "drc",
        "--refill-zones",
        "--schematic-parity",
        "--all-track-errors",
        *(["--save-board"] if save else []),
        "--format",
        "json",
        "-o",
        drc,
        pcb,
    )
    e, r = [json.loads(p.read_text("utf8")) for p in (erc, drc)]
    errors = [v for s in e["sheets"] for v in s["violations"]]
    for key in ("violations", "unconnected_items", "schematic_parity"):
        errors.extend(r[key])
    require(not errors, (n, "ERC/DRC", errors[:2]))
    nodes = ET.parse(net).findall("nets/net")
    found = {(p.get("ref"), p.get("pin")): t.get("name") for t in nodes for p in t.findall("node")}
    expected = {(c.ref, p.number): netname(c, p) for c in d.cs.values() for p in c.pads}
    require(
        sum(len(t.findall("node")) for t in nodes) == len(found) == len(expected)
        and found == expected,
        ("XML", set(found.items()) ^ set(expected.items())),
    )
    with patch.object(assembly, "project", lambda m: f), patch.object(
        assembly, "BOARDS", {n: dimensions or (d.w + WIDTH * 2, d.h + EAR)}
    ):
        b = ReadBoard(n)
    require(len(b.lands) == len(expected) and b.rev == version, "PCB completeness")
    for (ref, k), netid in expected.items():
        p = b.lands[ref + "." + k]
        require(p.net == ("NC" if netid.startswith("unconnected-") else netid), (ref, k, p.net))
    return b, f"KiCad {r['kicad_version']} ERC/DRC/parity 0, {len(found)} XML/board pin matches"


def wiring(b, d):
    pts = {k: v for k, v in d.board.lands.items() if k.startswith("TP")}
    count = 17 if d.board.model.endswith("D") else 16
    require(len(pts) == count and b.model == d.name, "head / DUT")
    dnp = set()
    value = {}
    for c in children(b.tree, "footprint"):
        props = {p[1]: p[2] for p in children(c, "property")}
        ref = props["Reference"]
        if "dnp" in map(str, ch(c, "attr")):
            dnp.add(ref)
        value[ref] = props["Value"]
    require(dnp == {"P6", "P11", "P12"}, dnp)
    keys = set()

    def check(k, net):
        keys.add(k)
        p = b.lands[k]
        require(p.net == net, (k, p.net, net))
        return p

    def resistor(i, v, left, right):
        ref = f"R{i}"
        require(RVALUES[value[ref]] == v, (ref, value[ref]))
        require(b.mpn[ref] == "Yageo RC0603FR-07" + value[ref] + "L", ref + " part")
        check(ref + ".1", left)
        check(ref + ".2", right)

    for i in range(1, count + 1):
        at = pts[f"TP{i}.1"]
        ref = f"P{i}"
        p = check(ref + ".1", at.net)
        require(
            (p.x, p.y, p.side, p.dr, p.w, p.shape)
            == (at.x, at.y, "B", (0.56, 0.56), 1.32, "circle")
            and b.mpn[ref] == "Mill-Max 0985-0-15-20-71-14-11-0",
            (ref, p),
        )
        if i in (2, 3, 4):
            continue
        resistor(i, INSTRUMENT[i], at.net, f"M{i}")
        o = check(f"TP{i}.1", f"M{i}")
        ret = check(f"TG{i}.1", "GND")
        require(
            o.shape == "rect"
            and ret.shape == "circle"
            and o.dr == ret.dr == (1, 1)
            and abs(math.hypot(o.x - ret.x, o.y - ret.y) - 3.81) < 1e-6,
            ("port", i),
        )
    resistor(21, 220, "SWDIO", "DIO")
    resistor(22, 220, "SWDCLK", "CLK")
    resistor(23, 330, "RESET_N", "NRST")
    require(b.mpn["J1"] == "Samtec FTSH-105-01-L-D-007", "wrong J1")
    one = b.lands["J1.1"]
    for i in range(1, 11):
        if i == 7:
            continue
        p = check("J1." + str(i), "NC" if i in NC_PINS else TAPS[i])
        require(
            p.dr == (0.71, 0.71)
            and abs(p.x - one.x - (1 - i % 2) * 1.27) < 1e-6
            and abs(p.y - one.y - (i - 1) // 2 * 1.27) < 1e-6
            and (p.shape == "rect") == (i == 1),
            ("header", i),
        )
    require(keys == set(b.lands), ("extra nets", set(b.lands) ^ keys))
    return f"{count} plunger sites, {count-3} fitted, {count-3} sense ports, SWD 1..10 and individual resistors"


def export(d, path):
    pcb = d.folder / (d.name + ".kicad_pcb")
    path.mkdir(exist_ok=True, parents=True)
    cli(
        "pcb",
        "export",
        "gerbers",
        "-o",
        path,
        "--layers",
        LAYERS,
        "--use-drill-file-origin",
        "--no-protel-ext",
        "--precision",
        "6",
        "--subtract-soldermask",
        "--check-zones",
        pcb,
    )
    cli(
        "pcb",
        "export",
        "drill",
        "--drill-origin",
        "plot",
        "--excellon-separate-th",
        "--excellon-oval-format",
        "alternate",
        "-o",
        path,
        pcb,
    )
    cli("pcb", "export", "ipcd356", "-o", path / (d.name + ".d356"), pcb)


def readplots(b, path, version="PF1", thickness=2.0):
    job = json.loads((path / (b.model + "-job.gbrjob")).read_text("utf8"))
    spec = job["GeneralSpecs"]
    require(
        spec["ProjectId"]["Name"] == b.model
        and spec["ProjectId"]["Revision"] == b.rev == version
        and spec["LayerNumber"] == 2
        and spec["BoardThickness"] == thickness
        and spec["Finish"] == "ENIG"
        and spec["Size"] == {"X": b.w + 0.05, "Y": b.h + 0.05},
        "fabrication job",
    )
    stack = job["MaterialStackup"]
    require(
        [(p["Name"], p["Thickness"]) for p in stack if p["Type"] == "Copper"]
        == [("F.Cu", 0.035), ("B.Cu", 0.035)],
        "copper weight",
    )
    require(
        [(p["Material"], p["Thickness"]) for p in stack if p["Type"] == "Dielectric"]
        == [("FR4", round(thickness - 0.09, 4))],
        "dielectric stack",
    )
    files = job["FilesAttributes"]
    paths = {f["Path"]: f for f in files}
    require(len(paths) == len(files) == len(PLOT), "job layer count")
    g = {}
    for role, func in PLOT.items():
        name = b.model + "-" + role + ".gbr"
        require(
            paths[name]["FileFunction"] == func
            and paths[name]["FilePolarity"]
            == ("Negative" if role.endswith("Mask") else "Positive"),
            (name, func),
        )
        tag = (
            func.replace("SolderPaste", "Paste")
            .replace("SolderMask", "Soldermask")
            .replace("Profile", "Profile,NP")
        )
        g[role] = cam.Plot(path / name, b.model, b.rev, tag)
    return g


def drill(b, p, n):
    v, pp, nn = cam.model_drill(b)
    require(Counter(p) == Counter(pp), "PTH centres and sizes")
    require(Counter(n) == Counter(nn), "NPTH centres and sizes")
    require(
        len(n) == 10 and len(v) == 2 and len(p) == (53 if len(b.lands) == 83 else 56),
        ("PTH census", len(p), len(n), len(v)),
    )
    return len(v)


def from_copper(b, d, path, faults=False):
    g = readplots(b, path)
    e = g["Edge_Cuts"]
    require(
        not e.arcs and Counter(e.lines) == Counter(zip(d.perim, d.perim[1:] + d.perim[:1])),
        "profile centreline",
    )
    profile = Polygon(d.perim)
    require(profile.is_valid and profile.area > 7000, "bad profile")
    info = []
    gaps = [
        cam.inspect_mask(b, s, g[s + "_Mask"], g[s + "_Silkscreen"], g[s + "_Paste"])
        for s in ("F", "B")
    ]
    require(len(b.paste) == (32 if len(b.lands) == 83 else 34), "paste count")
    nc = 3
    live = 32 if len(b.lands) == 83 else 34
    with patch.multiple(cam, COPPER=("F", "B"), BOTTOM=1, LIVE=live, NC=nc):
        p = cam.holes(path / (d.name + "-PTH.drl"), True)
        n = cam.holes(path / (d.name + "-NPTH.drl"), False)
        nv = drill(b, p, n)
        marks = cam.ipc(b, path / (d.name + ".d356"))
        copper = [g["F_Cu"], g["B_Cu"]]

        def check():
            return cam.connectivity(b, copper, p, n, profile)

        nets, islands, gap = check()
        info.append(
            f"X2 profile, solder masks min expansion {min(gaps):.4f} mm, {len(b.paste)} paste, clean silk"
        )
        info.append(f"{len(p)} PTH incl {nv} vias, {len(n)} NPTH, {marks} IPC records")
        info.append(
            f"X2 minus drills: {nets} groups incl {nc} NC, {islands} islands, min gap {gap:.4f} mm"
        )
        if faults:
            info.append(reject(b, d, copper, check, p, n))
    return info


def reject(b, d, copper, check, p, n):
    """Apply plausible single faults in memory. Check the rejection class as well."""
    failed = []

    def need(tag, reason, op):
        try:
            op()
        except ValueError as e:
            require(reason in str(e), (tag, str(e)))
            failed.append(tag)
            return
        raise AssertionError("missed " + tag)

    f = copper[0]
    lost = [i for i in f.items if i.net == "M10" and i.mode == "stroke"]
    require(len(lost) == 1, "M10 trace count")
    with patch.object(f, "items", [i for i in f.items if i is not lost[0]]):
        need("open-M10", "copper islands", check)

    def join(a, t):
        one, two = [b.lands[x] for x in (a, t)]
        line = LineString([(one.x, one.y), (two.x, two.y)]).buffer(0.12)
        defect = cam.Mark("stroke", one.net, "", "", line, ("C", 0.24, 0.24), two.rect()[:2])
        with patch.object(f, "items", f.items + [defect]):
            need("short-" + a + "/" + t, "copper islands", check)

    join("TP10.1", "TP13.1")
    join("J1.9", "J1.5")
    join("R11.1", "R11.2")
    at = next(k for k in p if k[2] == 0.56)
    need(
        "tip-drill",
        "PTH centres",
        lambda: drill(b, [k if k != at else (at[0] + 0.1, *at[1:]) for k in p], n),
    )
    need("pilot", "NPTH centres", lambda: drill(b, p, n[1:]))
    r = b.lands["P2.1"]
    with patch.dict(b.lands, {"P2.1": assembly.replace(r, side="F")}):
        need("reversed", "P2", lambda: wiring(b, d))
    with patch.dict(b.lands, {"P2.1": assembly.replace(r, x=d.w - r.x)}):
        need("mirror", "P2", lambda: wiring(b, d))
    return f"Rejected {len(failed)} injected faults: " + ", ".join(failed)


def digest(v):
    return hashlib.sha256(v).hexdigest()


def sources(d):
    paths = [
        d.board.path,
        *d.folder.glob("*.kicad_*"),
        *d.folder.glob("*.csv"),
        *BASE.glob("library/**/*.kicad_*"),
        *d.folder.glob("*lib-table"),
    ]
    return {
        p.relative_to(ROOT).as_posix(): digest(p.read_bytes().replace(b"\r\n", b"\n"))
        for p in sorted(paths)
        if p.suffix != ".kicad_prl" and not p.name.startswith("~")
    }


def archive(d, b, path, target):
    files = {p.name: p.read_bytes() for p in path.iterdir()}
    files[
        "BUILD.txt"
    ] = f"""YAAR {d.name} / {REV} SERVICE HEAD ONLY / REVIEW FIRST
Unpowered fixture. No Li cells. No firmware image. Match DUT {d.board.model} {REV}.
2.00 +/- 0.08 mm FR4, 2 x 35 um finished copper, ENIG, mask both faces.
Profile dimensions {b.w:.2f} x {b.h:.2f} mm on Edge.Cuts centreline, internal R up to 1 mm.
X2 positive Cu, metric PTH and NPTH files required, common origin at DUT top left.
Allow negative coordinates. No scaling, no mirroring. Check drill map before machining.
Finished pogo plated bore 0.56 +/- 0.04 mm. 0.71 +/- 0.04 mm at J1.
The two 2.065 NPTH pilots require matched finishing, see PF1 notes and optical test.
Do not substitute drill files or mix drawings from another head or badge.
Bare test holes. Fit Mill-Max tails perpendicular from B, P6/P11/P12 normally DNP.
J1 from F. Omit pin 7. Pin 9 open. Sense only. No supply. No panel in fixture.
This archive is NOT a release for production. Read hardware/fixture/README.md.
""".encode()
    meta = {"sources": sources(d), "files": {k: digest(data) for k, data in files.items()}}
    files["manifest.json"] = (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()
    with zipfile.ZipFile(target, "w") as out:
        for k, v in sorted(files.items()):
            out.writestr(zipfile.ZipInfo(k), v, compress_type=zipfile.ZIP_DEFLATED)


def unpack(d, target, folder):
    with zipfile.ZipFile(target) as z:
        meta = json.loads(z.read("manifest.json"))
        require(
            sources(d) == meta["sources"], "saved badge, fixture KiCad, libraries or CSV changed"
        )
        names = (
            {d.name + "-" + k + ".gbr" for k in PLOT}
            | {d.name + k for k in ["-PTH.drl", "-NPTH.drl", "-job.gbrjob", ".d356"]}
            | {"BUILD.txt"}
        )
        require(
            Counter(z.namelist()) == Counter(names | {"manifest.json"})
            and set(meta["files"]) == names,
            "archive members",
        )
        for k in names:
            v = z.read(k)
            require(digest(v) == meta["files"][k], k)
            (folder / k).write_bytes(v)


def evaluate(m, regen=False, check=False):
    if regen:
        generate(m)
    d = Head(m)
    target = BASE / "cam" / (d.name + ".zip")
    target.parent.mkdir(exist_ok=True)
    b, msg = cad(d, regen)
    info = [msg, wiring(b, d)]
    before = sources(d)
    with tempfile.TemporaryDirectory(dir=WORK) as t:
        folder = Path(t)
        if not check:
            temp = folder / "out"
            export(d, temp)
            from_copper(b, d, temp)
            archive(d, b, temp, folder / target.name)
        chosen = target if check else folder / target.name
        unpack(d, chosen, folder)
        info.extend(from_copper(b, d, folder, True))
        require(before == sources(d), "files changed during validation")
        if not check:
            target.write_bytes(chosen.read_bytes())
    return [f"{d.name} / {REV} / {digest(target.read_bytes())}"] + [
        "PASS  " + line for line in info
    ]


if __name__ == "__main__":
    opt = argparse.ArgumentParser()
    mode = opt.add_mutually_exclusive_group()
    mode.add_argument("--generate", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = opt.parse_args()
    WORK.mkdir(exist_ok=True, parents=True)
    report = []
    for m in BOARDS:
        lines = evaluate(m, args.generate, args.check)
        print(*lines, sep="\n")
        report += lines + [""]
    report.append("Files and simulated defects only. No measurement or release authority.")
    write(REPORT / (REV + "-kicad.txt"), "\n".join(report))
