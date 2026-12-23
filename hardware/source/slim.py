"""D2. The module, USB sink, battery protection interface and dual thermal
interlock inherit C2's net assignments. Coordinates refer to the F-side view.
"""
import parts as c2
from parts import Pad, Part, chip, line

BASE = c2.BASE / "D2"
EXTRA = 14.0
BOARDS = {m + "D": (w, h + EXTRA) for m, (w, h) in c2.BOARDS.items()}


def mounts(model):
    w, h = BOARDS[model]
    return [(x, y) for x in (3.3, w - 3.3) for y in (4.2, h - 3.3)]


def pack(model):
    w, h = BOARDS[model]
    # Maximum in-service volume includes protection and both thermistors.
    return w / 2 + 5, h - 50.3, 27.0, 45.0, 6.20


def display(model):
    # Face toward +Z. Viewed from F, turn the supplier's drawing CCW by 90 degrees.
    # COG band and flex point to the right. Pin 1 ends up toward USB.
    w, h = BOARDS[model]
    return w / 2 - 2.70, 23.0, 37.32, 31.80, 1.1


def fh12():
    # CL0586-0521-0-55, EDC3-150229-1 sheets 1,3,5. FPC enters from +Y.
    pads = [Pad(i + 1, (i - 11.5) * 0.5, -3.45, 0.30, 1.30) for i in range(24)]
    pads.extend(Pad(25 + i, s * 7.65, -0.2, 1.8, 2.2) for i, s in enumerate((-1, 1)))
    return (16.1, 5.6, 2.2), pads


def apfa():
    # Kingbright APFA2507LQBDSEEZGKC Rev V.9B p1, lens points -Y, rear at +.5.
    # Reference is package centre; solder pattern is based on its .50-deep substrate.
    return (2.5, 1.0, 0.7), [
        Pad(1, -1.325, 0.25, 0.85, 0.90),
        Pad(2, -0.425, 0.60, 0.4, 0.5),
        Pad(3, 0.425, 0.60, 0.4, 0.5),
        Pad(4, 1.325, 0.25, 0.85, 0.90),
    ]


def dgs():
    pads = [Pad(i + 1, -2.2, (i - 2) * 0.5, 1.45, 0.3) for i in range(5)]
    pads.extend(Pad(i + 6, 2.2, (2 - i) * 0.5, 1.45, 0.3) for i in range(5))
    return (3.1, 3.1, 1.1), pads


