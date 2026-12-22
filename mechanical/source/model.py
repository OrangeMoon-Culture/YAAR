"""FA1 modular frame, retaining cams, carrier and optional e-paper back."""
from form import *
from math import pi, sin, cos


def pcb(u):
    b, a, h = u.b, u.a, u.h
    holes = []
    for p in b.holes:
        x, y = p.x - a, p.y
        w, d = p.dr
        if w == d:
            holes.append(rod(x, y, w, -2, 0.3))
        else:
            holes.append(box(x, y, w, d, -2, 0.3, w / 2 - 0.001))
    u.add("PCB", "board", "pcb", remove(block(-a, a, 0, h, -1.20, 0, 3), *holes))
    for ref, c in u.refs.items():
        if ref.startswith("TP") or ref == "J4":
            continue
        x, y, rot, side = b.pos[ref]
        x -= a
        y += {"J2": -0.45, "J3": 0.45}.get(ref, 0)
        w, d, t = c.body
        if rot % 180:
            w, d = d, w
        z0, z1 = (0.0, t) if side == "F" else (-1.2 - t, -1.2)
        mat = "ic"
        if ref[0] == "C":
            mat = "tape"
        if ref[0] == "F":
            mat = "coating"
        if ref[0] == "J":
            mat = "jst"
        if side == "B":
            mat = "light"
        if ref in ("L1", "U1", "J1"):
            mat = "metal"
        geometry = box(x, y, w, d, z0, z1, min(0.12, w / 6, d / 6))
        if ref == "J1":
            # Connector metal extends 0.575 beyond the PCB. Recess modelled for visual checks.
            geometry = remove(geometry, box(x, h - 0.8, 8.32, 3.5, 0.42, 2.99, 0.48))
        elif ref.startswith("SW"):
            # EVQP7A. PCB datum to knob = (0.62 + 1.48) nominal.
            xx = abs(x)
            housing = box(xx + 0.03, y, 2.90, 3.50, 0, 1.35, 0.12)
            tip = block(xx + 1.35, xx + 2.10, y - 0.85, y + 0.85, 0.10, 1.20, 0.10)
            geometry = mirrored(x, join(housing, tip))
        u.add(ref, "board", mat, geometry)
    # Separate compound of visible pad markers, suppressed in mechanical checks.
    pads = []
    for p in b.lands.values():
        x = p.x - a
        z0, z1 = (-1.209, -1.20) if p.side == "B" else (0, 0.009)
        if p.shape == "circle":
            q = rod(x, p.y, p.w, z0, z1)
        elif p.dr:
            q = remove(
                box(x, p.y, p.w, p.h, z0, z1, 0.48), box(x, p.y, *p.dr, z0 - 0.1, z1 + 0.1, 0.299)
            )
        else:
            q = box(x, p.y, p.w, p.h, z0, z1)
        pads.append(q)
    u.add("Lands", "graphics", "gold", many(pads))
    marks = []
    for k in range(1, 11):
        p = b.lands[f"D{k}.1"]
        marks.append(rod(p.x - a, p.y, 0.38, -3.325, -3.30))
    u.add("PinOne", "graphics", "marker", many(marks))
    for i, (x, y) in enumerate(u.seats):
        u.add(
            f"BoardFix{i+1}",
            "mount",
            "screw",
            screw(x, y, 1.6, -getattr(u, "board_screw", 4), 0, 3.3, 1.18),
        )
    for r, n in [("J2", 4), ("J3", 8)]:
        x, y = b.pos[r][:2]
        x -= a
        y0, y1 = (y - 4.45, y - 2.70) if r == "J2" else (y + 2.70, y + 4.45)
        u.add(
            f"{r}Mate",
            "loom",
            "jst",
            block(x - (n + 1) / 2, x + (n + 1) / 2, y0, y1, 0.15, 2.95, 0.12),
        )


