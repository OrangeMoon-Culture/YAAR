"""Audit assembly critical geometry from saved boards, independently of parts.py's footprint definitions.

Coordinates in mm, looking at the component (F) face with USB below the antenna.
Always run verify.py first for schematic parity, filled pours, and native KiCad DRC.
"""
from __future__ import annotations
import argparse, csv, hashlib, io, math, re, struct, zipfile
from dataclasses import dataclass, replace
from pathlib import Path
import sexpdata
from shapely import box, LineString, Point, Polygon
from verify import ROOT, BOARDS, ORIGIN, ch, attr, children, project, loc, require, write

from family import REV, report as result_path

REPORT = result_path("assembly.txt").parent
# Real output openings, not a prediction of paste volume on the board.
FOIL = 0.10
EPS = 1e-5


@dataclass(frozen=True)
class Land:
    ref: str
    pin: str
    side: str
    net: str
    function: str
    x: float
    y: float
    w: float
    h: float
    shape: str
    dr: tuple

    def rect(self):
        return self.x, self.y, self.w, self.h

    def sized(self, delta):
        return replace(self, w=round(self.w + 2 * delta, 6), h=round(self.h + 2 * delta, 6))

    def outline(self):
        x, y, w, h = self.rect()
        if self.shape == "circle":
            return Point(x, y).buffer(w / 2, quad_segs=64)
        if self.shape == "oval":
            d = min(w, h)
            return LineString(
                [(x - (w - d) / 2, y - (h - d) / 2), (x + (w - d) / 2, y + (h - d) / 2)]
            ).buffer(d / 2, quad_segs=64)
        require(self.shape == "rect", self)
        return box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)

    def name(self):
        return self.ref + "." + self.pin


class ReadBoard:
    def __init__(self, model):
        self.model = model
        self.w, self.h = BOARDS[model]
        self.path = project(model) / (model + ".kicad_pcb")
        self.tree = sexpdata.loads(self.path.read_text("utf8"))
        self.pos, self.lands, self.holes, self.paste, self.mask, self.mpn = {}, {}, [], [], [], {}
        self.rev = attr(ch(self.tree, "title_block"), "rev")
        setup = ch(self.tree, "setup")
        swell = float(attr(setup, "pad_to_mask_clearance"))
        require(
            swell == 0.025 and float(attr(setup, "solder_mask_min_width")) == 0.08, "mask setup"
        )
        for c in children(self.tree, "footprint"):
            props = {k[1]: k[2] for k in children(c, "property")}
            ref = props["Reference"]
            self.mpn[ref] = props.get("MPN", "")
            angle = int((ch(c, "at") + [0])[3])
            require(angle % 90 == 0, ref)
            a = math.radians(angle)
            x, y = loc(c)
            side = attr(c, "layer")[0]
            self.pos[ref] = (round(x, 5), round(y, 5), angle % 360, side)
            for p in children(c, "pad"):
                at = ch(p, "at")
                dx, dy = at[1:3]
                ax = x + dx * math.cos(a) + dy * math.sin(a)
                ay = y + dy * math.cos(a) - dx * math.sin(a)
                w, h = ch(p, "size")[1:3]
                drill = ch(p, "drill", [])[1:]
                d = (
                    ()
                    if not drill
                    else (drill[0], drill[0])
                    if len(drill) == 1
                    else tuple(drill[1:])
                )
                if (at + [0])[3] % 180:
                    w, h = h, w
                    d = d[::-1]
                layers = ch(p, "layers")[1:]
                net = attr(p, "net")
                if net.startswith("unconnected-"):
                    net = "NC"
                item = Land(
                    ref,
                    p[1],
                    side,
                    net,
                    attr(p, "pinfunction"),
                    round(ax, 6),
                    round(ay, 6),
                    w,
                    h,
                    str(p[3]),
                    d,
                )
                for layer in ("F", "B"):
                    if layer + ".Mask" in layers or "*.Mask" in layers:
                        margin = float(attr(p, "solder_mask_margin", swell))
                        self.mask.append(replace(item.sized(margin), side=layer))
                    if layer + ".Paste" in layers:
                        require(
                            not d and side == layer and not ch(p, "solder_paste_margin_ratio"),
                            item.name(),
                        )
                        self.paste.append(item.sized(float(attr(p, "solder_paste_margin", 0))))
                if item.pin:
                    require(item.name() not in self.lands, item.name())
                    self.lands[item.name()] = item
                if d:
                    self.holes.append(item)

    def require_nets(self, ref, expected):
        for i, net in enumerate(expected.split(), 1):
            k = f"{ref}.{i}"
            require(self.lands[k].net == net, (k, net, self.lands[k].net))
        require(
            len(expected.split()) == sum(l.ref == ref for l in self.lands.values()),
            ref + " pin count",
        )

    def geometry(self, ref, n, dx, dy, w, h):
        p = self.lands[f"{ref}.{n}"]
        x, y, _, _ = self.pos[ref]
        target = (x + dx, y + dy, w, h)
        require(math.dist(p.rect(), target) < EPS, (p.name(), target, p.rect()))

    def place(self, ref, rot, side="F"):
        require(self.pos[ref][2:] == (rot, side), (ref, self.pos[ref]))