def component_map(model):
    w, h = BOARDS[model]
    m = w / 2
    d = c2.component_map(model[:-1])

    def move(ref, x, y, rot=None, side=None):
        p = d[ref]
        p.x, p.y = round(x, 4), round(y, 4)
        if rot is not None:
            p.rot = rot % 360
        if side is not None:
            p.side = side

    def delta(refs, x, y):
        for r in refs.split():
            move(r, d[r].x + x, d[r].y + y)

    def add(ref, val, mpn, pkg, geometry, x, y, nets, names=(), rot=0, side=0, note=""):
        p = Part(
            ref,
            val,
            mpn,
            pkg,
            group,
            round(x, 4),
            round(y, 4),
            *geometry,
            side=side,
            rot=rot,
            note=note,
        )
        p.connect(nets, names)
        assert ref not in d, ref
        d[ref] = p
        return p

    def resistor(ref, code, x, y, nets, rot=0, side=0, pkg="0603"):
        add(
            ref,
            code + " 1%",
            f"Yageo RC{pkg}FR-07{code.upper()}L",
            "R_" + pkg,
            chip(pkg),
            x,
            y,
            nets,
            rot=rot,
            side=side,
        )

    def cap(ref, x, y, net, rot=0, side=0, volts=50, low="GND", value="1u"):
        pkg, part = {
            ("10u", 16): ("0805", "CL21B106KOQNNNE"),
            ("100n", 50): ("0603", "CL10B104KB8NNNC"),
            ("1u", 25): ("0603", "CL10B105KA8NNNC"),
            ("4u7", 25): ("0805", "CL21B475KAFNNNE"),
            ("1u", 50): ("0805", "CL21B105KBFNNNE"),
            ("4u7", 50): ("1206", "CL31B475KBHNNNE"),
        }[value, volts]
        add(
            ref,
            f"{value} {volts}V X7R",
            "Samsung " + part,
            "C_" + pkg,
            chip(pkg),
            x,
            y,
            [net, low],
            rot=rot,
            side=side,
        )

    for r in "J3 U8 C13 C14 C15 Q1 R16 R17 D13 J4".split():
        del d[r]
    for p in d.values():
        if (
            p.group in ("Power", "USB", "Indicators", "Thermal")
            or p.ref in "U10 C29 Q4 R41 R43 TP15".split()
        ):
            p.y = round(p.y + EXTRA, 4)

    # Move the battery sense tee and fuse together. The NTC current returns via J2.4.
    delta("U10 C29", -1.8, 0)
    delta("F2", -0.9, 0)
    delta("U9 L1 C26 C27 C28 R39 R40 C31 R44 R45 TP14 TP16", -0.9, 49.3 - d["U9"].y)
    origin = d["U4"].y
    for ref in "U4 C10 C11 R14 R15 C12".split():
        p = d[ref]
        move(ref, p.x, h / 2 + 1.2 - (p.y - origin), -p.rot, 1)
    d["R14"].part = "Yageo RC0603FR-0737K4L"
    d["R14"].value = "37k4 1%"
    d["R14"].note = "1.97 mA/channel nominal. Use D2 optical profile."
    for i in range(10):
        left = i < 5
        slot = 4 - i if left else i - 5
        y = round(12 + (h - 33) * slot / 4, 2)
        p = d[f"D{i+1}"]
        p.body, p.pads = apfa()
        p.part = "Kingbright APFA2507LQBDSEEZGKC"
        p.value, p.pkg = "EDGE RGB CA", "APFA2507"
        p.connect([f"L{i}B", "VLED", f"L{i}R", f"L{i}G"], ["K_BLUE", "A", "K_RED", "K_GREEN"])
        p.note = "Face lens outward. B face. End with rear dot is pin 1."
        move(p.ref, 1.0 if left else w - 1.0, y, 270 if left else 90, 1)
    # Keep both keys clear of the flex loop and the status windows.
    delta("SW1 SW2 R6 C4 D11 R7 C5 D12", 0, 14)
    move("R1", m + 12.8, 9.35)
    move("U13", m + 16.35, 9.8)
    move("C45", m + 16.8, 12.55, 0)
    move("R46", m + 12.8, 10.95)
    group = "Paper"
    add(
        "J3",
        "EPD 24P",
        "Hirose FH12-24S-0.5SH(55)",
        "FH12_24",
        fh12(),
        m + 12.1,
        22.95,
        [
            "",
            "GDR",
            "RESE",
            "",
            "VSH2",
            "",
            "",
            "GND",
            "EPD_BUSY",
            "EPD_RST",
            "EPD_DC",
            "EPD_CS",
            "EPD_CLK",
            "EPD_DIN",
            "EPD_V",
            "EPD_V",
            "GND",
            "EPD_CORE",
            "",
            "VSH1",
            "VGH",
            "VSL",
            "VGL",
            "VCOM",
            "GND",
            "GND",
        ],
        "NC GDR RESE NC VSH2 TSCL TSDA BS1 BUSY RES_N DC CS_N SCL SDA VDDIO VCI VSS VDD VPP VSH1 PREVGH VSL PREVGL VCOM MP1 MP2".split(),
        90,
        note="Bottom contact. GDEY0154D67 only. Contact 1 toward USB.",
    )
    for i in range(5):
        r = f"TP{i+1}"
        d[r].body, d[r].pads = line(1, 1.1, 1.1, 1.1, False, "circle")
        d[r].pkg = "TP_1_1"
        d[r].connect([["+3V3", "SWDIO", "GND", "SWDCLK", "RESET_N"][i]], ["TP"])
        move(r, w - 1.8, 7.3 + i * 2)
    # SSD1681 external booster. VPP, TSCL and TSDA are open. BS1 selects 4-wire SPI.
    # Si1308EDL, Vishay SC-70 3-lead pad drawing, round to 1 um. Drain faces board bottom.
    add(
        "Q5",
        "Si1308EDL",
        "Vishay Si1308EDL-T1-GE3",
        "SC70_3",
        (
            (1.4, 2.2, 1.1),
            [
                Pad(1, -0.895, -0.622, 0.648, 0.559),
                Pad(2, -0.895, 0.622, 0.648, 0.559),
                Pad(3, 0.895, 0, 0.648, 0.559),
            ],
        ),
        m + 6.6,
        31.4,
        ["GDR", "RESE", "EPD_SW"],
        ["G", "S", "D"],
        270,
    )
    resistor("R47", "1M", m + 9.55, 32.2, ["GDR", "GND"])
    # Cold pump charging gives R48 short pulses well above its average power.
    # Vishay 20115 p9, reflow footprint X=1.45, Y=.95, G=1.00.
    add(
        "R48",
        "2R2 1% 0.5W pulse",
        "Vishay CRCW08052R20FKEAHP",
        "CRCW0805_HP",
        ((2.0, 1.25, 0.6), [Pad(1, -0.975, 0, 0.95, 1.45), Pad(2, 0.975, 0, 0.95, 1.45)]),
        m + 3.6,
        30.5,
        ["RESE", "GND"],
        rot=180,
        note="Use HP pulse-rated part only. Critical current-sense impedance.",
    )
    add(
        "L2",
        "47uH 10%",
        "Bourns SRN5040TA-470K",
        "SRN5040",
        ((5.15, 5.15, 4.0), [Pad(1, -1.8, 0, 1.5, 4.2), Pad(2, 1.8, 0, 1.5, 4.2)]),
        m + 7.2,
        35.9,
        ["EPD_V", "EPD_SW"],
        rot=90,
    )
    cap("C32", m + 7.2, 39.6, "EPD_V", 0, volts=25, value="4u7")
    cap("C33", m + 2, 33.6, "EPD_SW", 180, low="PUMP", value="4u7")

    def schottky(num, x, y, k, a, rot=0):
        add(
            "D" + str(num),
            "1A 100V",
            "ST STPS1H100AF",
            "SMA_FLAT",
            ((5.60, 2.95, 1.1), [Pad(1, -2.16, 0, 1.2, 1.52), Pad(2, 2.16, 0, 1.2, 1.52)]),
            x,
            y,
            [k, a],
            ["K", "A"],
            rot,
        )

    schottky(21, m - 3.3, 32.5, "PUMP", "VGL", 180)
    schottky(22, m + 0.9, 37.7, "GND", "PUMP", 90)
    schottky(23, m + 12.9, 34.66, "VGH", "EPD_SW", 180)
    cap("C42", m - 5.4, 35.0, "VGL", value="100n", rot=180)
    cap("C43", m + 15.0, 37.1, "VGH", value="100n")
    resistor("R49", "2M2", m - 5.4, 36.6, ["VGL", "GND"], 180)
    resistor("R50", "2M2", m + 15.0, 38.7, ["VGH", "GND"])
    # Output capacitors sited under the FPC connector. B-side cut lengths are
    # checked after routing as well as continuity to the pin and to local ground.
    for i, net in enumerate(["VCOM", "VGL", "VSL", "VGH", "VSH1", "EPD_CORE", "EPD_V", "VSH2"]):
        cap(
            "C" + str(i + 34),
            m + 14.4,
            13 + 2.15 * i,
            net,
            0,
            1,
            25 if net in ("EPD_CORE", "EPD_V") else 50,
        )
    # Shorter SPI stubs. Pilot keeps the empirically adjustable 47 ohm terminations.
    delta("U7 C8 C9 R9 R10 R11 R12 R13", m - 0.4 - d["U7"].x, -1)
    move("R10", m + 9.4, 9.3)
    move("R11", m + 9.4, 10.9)
    move("R12", m + 3.3, 27.6, 0)
    move("R13", m - 1.0, 29.0, 180)
    move("U11", 7.6, 9)
    move("C30", 9.7, 10.25)
    move("R42", 5.4, 8.45)
    group = "Haptics"
    add(
        "U8",
        "DRV2605L",
        "TI DRV2605LDGSR",
        "DGS10",
        dgs(),
        8,
        63.4,
        ["VREG_H", "HAP_SCL", "HAP_SDA", "GND", "HAP_V", "", "HPLUS", "GND", "HMINUS", "HAP_V"],
        ["REG", "SCL", "SDA", "IN/TRIG", "EN", "VDD_OR_NC", "OUT+", "GND", "OUT-", "VDD"],
        side=1,
    )
    cap("C13", 3.65, 64.4, "VREG_H", 90, 1, 25)
    cap("C14", 12, 64.4, "HAP_V", 90, 1, 25)
    cap("C15", 14.1, 64.4, "HAP_V", 90, 1, 25, value="4u7")
    # TPS22917, active HIGH. CT is referenced to VIN. Hardware timer owns ON.
    # Power-cycle VDD and EN together, with both I2C pullups in that power domain.
    add(
        "U14",
        "TPS22917",
        "TI TPS22917DBVR",
        "DBV6",
        (
            (1.75, 3.05, 1.45),
            [Pad(i + 1, -1.3, (i - 1) * 0.95, 1.1, 0.60) for i in range(3)]
            + [Pad(i + 4, 1.3, (1 - i) * 0.95, 1.1, 0.60) for i in range(3)],
        ),
        12.8,
        56.9,
        ["+3V3", "GND", "HAPTIC", "HAP_CT", "HAP_V", "HAP_V"],
        ["VIN", "GND", "ON", "CT", "QOD", "VOUT"],
        rot=270,
        note="Active HIGH only. 1IAF. Do not substitute TPS22917L.",
    )
    cap("C46", 12.85, 53.25, "+3V3", 180, volts=16, value="10u")
    add(
        "C47",
        "180p 50V C0G",
        "Samsung CL10C181JB8NNNC",
        "C_0603",
        chip("0603"),
        10.0,
        57.4,
        ["HAP_CT", "+3V3"],
        rot=90,
        note="5% C0G. CT to VIN.",
    )
    resistor("R17", "100k", 9.75, 55.35, ["HAPTIC", "GND"], 180)
    # P1.02/P1.06 are standard drive and <=10 kHz. Only assign
    # slow status inputs there. The 100 kHz bus uses P0.07 and P1.09.
    for pin, net in ((17, "HAP_SDA"), (22, "HAP_SCL"), (38, "EPD_BUSY"), (42, "CHG_N")):
        d["U1"].pads[pin - 1].net = net
    resistor("R52", "2k2", 4.25, 59.3, ["HAP_SCL", "HAP_V"], 0, 1)
    resistor("R53", "2k2", 4.25, 60.8, ["HAP_SDA", "HAP_V"], 0, 1)
    add(
        "TP17",
        "HAP_V",
        "PCB test land",
        "TP_1_1",
        line(1, 1.1, 1.1, 1.1, False, "circle"),
        11.7,
        60.1,
        ["HAP_V"],
        ["TP"],
    )
    add(
        "J4",
        "LRA",
        "Precision Microdrives C08-00A",
        "LRA2",
        line(2, 2.54, 1.65, 2.25),
        9,
        68.0,
        ["HPLUS", "HMINUS"],
        ["RED+", "BLACK-"],
        note="Trim and solder paired leads. Neither lead is ground. Mount to carrier.",
    )
    return d