def card_case(u):
    a, h = u.a, u.h
    part = remove(
        u.outside(-11.85, 0),
        u.tab(-14, 0.2),
        block(-a - 0.68, a + 0.68, -0.68, h + 0.68, -3.95, 0.15, 2.25),
        block(-a - 0.78, a + 0.78, -0.75, h + 0.75, -12.5, -4.95, 0.75),
        *u.keys(),
        *u.plugs(),
    )
    # Optical holes are sealed under a replaceable translucent sheet.
    windows = []
    for i in [*range(1, 11), 17, 18, 19, 20]:
        x, y = u.b.pos[f"D{i}"][:2]
        windows.append(rod(x - a, y, 4.6 if i <= 10 else 2.55, -5.6, -3.50))
    part = remove(part, *windows)
    # Bosses, cover lip, upper stop, latch spindles. Hanger load stays on chassis.
    feet = [rod(x, y, 4.05, -3.96, -1.20) for x, y in u.seats]
    lip = remove(
        block(-a - 3.3, a + 3.3, h + 1.15, h + 5.95, -14.85, -11.75, 1.5),
        block(-a - 2.30, a + 2.30, h + 0.1, h + 3.76, -13.56, -11.55, 0.5),
    )
    # Release space for the clear tongue; cut open at its two corners.
    stop = box(0, -3.48, 23, 1.15, -13.62, -11.73, 0.35)
    rails = [
        box(s * (a + 2.93), y, 1.28, 15, -13.30, -11.55, 0.56)
        for s in (-1, 1)
        for y in (10.5, h / 2, h - 10.5)
    ]
    part = join(
        part, lip, stop, *rails, *feet, *[rod(x, y, 4.64, -13.35, -11.75) for x, y in u.clips]
    )
    u.blanks["Frame"] = remove(
        part,
        *[rod(x, y, 1.25, -5.20, 0.2) for x, y in u.seats],
        *[rod(x, y, 1.60, -5.10, 0.2) for x, y in u.fix],
        *[rod(x, y, 1.60, -14.55, -7.35) for x, y in u.clips],
    )
    part = remove(
        part,
        *[rod(x, y, 1.6, -5.20, 0.2) for x, y in u.seats],
        *[rod(x, y, 2, -5.10, 0.2) for x, y in u.fix],
        *[rod(x, y, 2, -14.55, -7.35) for x, y in u.clips],
    )
    u.add("Frame", "shell", "nylon", part, "PA12")
    keycaps(u)
    latch_and_stack(u)


def keycaps(u):
    a = u.a
    # Flexible caps are trapped in a rabbet between the shell and carrier.
    for j, s in enumerate([-1, 1]):
        head = block(a + 2.26, a + 3.21, 17.7, 25.3, -1.16, 2.56, 0.18)
        stem = block(a + 0.72, a + 5.8, 19.15, 23.85, -0.20, 1.60, 0.36)
        body = join(head, stem)
        # One raised tactile rib on the wearer-facing left key, two on the right.
        ribs = [
            block(a + 5.65, a + 6.16, y - 0.46, y + 0.46, 0.02, 1.38, 0.23)
            for y in ([21.5] if s > 0 else [20.6, 22.4])
        ]
        u.add(f"Key{2-j}", "keys", "button", mirrored(s, join(body, *ribs)), "TPU")


def latch_and_stack(u):
    a, h = u.a, u.h
    for i, (x, y) in enumerate(u.clips):
        # M2 pivot, one washer (retention friction), short cam tail over clear cover.
        cam = remove(
            block(x - 2.54, x + 2.54, y - 2.54, y + 7.40, -15.0, -13.35, 2.5),
            rod(x, y, 2.40, -16.1, -13.1),
        )
        u.add(f"Cam{i+1}", "latch", "cap", cam, "PA12")
        u.add(f"Washer{i+1}", "mount", "coating", tube(x, y, 4.1, 2.2, -15.30, -15))
        u.add(f"Pivot{i+1}", "mount", "screw", screw(x, y, 2, -15.30, -8.30, 3.9, 1.18, True))
    # Partitions leave 6.40 total for the pass, liner, backing, film and float.
    u.add(
        "Diffuser",
        "optics",
        "guide",
        box(0, h / 2, u.w + 0.8, h + 0.8, -5.45, -4.95, 0.7),
        "PC sheet",
        0.76,
    )
    u.add(
        "Spacer",
        "optics",
        "tp",
        remove(
            box(0, h / 2, u.w + 0.55, h + 0.55, -6.45, -5.45, 0.70),
            box(0, h / 2, u.w - 4, h - 4, -6.6, -5.2, 1.35),
        ),
        "PET sheet",
    )
    u.add(
        "Inlay", "insert", "tape", box(0, h / 2, u.w - 0.1, h - 0.1, -6.60, -6.45, 0.4), "template"
    )
    u.add("Pass", "insert", "card", box(0, h / 2, u.w, h, -11.60, -6.60, 0.42), "reference")
    u.add(
        "Cover",
        "window",
        "glass",
        block(-a - 1.84, a + 1.84, -2.45, h + 3.25, -13.05, -11.85, 0.95),
        "PC sheet",
        0.18,
    )


