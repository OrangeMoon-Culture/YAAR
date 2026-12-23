"""FD2 detachable battery loop and captive LRA. Coordinates on the assembly drawing.
Four individual 30 AWG conductors, unstrapped in the turning sections.
"""
from math import sqrt, pi
from layout import *

HALF = 0.25  # maximum accepted diameter 0.50
BEND = 3.36
LOW, HIGH = 1.65, 6.20
SPAN = sqrt((2 * BEND) ** 2 - (HIGH - LOW) ** 2)
JST_SWEEP = 4.0
FREE = 3.50
REACH = -8.50
MOTOR_WIRE = 0.225
K = (sqrt(2) - 1) * 4 / 3


def pack_segments(u, pin, withdraw=0.0):
    pad = u.b.lands["J2." + str(pin)]
    x = pad.x - u.a
    start = u.b.pos["J2"][1] - 4.45 - withdraw
    origin = start - FREE + withdraw / 2
    r = 4.0 + pin - 1
    x2 = x - SPAN
    y2 = u.h - 40.0
    xc = x2 + r
    end = y2 + r
    require(FREE - withdraw / 2 >= 1.50 and REACH - xc > 6.5, "JST straight")
    p = (x, start, LOW)
    q = (x, origin, LOW)
    top = (x2, origin, HIGH)
    after = (x2, y2, HIGH)
    turn = (xc, end, HIGH)
    return [
        (p, q),
        (q, (x - SPAN / 2, origin - BEND, (LOW + HIGH) / 2), top),
        (top, after),
        (after, (xc - r / sqrt(2), y2 + r / sqrt(2), HIGH), turn),
        (turn, (REACH, end, HIGH)),
    ]


def battery(u):
    x, y, w, h, t = u.pack
    x -= u.a
    require(x - w / 2 == REACH, "pack outlet mismatch")
    # In service limit, including protection and swell allowance.
    u.add("Battery", "cell", "cell", box(x, y, w, h, 0.45, t + 0.45, 0.7))
    u.add("Barrier", "cell", "tp", box(x, y, w + 0.44, h + 0.44, 0, 0.25, 0.85), "PC sheet")
    for i, delta in enumerate([-7, 7]):
        u.add(
            "BatteryPad" + str(i + 1),
            "cell",
            "seal",
            box(x + delta, y, 7.0, 33.0, 0.25, 0.45, 0.55),
            "PSA strip",
        )
    for j, c in enumerate(("plus", "sense1", "sense2", "negative"), 1):
        swept(u, f"Pack{j}", c, HALF, pack_segments(u, j))


def actuator_segments(u, pin):
    # Lead exit aperture is a harness request, not a verified motor detail.
    # Match the as-received samples and keep the moulded neck unstressed.
    red = pin == 1
    c = (10.20 if red else 10.92) - u.a
    y0 = u.actuator_y + (0.50 if red else -0.50)
    y1 = 65.89 if red else 67.68
    r = (y1 - y0) / 2
    ym = y0 + r
    head = u.bearing - 2.39
    low = 0.88 if red else 0.64
    mid = (head + low) / 2
    slide = 0.94 if red else 0.77
    ax, ay = (1.10, 1.365) if red else (K * r, K * r)
    first = (9.60 - u.a, y0, head)
    a = (c, y0, head)
    b = (c + r, ym, mid)
    d = (c, y1, low)
    curves = [
        (first, a),
        (a, (c + ax, y0, head), (c + r, ym - ay, mid + slide), b),
        (b, (c + r, ym + ay, mid - slide), (c + ax, y1, low), d),
    ]
    if red:
        px = 7.73 - u.a
        curves.extend(
            [
                (d, (c - 1.74, y1, low), (px, 66.865, MOTOR_WIRE), (px, 68.0, MOTOR_WIRE)),
                ((px, 68.0, MOTOR_WIRE), (px, 68.67, MOTOR_WIRE)),
            ]
        )
    else:
        # Horizontal insulated neck ends at exposed solder. Keep both leads clear of PACK.
        curves[-1] = (
            b,
            (c + r, ym + K * r, mid - slide),
            (c + K * r, y1, MOTOR_WIRE),
            (c, y1, MOTOR_WIRE),
        )
        curves.append(((c, y1, MOTOR_WIRE), (9.87 - u.a, y1, MOTOR_WIRE)))
    return curves


def actuator(u):
    a = u.a
    seat = u.bearing
    u.add("Coin", "haptic", "metal", rod(u.mx, u.actuator_y, 8.1, seat - 3.00, seat - 0.25))
    u.add(
        "CoinAdhesive",
        "haptic",
        "seal",
        rod(u.mx, u.actuator_y, 7.75, seat - 0.25, seat),
        "PSA disk",
    )
    for j, c in enumerate(("plus", "negative"), 1):
        swept(u, f"LRA{j}", c, MOTOR_WIRE, actuator_segments(u, j))
    # Independent ears; opening the large cover cannot pull on the motor.
    plate = join(
        block(-a - 5.33, -a + 0.32, 54.75, 70.25, 0, u.foot_z, 1.48),
        block(-a - 0.92, -a + 0.32, 56.85, 65.30, u.foot_z - 0.13, u.bridge_top, 0.30),
        block(-a - 0.92, -a + 10.25, 56.45, 65.95, seat, u.bridge_top, 0.72),
    )
    plate = remove(plate, *[rod(x, y, 2.40, -0.1, 7.4) for x, y in u.side_mount])
    u.add("HapticBracket", "mount", "stand", plate, "PA12")
    for j, (x, y) in enumerate(u.side_mount, 1):
        u.add(f"CoinFix{j}", "mount", "screw", screw(x, y, 2, u.foot_z - 10, u.foot_z, 3.92, 1.30))
