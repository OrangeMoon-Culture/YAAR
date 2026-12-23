"""PF1 quantitative clearance checks and explicit incoming inspection limits."""
from carrier import *
from itertools import product
import hashlib
import argparse
import io

# The following are incoming *selection and measurement* limits. Standard PCB
# and hand-solder tolerances alone cannot guarantee a pass.
XY = dict(
    pilot_min=2.017,
    pilot_max=2.023,
    pass_min=2.080,
    pass_max=2.120,
    plate_min=2.061,
    plate_max=2.069,
    axis=0.008,
    pad_xy=0.032,
    tip_xy=0.048,
    tilt=0.022,
    land=0.510,
    tip=0.021 * 25.4 / 2,
)
# Positive errors increase working gap. Head warp is checked with head installed
# on stops before contacts touch. Board bow is measured clamped against datum.
Z = dict(
    stop=(-0.015, 0.015),
    board=(-0.080, 0.080),
    local_pad=(-0.035, 0.035),
    support=(-0.02, 0.02),
    initial_bow=(-0.035, 0.035),
    residual_bow=(-0.03, 0.03),
    head_load=(-0.008, 0.075),
    board_load=(-0.010, 0.015),
)
FLUSH = (0, 0.03)
LENGTH = (-0.005 * 25.4, 0.005 * 25.4)
TRAVEL_MIN = (0.055 - 0.005) * 25.4


def endpoints(t):
    a, b = t.rods
    rad = (XY["pass_max"] + XY["plate_max"] - 2 * XY["pilot_min"]) / 2 + XY["axis"]
    require(XY["plate_min"] > XY["pilot_max"] and XY["pass_min"] > XY["pilot_max"], "pin fit")
    # Complex-plane interpolation of deviations at two pilots is exact for
    # rigid rotation/translation. Sum of moduli bounds independent vectors.
    length = math.dist(a, b)
    rows = []
    for i, p in t.contacts.items():
        pt = (p.x, p.y)
        lam = (math.dist(a, pt) + math.dist(b, pt)) / length
        delta = rad * lam + XY["pad_xy"] + XY["tip_xy"] + XY["tilt"]
        left = XY["land"] - XY["tip"] - delta
        # A round plunger should never have to rely on the soldermask edge.
        require(left > 0.01, (p.ref, lam, delta, left))
        near = min((Point(pt).distance(geom), ref) for ref, (geom, z) in t.front.items())
        spare = near[0] - max(DIAM + 0.002 * 25.4, 1.15) / 2 - delta - 0.22
        require(spare > 0.12, ("neighbour", p.ref, near, spare))
        rows.append([i, p.net, p.x, p.y, p.w, lam, delta, left, near[1], spare])
    return rows


def zstack():
    data = []
    for v in product(*Z.values(), LENGTH, FLUSH):
        gap = GAP + sum(v[:-2])
        reach = FREE + v[-2] + v[-1]
        stroke = reach - gap
        body_clear = gap - BARREL - 0.127 - v[-1]
        data.append((gap, reach, stroke, TRAVEL_MIN - stroke, body_clear))
    lo = [min(c) for c in zip(*data)]
    hi = [max(c) for c in zip(*data)]
    require(lo[2] > 0.22 and lo[3] > 0.1 and lo[4] > 0.24, (lo, hi))
    return len(data), lo, hi


def incoming(t):
    files = [REPORT / (REV + "-" + p + ".csv") for p in ("flexure", "board")]
    flex, board = [
        [row for row in csv.DictReader(f.read_text("ascii").splitlines()) if row["head"] == t.name]
        for f in files
    ]
    require(len(flex) == 11 and len(board) == 6, "run all FE sets before assembly")
    for rows, col, name in (
        (flex, "max_Z_mm", "head_load"),
        (board, "max_contact_mm", "board_load"),
    ):
        require(max(float(row[col]) for row in rows) < Z[name][1], name)
    require(min(float(row["min_Z_mm"]) for row in flex) > Z["head_load"][0], "upward head motion")
    require(max(float(row["max_tip_XY_mm"]) for row in flex) < XY["tilt"], "leans")
    require(
        max(abs(float(row["max_contact_delta_mm"])) for row in flex if row["mesh_mm"] == "1.15")
        < 0.003,
        "mesh drift",
    )
    require(min(float(row["uplift_mm"]) for row in board) > Z["board_load"][0], "uplift")
    return [f"Checked {len(flex)} lid and {len(board)} board solves against allowances"]


