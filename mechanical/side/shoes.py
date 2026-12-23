"""Removable split former. Upper part toward RF, lower toward the empty cell
bay. Both move with the display at insertion. All tools leave before power."""
from reader import *
from fold import INSERT
from review import obstacles

A = 15.62
B = 30.25
LOW_TRAVEL = 31.50
TOP_TRAVEL = 32.50
DU = 0.12
DOWN = 0.10
UP = 0.45
LOWER_SETBACK = 0.50


def toolset(u):
    t, p = u.tail, u.path
    x = t.tip_x + p.base
    r = t.r - t.film / 2
    lo = t.tip_z + t.r
    hi = t.edge_z - t.r
    mid = (lo + hi) / 2

    # Neutral geometrical contact at the inside of the bend. Each blade is
    # a quadrant plus a locating flat. Split clears both radii, taper on stem.
    def shoe(s):
        z = hi if s > 0 else lo
        dz = s * r
        path = (
            cq.Workplane("XZ", origin=(0, -A, 0))
            .moveTo(x, mid + s * 0.22)
            .lineTo(x, z + dz)
            .threePointArc((x + r / (2**0.5), z + dz / (2**0.5)), (x + r, z))
            .lineTo(x + r, mid + s * 0.22)
            .close()
        )
        return path.extrude(B - A).val()

    upper = join(
        shoe(1),
        block(x + 0.05, x + r - 0.14, -6.0, A + 0.20, 3.27, 4.31, 0.18),
        block(x - 1.45, x + r + 1.45, -9.40, -4.60, 3.24, 10.0, 0.66),
    )
    lower = join(
        shoe(-1),
        block(x + 0.05, x + r - LOWER_SETBACK, B - 0.20, 51.0, 1.65, 2.60, 0.18),
        block(x - 1.45, x + r + 1.45, 49.6, 54.4, 1.64, 10.0, 0.66),
    )
    return {"FormerUpper": upper, "FormerLower": lower}


def swing_paths(u, bars):
    # The film and both tools move together at insertion. A final-pose
    # intersection cannot detect the pull tab sweeping just above a shank.
    from math import radians
    from shapely.geometry import box as rect, MultiPoint
    from fold import bend, envelope, PRE

    t, p = u.tail, u.path
    losses = radians(0.1) / 2
    for name, along, section, Y0, Y1, gate in (
        ("Glass", (0.0, t.width), (-0.56, 0.54), p.center_y - 15.9, p.center_y + 15.9, 0.40),
        ("Tab", (-4.75, 0.0), (-0.2, 0.33), p.center_y + 10.7, p.center_y + 15.9, 0.25),
    ):
        tools = []
        old = []
        for mark, x, X, y, Y, z, Z in bars:
            dy = max(0.0, Y0 - Y, y - Y1)
            if dy >= 2.0:
                continue
            tools.append((rect(x, z, X, Z), dy))
            if mark == "bottom shank":
                old.append(rect(x, z, X + LOWER_SETBACK - 0.14, Z))
        gap = 1e3
        control = 1e3
        for index in range(PRE * 10, 1801):
            moving = MultiPoint(envelope(*bend(t, p, index / 10.0), along, section)).convex_hull
            gap = min(gap, *[hypot(moving.distance(r), dy) for r, dy in tools])
            if name == "Tab":
                control = min(control, moving.distance(old[0]))
        allowance = losses * (t.length - p.base + max(map(abs, along)) + max(map(abs, section)))
        u.add_gap(
            f"{name} to tooling through 1251 poses incl. pitch allowance", gap - allowance, gate
        )
        if name == "Tab":
            require(control < 0.02, "obsolete shank should have insufficient clearance")
            u.log.append(f"  HOLD old shank: {control:.4f} mm nominal sampled tab gap.")