def carrier(u):
    a, h = u.a, u.h
    part = remove(
        block(-u.ext, u.ext, -3.5, u.bottom, 0, 12.8, 4.8),
        block(-a - 0.68, a + 0.68, -0.68, h + 0.68, -0.2, 13, 2.25),
        *u.keys(),
        *u.plugs(),
    )
    part = deck_parts(u, part)
    case_back(u, part)


def deck_parts(u, part):
    a, h = u.a, u.h
    # Reinforced shelf under the sealed pack. The front frame receives the screws,
    # so neither clamping pressure nor the fasteners pass through the cell envelope.
    deck = block(-a - 0.88, a + 0.88, h - 32.55, h - 0.85, 4.05, 5.05, 1.0)
    rim = remove(
        block(-a - 0.88, a + 0.88, h - 32.55, h - 1.55, 5, 12.80, 1.1),
        block(-23.15, 23.15, h - 31.25, h - 2.75, 4.8, 13, 0.9),
        box(-16.85, h - 31.9, 8.1, 3.6, 5.40, 13, 0.5),
    )
    anchors = []
    for x, y in u.panel:
        foot = rod(x, y, 4.80, 4.0, 7.70)
        arm = mirrored(x, block(abs(x), a + 1.15, y - 2, y + 2, 5.6, 7.70, 0.48))
        anchors.extend([foot, arm])
    # Keep the ERM on the carrier, never tether the service cover by its leads.
    # One rounded shelf fills out to the wall and is supported by the bottom rim.
    mx, my = u.mx, h - 38.40
    ledge = join(
        rod(mx, my, 10.94, 6.94, 8.95),
        block(mx, a + 1.2, my - 4.40, my + 4.4, 6.94, 8.95),
        block(mx - 4.15, mx + 4.15, my, h - 32.24, 6.94, 8.95),
    )
    if u.model == "AK50":
        ledge = join(ledge, block(mx - 1.50, a + 1.2, my - 6.45, my - 2.5, 6.94, 8.95))
    return join(part, deck, rim, ledge, *anchors)


def case_back(u, part):
    u.blanks["Carrier"] = remove(
        part,
        *u.plugs(),
        *[rod(x, y, 1.60, -0.15, 8.2) for x, y in u.panel],
        *[rod(x, y, 2.48, -0.15, 13.1) for x, y in u.fix],
    )
    part = remove(
        part,
        *u.plugs(),
        *[rod(x, y, 2, -0.15, 8.2) for x, y in u.panel],
        *[rod(x, y, 2.48, -0.15, 13.1) for x, y in u.fix],
    )
    u.add("Carrier", "support", "lid", part, "PA12")
    lid = remove(
        block(-u.ext, u.ext, -3.5, u.bottom, 12.80, 14.53, 4.8),
        box(0, 36.8 + u.dy, 30.4, 31.6, 12.7, 14.7, 1.0),
        box(0, 36.8 + u.dy, 34.35, 35.6, 13.68, 14.7, 1.15),
        *[rod(x, y, 2.48, 12.5, 14.7) for x, y in u.fix],
    )
    u.add("Back", "rear", "lid", lid, "PA12")
    u.add(
        "ScreenLens",
        "rear",
        "glass",
        box(0, 36.8 + u.dy, 33.95, 35.2, 13.83, 14.58, 1.05),
        "PC sheet",
        0.12,
    )
    for j, (x, y) in enumerate(u.fix):
        u.add(f"CaseFix{j+1}", "fastener", "screw", screw(x, y, 2, -3.47, 14.53, 3.90, 1.45))


