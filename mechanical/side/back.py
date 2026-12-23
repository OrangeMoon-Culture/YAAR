"""Non-load-bearing display glass and cell clearance. Rear window has its own
continuous rebate and an annular bond. Cross ribs sit outside the pack limit.
"""
from layout import *


def back(u):
    a, h, roof = u.a, u.h, u.rear
    cx, cy = u.apx, u.spy
    cover = block(-a - 6.12, a + 6.12, -2.72, u.bottom, 0, roof, 4.45)
    seat = u.ceiling
    hole = block(-a - 0.72, a + 0.72, -0.74, h + 0.72, -0.16, seat, 2.16)
    # Deliberate open faces on the four screen bridge feet and actuator mount.
    relief = []
    for s in (-1, 1):
        for y0, y1 in ((1.62, 7.82), (39.10, 45.97)):
            relief.append(mirrored(s, block(a + 0.35, a + 7, y0, y1, -0.10, 4.45)))
        relief.append(rod(s * (a + 13.75), u.key_y, 18.2, -0.20, roof + 0.20))
    relief.append(block(-a - 7, -a + 1.0, 54.27, 70.73, -0.1, seat))
    cover = remove(cover, hole, *relief, *u.keys(), *u.plugs(), *u.lighten(False))
    # FPC relief remains on the right. The screen plate does not brace the lid.
    bezel = box(cx, cy, 35.95, 35.26, 6.65, 7.72, 2.95)
    ribs = [
        block(-a + 0.55, a - 0.55, h - 26.52, h - 24.66, 4.68, 7.72, 0.50),
        block(-11.40, -9.5, 40.38, h - 45.5, 5.15, 7.72, 0.52),
        block(19.50, 21.40, 42.0, h - 26.10, 5.15, 7.72, 0.52),
    ]
    cover = join(cover, bezel, *ribs)
    cover = remove(
        cover,
        box(cx, cy, 34.42, 34.42, 7.68, 9.5, 2.32),
        box(cx, cy, 30.20, 30.20, 6.1, 9.55, 0.80),
        *[rod(x, y, 2.44, -0.15, roof + 0.2) for x, y in u.fix],
        *[rod(x, y, 4.30, 7.72, roof + 0.2) for x, y in u.fix],
    )
    u.add("Back", "shell", "lid", cover, "PA12")
    u.add(
        "ScreenLens",
        "window",
        "glass",
        box(cx, cy, 34.02, 34.02, 7.83, 9.08, 2.25),
        "PC sheet",
        0.20,
    )
    tape = remove(
        box(cx, cy, 33.82, 33.82, 7.68, 7.83, 2.14), box(cx, cy, 30.55, 30.55, 7.49, 7.93, 0.92)
    )
    u.add("LensBond", "window", "seal", tape, "PSA sheet")
    for k, (x, y) in enumerate(u.fix, 1):
        u.add(f"BackFix{k}", "mount", "screw", screw(x, y, 2.00, -4.28, 7.72, 3.90, 1.32))


def make(model):
    from face import face
    from loom import battery, actuator
    from reader import display

    u = Side(model)
    circuit(u)
    face(u)
    display(u)
    actuator(u)
    battery(u)
    back(u)
    return u