def two_columns(b, ref, n, x, y_pitch, w, h):
    b.place(ref, 0)
    for i in range(n):
        y = (i - (n - 1) * 0.5) * y_pitch
        b.geometry(ref, i + 1, -x, y, w, h)
        b.geometry(ref, i + 1 + n, x, -y, w, h)


def qfn(b, ref, nx, ny, pitch, x, y, a, t, epw, eph):
    flip = ref == "U4" and b.rev in ("D2", "E1")
    b.place(ref, 0, "B" if flip else "F")
    sign = -1 if flip else 1
    for i in range(ny):
        dy = (i - (ny - 1) * 0.5) * pitch * sign
        b.geometry(ref, i + 1, -x, dy, a, t)
        b.geometry(ref, i + 1 + ny + nx, x, -dy, a, t)
    for i in range(nx):
        dx = (i - (nx - 1) * 0.5) * pitch
        b.geometry(ref, i + 1 + ny, dx, sign * y, t, a)
        b.geometry(ref, i + 1 + 2 * ny + nx, -dx, -sign * y, t, a)
    b.geometry(ref, 2 * (ny + nx) + 1, 0, 0, epw, eph)


def semiconductors(b):
    b.require_nets(
        "U2", "TS BAT BAT CE_N USB_HIGH GND PG_N GND CHG_N SYS SYS ILIM VBUS TMR NC ISET GND"
    )
    qfn(b, "U2", 4, 4, 0.50, 1.4, 1.4, 0.6, 0.24, 1.68, 1.68)
    lp = " ".join(f"L{i}{color}" for i in range(10) for color in "RGB")
    b.require_nets(
        "U4",
        lp
        + " NC NC NC NC NC NC GND GND GND SYS "
        + ("DATA_RGB" if b.rev == "E1" else "SDA")
        + " SCL LIGHT_EN IREF VCAP GND GND",
    )
    qfn(b, "U4", 10, 13, 0.40, 2.425, 2.925, 0.55, 0.20, 2.8, 3.8)
    b.require_nets("U9", "GND VLED FB BS_ILIM LED_PG LIGHT_EN SW SYS GND")
    two_columns(b, "U9", 4, 0.95, 0.50, 0.5, 0.25)
    b.geometry("U9", 9, 0, 0, 0.9, 1.6)
    b.require_nets(
        "U10", "GND BAT BAT GND NC GND SCL " + ("DATA_BAT" if b.rev == "E1" else "SDA") + " GND"
    )
    if b.rev == "E1":
        from day_audit import telemetry

        telemetry(b)
    else:
        two_columns(b, "U10", 4, 0.9875, 0.50, 0.775, 0.25)
        b.geometry("U10", 9, 0, 0, 0.8, 1.2)
    b.require_nets(
        "U11", "RTC_BACK " + ("DATA_RTC" if b.rev == "E1" else "SDA") + " NC GND GND +3V3 NC SCL"
    )
    two_columns(b, "U11", 4, 0.60, 0.90, 0.8, 0.5)
    for ref, output in [("U3", "+3V3"), ("U8", "VMOT")]:
        if ref == "U8" and b.rev in ("D2", "E1"):
            continue
        b.place(ref, 0)
        b.require_nets(ref, "SYS GND SYS NC " + output)
        require(
            b.mpn[ref] == "SGMICRO SGM2210-" + ("3.3" if ref == "U3" else "3.0") + "XN5G/TR",
            "RCP regulator " + ref,
        )
        for i, y in enumerate([-0.95, 0, 0.95, 0.95, -0.95], 1):
            b.geometry(ref, i, -1.295 if i <= 3 else 1.295, y, 0.99, 0.69)
    # TI DBZ0003A. Distinct thresholds. R pinout variants are not interchangeable.
    for ref in ("U12", "U13"):
        b.place(ref, 0)
        for i, (x, y) in enumerate([(-1.05, -0.95), (-1.05, 0.95), (1.05, 0)], 1):
            b.geometry(ref, i, x, y, 1.30, 0.60)
    for ref, mpn, nets in (
        ("U13", "TI TLV803EA26DBZR", "GND RESET_N +3V3"),
        ("C45", "Samsung CL10B104KB8NNNC", "+3V3 GND"),
        ("R1", "Yageo RC0603FR-0747KL", "RESET_N +3V3"),
        ("U12", "TI TLV803EA30DBZR", "GND SAFE_NTC +3V3"),
        ("R51", "Yageo RC0603FR-071K8L", "T_OK SAFE_NTC"),
        ("R25", "Yageo RT0603BRD0723K2L", "T_BIAS NTC2"),
        ("R26", "Yageo RT0603BRD0769K8L", "NTC2 HOT_IN"),
        ("R27", "Yageo RT0603BRD0749K9L", "HOT_IN COLD_IN"),
        ("R28", "Yageo RT0603BRD0749K9L", "COLD_IN GND"),
        ("R29", "Yageo RC0603FR-07100KL", "SAFE_NTC T_BIAS"),
        ("R30", "Yageo RC0603FR-071ML", "T_OK GND"),
        ("C23", "Samsung CL10B105KA8NNNC", "T_OK GND"),
        ("C44", "Samsung CL10B104KB8NNNC", "+3V3 GND"),
    ):
        require(b.mpn[ref] == mpn, (ref, b.mpn[ref]))
        b.require_nets(ref, nets)
    b.require_nets("U5", "SAFE_NTC GND HOT_IN COLD_IN SYS SAFE_NTC")
    b.require_nets("C22", "SYS GND")
    two_columns(b, "U5", 3, 1.35, 0.95, 1.10, 0.6)
    b.require_nets("U7", "+3V3 GND PAPER_EN NC EPD_V EPD_V")
    two_columns(b, "U7", 3, 1.10, 0.65, 0.9, 0.4)
    for i, nets in enumerate(
        ["GATE_M GND MOTOR_N", "T_OK GND CE_N", "PG_N +3V3 T_BIAS", "T_OK GND THERM_N"], 1
    ):
        if i == 1 and b.rev in ("D2", "E1"):
            continue
        ref = f"Q{i}"
        back = b.rev == "E1" and ref == "Q4"
        b.place(ref, 0, "B" if back else "F")
        b.require_nets(ref, nets)
        require(b.mpn[ref] == ("AOS AO3401A" if i == 3 else "AOS AO3400A"), ref)
        for k, (x, y) in enumerate([(-1.2, -0.95), (-1.2, 0.95), (1.2, 0)], 1):
            b.geometry(ref, k, x, -y if back else y, 0.8, 0.8)
    b.place("L1", 270)
    b.require_nets("L1", "SYS SW")
    b.geometry("L1", 1, 0, -1.185, 3.4, 0.98)
    b.geometry("L1", 2, 0, 1.185, 3.4, 0.98)
    if b.rev in ("D2", "E1"):
        from slim_audit import active

        active(b)
    else:
        b.place("D13", 90)
        b.require_nets("D13", "VMOT MOTOR_N")
        require(b.lands["D13.1"].y > b.lands["D13.2"].y, "flyback band")
    for ref, mpn, nets in [
        ("F1", "1206L075/16WR", "USB_IN VBUS"),
        ("F2", "1206L075SLYR", "PACK+ BAT"),
    ]:
        require(b.mpn[ref] == "Littelfuse " + mpn, ref + " PTC swap")
        b.require_nets(ref, nets)
        sign = 1 if ref == "F1" else -1
        for n in [1, 2]:
            if b.rev == "E1" and ref == "F2":
                b.place(ref, 270)
                b.geometry(ref, n, 0, (2 * n - 3) * 1.4, 1.8, 1.0)
            else:
                b.geometry(ref, n, sign * (3 - 2 * n) * 1.4, 0, 1.0, 1.8)
    for i in range(10 if b.rev == "C2" else 0):
        ref = f"D{i+1}"
        b.place(ref, 0, "B")
        b.require_nets(ref, f"L{i}R VLED L{i}B L{i}G")
        for n, (x, y) in enumerate([(-1, 1), (-1, -1), (1, -1), (1, 1)], 1):
            b.geometry(ref, n, 1.25 * x, 0.7 * y, 1, 0.8)
    for i, cathode in enumerate(["CHG_N", "LED_BLUE", "LED_GREEN", "LED_AMBER"], 17):
        ref = f"D{i}"
        b.place(ref, 90, "B")
        expected = ("LSURCK", "LVBC/D", "LZGCK", "LSYCK")[i - 17]
        require(b.mpn[ref] == "Kingbright APHD1608" + expected, ref + " status LED variant")
        b.geometry(ref, 1, 0, 0.75, 0.80, 0.70)
        b.geometry(ref, 2, 0, -0.75, 0.80, 0.70)
        p = b.lands[ref + ".1"]
        require(p.net == cathode and p.function == "K" and p.y > b.lands[ref + ".2"].y, ref)


