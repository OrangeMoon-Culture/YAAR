"""FE1 transverse neutral battery dummy, plug fore/aft travel and motor fixture.
The installed pack is a geometric limit, not a LiPo part recommendation.
"""
from chassis import *
from math import sqrt

HALF = 0.25
BEND = 3.36
LOW, HIGH = 1.65, 6.20
SPAN = sqrt((2 * BEND) ** 2 - (HIGH - LOW) ** 2)
PULL = 6.0
STRAIGHT = 13.05
TURN = 10.9
WIRE = 0.225


def route(u, pin, travel=0):
    require(0 <= travel <= PULL and pin in range(1, 5), "lead request")
    pad = u.b.lands["J2." + str(pin)]
    y = pad.y
    require(abs(y - (u.h - 24.9 - pin)) < 1e-6, "terminal pitch")
    outlet = u.position("J2")[0] + 4.45
    # The U plan changes length on both straight sides by half the stroke.
    xc = outlet + STRAIGHT + travel / 2
    xc0 = outlet + travel
    y2 = y + SPAN
    r = 8.0 - pin
    q = (xc, y, LOW)
    b = (xc, y2, HIGH)
    c = (TURN, y2, HIGH)
    d = (TURN - r, y2 - r, HIGH)
    require(
        xc - xc0 >= 9.0 and xc - TURN >= 2.50 and d[1] - (u.h - 31.5) > 3.0, "plug strain allowance"
    )
    return [
        ((xc0, y, LOW), q),
        (q, (xc + BEND, y + SPAN / 2, (LOW + HIGH) / 2), b),
        (b, c),
        (c, (TURN - r / sqrt(2), y2 - r + r / sqrt(2), HIGH), d),
        (d, (TURN - r, u.h - 31.50, HIGH)),
    ]


def bundle(u, travel=0):
    for j, c in enumerate(("plus", "sense1", "sense2", "negative"), 1):
        swept(u, f"Pack{j}", c, HALF, route(u, j, travel))


def battery(u):
    x, y, w, h, t = u.pack
    x -= u.a
    require((x, y, w, h, t) == (0, u.h - 45.0, 45.0, 27.0, 6.2), "wrong pack")
    u.add("Battery", "cell", "cell", box(x, y, w, h, 0.45, 0.45 + t, 0.70))
    u.add("Barrier", "cell", "tp", box(x, y, w + 0.44, h + 0.44, 0, 0.25, 0.85), "PC sheet")
    for j, s in enumerate((-1, 1), 1):
        u.add(
            f"BatteryPad{j}", "cell", "seal", box(s * 12, y, 8, 21, 0.25, 0.45, 0.55), "PSA strip"
        )
    bundle(u)


def lead(u, pin):
    # Paired wires turn away from the can without crossing the pack. Direction
    # and free length on the motor have to be matched at incoming inspection.
    x = u.mx + (-0.50 if pin == 1 else 0.50)
    y = u.actuator_y - 4.05
    y0 = u.h - (27.32 if pin == 1 else 26.93)
    z = u.bearing - 2.39
    pad = u.b.lands[f"J4.{pin}"]
    X = pad.x - u.a
    R = sqrt((X - x) ** 2 + (z - WIRE) ** 2) / 2
    return [
        ((x, y, z), (x, y0, z)),
        ((x, y0, z), ((x + X) / 2, y0 - R, (z + WIRE) / 2), (X, y0, WIRE)),
        ((X, y0, WIRE), (X, pad.y + 0.43, WIRE)),
    ]


def motor(u):
    a, y, seat = u.a, u.actuator_y, u.bearing
    u.add("Coin", "haptic", "metal", rod(u.mx, y, 8.10, seat - 3.00, seat - 0.25))
    u.add("CoinAdhesive", "haptic", "seal", rod(u.mx, y, 7.75, seat - 0.25, seat), "PSA disk")
    for j, c in enumerate(("plus", "negative"), 1):
        swept(u, f"LRA{j}", c, WIRE, lead(u, j))
    plate = join(
        block(-a - 5.33, -a + 0.32, y - 9.15, y + 4.45, 0, u.fz, 1.48),
        block(-a - 0.92, -a + 0.32, y - 4.0, y + 3.78, u.fz - 0.13, u.bridge_top, 0.30),
        block(-a - 0.92, -a + 9.65, y - 4.75, y + 4.75, seat, u.bridge_top, 0.72),
    )
    plate = remove(plate, *[rod(x, y, 2.40, -0.1, 7.40) for x, y in u.side_mount])
    u.add("HapticBracket", "mount", "stand", plate, "PA12")
    for j, (x, y) in enumerate(u.side_mount, 1):
        u.add(f"CoinFix{j}", "mount", "screw", screw(x, y, 2, u.fz - u.coinlen, u.fz, 3.92, 1.30))


if __name__ == "__main__":
    from fit import collisions

    for m in BOARDS:
        u = FrameSet(m, "Daily")
        populate(u)
        battery(u)
        motor(u)
        print(m, collisions(u), u.paths)
        print(
            [
                round(u[l].distance(u[p]), 3)
                for l, p in (
                    ("LRA1", "LRA2"),
                    ("LRA2", "Battery"),
                    ("LRA1", "R63"),
                    ("LRA1", "J2"),
                    ("Battery", "Carrier"),
                    ("J2", "J2Mate"),
                    ("Barrier", "Carrier"),
                )
            ]
        )
