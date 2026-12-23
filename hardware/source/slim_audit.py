"""Independent D2 population and polarity checks on a saved board.
Uses library-independent reference dimensions, looking from the component face.
"""
from dataclasses import replace
from math import isclose
from shapely import box
from verify import require, children, attr


def flex(b):
    b.place("J3", 90)
    require(b.mpn["J3"] == "Hirose FH12-24S-0.5SH(55)", "J3 contact family")
    b.require_nets(
        "J3",
        "NC GDR RESE NC VSH2 NC NC GND EPD_BUSY EPD_RST EPD_DC EPD_CS "
        "EPD_CLK EPD_DIN EPD_V EPD_V GND EPD_CORE NC VSH1 VGH VSL VGL VCOM GND GND",
    )
    # Hirose EDC3-150229-1 sheets 1, 3 and 5 with 24 ways. Body front at +2.8.
    for k in range(24):
        b.geometry("J3", k + 1, -2.8 - 1.3 / 2, 5.75 - k * 0.5, 1.30, 0.30)
    for k, s in enumerate([1, -1], 25):
        b.geometry("J3", k, -2.8 + 1.5 + 2.2 / 2, s * (13.5 + 17.1) / 4, 2.20, 1.80)
    x, y, _, _ = b.pos["J3"]
    # The folded tail approaches from +X and continues to the module edge.
    # After a 90 degree turn viewed from the display, pin 1 is at +Y.
    # Pin 24 is at -Y. The drawing's 9.6 measured to its edge is now
    # relative to the TOP of the glass, not the edge by pin 1.
    if b.rev == "E1":
        from daylight import display
    else:
        from slim import display

    gx, gy, gw, gh, _ = display(b.model)
    require(isclose(y, gy - gh / 2 + 9.6 + 12.50 / 2, abs_tol=1e-5), "tail centre mismatch")
    require(isclose(gx + gw / 2 - x, 3.86, abs_tol=1e-5), "FD2 nominal glass position")
    require(b.lands["J3.24"].y < b.lands["J3.1"].y, "flex reversed")
    free = box(x + 2.8, y - 7, b.w, y + 7)
    for p in b.lands.values():
        if p.side == "F" and p.ref != "J3":
            require(not free.intersects(p.outline()), ("flex obstructed", p.name()))


