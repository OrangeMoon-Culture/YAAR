"""One-time installation. Start with a formed 55 degree free bend below the
glass. Keep the contact strip flat; roll the remainder onto a second radius.
This study cannot certify copper strain or the adhesive bond."""
from math import pi, cos, sin, radians
from layout import *
from review import obstacles

PRE = 55
INSERT = 4.80  # contact tip starts .40 beyond the housing


def bend(t, p, angle, offset=0):
    theta = radians(angle)
    c, s = cos(theta), sin(theta)
    x = t.tip_x + p.base + offset
    high = angle > 90
    z = t.edge_z - t.r if high else t.tip_z + t.r
    start_z = t.tip_z + t.r
    free = t.length - p.base - theta * t.r - (t.vertical if high else 0)
    pos = (x + t.r * s + free * c, z - t.r * c + free * s)
    assert abs(p.base + t.r * theta + free + (z - start_z) - t.length) < 1e-7
    assert free > 1.0 and p.base - t.stiff > 0.35
    return pos, (c, s), (s, -c)


def envelope(pos, d, n, fwd, profile):
    x, z = pos
    return [
        (x + d[0] * q + n[0] * height, z + d[1] * q + n[1] * height)
        for q in fwd
        for height in profile
    ]


def check_fold(u, verbose=False):
    p, t = u.path, u.tail
    assert abs(bend(t, p, 180)[0][0] - p.edge) < 1e-8
    assert abs(bend(t, p, 180)[0][1] - t.edge_z) < 1e-8
    # The motion is on an open board fixture. No bracket, keys or ID card fitted.
    fixed = {k for k, i in u.items.items() if i.section == "board" or k.startswith("BoardFix")}
    fixed.add("Carrier")
    exclude = set(u.items) - fixed
    tests = 0
    base = t.tip_x + p.base
    # Tray and PCB clearance for a full 4.8 travel, 90-degree latch and access.
    tests += obstacles(
        u, block(10.5, base + INSERT, 16.70, 29.20, 0.55, 0.85), "contact strip", exclude
    )
    tests += obstacles(
        u, block(8.45, 16.50, 14.28, 31.62, 2.15, 13.0), "open J3 and tool", exclude | {"J3"}
    )
    require(base - t.film / 2 > 16.50, "begin bend after latch tooling")
    require(p.stem0 < t.taper0 and p.stem1 > t.taper1, "no taper on arcs")
    # First bent arc always X>=base. Second bend can turn the remaining
    # straight toward -X, but ends at the glass edge. At any theta>pi/2,
    # dX_edge/dtheta = -free * sin(theta), so its minimum is at seating.
    # At theta<pi/2 the exiting direction is still towards +X.
    tests += obstacles(u, block(p.edge - 0.10, 32.0, 16.0, 29.90, 0.54, 9.0), "bent strip", exclude)
    # The glass may only contact its prepositioned adhesive as it comes down.
    # z_edge'=free*cos(theta). Lowest glass = edge - 0.54*cos(theta) for
    # theta<=pi/2, edge + .56*cos(theta) thereafter, both minima at ends.
    # The tab extends to negative local X; bound the sampling error below.
    glass = []
    tab = []
    for angle in range(PRE * 10, 1801):
        theta = angle / 10
        a = bend(t, p, theta)
        glass.extend(envelope(*a, (0, t.width), (-0.56, 0.54)))
        tab.extend(envelope(*a, (-4.75, 0), (-0.2, 0.33)))
    # Straight insertion adds a rigid X-translation to the first pose.
    # Worst derivative in either coordinate is bounded by free + l + h.
    # No continuity loss at pi/2 because the vertical stem has the same tangent.
    delta = radians(0.10) / 2
    tab_loss = delta * (t.length - p.base + 4.75 + 0.33)
    glass_loss = delta * (t.length - p.base + t.width + 0.56)
    g_low = min(z for x, z in glass) - glass_loss
    t_low = min(z for x, z in tab) - tab_loss
    x_t = min(x for x, z in tab) - tab_loss
    gx = max(x for x, z in glass) + INSERT + glass_loss
    gz = max(z for x, z in glass) + glass_loss
    tests += obstacles(
        u,
        block(p.left - glass_loss, gx, p.center_y - 15.9, p.center_y + 15.9, g_low, gz),
        "swing glass",
        exclude,
    )
    tests += obstacles(
        u, block(x_t, gx, p.center_y + 10.7, p.center_y + 15.9, t_low, gz), "swing tab", exclude
    )
    # Ensure there is clearance to swing in the proposed nest.
    require(
        gx < 54 and gz < 48 and t_low > 1.75 and x_t > 15.5 and g_low > 4.60,
        (gx, gz, x_t, t_low, g_low),
    )
    # Flat insertion is inadmissible: at least one part of the tab is below
    # the switch top over the switch footprint while sliding into the socket.
    pos, d, n = bend(t, p, 0)
    low = min(z for x, z in envelope(pos, d, n, (-4.75, 0), (-0.2, 0.33)))
    x0 = pos[0] - 4.75
    sw = bounds(u["SW1"])
    assert min(sw[1], x0 + 4.75) > max(sw[0], x0) and low < sw[5]
    u.log.extend(
        [
            f"PASS 4.80 mm insertion at {PRE} deg, tool and 1251 bend poses; {tests} narrow sweep checks.",
            f"  Fixture from midline: +X <= {gx:.3f}, +Z <= {gz:.3f}. Glass z >= {g_low:.3f}, tab z >= {t_low:.3f}.",
            "  HOLD flat feed at 0 degrees: tab overlaps SW1 envelope. Seat at 55 degrees, lock, then roll.",
        ]
    )
    u.add_gap("Glass to L2", u["Glass"].distance(u["L2"]), 0.60)
    u.add_gap("Shelf to E73 module body", u["Carrier"].distance(u["U1"]), 0.40)
    # Distance to the whole housing is intentionally zero at the insertion stop.
    require(u["Ribbon"].distance(u["J3"]) < 1e-6, "tail not against stop")
    samples = [
        cq.Vertex.makeVertex(t.tip_x + 2, -flex.SLOT_Y + s * t.fingers / 2, 0.70) for s in (-1, 1)
    ]
    u.add_gap(
        "Geometric finger edge to slot wall (mock housing)",
        min(point.distance(u["J3"]) for point in samples),
        0.065,
    )
