"""Create four independent KiCad PF1 service heads; never rebuild the badges."""
import argparse
import csv
import json
from pathlib import Path

from layout import *
import cad, board, schematic as sch
from board import a, netname
from schematic import g, fx


def schematic(d):
    name = d.name
    symbols = {}
    rows = {}
    for c in d.cs.values():
        part = sch.make_symbol(c, "")
        if c.pkg in symbols:
            require(symbols[c.pkg] == part, c.ref)
        symbols[c.pkg] = part
    write(
        BASE / "library" / "YAAR.kicad_sym",
        "\n".join(
            [
                '(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor")',
                *symbols.values(),
                ")",
            ]
        ),
    )
    out = [
        '(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0")',
        f'(uuid "{uid(name,"sch")}") (paper "A3")',
        f'(title_block (title "YAAR   /   {name}   •   Passive test head") (rev "PF1") (company "OrangeMoon Culture")',
        f'(comment 1 "{REV}   •   EVT ONLY    /    No source on this board") (comment 2 "P6, P11 and P12 normally not installed"))',
        "(lib_symbols",
        *[sch.make_symbol(c, "YAAR:") for c in {c.pkg: c for c in d.cs.values()}.values()],
        ")",
    ]

    def caption(x, y, t, h=1.35, strong=False):
        out.append(
            f'(text {q(t)} (exclude_from_sim no)(at {g(x,y)} 0) {fx(h,False,"left",strong)} (uuid "{uid(name,"txt",x,y)}"))'
        )

    def rule(x, y, x2, y2, width=0.25):
        out.append(
            f'(polyline (pts (xy {g(x,y)}) (xy {g(x2,y2)})) (stroke (width {num(width)}) (type default) (color 50 100 110 1)) (fill (type none)) (uuid "{uid(name,"rule",x,y,x2,y2)}"))'
        )

    def frame(x, y, w, h):
        rule(x, y, x + w, y, 0.42)
        rule(x, y, x, y + h)
        rule(x, y + h, x + w, y + h)
        rule(x + w, y, x + w, y + h)

    def item(ref, x, y):
        require(ref not in rows, ref)
        rows[ref] = (x, y)
        line = sch.make_instance(d.cs[ref], name, x, y)
        if ref in HI:
            line = line.replace("(dnp no)", "(dnp yes)")
        out.append(line)

    caption(11, 14.2, "YAAR   /   " + name, 4, True)
    caption(
        115,
        14.2,
        "INSPECTION HEAD      •      " + REV + "      /      2 LAYERS      /      2.00 mm",
        2.0,
    )
    caption(249, 14.2, "LABELS MATCH THE BADGE TP IDS", 1.65, True)
    frame(11, 22, 190, 177)
    caption(15, 28, "A    /    OBSERVE", 1.92, True)
    caption(67, 28, "SERIES  1%", 1.53, True)
    caption(115, 28, "SQUARE   +", 1.53, True)
    caption(160, 28, "ROUND   −", 1.53, True)
    rule(11, 34, 201, 34)
    for j, i in enumerate(d.readouts):
        y = 40 + 11 * j
        caption(15, y, str(i).zfill(2), 1.5, True)
        for prefix, x in zip(("P", "R", "TP", "TG"), (47, 87, 132, 176)):
            item(prefix + str(i), x, y)
        if i in DNP:
            caption(15, y + 3.3, "DNP", 1.17, True)
        if i in (5, 10, 12):
            rule(11, y + 5.75, 201, y + 5.75, 0.16)
    caption(
        15,
        195,
        "High impedance only. M6 / M11 / M12 isolated by omitting pogo P6 / P11 / P12.",
        1.53,
        True,
    )
    caption(
        11,
        206,
        "P = Mill-Max 0985-0-15-20-71-14-11-0   /   Tails through board   /   Solder upright with jig on face B.",
        1.44,
    )
    caption(
        11,
        212,
        "TP / TG are bare holes, not connector power pins. One common return through P3.",
        1.44,
    )
    frame(206, 22, 113, 114)
    caption(210, 28, "B    /    SWD", 1.92, True)
    caption(250, 28, "J1    FTSH-105-01-L-D-007", 1.48)
    rule(206, 34, 319, 34)
    for i, y in zip((2, 4, 3), (42, 54, 66)):
        item("P" + str(i), 240, y)
    for i, y in zip((21, 22, 23), (42, 54, 66)):
        item("R" + str(i), 288, y)
    caption(210, 76, "Single-ended I/O     •     shared ground     •     no external pulls", 1.37)
    item("J1", 262, 99)
    caption(210, 118, "1 = VTref sense only.  7 = key.  Leave 6, 8 and 9 open.", 1.55, True)
    caption(210, 125, "SWD short lead. Open drain reset. Start at 100 kHz.", 1.43)
    caption(210, 131, "Check P3 continuity before attaching a debug lead.", 1.43)
    frame(206, 141, 113, 45)
    caption(210, 147, "C    /    UNPOWERED SETUP", 1.81, True)
    rule(206, 152, 319, 152)
    for j, t in enumerate(
        (
            "Match the badge ID. Verify all four seating holes.",
            "No cell. Unplug glass and USB. Fit J2 emulator only.",
            "Check stop height, every tip and contact resistance.",
            "See PF1 procedure before enabling a bench supply.",
        )
    ):
        caption(210, 158 + j * 7, t, 1.42)
    require(set(rows) == set(d.cs), set(rows) ^ set(d.cs))
    out += ['(sheet_instances (path "/" (page "1")))', ")"]
    write(d.folder / (name + ".kicad_sch"), "\n".join(out))