def connectors(b):
    for i, signal in [(11, "KEY_L"), (12, "KEY_R"), (14, "USB_IN"), (15, "CC_A"), (16, "CC_B")]:
        ref = f"D{i}"
        b.place(ref, 0)
        b.require_nets(ref, signal + " GND")
        for k, s in [(1, -1), (2, 1)]:
            b.geometry(ref, k, 0.35 * s, 0, 0.3, 0.5)
    b.place("J1", 0)
    b.require_nets("J1", "GND USB_IN NC CC_A NC NC NC NC NC CC_B USB_IN GND GND GND GND GND")
    x, y, _, _ = b.pos["J1"]
    # GCT's datum is the USB mouth. 0.575 mm protrusion, pins 1/12 shortened by 40 um.
    require(abs(x - b.w / 2) < EPS and abs(y + 7.35 / 2 - b.h - 0.575) < EPS, "USB edge")
    for k, dx in enumerate(
        [-3.2, -2.4, -1.75, -1.25, -0.75, -0.25, 0.25, 0.75, 1.25, 1.75, 2.4, 3.2], 1
    ):
        trim = 0.04 if k in (1, 12) else 0
        b.geometry(
            "J1",
            k,
            dx,
            1.075 - 4.18 - (1.15 + trim) / 2,
            0.60 if abs(dx) > 2 else 0.30,
            1.15 - trim,
        )
    for k, sign in enumerate([-1, 1]):
        for pad, oy, length in [(13, 1.075 - 4.18, 1.7), (14, 1.075, 1.4)]:
            n = pad + 2 * k
            b.geometry("J1", n, sign * 4.32, oy, 1, length + 0.4)
            require(b.lands["J1." + str(n)].dr == (0.60, length), "USB stake slot")
        require(
            any(
                p.ref == "J1"
                and not p.pin
                and p.dr == (0.65, 0.65)
                and math.dist((p.x, p.y), (x + sign * 2.89, y + 1.075 - 3.68)) < EPS
                for p in b.holes
            ),
            "USB locating peg",
        )
    b.require_nets("J2", "PACK+ TS NTC2 GND GND GND")
    if b.rev in ("D2", "E1"):
        from slim_audit import flex

        flex(b)
        b.require_nets("J4", "HPLUS HMINUS")
    else:
        b.require_nets("J3", "EPD_V GND EPD_DIN EPD_CLK EPD_CS EPD_DC EPD_RST EPD_BUSY GND GND")
        b.require_nets("J4", "VMOT MOTOR_N")
    b.place("J4", 0)
    for ref, count, dy in [("J2", 4, -1), ("J3", 8, 1)]:
        if ref == "J3" and b.rev in ("D2", "E1"):
            continue
        if ref == "J2" and b.rev == "E1":
            from day_audit import entry

            entry(b)
            continue
        b.place(ref, 180 if dy < 0 else 0)
        x, y, _, _ = b.pos[ref]
        for i in range(count):
            b.geometry(ref, i + 1, dy * (i - (count - 1) / 2), dy * (-2), 0.60, 1.55)
        for i, sgn in enumerate([-1, 1]):
            b.geometry(ref, i + count + 1, dy * sgn * (count / 2 + 0.8), dy * 1.875, 1.20, 1.80)
        # Unmated shell from y=-1.675 to +2.575. Mated rear +4.575.
        # Largest housing with protrusions: count+4 mm across on a mating axis.
        # Also reserve 6 mm for in-plane disengagement before dressing free wires.
        near, far = sorted((y + dy * 2.575, y + dy * 10.575))
        half = (count + 4) / 2
        corridor = box(x - half, near, x + half, far)
        for p in b.lands.values():
            if p.ref != ref and p.side == "F":
                require(not corridor.intersects(p.outline()), (ref, "obstructed entry", p.name()))
    for ref, sgn, net in [("SW1", 1, "KEY_L"), ("SW2", -1, "KEY_R")]:
        x, y, _, _ = b.pos[ref]
        b.place(ref, 90 if sgn > 0 else 270)
        require(abs((b.w - x if sgn > 0 else x) - 1.6) < EPS, "side button overhang")
        b.require_nets(ref, f"{net} {net} GND GND")
        for k in range(4):
            b.geometry(
                ref,
                k + 1,
                sgn * (0.72 if k > 1 else -0.72),
                sgn * (1.8 if k % 2 == 0 else -1.8),
                1.05,
                1.4,
            )


