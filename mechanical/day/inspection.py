"""Independent checks on the solids, clearance bodies and assembly operations."""
from housing import *
from trap import fitted as make
from fit import collisions, closed_envelope, no_hit, penetrates, LIMIT
from fold import check_fold
from shoes import tool_paths, toolset
from build_order import install
from sweep import lines, bounds_check
from access import service
from math import hypot


def holes(u):
    count = 0
    for pts, start, end, label, sign, allowance, skin, major, pilot in (
        (u.fix, 0, u.frame_bore, "BackFix", -1, 0.4, 0.84, 2, 1.60),
        (u.side_mount, 0, u.frame_bore, "CoinFix", -1, 0.4, 0.84, 2, 1.60),
        (u.seats, -1.2, u.board_bore, "BoardFix", -1, 0.3, 0.84, 1.6, 1.25),
        (u.clips, u.rim + 1.0, u.bore_end, "Pivot", 1, 0.4, 1.0, 2, 1.6),
    ):
        gap = 100
        for j, (x, y) in enumerate(pts, 1):
            b = u.items[f"{label}{j}"].limits
            tip = b[4 if sign < 0 else 5]
            no_hit(rod(x, y, pilot - 0.002, min(start, end), max(start, end)), u.blanks["Frame"])
            target = end + skin * sign
            test = rod(x, y, major, min(end, target), max(end, target))
            require(
                abs(penetrates(test, u.blanks["Frame"]) - test.Volume()) < 1e-4,
                (label, j, "blind floor"),
            )
            gap = min(gap, (end - tip) * sign - allowance)
            require((tip - start) * sign >= 1.70, "nominal engagement")
            count += 1
        u.add_gap(f"{label} pilot margin after {allowance:.2f} grip allowance", gap, 0.29)
    u.log.append(
        f"PASS {count} blind pilots with at least 0.84 nominal skin checked at major diameter."
    )


def mass(u):
    total = 0.0
    for process, density in [("PA12", 0.99), ("PC sheet", 1.20), ("PMMA section", 1.19)]:
        vol = (
            sum(
                u.blanks.get(i.name, i.shape).Volume()
                for i in u.items.values()
                if i.process == process
            )
            / 1000.0
        )
        total += vol * density
        u.log.append(
            f"  {process} {vol:.3f} cm^3 at assumed {density:.2f} g/cm^3 = {vol*density:.2f} g."
        )
    u.log.append(
        f"SUBTOTAL {total:.2f} g (3 materials only, dielectric counted as PC). Excludes paper, pass, PCB, display, pack, keys, adhesive, hardware and strap."
    )
    return total


def core(u):
    errs, n, pairs, close = collisions(u)
    require(not errs, errs)
    require(sum(k in u.refs for k in u.items) == 160 and len(u.refs) == 178, "component count")
    require(n + 2 == len(u.items) and n == (233 if u.daily else 239) + len(u.fix), ("inventory", n))
    u.log.append(
        f"PASS {n} physical envelopes incl. 160 SMT, {pairs} pairs, {close} narrow checks. No positive intersections."
    )
    dims = closed_envelope(u)
    expected = (u.w + 12.32, u.h + (15.8 if u.daily else 25.75), 16.36 if u.daily else 21.56)
    require(dims == expected, ("envelope", dims))
    u.log.append("SIZE %.2f x %.2f x %.2f mm over screw heads and keys." % dims)
    mass(u)
    b_count = f_count = 0
    near = {"C15", "C34", "C35", "C36", "C37", "C38", "C41", "C46", "Q4"}
    for key in u.refs:
        if key not in u.items:
            continue
        if u.position(key)[-1] == "B":
            minimum = 0.70 if key in near else 0.85
            solid = "Frame"
            b_count += 1
        else:
            minimum = {"U1": 0.60, "U15": 0.45}.get(key, 0.66)
            solid = "Carrier"
            f_count += 1
        actual = u[solid].distance(u[key])
        require(actual + 1e-5 >= minimum, (solid, key, actual, minimum))
    u.log.append(
        f"PASS {b_count} B components to bed (9 at >=0.70, rest >=0.85), {f_count} F to tray (U1 >=0.60, U15 >=0.45, rest >=0.66)."
    )
    rf = block(-13, 13, u.top, 6.5, -15.0, 15.0)
    no_hit(
        rf,
        *[
            p.shape
            for p in u.items.values()
            if p.section in ("display", "loom", "mount", "haptic", "cell") and p.name != "Carrier"
        ],
    )
    no_hit(block(-13, 13, u.top, 3.6, -15, 15), u["Carrier"])
    u.log.append(
        "PASS antenna metal exclusion 26 x 6.50 plus hanger extension, assuming nonmetallic inserts and strap."
    )
    x, y, w, h, t = u.pack
    dummy = box(x - u.a, y, w + 0.60, h + 0.60, 0.45, 0.45 + t + 0.80, 0.66)
    no_hit(dummy, u["Back"], u["Carrier"], u["HapticBracket"], u["Coin"])
    require(penetrates(dummy.translate((0, 0, 0.3)), u["Back"]) > LIMIT, "height control")
    for A, B, v in [
        ("Battery", "Back", 0.85),
        ("Battery", "Carrier", 0.75),
        ("HapticBracket", "Back", 0.73),
        ("Frame", "U14", 0.85),
        ("Glass", "Back", 0.84),
        ("Ribbon", "Back", 2.15),
        ("EPD", "ScreenLens", 2.0),
        ("Carrier", "U15", 0.44),
        ("Carrier", "L1", 1.2),
        ("Carrier", "L2", 0.6),
        ("L1", "Glass", 1.50),
    ]:
        u.add_gap(A + " to " + B, u[A].distance(u[B]), v)
    u.add_gap("Harness to lid", min(u[f"Pack{j}"].distance(u["Back"]) for j in range(1, 5)), 1.09)
    no_hit(box(u.apx, u.spy, 29.0, 29.0, 5.80, 10.0), u["Back"], u["LensBond"])
    no_hit(u["HapticBracket"].translate((0, 0, 0.70)), u["Back"])
    require(
        penetrates(u["HapticBracket"].translate((0, 0, 0.85)), u["Back"]) > LIMIT, "roof control"
    )
    u.log.append(
        "PASS 29 square visual field, pack +0.30 radial and +0.80 height, bracket +0.70. Tall controls rejected."
    )


