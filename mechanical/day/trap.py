"""C-section non-conductive optical fences. Applied to the bare board edges
on either side of the ALS package. No pressure or adhesive on the sensor.
"""
from housing import *

SECTION = (
    (-2.10, 0.10),
    (0.10, 0.10),
    (0.10, -1.30),
    (-2.10, -1.30),
    (-2.10, -2.26),
    (0.45, -2.26),
    (0.45, 2.63),
    (-2.10, 2.63),
)
HALF = 0.88
CENTRES = (-4.95, 4.95)


def fit(u):
    profile = [(-u.a - v, z) for v, z in SECTION]
    for i, y in enumerate(CENTRES, 1):
        center = u.ay + y
        shield = layout.xz(profile, center - HALF, center + HALF)
        u.add(f"Shade{i}", "board", "baffle", shield, "black foam")
        for face, z in [("F", 0), ("B", -1.30)]:
            # Opaque PSA on both fingers. Flex the dry clip to fit before removing
            # liners. Never slide the exposed adhesive along the PCB.
            shoe = block(-u.a + 0.02, -u.a + 2.0, center - 0.82, center + 0.82, z, z + 0.10, 0.15)
            u.add(f"ShadePSA{i}{face}", "board", "baffle", shoe, "black PSA")
    return u


def fitted(model, profile):
    from support import version

    u = fit(make(model, profile))
    u.items["Carrier"] = replace(u.items["Carrier"], shape=version(u))
    return u


if __name__ == "__main__":
    from fit import collisions
    from package import scene

    u = fitted(*sys.argv[1:])
    print(u.model, u.profile, collisions(u))
    for i in (1, 2):
        bar = u[f"Shade{i}"]
        for k in ("Back", "PCB", "U15", "Frame", "Carrier"):
            print(k, round(u[k].distance(bar), 4))
    scene(u, ROOT / ".work/mcad/FE1" / u.profile)