def seat(t):
    w, h = t.w, t.h
    skin = t.nest
    behind = {p.name(): p.outline() for p in t.board.lands.values() if p.side == "B" or p.dr}
    behind.update({k: g for k, (g, z) in t.back.items()})
    minimum = min((skin.distance(g), k) for k, g in behind.items())
    web = min((a.zone().distance(b.zone()), a.tag, b.tag) for a, b in combinations(t.windows, 2))
    holes = min((skin.boundary.distance(Point(x, y)) - d / 2, x, y) for x, y, d in t.bores)
    # Counterbores are larger than the shank and evaluated separately.
    stress = min((skin.boundary.distance(Point(p)) - CB_DIAM / 2, p) for p in t.posts)
    require(
        minimum[0] > 0.80 and web[0] > 1.3 and min(holes[0], stress[0]) > 1.0,
        (minimum, web, holes, stress),
    )
    # Flipping face-down puts the radio shield against solid base material.
    shield = t.front["U1"][0].buffer(-0.6)
    mirror = scale(shield, xfact=-1, origin=(w / 2, 0))
    require(skin.intersection(mirror).area > 80, "face down not obvious")
    # Aligning the diagonal after a half turn displaces the old top edge down
    # by 0.90 mm. It will meet both bottom stops even with 0.30 mm lost.
    offset = t.holes[0][1] - (h - t.holes[-1][1])
    require(offset - WITHDRAW - 0.30 > 0.20, "rotation")
    upside = translate(rotate(t.badge, 180, origin=(w / 2, h / 2)), yoff=offset)
    for pt in t.stops:
        require(upside.distance(Point(pt)) < STOP / 2 - 0.30, "rotated fit")
    return [
        f"Underside minimum {minimum[0]:.3f} mm at {minimum[1]}; web {web[0]:.3f} mm",
        f"Web at drill {holes[0]:.3f} mm, under counterbore {stress[0]:.3f} mm",
        f"Face-down shield overlap {skin.intersection(mirror).area:.1f} mm2; half-turn interference {offset-WITHDRAW:.2f} mm",
    ]


def spaces(assembly):
    pieces = assembly.solids
    # Check every wire against adjacent live and mechanical objects using the
    # original curved solids. Skip the termination on its own connector/pad.
    bbs = {k: bounds(s) for k, s in pieces.items()}
    best = (99.0, None, None)
    for a, g in pieces.items():
        if not a.startswith("Harness_"):
            continue
        j2 = a.startswith("Harness_J2")
        for b, v in pieces.items():
            if a == b or b in ("DUT", "DUT_J2", "Harness_J2_mated"):
                continue
            if a == "Harness_J2_mated" and b.startswith("Harness_J2"):
                continue
            if (
                b.startswith("Harness_")
                and not b.startswith("Harness_J2_mated")
                and a != "Harness_J2_mated"
            ):
                if j2 == b.startswith("Harness_J2"):
                    continue
            if coarse(bbs[a], bbs[b]) >= best[0]:
                continue
            d = BRepExtrema_DistShapeShape(g.wrapped, v.wrapped)
            require(d.IsDone(), "wire distance")
            best = min(best, (d.Value(), a, b))
    require(best[0] > 0.65, best)
    return f"Nominal harness separation {best[0]:.3f} mm between {best[1]} and {best[2]} (excluding mating and wires in same bundle)"


def tolerances(t):
    terminals = endpoints(t)
    n, lo, hi = zstack()
    small = min(terminals, key=lambda q: q[7])
    closest = min(terminals, key=lambda q: q[9])
    # 1.00 exposed diameter is insufficient under the relaxed incoming limit.
    ext = max(q[6] for q in terminals)
    require(
        XY["land"] - XY["tip"] - ext > 0 and XY["land"] - XY["tip"] - ext - 0.06 < 0,
        "edge miss control",
    )
    require(
        BUSH < STOPS - 0.053 * 25.4 - 0.127 - 0.030 - 0.2 and BLIND - 0.010 >= 0.039 * 25.4 + 0.02,
        "solder pallet to collar and bore",
    )
    require(lo[0] - 4.50 > 0.64, "top height envelope")
    require(lo[0] - hi[1] + DUT_T > 0.08, "fully extended tip vs empty seat")
    return [
        *incoming(t),
        *seat(t),
        f"{n} signed Z stacks: gap {lo[0]:.4f}..{hi[0]:.4f}, stroke {lo[2]:.4f}..{hi[2]:.4f} mm",
        f"Travel remaining {lo[3]:.4f} mm, barrel clearance >= {lo[4]:.4f} mm, component height cap 4.50 mm",
        f"Limiting tip P{small[0]}: radial error {ext:.4f} mm, land left {small[7]:.4f} mm",
        f"Minimum barrel side clearance {closest[9]:.4f} mm at P{closest[0]} / {closest[8]}",
        "An extra 0.06 mm of tip offset violates the landing budget, rejected.",
    ], terminals