def reference_ebyte(path):
    """Read the manufacturer's dated footprint archive locally, without unpacking to disk.
    This reader is intentionally restricted to this one known reference file revision.
    """
    import olefile

    packed = path.read_bytes()
    digest = hashlib.sha256(packed).hexdigest()
    require(
        digest == "6509e29b4cc9c48fc693349f891257e0bffa9e1505be02d6a90488e58e859482",
        "Check revision and pin definitions before accepting another archive",
    )
    with zipfile.ZipFile(io.BytesIO(packed)) as z:
        lib = z.read("E73(2G4M08S1C).PcbLib")
    with olefile.OleFileIO(io.BytesIO(lib)) as f:
        raw = f.openstream(["E73(2G4M08S1C)", "Data"]).read()
    reference = {}
    for m in re.finditer(
        rb"\x02[\002\003]\x00\x00\x00[\001\002](\d{1,2})\x01\0\0\0\0\x05\0\0\0\x04\|&\|0", raw
    ):
        number = int(m.group(1))
        x, y, w, h = [k * 0.00000254 for k in struct.unpack_from("<4i", raw, m.end() + 22)]
        rotation = struct.unpack_from("<d", raw, m.end() + 61)[0]
        require(rotation in (0.0, 90.0, 270.0), "module pad rotation")
        if rotation == 0:
            w, h = h, w
        # Rotate from the Altium library origin to ceramic antenna north.
        reference[number] = (6.5 - y, 9.0 - x, w, h)
    require(set(reference) == set(range(1, 44)), "reference library incomplete")
    return reference