def footprint(c, *args):
    s = board.footprint(c, *args)
    if c.pkg in ("MM0985", "FTSH_007"):
        s = s.replace(
            "(attr smd)", "(attr through_hole%s)" % (" dnp" if c.ref in HI and args else "")
        )
    return s


def pcb(d):
    board.N = 2
    board.LAYERS = ("F.Cu", "B.Cu")
    board.GAPS = (THICKNESS - 0.09,)
    board.FOILS = (0.035, 0.035)
    cs = {**d.cs, **{p.ref: p for p in d.bushes}}
    libs = {}
    for c in cs.values():
        f = footprint(c)
        if c.pkg in libs:
            require(libs[c.pkg] == f, c.ref)
        libs[c.pkg] = f
    for k, f in libs.items():
        write(BASE / "library" / "YAAR.pretty" / (k + ".kicad_mod"), f)
    name = d.name
    nets = {
        n: j
        for j, n in enumerate(
            sorted(set(netname(c, p) for c in cs.values() for p in c.pads if p.number)), 1
        )
    }
    out = [
        '(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")',
        f'(general (thickness {THICKNESS}) (legacy_teardrops no))(paper "A4")',
        f'(title_block(title "YAAR   /   {name}")(rev "PF1")(comment 1 "EVT only / no source or cell"))',
        board.stack(),
        '(net 0 "")',
    ]
    out.extend(f"(net {i} {q(n)})" for n, i in nets.items())
    out.extend(footprint(c, name, nets) for c in cs.values())
    for i, (p, r) in enumerate(zip(d.perim, d.perim[1:] + d.perim[:1])):
        out.append(
            f"(gr_line (start {a(*p)}) (end {a(*r)}) (stroke (width 0.05)(type default))"
            f' (layer "Edge.Cuts") (uuid "{uid(name,"edge",i)}"))'
        )
    for i, (net, side, width, p, r) in enumerate(d.traces):
        out.append(
            f'(segment (start {a(*p)})(end {a(*r)}) (width {width}) (layer "{side}.Cu") '
            f'(net {nets[net]})(uuid "{uid(name,"seg",i)}"))'
        )
    for i, (net, p) in enumerate(d.vias):
        out.append(
            f'(via (at {a(*p)}) (size .5)(drill .25) (layers "F.Cu" "B.Cu") '
            f'(net {nets[net]}) (uuid "{uid(name,"via",i)}"))'
        )
    for i, (x, y, t, h, rot, side) in enumerate(d.silk):
        mirror = "(justify mirror)" if side == "B" else ""
        out.append(
            f'(gr_text {q(t)} (at {a(x,y)} {rot}) (layer "{side}.SilkS") (uuid "{uid(name,"silk",i)}") '
            f"(effects (font (size {xy(h,h)}) (thickness {num(max(h/6.6,.125))})) {mirror}))"
        )

    def poly(pts):
        return "(polygon (pts " + "".join(f"(xy {a(x,y)})" for x, y in pts) + "))"

    for i, c in enumerate(d.bushes):
        r = c.body[0] / 2
        pts = [
            (
                c.x + r * board.math.cos(t * board.math.pi / 16),
                c.y + r * board.math.sin(t * board.math.pi / 16),
            )
            for t in range(32)
        ]
        out.append(
            f'(zone (net 0) (net_name "") (layers "F.Cu" "B.Cu") (uuid "{uid(name,"keep",i)}") (name "SEAT_{i+1}") '
            f"(hatch edge 0.45) (connect_pads (clearance 0)) (min_thickness 0.15) "
            f"(keepout (tracks not_allowed)(vias not_allowed)(pads allowed)(copperpour not_allowed)(footprints allowed)) "
            f"(fill (thermal_gap 0.3)(thermal_bridge_width 0.3)) {poly(pts)})"
        )
    for z in board.LAYERS:
        out.append(
            f'(zone (net {nets["GND"]}) (net_name "GND") (layer "{z}") (uuid "{uid(name,"zone",z)}") '
            f"(hatch edge 0.5) (connect_pads yes (clearance .28)) (min_thickness 0.22) "
            f"(fill yes (thermal_gap 0.3)(thermal_bridge_width 0.3)) {poly(d.perim)})"
        )
    write(d.folder / (name + ".kicad_pcb"), "\n".join(out + [")"]))


