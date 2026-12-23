"""E1. Side-looking ambient sensor, transverse pack and card-sized board.
F side is the e-paper side. Dimensions in mm with Y increasing toward USB.
"""
import parts
from parts import Part, Pad, chip
import slim

BASE = parts.BASE / "E1"
BOARDS = {m + "E": size for m, size in parts.BOARDS.items()}


def mounts(model):
    w, h = BOARDS[model]
    return [(x, y) for x in (3.3, w - 3.3) for y in (4.2, h - 3.3)]


def pack(model):
    w, h = BOARDS[model]
    return w / 2, h - 45.0, 45.0, 27.0, 6.2


def display(model):
    return slim.display(model[:-1] + "D")


def veml7700():
    # Vishay 84286 r1.8 p1 and p10. Mounted on F, optical face towards -X.
    # Lead 1 at smaller board Y. Side-view (TR) toe/heel symmetric about
    # the 1.0 contact, on the window side of the transparent package.
    return (2.35, 6.8, 3.0), [Pad(i + 1, -0.675, (i - 1.5) * 1.27, 1.40, 0.70) for i in range(4)]


def component_map(model):
    d = slim.component_map(model[:-1] + "D")
    w, h = BOARDS[model]
    m = w / 2

    def shift(names, x=0, y=0):
        for ref in names.split():
            p = d[ref]
            p.x, p.y = round(p.x + x, 4), round(p.y + y, 4)

    def locate(ref, x, y):
        d[ref].x, d[ref].y = round(x, 4), round(y, 4)

    # Keep screen and antenna datums independent of the battery tray.
    for r, p in d.items():
        if (
            p.group in ("Power", "USB", "Indicators", "Thermal")
            or r in "U10 C29 Q4 R41 R43 TP15".split()
        ):
            shift(r, y=-slim.EXTRA)
    shift("U4 C10 C11 R14 R15 C12", y=-slim.EXTRA / 2)
    for i in range(10):
        slot = 4 - i if i < 5 else i - 5
        # Keep the second pair outside the opposite-F key escape on both widths.
        d["D" + str(i + 1)].y = (11.0, 30.0, h / 2 - 1, round(11 + 3 * (h - 24) / 4, 2), h - 13.0)[
            slot
        ]
    # Keep the local BAT sense tee, fuel gauge and PTC together. The positive
    # lead now exits on the USB side of the right-facing JST entry.
    for r in ("U10", "C29", "F2", "J2"):
        p = d[r]
        locate(r, m - 4.0 - (p.y - (h - 34.0)), h - 27.4 + p.x - 7.8)
        p.rot = (p.rot - 90) % 360
    # Shift the complete boost cell. Nothing fitted under the pouch.
    shift("U9 L1 C26 C27 C28 R39 R40 C31 R44 R45 TP14 TP16", 10.9 - 7.1, 25.20 - 49.3)
    # Keep the full length of the JST insertion corridor clear on F.
    for r in ("Q4", "R41", "R43"):
        d[r].side = 1
    locate("TP15", m + 1.7, h - 22.7)
    shift("U6 C6 C7", y=2.9)
    locate("R8", 5.4, 31.6)
    locate("TP12", m - 8.85, h - 16.6)
    # Align the haptic output and its two dedicated feedthroughs.
    shift("U8 C13 C14 C15 R52 R53 J4", y=h - 94.0)
    for r in "U14 C46 R17 C47 TP17".split():
        p = d[r]
        locate(r, 16.5 + (p.x - 12.8), h - 36.8 - (p.y - 56.9))
        p.side = 1
        p.rot = (-p.rot) % 360
    # Sensor, optical centre 1.95 above lead seating plane. No power gating
    # across the always-powered bus. Use software shutdown between samples.
    sensor = Part(
        "U15",
        "VEML7700",
        "Vishay VEML7700-TR",
        "VEML7700_TR",
        "Motion",
        1.8,
        20.55,
        *veml7700(),
        note="Side view only. Aperture at left. Pin 1 toward antenna.",
    )
    sensor.connect(["SCL", "+3V3", "GND", "SDA"], ["SCL", "VDD", "GND", "SDA"])
    d["U15"] = sensor
    c = Part(
        "C48",
        "100n 50V X7R",
        "Samsung CL10B104KB8NNNC",
        "C_0603",
        "Motion",
        3.95,
        20.55,
        *chip("0603"),
        rot=270,
    )
    c.connect(["+3V3", "GND"])
    d["C48"] = c
    series(d, m, h)
    return d


def series(d, m, h):
    """Damp bidirectional data at every source, clocks at the master."""
    for ref in ("R2", "R3"):
        d[ref].value = "1k69 1%"
        d[ref].part = "Yageo RC0603FR-071K69L"

    def pin(index, ref, num, local, net, ohm, x, y, rot, side):
        pad = d[ref].pads[num - 1]
        assert pad.number == str(num) and pad.net == net
        pad.net = local
        r = Part(
            "R" + str(index),
            f"{ohm} 1%",
            f"Yageo RC0402FR-07{ohm}RL",
            "R_0402",
            "Motion",
            x,
            y,
            *chip("0402"),
            rot=rot,
            side=side,
            note="Series damping. Pin 1 toward " + ref + ".",
        )
        r.connect([local, net])
        d[r.ref] = r

    pin(54, "U1", 12, "DATA_M", "SDA", 33, m - 3.8, 13.6, 90, 1)
    pin(55, "U1", 14, "CLK_M", "SCL", 47, m - 2.5, 13.6, 90, 1)
    pin(56, "U1", 17, "HDATA_M", "HAP_SDA", 68, m - 1.3, 18.5, 90, 1)
    pin(57, "U1", 22, "HCLK_M", "HAP_SCL", 68, m + 2.5, 13.6, 90, 1)
    pin(58, "U15", 4, "DATA_ALS", "SDA", 33, 3.95, 22.6, 0, 0)
    pin(59, "U11", 2, "DATA_RTC", "SDA", 33, 7.35, 6.35, 0, 0)
    pin(60, "U6", 4, "DATA_ACC", "SDA", 33, 8.0, 35.05, 270, 1)
    pin(61, "U4", 41, "DATA_RGB", "SDA", 33, m + 0.4, d["U4"].y + 6.05, 270, 1)
    pin(62, "U10", 8, "DATA_BAT", "SDA", 33, m - 8.55, h - 19.7, 270, 0)
    pin(63, "U8", 3, "HDATA_D", "HAP_SDA", 68, 4.6, h - 29.1, 270, 0)
