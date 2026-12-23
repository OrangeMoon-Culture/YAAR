"""GDEY0154D67, FH12 bottom contact and a detachable bridge. No hinge in use."""
from math import cos, sin, pi
from layout import *


def shelf(u):
    # The tails are inserted before the frame surrounds the board.
    # Only the short cross-member runs below L2. Nothing loads the glass.
    a = u.a
    body = remove(
        block(-21.95, 7.90, 5.68, 40.19, 3.45, 4.45, 0.62),
        block(3.92, 9.25, 32.59, 39.52, 3.25, 4.65, 0.56),
    )
    # Lower the far end of the rail; a continuous high beam traps the FPC former.
    top = join(
        block(-a - 2.55, 12.45, 4.00, 7.40, 3.45, 4.45, 0.54),
        block(10.30, 12.45, 4.00, 7.40, 1.78, 4.45, 0.54),
        block(10.30, a + 2.55, 4.00, 7.40, 1.78, 2.80, 0.54),
    )
    lower = block(-a - 2.65, a + 2.65, 39.52, 40.74, 3.45, 4.45, 0.45)
    # The top and bottom ears are physically distinct from the raised rear bosses.
    ears = []
    for x, y in u.panel_mount:
        if y < 10:
            ears.append(box(x, 4.55, 4.50, 4.96, 0, 4.45, 1.38))
        else:
            ears.append(box(x, 42.54, 4.46, 5.96, 0, 4.45, 1.31))
    tray = join(body, top, lower, *ears)
    tray = remove(
        tray,
        *[rod(x, y, 4.04, -0.1, 4.65) for x, y in u.seats if y < 10],
        *[rod(x, y, 2.42, -0.1, 4.55) for x, y in u.panel_mount],
    )
    u.add("Carrier", "display", "stand", tray, "PA12")
    for i, (x, y, w, d) in enumerate(
        (
            (-19.05, 23.0, 2.1, 26.0),
            (-6.96, 9.70, 19.0, 2.25),
            (-6.96, 36.30, 19.0, 2.25),
            (5.64, 21.43, 2.25, 20.0),
        ),
        1,
    ):
        u.add(
            "GlassBond" + str(i), "display", "seal", box(x, y, w, d, 4.45, 4.70, 0.25), "PSA strip"
        )


def curved(x, z, y, w, r, t, a, b):
    def pt(angle, offset):
        d = r + offset * t / 2
        return x + sin(angle) * d, z - cos(angle) * d

    mid = (a + b) / 2
    return (
        cq.Workplane("XZ", origin=(0, -y + w / 2, 0))
        .moveTo(*pt(a, 1))
        .threePointArc(pt(mid, 1), pt(b, 1))
        .lineTo(*pt(b, -1))
        .threePointArc(pt(mid, -1), pt(a, -1))
        .close()
        .extrude(w)
        .val()
    )


def ribbon(u):
    t, p = u.tail, u.path
    w, k = t.fingers, t.film
    x, y = t.tip_x, flex.SLOT_Y
    r = t.r
    upper = 13.9
    tangent = x + p.base
    lo, hi = t.tip_z + r, t.edge_z - r
    sides = []
    for s in (-1, 1):
        one = [
            (y + s * w / 2, lo),
            (y + s * w / 2, lo + t.taper0 - p.stem0),
            (y + s * upper / 2, lo + t.taper1 - p.stem0),
            (y + s * upper / 2, hi),
        ]
        sides += one if s < 0 else one[::-1]
    step = block(x, tangent, y - w / 2, y + w / 2, t.tip_z - k / 2, t.tip_z + k / 2)
    low = curved(tangent, lo, y, w, r, k, 0, pi / 2)
    neck = yz(sides, p.outer - k / 2, p.outer + k / 2)
    high = curved(tangent, hi, y, upper, r, k, pi / 2, pi)
    land = block(p.edge, tangent, y - upper / 2, y + upper / 2, t.edge_z - k / 2, t.edge_z + k / 2)
    item = join(step, low, neck, high, land)
    # Developed surface accounting for the transition. Valid because the two
    # arcs have constant width and the width change sits on the vertical run.
    theoretical = k * (
        t.taper0 * w + (t.taper1 - t.taper0) * (w + upper) / 2 + (t.length - t.taper1) * upper
    )
    require(len(item.Solids()) == 1 and abs(item.Volume() - theoretical) < 1e-5, "FPC volume")
    u.add("Ribbon", "loom", "fold", item)
    u.add(
        "Stiffener",
        "loom",
        "tail",
        block(
            x, x + t.stiff, y - w / 2, y + w / 2, t.tip_z + k / 2, t.tip_z - k / 2 + t.tip_thickness
        ),
    )
    # Pin 1 near the USB end of the board, bottom contacts at z=.55.
    fingers = []
    for j in range(1, 25):
        yy = u.b.lands[f"J3.{j}"].y
        require(abs(yy - (y + 5.75 - 0.5 * (j - 1))) < 1e-5, "J3 finger")
        fingers.append(
            block(x, x + t.plated, yy - 0.175, yy + 0.175, t.tip_z - k / 2 - 0.003, t.tip_z - k / 2)
        )
    u.add("Fingers", "graphics", "gold", many(fingers))


def display(u):
    shelf(u)
    ribbon(u)
    t, p = u.tail, u.path
    y = p.center_y
    base = 4.70
    height = u.glass[-1]
    ink = box(p.active, y, 27, 27, base + height - 0.01, base + height)
    sheet = block(p.left, p.edge, y - t.body_y / 2, y + t.body_y / 2, base, base + height)
    u.add("Glass", "display", "black", remove(sheet, ink))
    u.add("EPD", "display", "screen", ink)
    # Hatched extension on page 7. Reserved even if it is a removable film tab.
    u.add(
        "TabAllowance",
        "display",
        "poly",
        block(p.edge, p.edge + 4.75, y + t.body_y / 2 - 5.20, y + t.body_y / 2, 5.06, 5.59),
        alpha=0.37,
    )
