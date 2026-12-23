"""Single-page D2 schematic. Dimensions are multiples of 50 mil."""


def groups(rev="D2"):
    pos = {}
    boxes = []

    def area(col, y, h, name, note):
        nonlocal x
        x = 17 + 158 * col
        boxes.append((x, y, 152, h, name, note))

    def at(ref, u, v):
        assert ref not in pos, ref
        pos[ref] = (x + u, v)

    def row(refs, u, v, dx, dy, n=2):
        for i, r in enumerate(refs.split()):
            at(r, u + i % n * dx, v + i // n * dy)

    x = 0
    area(0, 36, 117, "01   Radio & SWD", "LFRC   /   3V3   /   RF edge at the top")
    at("U1", 37, 92)
    at("U13", 37, 139)
    row("C1 C2 R1 R2 R3 R4 R5 C3 TP6 TP1 TP2 TP3 TP4 TP5 C45", 94, 58, 36, 12)
    area(0, 159, 85, "02   Motion & controls", "LIS2DW12   0x19  /  INT1   /   active-low keys")
    at("U6", 37, 189)
    at("SW1", 37, 212)
    at("SW2", 37, 232)
    row("R6 C4 R7 C5 D11 D12 C6 C7 R8", 94, 180, 36, 13)
    area(0, 250, 73, "03   Battery telemetry", "MAX17048   0x36   /   cross-check via ADC")
    at("U10", 37, 282)
    at("Q4", 37, 306)
    row("C29 R41 R43 TP15", 94, 277, 36, 25)
    area(0, 329, 79, "04   Time base", "RV-3032-C7  0x51   /   no backup cell")
    at("U11", 37, 362)
    row("R42 C30", 94, 362, 36, 12)

    area(1, 36, 91, "05   USB-C sink", "Power only   /   Rd on both CC   /   no PD")
    at("J1", 36, 82)
    row("F1 D14 D15 D16 R31 R32 R33 R34 C24 C25 TP13", 94, 58, 36, 12)
    area(1, 133, 131, "06   Power path", "1S 4.20 V   /   protected pack   /   two NTCs")
    at("U2", 36, 171)
    at("U3", 36, 209)
    at("J2", 36, 241)
    row("F2 C16 C17 C18 C19 R18 R19 R20 R21 R22 R23 R24 C20 C21 TP7 TP8 TP9", 94, 152, 36, 13)
    area(1, 270, 138, "07   Charge interlock", "Thermal and undervoltage inhibit")
    at("U5", 36, 301)
    at("U12", 36, 326)
    at("Q2", 36, 349)
    at("Q3", 36, 371)
    row("R25 R26 R27 R28 R29 R30 C22 C23 TP10 TP11 TP12 C44 R51", 94, 299, 36, 14)

    area(2, 36, 96, "08   Panel isolation", "Switchable from 3V3   /   SPI mode 0")
    at("U7", 38, 77)
    row("C8 C9 R9 R10 R11 R12 R13", 94, 60, 36, 17)
    area(2, 138, 135, "09   Raw e-paper", "GDEY0154D67   /   24-pin   /   bottom contact")
    at("J3", 38, 199)
    row("C34 C35 C36 C37 C38 C39 C40 C41", 94, 172, 36, 21)
    area(2, 279, 129, "10   Panel converter", "SSD1681   /   GDR   /   RESE 2.2 ohm")
    at("Q5", 38, 320)
    row("L2 C32 C33 D21 D22 D23 C42 C43 R47 R48 R49 R50", 94, 302, 36, 15)
    area(3, 36, 147, "11   Edge lighting", "LP5030   0x30   /   10 RGB common anodes")
    at("U4", 38, 95)
    row("D5 D6 D4 D7 D3 D8 D2 D9 D1 D10", 94, 59, 36, 19)
    row("R14 R15 C10 C11 C12", 24, 158, 51, 13, 3)
    area(3, 189, 92, "12   LED rail", "4.90 V   /   0.50 A in   /   monitor PG")
    at("U9", 38, 225)
    row("L1 C26 C27 C28 R39 R40 R44 C31 R45 R46", 94, 209, 36, 15)
    row("TP14 TP16", 22, 255, 34, 10)
    area(3, 287, 62, "13   Resonant haptics", "DRV2605L   0x5A   /   differential output")
    at("U8", 38, 310)
    at("U14", 38, 336)
    row("C13 C14 C15 R17 J4 R52 R53 C46 C47 TP17", 94, 302, 36, 10)
    area(3, 355, 53, "14   State indicators", "Active low   /   power, link, state, alert")
    row("R35 R36 R37 R38 D17 D18 D19 D20", 21, 374, 36, 14, 4)
    if rev == "E1":
        area(2, 414, 39, "15   Ambient light", "VEML7700-TR   /   I2C 0x10   /   side view")
        at("U15", 38, 437)
        at("C48", 114, 437)
        area(1, 414, 39, "16   Bus damping", "Bidirectional data   /   source clock")
        row("R54 R55 R56 R57 R58 R59 R60 R61 R62 R63", 17, 430, 30, 13, 5)
    # Lower right of the A1 worksheet is occupied by the KiCad title block.
    assert all(x + w < 565 or y + h < 430 for x, y, w, h, *_ in boxes)
    return boxes, pos


def header(model, t):
    day = model.endswith("E")
    t(17, 16, "YAAR     /     " + model + ("    E1" if day else "    D2"), 4.2, True)
    t(
        122,
        16,
        "PERSONAL   ENCOUNTER   BADGE      •      SIDE LIGHTS    /    INTEGRATED DISPLAY    /    LRA",
        2.4,
    )
    t(491, 16, "ENGINEERING   PROTOTYPE     /     VALIDATE ON BENCH", 1.8, True)
    for i, z in enumerate(
        (
            "01     WEARER  &  TIME",
            "02     POWER  &  PROTECTION",
            "03     E-PAPER",
            "04     FEEDBACK",
        )
    ):
        t(17 + 158 * i, 29, z, 1.85, True)
    t(22, 390, "Set the RTC again after total power loss.", 1.36, True)
    t(180, 255, "J2    1 PACK+     2 TS     3 NTC2     4 GND   /   both sensors 10k, B3435", 1.33)
    t(180, 393, "Charge permission requires both independent temperature checks.", 1.39)
    t(339, 117, "Isolate all SPI and control lines before disconnecting the panel rail.", 1.35)
    t(
        339,
        255,
        "J3    Contact 1 toward USB   /   Leave VPP, TSCL, TSDA and both NC pins open.",
        1.35,
    )
    t(
        339,
        394,
        "Floating pump capacitor C33    /    Confirm both rail voltages and discharge before handling.",
        1.35,
    )
    t(
        17,
        421,
        "J4     C08-00A   •   Neither lead is a ground.   /   J2    Check polarity and sensor returns before attachment.",
        1.8,
        True,
    )
    t(
        17,
        435,
        "E1 only    /    J2 mates from the right. U15 faces the left edge.   /   See pins.csv and via_fill.csv."
        if day
        else "Do not fit C2 firmware, display module, ERM or optical components on D2.   /   See pins.csv and via_fill.csv.",
        1.8,
    )


def silk(model, d, w, h, txt, line):
    m = w / 2
    day = model.endswith("E")
    yield txt(m, 2.0, "RF   /   NO METAL", 0.9, "B")
    yield txt(m, 7.9, "Y A A R", 2.15, "B")
    yield txt(m, 11.4, f"{model}    /    " + ("E1" if day else "D2"), 1.1, "B")
    yield txt(m, h - 4.7, "5 V IN", 0.89, "B")
    yield txt(m, h - 15, "OPTICAL SIDE", 0.92, "B")
    for j, label in enumerate(("V", "D", "G", "C", "R")):
        yield txt(w - 3.55, 7.3 + j * 2, label)
    yield txt(2.7, 12.8, "RTC", 0.82)
    if day:
        yield txt(4.3, 15.5, "ALS")
        yield txt(5.5, 40.3, "RIGHT")
    else:
        yield txt(6.6, 32.6, "RIGHT")
    yield txt(w - 4.0, 40.2, "LEFT")
    if day:
        yield txt(m + 3.3, h - 27.4, "1+   T  T  -4", 0.8, "F", 90)
        yield txt(8.9, h - 28.2, "+  LRA  -")
        yield txt(8.5, h - 27.9, "HAP", 0.82, "B")
    else:
        yield txt(7.8, h - 39.1, "4   1S   1")
        yield txt(7.8, h - 37.5, "-   T2 T1   +")
        yield txt(8.9, 69.97, "+  LRA  -")
        yield txt(12.2, 61.48, "HAP")
    yield txt(m + 5, h - 44.5, "PROTECTED   1S", 1.20)
    yield txt(m + 5, h - 41.5, "4.20 V     /     2 NTC", 0.9)
    yield txt(m + 5, h - 37.8, model + ("    E1" if day else "    D2"), 1.3)
    yield txt(m + 18.1, 23.7, "GDEY0154D67", 0.84, "F", 90)
    yield txt(m + 15.9, 28.25, "1", 0.84)
    yield txt(m + 16.0, 17.8, "24", 0.84)
    for i in range(1, 11):
        p = d[f"D{i}"]
        s = 1 if p.x < m else -1
        # B-side pin 1 is on the -Y end for west-facing devices.
        y = p.y - s * 1.325
        yield line(p.x + s * 1.16, y, p.x + s * 1.57, y, 0.26, "B")
        yield txt(p.x + s * 2.75, p.y, f"{i-1:02}", 0.8, "B")
    for i in range(17, 21):
        c = d[f"D{i}"]
        yield line(c.x - 0.55, c.y + 1.57, c.x + 0.55, c.y + 1.57, 0.18, "B")
    for s, x in [("CHG", w - 9.5), ("B", w - 13), ("G", 13), ("A", 9.5)]:
        yield txt(x, h - 8.3, s, 0.8, "B")
    for i in range(21, 24):
        c = d["D" + str(i)]
        p = next(c.absolute())
        s = 1 if p.x > c.x else -1
        if s:
            yield line(p.x + 0.99 * s, p.y - 0.57, p.x + 0.99 * s, p.y - 0.04, 0.18)
        else:
            yield line(p.x - 0.64, p.y + 1.02, p.x + 0.64, p.y + 1.02, 0.18)
    c = d["L1"]
    yield line(c.x - 1.25, c.y + 2.42, c.x + 1.25, c.y + 2.42, 0.2)
    for ref, dx, dy in [
        ("U9", -1.85, -1.27),
        ("U10", -1.55, -1.22),
        ("U11", -1.42, -1.98),
        ("U4", -2.87, 3.15),
        ("U2", -1.85, -1.6),
        ("U1", -8.25, -5),
        ("U6", -1.42, -1.28),
        ("U12", -1.3, -1.77),
        ("U13", -1.3, -1.77),
        ("U3", -1.75, -1.72),
        ("U5", -1.85, -1.72),
        ("U8", -2.2, 1.72),
        ("U14", 1.88, -1.3),
        ("U7", -1.58, -1.31),
        ("Q5", 1.1, -1.58),
        *[(q, -1.25, -1.86) for q in ("Q2", "Q3", "Q4")],
    ]:
        c = d[ref]
        if day:
            if ref == "U10":
                dx, dy = 1.22, -1.55
            if ref in ("U14", "Q4"):
                dy = -dy
        yield line(
            c.x + dx - 0.13, c.y + dy, c.x + dx + 0.13, c.y + dy, 0.27, "B" if c.side else "F"
        )

    if day:
        p = d["U15"]
        yield line(0.93, p.y - 2.75, 1.37, p.y - 2.75, 0.22)


def optical(self):
    from drawing import BOLD, INK, MUTED, ACCENT, COPPER, WHITE, TEAL, require

    b = self.b
    self.title(67, "02", "D1 至 D10 侧发光共阳灯")
    for x, sign, name, ids in [(206, -1, "D6", range(6, 11)), (259, 1, "D1", range(1, 6))]:
        self.text(x, 78, "D%d - D%d" % (ids.start, ids.stop - 1), 9, TEAL, BOLD, "center")
        self.rect(x - 6, 83, 12, 35, INK, "", 0.65)
        self.rect(x + sign * 6 - 1.4, 88, 2.8, 25, COPPER, "", 0.35)
        for j in (94, 100, 106):
            self.rule(x + sign * 9, j, x + sign * 14, j, MUTED, 0.3)
            for d in (-1.6, 1.6):
                self.rule(x + sign * 12, j + d, x + sign * 14, j, MUTED, 0.3)
        for i, (fn, n) in enumerate(
            [("K_BLUE", "B"), ("A", "VLED"), ("K_RED", "R"), ("K_GREEN", "G")], 1
        ):
            for ref in ids:
                p = b.lands[f"D{ref}.{i}"]
                require(
                    p.function == fn
                    and (p.y - b.pos[f"D{ref}"][1]) * (i - 2.5) * sign > 0
                    and (b.w / 2 - p.x) * sign > 0,
                    ("Optical diagram", p.name()),
                )
            y = 100.5 + (i - 2.5) * sign * 8.5
            self.rect(
                x - sign * 1.35 - 3.2, y - 3.2, 6.4, 6.4, ACCENT if i == 1 else COPPER, "", 0.6
            )
            self.text(x - sign * 1.35, y, i, 9, WHITE if i == 1 else INK, BOLD, "center")
            self.text(
                x - sign * 8,
                y,
                n,
                9,
                ACCENT if i == 1 else INK,
                BOLD,
                "right" if sign == 1 else "left",
            )
    self.para(124, ["两列透镜均朝板外。图右列 1 脚在上，左列在下。", "1 脚为蓝色阴极，2 脚共阳。先核对料带方向。", "逐颗点亮蓝、红、绿，核对光窗和灯号。"])


def gauge(self):
    from drawing import BOLD, INK, MUTED, ACCENT, WHITE, TEAL, CN, PALE, SMOKE, require

    b = self.b
    self.text(12, 29, "A4 纵向，实际大小打印，关闭缩放。先量下方标尺，再将裸板与孔位对齐。", 9.2)
    for s, m, t in [("F", 57, "F   /   元件面"), ("B", 153, "B   /   发光面")]:
        self.text(m, 35, t, 10, TEAL, CN, "center")
        self.board(s, m, 107, 1, False)
    self.rule(12, 182, 62, 182, INK, 0.28)
    for j in range(11):
        x = 12 + j * 5
        self.rule(x, 182, x, 179 if j % 2 == 0 else 180.5, INK, 0.24)
    self.text(66, 180.6, "50 mm", 9, INK, BOLD)
    self.text(
        198,
        180.6,
        f"{b.w:g} x {b.h:g}   /   R3   /   4 x NPTH 2.10   /   t 1.20",
        9,
        INK,
        BOLD,
        "right",
    )
    self.rule(12, 187, 198, 187, INK, 0.32)
    self.text(12, 193, "线束与排线", 12, INK)
    self.text(198, 193, "F 面观察，USB-C 在下。先确认 1 脚和端子方向，再断电查线。", 9, MUTED, CN, "right")
    self.rect(12, 199, 186, 8, INK)
    self.text(15, 203, "J2    /    保护包    4P", 9, WHITE)
    self.text(80, 203, "J3    /    GDEY0154D67 裸屏    24P    下接触", 9, WHITE)
    for i, n in enumerate(["PACK+    保护包正极", "NTC1    充电温度探头", "NTC2    独立温度联锁", "PACK-    保护包负极"]):
        if b.rev == "E1":
            pin = b.lands[f"J2.{i+1}"]
            require(abs(pin.y - (b.h - 27.4 + 1.5 - i)) < 0.001, pin.name())
        y = 210.3 + i * 6.6
        if not i % 2:
            self.rect(12, y - 3.3, 62, 6.6, SMOKE)
        self.text(15, y, i + 1, 9, ACCENT if not i else TEAL, BOLD)
        self.text(22, y, n, 9, INK)
    self.rect(12, 235, 62, 26, PALE)
    self.para(
        240,
        [
            "J2 开口向右，1 脚在下。" if b.rev == "E1" else "J2 开口向上，1 脚在右。",
            "仅限单节双探头保护包。",
            "J4 接线性振子，两端都禁止接地。",
        ],
        15,
        8,
        8.6,
        INK,
    )
    for i in range(24):
        p = b.lands[f"J3.{i+1}"]
        require(abs(p.y - (28.7 - 0.5 * i)) < 0.001, p.name())
        x = 77 + (i // 8) * 40.3
        y = 210.3 + i % 8 * 6.6
        if not i % 2:
            self.rect(x, y - 3.3, 40.3, 6.6, SMOKE)
        self.text(x + 3, y, i + 1, 9, ACCENT if not i else TEAL, BOLD)
        self.text(
            x + 11,
            y,
            p.function + ("  /  NC" if p.net == "NC" and p.function != "NC" else ""),
            8.6,
            INK,
            BOLD,
            limit=29,
        )
    self.text(12, 267, "J3 从板右侧进线，触点朝向 PCB，1 脚靠近 USB 端。先插线并合锁，再按弯曲工装折回屏体。", 9, INK)
    self.text(12, 273, "禁插 C2 屏模块。接触裸屏升压区前，断开电源并测量各高压节点确认已放电。", 8.7, ACCENT)
    self.paper.showPage()