def tables(d):
    from unittest.mock import patch

    with patch.object(cad, "BASE", BASE):
        cad.aux(d.name)

    def table(path, header, rows):
        with (d.folder / path).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows(rows)

    lines = []
    bom = {}
    pins = []
    for c in sorted(d.cs.values(), key=lambda c: natural(c.ref)):
        mode = (
            "DNP"
            if c.ref in HI
            else "Bare, no part"
            if c.pkg.startswith("TP_")
            else "Hand"
            if c.pads[0].drill
            else "Reflow"
        )
        face = "B" if c.side else "F"
        lines.append([c.ref, face, num(c.x), num(c.y), c.rot, c.part, c.pkg, mode])
        bom.setdefault((c.part, c.value, c.pkg, mode), []).append(c.ref)
        for p in c.absolute():
            pins.append([c.ref, p.number, p.pin, p.net or "NC", face, num(p.x), num(p.y)])
    table(
        "placement.csv",
        ["Ref", "Side", "X mm DUT F", "Y mm DUT F", "CCW deg", "MPN", "Footprint", "Fit"],
        lines,
    )
    table(
        "BOM.csv",
        ["Part", "Value", "Footprint", "Fit", "Qty", "Refs"],
        [(*k, len(v), " ".join(v)) for k, v in bom.items()],
    )
    table("pins.csv", ["Ref", "Land", "Pin", "Net", "Side", "DUT X mm", "DUT Y mm"], pins)


def generate(model):
    d = Head(model)
    tables(d)
    schematic(d)
    pcb(d)
    print(d.name, "generated")


if __name__ == "__main__":
    for model in BOARDS:
        generate(model)
