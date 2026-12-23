"""Common light-tight rear geometry and detachable dark-channel lens."""
from chassis import *
from front import frame, pockets
from wiring import battery, motor


def port(u, inner, outer, horizontal, vertical, r):
    """Rounded YZ slot measured outwards from the left edge of the board."""
    x0, x1 = -u.a - outer, -u.a - inner
    beam = cq.Workplane("XY").box(x1 - x0, 2 * horizontal, 2 * vertical)
    if r:
        beam = beam.edges("|X").fillet(r)
    return beam.val().translate(((x0 + x1) / 2, -u.ay, u.az))


def chamber(u):
    y, a, z = u.ay, u.a, u.az
    tongue = block(-a - 6.12, -a - 0.72, y - 5.99, y + 5.99, -3.1, 0.24)
    throat = port(u, -0.05, 5.58, 3.95, 3.05, 0.56)
    step = port(u, 5.22, 6.84, 5.12, 4.15, 0.85)
    pane = port(u, 5.37, 5.87, 4.95, 3.95, 0.75)
    psa = remove(port(u, 5.22, 5.37, 4.84, 3.86, 0.70), port(u, 5.10, 5.48, 4.08, 3.18, 0.64))
    u.add("SkyLens", "window", "glass", pane, "PC sheet", 0.30)
    u.add("SkyBond", "window", "baffle", psa, "black PSA")
    return tongue, throat, step


def rear(u):
    a, h, roof = u.a, u.h, u.rear
    cx, cy = u.apx, u.spy
    seat = u.ceiling
    cap = block(-a - 6.12, a + 6.12, -2.72, h + 2.60, 0, roof, 4.45)
    well = block(-a - 0.72, a + 0.72, -0.74, h + 0.72, -0.16, seat, 2.16)
    tongue, throat, step = chamber(u)
    cuts = []
    for s in (-1, 1):
        for y0, y1 in ((1.62, 7.82), (39.10, 45.97)):
            cuts.append(mirrored(s, block(a + 0.35, a + 7, y0, y1, -0.1, 4.45)))
        cuts.append(rod(s * (a + 13.75), u.key_y, 18.2, -0.2, roof + 0.2))
    cuts.append(block(-a - 7, -a + 1.36, h - 29.88, h - 14.55, -0.1, seat))
    cap = remove(
        join(cap, tongue), well, throat, step, *cuts, *u.keys(), *u.plugs(), *pockets(u, False)
    )
    bezel = box(cx, cy, 35.95, 35.26, 6.65, 7.72, 2.95)
    ribs = [block(-a + 0.55, a - 0.55, h - 13.56, h - 11.7, 4.68, 7.72, 0.50)]
    if h > 110:
        ribs.extend(block(x - 0.87, x + 0.87, 40.17, h - 60.0, 5.12, 7.72, 0.50) for x in (-11, 12))
        ribs.append(block(-a + 0.55, a - 0.55, h - 62.42, h - 60.56, 5.12, 7.72, 0.50))
    cap = join(cap, bezel, *ribs)
    cap = remove(
        cap,
        box(cx, cy, 34.42, 34.42, 7.68, 9.50, 2.32),
        box(cx, cy, 30.20, 30.20, 6.1, 9.55, 0.80),
        *[rod(x, y, 2.44, -0.15, roof + 0.2) for x, y in u.fix],
        *[rod(x, y, 4.30, u.backseat, roof + 0.2) for x, y in u.fix],
    )
    u.add("Back", "shell", "lid", cap, "PA12")
    u.add(
        "ScreenLens",
        "window",
        "glass",
        box(cx, cy, 34.02, 34.02, 7.83, 9.08, 2.25),
        "PC sheet",
        0.20,
    )
    ring = remove(
        box(cx, cy, 33.82, 33.82, 7.68, 7.83, 2.14), box(cx, cy, 30.55, 30.55, 7.49, 7.93, 0.92)
    )
    u.add("LensBond", "window", "seal", ring, "PSA sheet")
    for j, (x, y) in enumerate(u.fix, 1):
        u.add(
            f"BackFix{j}",
            "mount",
            "screw",
            screw(x, y, 2.0, u.backseat - u.backlen, u.backseat, 3.90, 1.32),
        )


def make(model, profile):
    u = FrameSet(model, profile)
    populate(u)
    frame(u)
    motor(u)
    battery(u)
    rear(u)
    return u


if __name__ == "__main__":
    from fit import collisions, closed_envelope
    import thickness, sys

    u = make(*sys.argv[1:])
    print(u.model, u.profile, len(u.items), closed_envelope(u), collisions(u), flush=True)
    for n, k in [
        ("Carrier", "U15"),
        ("Carrier", "L1"),
        ("Back", "Battery"),
        ("Back", "Ribbon"),
        ("Back", "Glass"),
        ("Back", "HapticBracket"),
        ("Back", "Pack1"),
        ("Back", "Coin"),
        ("LRA1", "LRA2"),
    ]:
        print(n, k, round(u[n].distance(u[k]), 3))
    print("wall test", flush=True)
    thickness.write_stls(u, ROOT / ".work/walls" / u.profile / u.model, True)