def module(b, reference=None):
    b.place("U1", 0)
    controls = {
        "C2": "NC SDA NC SCL LED_GREEN LIGHT_EN CHG_N HAPTIC +3V3 PAPER_EN GND EPD_BUSY ",
        "D2": "NC SDA NC SCL LED_GREEN LIGHT_EN HAP_SDA HAPTIC +3V3 PAPER_EN GND HAP_SCL ",
        "E1": "NC DATA_M NC CLK_M LED_GREEN LIGHT_EN HDATA_M HAPTIC +3V3 PAPER_EN GND HCLK_M ",
    }
    b.require_nets(
        "U1",
        "KEY_R MOTION CC_A_ADC CC_B_ADC GND USB_HIGH VBAT_SENSE PG_N LED_BLUE LED_AMBER "
        + controls[b.rev]
        + "+3V3 GND NC RESET_N NC EPD_RST NC EPD_DC NC EPD_CS EPD_SCK PACK_OK_N EPD_MOSI LED_PG SWDIO "
        + (
            "EPD_BUSY SWDCLK KEY_L NC CHG_N NC"
            if b.rev in ("D2", "E1")
            else "NC SWDCLK KEY_L NC NC NC"
        ),
    )
    require(b.mpn["U1"] == "Ebyte E73-2G4M08S1C", "wrong radio variant")
    x, y, _, _ = b.pos["U1"]
    require(abs(x - b.w / 2) < EPS and abs(y - 9.3) < EPS, "module edge setback")
    worst = 0
    if reference:
        for n, (dx, dy, w, h) in reference.items():
            p = b.lands["U1." + str(n)]
            err = math.dist((p.x - x, p.y - y), (dx, dy))
            worst = max(err, worst)
            require(err < 0.0051 and math.dist((w, h), (p.w, p.h)) < 0.00001, ("E73", n))
    return worst