def display(u):
    # Original PH receptacle points down and the factory FPC folds over the north edge.
    pcb = remove(
        box(0, 34 + u.dy, 33, 48, 7.70, 9.3, 1.5),
        box(0, 10.55 + u.dy, 16.50, 1.90, 7.6, 9.4),
        *[rod(x, y, 2.84, 7.50, 9.55) for x, y in u.panel],
    )
    u.add("ModulePCB", "display", "epd", pcb)
    for j, (x, y) in enumerate(u.panel):
        u.add(f"ModuleFix{j+1}", "display", "screw", screw(x, y, 2, 4.30, 9.30, 3.9, 1.42))
    u.add("Glass", "display", "black", box(0, 34 + u.dy, 31.80, 37.32, 9.3, 10.88, 0.18))
    u.add("Active", "display", "screen", box(0, 36.76 + u.dy, 27.6, 27.6, 10.88, 10.90))
    u.add(
        "Fold",
        "display",
        "tape",
        join(
            box(0, 12.10 + u.dy, 11.20, 6.48, 9.5, 10.41, 0.38),
            box(0, 9.72 + u.dy, 11.20, 1.74, 6.1, 10.35, 0.70),
            box(0, 12.10 + u.dy, 11.20, 6.48, 6.1, 7.7, 0.60),
        ),
    )
    # Bounding volumes, not a reverse-engineered driver circuit.
    u.add("ModuleParts", "display", "ic", box(0, 33 + u.dy, 21.6, 31.6, 4.25, 7.7, 0.7))
    u.add("PH8", "display", "jst", block(-10.28, 10.28, 50.7 + u.dy, 58.0 + u.dy, 2.40, 7.7, 0.35))
    u.add("PH8Mate", "loom", "jst", box(0, 59.85 + u.dy, 17.80, 3.70, 2.62, 7.22, 0.25))


def pack(u):
    h = u.h
    u.add("PackPad", "power", "guide", box(0, h - 17.0, 42, 24, 5.05, 5.30, 1))
    u.add("PackMax", "power", "cell", box(0, h - 17.00, 45, 27, 5.30, 11.50, 0.80))
    # Includes motor adhesive allowance, connect the two insulated leads before closing.
    u.add("Motor", "haptic", "metal", rod(u.mx, h - 38.40, 10.40, 8.95, 12.19))


def harnesses(u):
    a, h = u.a, u.h
    j2 = 7.8 - a
    j4 = a - 9
    # The battery takes a return bend above the left lower mounting arm.
    # Route the bend north of the arm, not through its support column.
    xx = -19.8
    yy = h - 48.6
    start = (j2, h - 38.45, 1.7)
    low = (xx, yy, 1.7)
    top = (xx, yy, 9.5)
    swept(
        u,
        "PackHarness",
        "lead",
        1.1,
        [
            (start, (j2, h - 42.1, 1.7), (xx, yy + 3.65, 1.7), low),
            (low, (xx, yy - 3.9, 5.6), top),
            (top, (xx, yy + 7.5, 9.5), (-17, h - 36, 9.5), (-17, h - 30.5, 9.5)),
        ],
    )
    screen_loom(u)
    # Keep the motor tails outboard of the display bundle, retaining their service loop.
    x = u.mx + 3.4
    y = h - 46.7
    neck = (x, h - 43, 1.45)
    rise = (x, y, 1.45)
    turn = (x, y, 10.54)
    end = (u.mx + 2.6, h - 38.40 - 2.6 * 3**0.5, 10.54)
    swept(
        u,
        "MotorLeads",
        "black",
        0.68,
        [
            ((j4, h - 38.10, 1.45), (j4 + 3.95, h - 38.1, 1.45), (x, h - 39.6, 1.45), neck),
            (neck, rise),
            (rise, (x, y - 4.545, 5.995), turn),
            (turn, (x, y + 1.3, 10.54), (end[0] + 0.65, end[1] - 0.65 * 3**0.5, 10.54), end),
        ],
    )


def make(model, wires=True):
    u = Set(model)
    pcb(u)
    card_case(u)
    carrier(u)
    display(u)
    pack(u)
    if wires:
        harnesses(u)
    return u


def screen_loom(u, lift=0):
    """Routing study with the display connector lifted for mating on EF47."""
    if hasattr(u, "route_screen"):
        return u.route_screen(lift)
    j3 = u.a - 10
    sy = 64 + u.dy
    u.add(
        "ScreenFan",
        "loom",
        "cable",
        block(-8.4, 11.65, sy - 2.30, sy + 2.90, 3.35 + lift, 6.45 + lift, 0.28),
    )
    neck = (18.7, sy - 7.1, 3.4 + lift * 0.35)
    elbow = (18.7, 50, 2.0)
    swept(
        u,
        "ScreenHarness",
        "cable",
        1.35,
        [
            ((11.65, sy, 4.9 + lift), (15.65, sy, 4.9 + lift), (18.7, sy - 2.5, neck[-1]), neck),
            (neck, (18.7, sy - 9.3 - 0.18 * lift, neck[-1]), (18.7, 52 + 0.32 * lift, 2.0), elbow),
            (elbow, (18.7, 44.7, 2.0), (j3, 42.75, 1.63), (j3, 37.45, 1.63)),
        ],
    )
