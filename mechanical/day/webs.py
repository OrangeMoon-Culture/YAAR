"""Low webs on the inside of the insert bed and the underside of the EPD carrier.
Coordinate limits are checked against both saved KiCad assemblies.
"""
from form import block, box, join, remove


def bed(u, blank):
    a, h = u.a, u.h
    tx, ty = u.position("U14")[:2]
    z = -2.08

    def arch(y, half):
        return block(-a + 0.72, a - 0.72, y - half, y + half, -3.35, z, 0.53)

    ribs = [
        arch(h - 40.25, 1.00),
        arch(h - 27.20, 0.62),
        arch(h / 2 - 4.40, 1.10),
        block(-8.92, -6.95, h / 2 - 13.0, h - 39.6, -3.35, z, 0.55),
        block(5.73, 7.82, h / 2 - 13.0, h - 33.0, -3.35, z, 0.55),
        block(-a + 20.75, a - 2.90, h - 37.76, h - 35.64, -3.35, z, 0.55),
        block(-a + 20.25, -a + 22.15, h - 41.0, h - 15.15, -3.35, z, 0.55),
        block(10.0, 11.82, h / 2 - 8.0, h - 15.15, -3.35, z, 0.55),
        block(-14.95, -13.20, h / 2 - 8.0, h - 33.00, -3.35, z, 0.55),
    ]
    # Leave a nominal 1.00 skin beneath the taller buck, and keep the
    # surrounding bypasses on an independent clearance allowance.
    floor = remove(blank, box(tx, ty, 5.40, 4.45, -3.50, -2.82, 0.74))
    return join(floor, *ribs)


def bridge(u, tray):
    # Avoid the access channel to the right of L2 and both former paths.
    members = [
        block(-u.a - 1.45, 15.98, 39.52, 40.74, 2.03, 3.72, 0.45),
        block(13.85, u.a - 0.04, 39.52, 40.74, 4.14, 5.82, 0.45),
        block(-20.06, 6.74, 28.5, 30.32, 2.35, 3.68, 0.53),
        block(-16.75, -14.91, 7.15, 40.42, 2.26, 3.67, 0.53),
        block(-4.1, -2.33, 19.18, 40.42, 2.33, 3.67, 0.53),
        block(-19.22, -1.18, 19.01, 20.21, 2.29, 3.67, 0.46),
    ]
    return join(tray, *members)