def mems_and_rf(b):
    b.require_nets(
        "U6",
        "SCL +3V3 +3V3 "
        + ("DATA_ACC" if b.rev == "E1" else "SDA")
        + " NC GND GND GND +3V3 +3V3 NC MOTION",
    )
    b.place("U6", 0)
    for i in range(4):
        b.geometry("U6", 1 + i, -0.7625, -0.75 + 0.5 * i, 0.375, 0.35)
        b.geometry("U6", 7 + i, 0.7625, 0.75 - 0.5 * i, 0.375, 0.35)
    for i in range(2):
        b.geometry("U6", 5 + i, -0.25 + 0.5 * i, 0.7625, 0.35, 0.375)
        b.geometry("U6", 11 + i, 0.25 - 0.5 * i, -0.7625, 0.35, 0.375)
    m = b.w / 2
    rf = box(m - 13 + EPS, 0, m + 13 - EPS, 3.60 - EPS)  # zero-area contact at zone boundary is OK
    x, y, _, _ = b.pos["U6"]
    mems = box(x - 1, y - 1, x + 1, y + 1)
    centre = box(x - 0.5, y - 0.5, x + 0.5, y + 0.5)
    radio = box(m - 6.5, 0.3, m + 6.5, 18.3)
    for z in children(b.tree, "zone"):
        for p in children(z, "filled_polygon"):
            pts = [(u - ORIGIN[0], v - ORIGIN[1]) for _, u, v in children(ch(p, "pts"), "xy")]
            surface = Polygon(pts).buffer(0)
            require(not surface.intersects(rf), "plane under antenna " + attr(p, "layer"))
            if attr(p, "layer") == "F.Cu":
                require(not surface.intersects(mems), "pour under MEMS")
    for p in b.lands.values():
        geom = p.outline()
        require(not geom.intersects(rf), p.name() + " under antenna")
        if p.side == "F":
            require(not centre.intersects(geom), p.name() + " under MEMS")
    for v in children(b.tree, "via"):
        via = Point(loc(v)).buffer(float(attr(v, "size")) / 2)
        require(
            not via.intersects(mems) and not via.intersects(rf), "via in antenna or MEMS region"
        )
    for h in b.holes:
        require(h.outline().distance(mems) > 2.0, "mechanical stress at U6")
    spi = {"EPD_SCK": 0.0, "EPD_MOSI": 0.0, "EPD_CLK": 0.0, "EPD_DIN": 0.0, "SW": 0.0}
    for t in children(b.tree, "segment"):
        a, z = [tuple(k - o for k, o in zip(ch(t, h)[1:3], ORIGIN)) for h in ("start", "end")]
        axis = LineString([a, z])
        trace = axis.buffer(float(attr(t, "width")) / 2)
        require(not trace.intersects(rf), "trace under antenna")
        if attr(t, "layer") == "F.Cu":
            require(not centre.intersects(trace), "MEMS central track")
        net = attr(t, "net")
        if net in spi:
            spi[net] += radio.intersection(axis).length
    require(max(spi.values()) <= 1.35, ("fast signal crosses E73", spi))
    return spi


def closest(items):
    from shapely import STRtree

    shapes = [p.outline() for p in items]
    tree = STRtree(shapes)
    gap = 1e6
    pair = ""
    for i, shape in enumerate(shapes):
        for j in tree.query(shape, predicate="dwithin", distance=1.0):
            if i >= j or items[i].side != items[j].side:
                continue
            dist = shape.distance(shapes[j])
            if dist < gap:
                gap = dist
                pair = items[i].name() + "/" + items[j].name()
    return gap, pair


def stencil(b):
    require(len(b.paste) == {"C2": 457, "D2": 528, "E1": 554}[b.rev], "missing or extra aperture")
    ep = {"U2": (17, 4, 0.5988), "U4": (47, 6, 0.619), "U9": (9, 2, 0.875), "U10": (9, 2, 0.58125)}
    row = []
    covered = set()
    epi = {}
    for p in b.paste:
        require(p.shape == "rect" and min(p.w, p.h) > 0, "aperture " + p.name())
        name = p.name()
        separate = p.ref == "J3" and b.rev in ("D2", "E1") and not p.pin
        if separate:
            matches = [
                k
                for k, s in b.lands.items()
                if s.ref == "J3"
                and int(s.pin) <= 24
                and abs(s.x - p.x) < EPS
                and abs(s.y - p.y) < EPS
            ]
            require(
                len(matches) == 1 and abs(p.w - 1.30) < EPS and abs(p.h - 0.25) < EPS,
                "ZIF aperture",
            )
            name = matches[0]
        elif not p.pin:
            name += str(ep[p.ref][0])
            epi.setdefault(p.ref, []).append(p)
        pad = b.lands[name]
        if p.pin or separate:
            require(name not in covered, "doubled paste")
        covered.add(name)
        require(
            pad.side == p.side and pad.outline().buffer(EPS).covers(p.outline()),
            "escaped aperture " + name,
        )
        coverage = p.w * p.h / (pad.w * pad.h)
        if p.pin:
            require(
                0.70 <= coverage <= 0.90 if p.ref == "U6" else abs(coverage - 1.0) < EPS,
                "paste ratio " + name,
            )
        ar = p.h * p.w / (2 * (p.h + p.w) * FOIL)
        aspect = min(p.w, p.h) / FOIL
        require(ar >= 0.66 and aspect > 1.5, "release " + name)
        row.append(
            [
                b.model,
                p.side,
                name,
                p.x,
                p.y,
                p.w,
                p.h,
                round(coverage, 8),
                round(ar, 4),
                round(aspect, 3),
            ]
        )
    required = {
        k for k, p in b.lands.items() if not p.dr and p.ref != "J4" and not p.ref.startswith("TP")
    }
    require(covered == required, ("paste mismatch", required ^ covered))
    for ref, (n, count, target) in ep.items():
        xp = epi[ref]
        pad = b.lands[ref + "." + str(n)]
        r = sum(i.w * i.h for i in xp) / (pad.w * pad.h)
        require(len(xp) == count and abs(r - target) < 0.001, ("exposed pad", ref, r))
    mw, mp = closest(b.mask)
    pg, pp = closest(b.paste)
    require(mw >= 0.08 - EPS, ("mask web", mw, mp))
    require(pg >= 0.12 - EPS, ("stencil web", pg, pp))
    return row, mw, pg