def tool_paths(u):
    fixed = {k for k, i in u.items.items() if i.section == "board" or k.startswith("BoardFix")}
    fixed |= {"Carrier", "Glass", "EPD", "TabAllowance", "Stiffener"}
    fixed.update(k for k in u.items if k.startswith("GlassBond"))
    exclude = set(u.items) - fixed
    t, p = u.tail, u.path
    x = t.tip_x + p.base
    X = p.outer - t.film / 2
    middle = (t.tip_z + t.edge_z) / 2
    tests = 0
    # Sweep boxes cover the slide, not just a few discrete poses. At withdrawal
    # ribbon contact is tangential along Y. A dry run with dummy stock is mandatory.
    tools = toolset(u)
    for key, shape in tools.items():
        require(shape.isValid() and len(shape.Solids()) == 1, key)
        from fit import no_hit

        no_hit(shape, u["Ribbon"], u["Stiffener"], u["TabAllowance"])
        require(abs(shape.distance(u["Ribbon"])) < 1e-6, "nominal mandrel not touching")
    no_hit(*tools.values())
    # Upper shoe retracts first. X relief and vertical lift leave the bend untouched.
    require(middle + 0.22 - DOWN > middle - 0.22 + 0.20, "shoe separation")
    # Each rectangular enclosure is shown as start lower and upper bounds.
    # At insertion both blades translate along X with the FPC. During extraction
    # relax inward, then translate in Y and lift at the free end.
    bars = [
        ("top mandrel", x, X, A, B, middle + 0.22, t.edge_z - t.film / 2),
        ("top shank", x + 0.05, X - 0.14, -6, A + 0.2, 3.27, 4.31),
        ("top handle", x - 1.45, X + 1.45, -9.4, -4.6, 3.24, 10.0),
        ("bottom mandrel", x, X, A, B, t.tip_z + t.film / 2, middle - 0.22),
        ("bottom shank", x + 0.05, X - LOWER_SETBACK, B - 0.2, 51.0, 1.65, 2.60),
        ("bottom handle", x - 1.45, X + 1.45, 49.6, 54.4, 1.64, 10.0),
    ]
    swing_paths(u, bars)
    for name, x0, x1, y0, y1, z0, z1 in bars:
        dy = -TOP_TRAVEL if name.startswith("top") else LOW_TRAVEL
        # Ignore the display at insertion, since it travels together and its
        # changing shape is verified independently by check_fold.
        relaxed = exclude | {"Glass", "EPD", "TabAllowance", "Stiffener"}
        tests += obstacles(u, block(x0, x1 + INSERT, y0, y1, z0, z1), name + " mating", relaxed)
        dz = -DOWN if name.startswith("top") else UP
        tests += obstacles(
            u,
            block(x0 - DU, x1, y0, y1, z0 + min(0, dz), z1 + max(0, dz)),
            name + " relax",
            exclude,
        )
        tests += obstacles(
            u,
            block(x0 - DU, x1 - DU, y0 + min(0, dy), y1 + max(0, dy), z0 + dz, z1 + dz),
            name + " release",
            exclude,
        )
        tests += obstacles(
            u,
            block(x0 - DU, x1 - DU, y0 + dy, y1 + dy, z0 + dz, z1 + dz + 10),
            name + " lift",
            exclude,
        )
    # A retracted shoe's extreme right is inside the unbent tangent. Both arcs
    # move strictly towards their centres, never through film. Check at small steps too.
    from fit import penetrates

    for key, dz in (("FormerUpper", -DOWN), ("FormerLower", UP)):
        for k in range(1, 7):
            tool = tools[key].translate((-DU * k / 6, 0, dz * k / 6))
            no_hit(tool, u["Ribbon"], u["Stiffener"])
    if u.model == "EF47D":
        bare = tools["FormerLower"].translate((0, -10, 0))
        require(
            all(penetrates(bare, u[k]) > 1e-4 for k in ("R6", "C4")),
            "flat pull failed to hit passives",
        )
        u.log.append(
            "PASS flat-pull controls collide with R6 and C4 on EF47D. Lift then translate."
        )
    # Exercise a genuine impossible sequence: the old high rail traps the shoe.
    from fit import penetrates

    bad = block(x, X, 4.0, 6.3, 3.45, 4.45)
    require(
        penetrates(tools["FormerUpper"].translate((0, 14, 0)), bad) > 1.0, "obsolete rail must foul"
    )
    u.log.append(
        f"PASS two forming blades, 24 travel envelopes, {tests} narrow checks. High-rail control rejected."
    )
    u.log.append(
        "  Upper -0.12 X / -0.10 Z, withdraw 32.50 toward antenna. Lower -0.12 X / +0.45 Z, 31.50 toward empty bay."
    )