def optics(u):
    a = u.a
    for i, (s, y) in enumerate(u.emitter, 1):
        d = u[f"D{i}"]
        g = u[f"Prism{i}"]
        require(abs(d.distance(g) - 0.95) < 1e-4, "inlet gap")
        out = mirrored(s, block(a + 1.80, a + 4.45, y - 2.20, y + 2.20, -13.0, u.guide.tip))
        enter = mirrored(s, block(a - 0.50, a + 0.45, y - 1.25, y + 1.25, -1.90, -1.20))
        no_hit(out, u["Frame"], u["Cover"])
        no_hit(enter, u["Frame"], u["PCB"], u["Key1"], u["Key2"])
        require(g.distance(u["Frame"]) >= 0.1299, (i, "guide rim"))
        require(penetrates(g.translate((s * 0.26, 0, 0)), u["Frame"]) > LIMIT, "shift control")
    for i in range(17, 21):
        x, y, _, _ = u.position(f"D{i}")
        ray = rod(x, y, 2.10, -13, -2.75)
        no_hit(ray, u["Frame"], u["Inlay"])
        if not u.daily:
            no_hit(ray, u["Pass"], u["SignalsBond1"], u["SignalsBond2"], u["Cover"])
        else:
            # 0.31 side slip plus a 0.25 radial registration error. Clear
            # cone about nominal PCB placement, not full-size aperture.
            for dx in (-0.31, 0.31):
                for dy in (-0.31, 0.31):
                    no_hit(
                        rod(x, y, 1.22, -6.0, -4.0),
                        u["Inlay"].translate((dx + (0.25 if dx > 0 else -0.25), dy, 0)),
                    )
            require(
                penetrates(rod(x, y, 1.22, -6.0, -4.0), u["Inlay"].translate((0.87, 0, 0))) > LIMIT,
                "slip",
            )
    for key in ("Shade1", "Shade2"):
        g = u[key]
        for label, amount in (("U15", 0.66), ("Back", 0.26), ("Frame", 0.42), ("Carrier", 0.81)):
            require(g.distance(u[label]) >= amount, (key, label, "screen clearance"))
        require(penetrates(g.translate((0.20, 0, 0)), u["PCB"]) > LIMIT, "overseated clip")
        require(penetrates(g.translate((-0.42, 0, 0)), u["Back"]) > LIMIT, "underseated clip")
    u.log.append(
        "PASS two clips, 0.66 to U15 and 0.26 to back. Over- and under-insertion controls rejected."
    )
    # Side path centred on the photodiode. A horizontal or vertical lens
    # assembly error must obstruct the clearance gauge.
    aperture = port(u, -0.625, 6.80, 3.90, 3.00, 0.66)
    no_hit(aperture, u["Frame"], u["Back"], u["SkyBond"])
    for delta in ((0, 0.25, 0), (0, 0, 0.25)):
        require(penetrates(aperture, u["SkyBond"].translate(delta)) > LIMIT, "bond offset")
    u.log.append(
        "PASS 10 side outputs, 4 status ports, central 7.80 x 6.00 ALS gauge. Off-centre prism and adhesive controls rejected."
    )


def validate(u, short=False):
    for fn in (core, holes, optics, bounds_check, check_fold, tool_paths, service):
        fn(u)
    if not short:
        lines(u)
        install(u)
    return u.log


if __name__ == "__main__":
    u = make(*sys.argv[1:3])
    try:
        validate(u, True)
    finally:
        print(u.model, u.profile, *u.log, sep="\n")