def placement(b):
    result = []
    for ref in sorted(b.pos, key=lambda s: (re.sub("[0-9]", "", s), int(re.sub("[^0-9]", "", s)))):
        x, y, rot, side = b.pos[ref]
        if ref.startswith(("TP", "H")) or ref == "J4":
            continue
        index = b.lands[ref + ".1"]
        # Datum of the connector land pattern differs from the plastic centre.
        delta = {"J2": -0.45, "J3": 0.45 if b.rev == "C2" else 0}.get(ref, 0)
        result.append(
            [
                ref,
                b.mpn[ref],
                side,
                x,
                y,
                rot,
                round(x - delta, 5) if b.rev == "E1" and ref == "J2" else x,
                y if b.rev == "E1" and ref == "J2" else round(y + delta, 5),
                index.x,
                index.y,
                index.net,
                "SMT + 4 PTH stakes" if ref == "J1" else "SMT",
            ]
        )
    return result


def fault_tests(b):
    # Perturb parsed data, never the board file. A failed run must not overwrite prior reports.
    total = 0

    def reject(check, d, k, value):
        nonlocal total
        saved = d[k]
        try:
            d[k] = value
            check(b)
        except ValueError:
            total += 1
            return
        finally:
            d[k] = saved
        raise AssertionError(("escaped mutation", k))

    for test, key, change in [
        (connectors, "J2.1", {"net": "GND"}),
        (connectors, "J3.8", {"net": "EPD_RST"}),
        (connectors, "J1.15", {"dr": (0.6, 1.4)}),
        (connectors, "SW2.2", {"net": "GND"}),
        (semiconductors, "D2.3", {"net": "GND"}),
        (semiconductors, "U8.1", {"x": b.lands["U8.1"].x + 0.2}),
        (semiconductors, "U11.5", {"w": 0.95}),
        (semiconductors, "U13.2", {"net": "SAFE_NTC"}),
        (semiconductors, "U12.2", {"net": "T_OK"}),
        (semiconductors, "U5.5", {"net": "+3V3"}),
        (semiconductors, "C22.1", {"net": "+3V3"}),
        (semiconductors, "U5.6", {"net": "CE_N"}),
        (semiconductors, "R51.2", {"net": "T_OK"}),
        (semiconductors, "U3.1", {"w": 1.1}),
        (semiconductors, "Q3.2", {"net": "GND"}),
        (module, "U1.36", {"net": "NC"}),
    ]:
        reject(test, b.lands, key, replace(b.lands[key], **change))
    reject(semiconductors, b.mpn, "U12", "TI TLV803EA26DBZR")
    reject(semiconductors, b.mpn, "R1", "Yageo RC0603FR-0710KL")
    reject(semiconductors, b.mpn, "U13", "TI TLV803EA30DBZR")
    reject(semiconductors, b.mpn, "U12", "TI TLV803EA30RDBZR")
    reject(semiconductors, b.mpn, "U3", "TI TPS7A2033PDBVR")
    reject(semiconductors, b.mpn, "R25", "Yageo RT0603BRD0710KL")
    reject(semiconductors, b.mpn, "F2", b.mpn["F1"])
    idx = next(i for i, p in enumerate(b.paste) if p.name() == "U6.11")
    reject(stencil, b.paste, idx, b.lands["U6.11"])
    idx = next(i for i, p in enumerate(b.paste) if p.ref == "U4" and not p.pin)
    reject(stencil, b.paste, idx, replace(b.paste[idx], x=0.0))
    reject(semiconductors, b.mpn, "D17", b.mpn["D19"])
    reject(semiconductors, b.lands, "D18.1", replace(b.lands["D18.1"], h=0.90))
    reject(semiconductors, b.lands, "D19.1", replace(b.lands["D19.1"], net="AN_GREEN"))
    if b.rev in ("D2", "E1"):
        from slim_audit import mutations

        mutations(b, reject, stencil)
    if b.rev == "E1":
        from day_audit import faults

        faults(b, reject)
    return total