def active(b):
    # DRV2605L DGS0010A. B mounted, pin row order reverses in the F view.
    b.place("U8", 0, "B")
    require(b.mpn["U8"] == "TI DRV2605LDGSR", "U8 variant")
    b.require_nets(
        "U8",
        "VREG_H HAP_SCL "
        + ("HDATA_D" if b.rev == "E1" else "HAP_SDA")
        + " GND HAP_V NC HPLUS GND HMINUS HAP_V",
    )
    b.require_nets("C13", "VREG_H GND")
    b.require_nets("C14", "HAP_V GND")
    b.require_nets("C15", "HAP_V GND")
    back = b.rev == "E1"
    b.place("U14", 90 if back else 270, "B" if back else "F")
    require(b.mpn["U14"] == "TI TPS22917DBVR", "active high switch")
    b.require_nets("U14", "+3V3 GND HAPTIC HAP_CT HAP_V HAP_V")
    for k in range(3):
        b.geometry("U14", 1 + k, (1 - k) * 0.95, 1.3 if back else -1.3, 0.60, 1.10)
        b.geometry("U14", 6 - k, (1 - k) * 0.95, -1.3 if back else 1.3, 0.60, 1.10)
    for r, n in (("R52", "HAP_SCL"), ("R53", "HAP_SDA")):
        b.require_nets(r, n + " HAP_V")
        require(b.mpn[r] == "Yageo RC0603FR-072K2L", "switched I2C bias")
    b.require_nets("C46", "+3V3 GND")
    b.require_nets("C47", "HAP_CT +3V3")
    b.require_nets("TP17", "HAP_V")
    require(b.mpn["C46"] == "Samsung CL21B106KOQNNNE", "switch input decoupling")
    require(b.mpn["C47"] == "Samsung CL10C181JB8NNNC", "CT 180 pF 5% required")
    b.require_nets("R17", "HAPTIC GND")
    for k in range(5):
        b.geometry("U8", 1 + k, -2.2, 1.0 - 0.5 * k, 1.45, 0.3)
        b.geometry("U8", 10 - k, 2.2, 1.0 - 0.5 * k, 1.45, 0.3)
    # Si1308EDL pin 1 = gate. Sense resistor in source lead to GND.
    b.require_nets("Q5", "GDR RESE EPD_SW")
    b.place("Q5", 270)
    for i, s in enumerate((1, -1), 1):
        b.geometry("Q5", i, s * 0.622, -0.895, 0.559, 0.648)
    b.geometry("Q5", 3, 0, 0.895, 0.559, 0.648)
    b.place("R48", 180)
    for k, s in enumerate((1, -1), 1):
        b.geometry("R48", k, s * 0.975, 0, 0.95, 1.45)
    b.place("L2", 90)
    b.require_nets("L2", "EPD_V EPD_SW")
    b.geometry("L2", 1, 0, 1.8, 4.2, 1.5)
    b.geometry("L2", 2, 0, -1.8, 4.2, 1.5)
    for ref, mpn, nets in (
        ("R47", "Yageo RC0603FR-071ML", "GDR GND"),
        ("R48", "Vishay CRCW08052R20FKEAHP", "RESE GND"),
        ("R49", "Yageo RC0603FR-072M2L", "VGL GND"),
        ("R50", "Yageo RC0603FR-072M2L", "VGH GND"),
        ("R14", "Yageo RC0603FR-0737K4L", "IREF GND"),
        ("C32", "Samsung CL21B475KAFNNNE", "EPD_V GND"),
        ("C33", "Samsung CL31B475KBHNNNE", "EPD_SW PUMP"),
        ("L2", "Bourns SRN5040TA-470K", "EPD_V EPD_SW"),
        ("Q5", "Vishay Si1308EDL-T1-GE3", "GDR RESE EPD_SW"),
        ("J4", "Precision Microdrives C08-00A", "HPLUS HMINUS"),
    ):
        require(b.mpn[ref] == mpn, (ref, b.mpn[ref]))
        b.require_nets(ref, nets)
    for ref, nets, dx, dy in (
        ("D21", "PUMP VGL", 2.16, 0),
        ("D22", "GND PUMP", 0, 2.16),
        ("D23", "VGH EPD_SW", 2.16, 0),
    ):
        require(b.mpn[ref] == "ST STPS1H100AF", ref + " type")
        b.require_nets(ref, nets)
        require(b.lands[ref + ".1"].function == "K", ref + " cathode")
        for k, s in enumerate((1, -1), 1):
            b.geometry(ref, k, s * dx, s * dy, 1.2 if dx else 1.52, 1.52 if dx else 1.2)
    for k, net in enumerate("VCOM VGL VSL VGH VSH1 EPD_CORE EPD_V VSH2 VGL VGH".split(), 34):
        ref = "C" + str(k)
        b.require_nets(ref, net + " GND")
        mpn = (
            "CL10B104KB8NNNC"
            if k >= 42
            else "CL10B105KA8NNNC"
            if k in (39, 40)
            else "CL21B105KBFNNNE"
        )
        require(b.mpn[ref] == "Samsung " + mpn, ref + " capacitor rating")
    for i in range(10):
        ref = f"D{i+1}"
        require(b.mpn[ref] == "Kingbright APFA2507LQBDSEEZGKC", ref + " optics")
        b.require_nets(ref, f"L{i}B VLED L{i}R L{i}G")
        # Lens normal points west in F view on the left edge, east on the right.
        left = i < 5
        b.place(ref, 270 if left else 90, "B")
        sign = 1 if left else -1
        x, y, _, _ = b.pos[ref]
        require(abs((x if left else b.w - x) - 1.0) < 0.001, "outboard distance")
        for n, v in enumerate((-1.325, -0.425, 0.425, 1.325), 1):
            wide = n in (1, 4)
            b.geometry(
                ref,
                n,
                sign * (0.25 if wide else 0.6),
                sign * v,
                0.90 if wide else 0.50,
                0.85 if wide else 0.4,
            )
        # No other B lands on the outward side of the emitters.
        out = box(x - 0.50 if left else x + 0.50, y - 1.3, 0 if left else b.w, y + 1.3)
        for p in b.lands.values():
            if p.side == "B" and p.ref != ref:
                require(not p.outline().intersects(out), ("LED blocked", p.name()))
    for t in children(b.tree, "segment"):
        if attr(t, "net") in ("HPLUS", "HMINUS"):
            require(float(attr(t, "width")) >= 0.30, "driver leg clearance")
        if attr(t, "net") in ("EPD_SCK", "EPD_CLK", "GDR", "RESE", "EPD_SW", "PUMP"):
            require(attr(t, "layer") == "F.Cu", "primary clock or power loop changed layer")


def mutations(b, reject, stencil):
    for fn, key, values in (
        (flex, "J3.24", {"net": "NC"}),
        (flex, "J3.23", {"net": "VGH"}),
        (flex, "J3.1", {"y": b.lands["J3.24"].y}),
        (active, "D21.1", {"function": "A"}),
        (active, "D22.1", {"net": "VGL"}),
        (active, "C33.2", {"net": "GND"}),
        (active, "Q5.2", {"net": "GND"}),
        (active, "U8.4", {"net": "HAPTIC"}),
        (active, "U8.3", {"net": "SDA"}),
        (active, "U8.5", {"net": "HAPTIC"}),
        (active, "U8.10", {"net": "+3V3"}),
        (active, "R52.2", {"net": "+3V3"}),
        (active, "R53.2", {"net": "+3V3"}),
        (active, "C47.2", {"net": "GND"}),
        (active, "U14.5", {"net": "NC"}),
        (active, "U14.3", {"net": "GND"}),
        (active, "J4.2", {"net": "GND"}),
        (active, "D6.1", {"net": "L5R"}),
        (active, "D5.2", {"x": 1.30}),
    ):
        reject(fn, b.lands, key, replace(b.lands[key], **values))
    reject(active, b.mpn, "U14", "TI TPS22917LDBVR")
    reject(active, b.mpn, "C47", b.mpn["C32"])
    reject(active, b.mpn, "R48", b.mpn["R47"])
    reject(active, b.mpn, "R48", "Vishay CRCW08052R20FKEA")
    reject(active, b.mpn, "L2", b.mpn["L1"])
    j = next(i for i, p in enumerate(b.paste) if p.ref == "J3" and not p.pin)
    reject(stencil, b.paste, j, replace(b.paste[j], h=0.30))