def table(path, header, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(header.split())
        out.writerows(rows)


def run(reference=None):
    report = [
        f"YAAR {REV} / saved board assembly checks / mm, F view, origin top left, +Y down",
        "100 um rectangular apertures. Fabrication registration tolerances are not included.",
    ]
    allrows = []
    pick = {}
    for model in BOARDS:
        b = ReadBoard(model)
        require(
            b.rev == REV and len(b.lands) == {"C2": 469, "D2": 541, "E1": 567}[REV], (model, b.rev)
        )
        semiconductors(b)
        connectors(b)
        error = module(b, reference)
        rf = mems_and_rf(b)
        rows, mw, pg = stencil(b)
        allrows.extend(rows)
        pick[model] = placement(b)
        ar = min(r[8] for r in rows)
        require(
            len(pick[model]) == {"C2": 125, "D2": 148, "E1": 160}[REV], model + " placement count"
        )
        n = fault_tests(b)
        if REV == "E1":
            report.append(
                "PASS "
                + model
                + " VEML7700-TR front, pin 1 north, 0x10 bus and bypass, rotated gauge and 4-way J2 mating corridor"
            )
        report.extend(
            [
                "",
                model
                + " SHA256 (LF) "
                + hashlib.sha256(b.path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                "PASS J1 slots/pegs/CC, J2 battery, J3 display, J4 motor and two side keys",
                "PASS 6 mm JST disengagement paths against other F lands",
                "PASS E73 S1C 43 assignments, 26 x 3.6 antenna clearance, max SPI clock/data or SW run below shield %.3f"
                % max(rf.values()),
                "PASS PTC variants, ICs, switch parts, coil dot end, RGB, charger, status and flyback polarity"
                if REV == "C2"
                else "PASS 10 APFA orientations, VSSOP LRA, isolated active-high switch, 24 FH12 contacts, pump polarities and passives, PTCs and status",
                "PASS SGM2210 RCP, TLV803EA30 charge / TLV803EA26 MCU reset, C23 discharge path and 4 NTC divider values",
                "PASS MEMS pad escape, poured ground exclusion, no via or centre trace, 79.12% paste target",
                f"PASS {len(pick[model])} machine placement candidates, 4 PTH stakes, J4 leads and test pads excluded",
                f"PASS {len(rows)} apertures, minimum web: mask {mw:.3f} stencil {pg:.3f}",
                "PASS lowest area ratio %.4f at 100 um, min aspect %.2f. Reject 120 um unmodified (%.4f)"
                % (ar, min(r[9] for r in rows), ar * 5 / 6),
                "PASS EP nominal paste ratios: "
                + ", ".join(
                    f"{ref} {100*sum(r[7] for r in rows if r[2]==key):.2f}%"
                    for ref, key in (
                        ("U2", "U2.17"),
                        ("U4", "U4.47"),
                        ("U9", "U9.9"),
                        ("U10", "U10.9"),
                    )
                ),
                f"PASS {n} controlled assembly mutations rejected",
            ]
        )
        if reference:
            report.append(f"PASS Ebyte AD library: all 43 pads, worst centre offset {error:.6f} mm")
    return report, pick, allrows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--ebyte", type=Path, help="optional original E73-2G4M08S1C PcbLib ZIP archive from Ebyte"
    )
    parser.add_argument("--check", action="store_true", help="do not update output files")
    args = parser.parse_args()
    reference = reference_ebyte(args.ebyte) if args.ebyte else None
    report, pick, rows = run(reference)
    if not args.check:
        for m, placed in pick.items():
            table(
                project(m) / "assembly.csv",
                "Ref MPN Side Datum_X Datum_Y KiCad_deg Body_X Body_Y Pin_1_X Pin_1_Y Pin_1_net Process",
                placed,
            )
        table(
            REPORT / "stencil.csv",
            "Board Side On_pad X Y Width Height Pad_fraction Area_ratio Aspect_ratio",
            rows,
        )
        write(REPORT / "assembly.txt", "\n".join(report))
    print(*report, sep="\n")


if __name__ == "__main__":
    main()
