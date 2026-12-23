"""Solid interference and movement checks for the FA1 assembly."""
from model import *
from itertools import combinations
from math import sqrt

LIMIT = 1e-5


def overlap(a, b, tol=LIMIT):
    return all(min(a[i + 1], b[i + 1]) - max(a[i], b[i]) > tol for i in (0, 2, 4))


def penetrates(a, b):
    if not overlap(bounds(a), bounds(b)):
        return 0
    # A compound of overlapping envelope primitives is not a boolean union.
    # OpenCascade may silently return an empty intersection for such operands.
    left, right = a.Solids(), b.Solids()
    if len(left) > 1 or len(right) > 1:
        return sum(penetrates(x, y) for x in left for y in right)
    require(left and right, "empty operand")
    test = a.intersect(b)
    require(test.isValid(), "failed solid intersection")
    return sum(abs(s.Volume()) for s in test.Solids())


def collisions(u):
    items = [i for i in u.items.values() if i.section != "graphics"]
    count = tested = 0
    problems = []
    for i in items:
        require(i.shape.isValid() and i.shape.Volume() > 0, (i.name, "invalid solid"))
        if i.process not in ("reference", "template"):
            require(len(i.shape.Solids()) == 1, (i.name, "separated printed part"))
    for a, b in combinations(items, 2):
        count += 1
        if not overlap(a.limits, b.limits):
            continue
        tested += 1
        v = penetrates(a.shape, b.shape)
        if v > LIMIT:
            problems.append((a.name, b.name, round(v, 6)))
    return problems, len(items), count, tested


def no_hit(thing, *targets):
    for target in targets:
        v = penetrates(thing, target)
        require(v < LIMIT, ("mechanical interference", round(v, 6), bounds(thing), bounds(target)))


def open_cam(u, i, angle):
    x, y = u.clips[i]
    return u[f"Cam{i+1}"].rotate((x, -y, 0), (x, -y, 1), angle if x < 0 else -angle)


def window_pose(u, slope, withdraw=0):
    # Pivot at the rear of the bottom edge, then translate toward the strap end.
    y, z = -u.items["Cover"].limits[3], u.items["Cover"].limits[5]
    return u["Cover"].rotate((0, y, z), (1, y, z), -slope).translate((0, withdraw, 0))


def motions(u):
    samples = 0
    for i in range(2):
        for angle in range(0, 91, 5):
            moving = open_cam(u, i, angle)
            no_hit(moving, u["Frame"], u["Cover"], u[f"Washer{i+1}"], u[f"Pivot{i+1}"])
            samples += 1
        require(
            penetrates(u[f"Cam{i+1}"], u["Cover"].translate((0, 0, -0.50))) > 1, "cam engagement"
        )
    stops = [
        u["Frame"],
        u["Pass"],
        open_cam(u, 0, 90),
        open_cam(u, 1, 90),
        u["Pivot1"],
        u["Pivot2"],
    ]
    for n in range(25):
        no_hit(window_pose(u, n * 0.25), *stops)
        samples += 1
    for n in range(1, 29):
        no_hit(window_pose(u, 6, n * 0.125), *stops)
        samples += 1
    # After this stroke the trailing edge clears the lip. Lift straight off.
    for n in range(1, 9):
        no_hit(window_pose(u, 6, 3.5).translate((0, 0, -n * 0.4)), *stops)
        samples += 1
    for i, s in [(1, 1), (2, -1)]:
        cap = u[f"Key{i}"]
        sw = u[f"SW{i}"]
        require(abs(cap.distance(sw) - 0.22) < 1e-4, "key gap")
        for n in range(13):
            distance = n * 0.05
            moving = cap.translate((-s * distance, 0, 0))
            no_hit(moving, u["Frame"], u["Carrier"], u["PCB"])
            require((penetrates(moving, sw) > LIMIT) == (distance > 0.22), "missed switch contact")
            samples += 1
        require(penetrates(cap.translate((-s * 0.83, 0, 0)), u["Frame"]) > LIMIT, "key hard stop")
    # USB cable enters from below. Check plastic overmould only, not pin fit.
    overmould = box(0, u.h + 10.575, 14.2, 20, -1.92, 5.38, 1.30)
    no_hit(overmould, u["Frame"], u["Carrier"], u["PCB"], u["PackMax"])
    usb_gap = min(overmould.distance(u[s]) for s in ("Carrier", "Frame"))
    require(usb_gap > 0.37, "USB port")
    return samples, usb_gap


def gaps(u):
    """Independently sample bundle centre lines at <=0.20 mm of arc length.
    A point-to-solid distance can drop at most half the spacing before reaching
    the next sample. Use the same argument for both curves of a pair of wires.
    """
    from math import ceil, dist

    paths = {}
    report = []
    for name, wire in u.bends.items():
        length, radius, bend = u.paths[name]
        require(bend >= 3.5 and length < 48, (name, "wire length/curvature"))
        require(abs(pi * length * radius**2 - u[name].Volume()) < 0.02, "sweep volume " + name)
        if name == "MotorLeads":
            require(length + 1.6 + 2 <= 39, "insufficient motor leads")
        n = ceil(length / 0.20)
        delta = length / n
        pts = [v.toTuple() for v in wire.positions([j / n for j in range(n + 1)])]
        require(
            max(dist(p, q) for p, q in zip(pts, pts[1:])) < delta + 0.002, "wire parameterization"
        )
        paths[name] = (pts, radius, delta)
        exclude = {
            "PackHarness": {"PackMax", "J2Mate"},
            "ScreenHarness": {"ScreenFan", "J3Mate"},
            "MotorLeads": {"Motor"},
        }[name]
        minimum = 1.50
        nearest = "outside search radius"
        for item in u.items.values():
            if (
                item.section == "graphics"
                or item.name in exclude
                or item.name in u.bends
                or item.name.startswith("Strand")
            ):
                continue
            if not overlap(u.items[name].limits, item.limits, -2.0):
                continue
            x0, x1, y0, y1, z0, z1 = item.limits
            for x, y, z in pts:
                b2 = (
                    max(0, x0 - x, x - x1) ** 2
                    + max(0, y0 + y, -y - y1) ** 2
                    + max(0, z0 - z, z - z1) ** 2
                )
                if b2 > (radius + minimum + 0.005) ** 2:
                    continue
                d = cq.Vertex.makeVertex(x, y, z).distance(item.shape) - radius
                if d < minimum:
                    minimum = d
                    nearest = item.name
        reserve = minimum - delta / 2
        require(reserve > 0.16, (name, nearest, "centreline clearance", reserve))
        report.append(
            f"PASS {name}: path {length:.3f}, radius {radius:.2f}, sampled min bend {bend:.3f}, gap >= {reserve:.3f} ({nearest})"
        )
    for a, b in combinations(paths, 2):
        p, r, dp = paths[a]
        q, s, dq = paths[b]
        gap = min(dist(x, y) for x in p for y in q) - r - s - (dp + dq) / 2
        require(gap > 0.25, (a, b, "inter-bundle clearance", gap))
        report.append(f"PASS {a} / {b} gap >= {gap:.3f} between envelopes")
    return report


def closed_envelope(u):
    actual = [i for i in u.items.values() if i.section != "graphics"]
    extreme = tuple((max if j % 2 else min)(i.limits[j] for i in actual) for j in range(6))
    return tuple(round(hi - low, 3) for low, hi in zip(extreme[::2], extreme[1::2]))


def verify_assembly(u):
    lines = []
    faults, count, pairs, examined = collisions(u)
    require(not faults, ("overlapping solids", faults))
    require(
        len(u.refs) == 142 and len([i for i in u.items.values() if i.name in u.refs]) == 125,
        "board mismatch",
    )
    lines.append(
        f"PASS {count} non-cosmetic items incl. all 125 placed parts, {pairs} pairs, {examined} narrow-phase checks, zero positive volume interference"
    )
    dims = closed_envelope(u)
    printed = (
        sum(u.blanks.get(i.name, i.shape).Volume() for i in u.items.values() if i.process == "PA12")
        * 0.001
    )
    lines.append(
        "SIZE maximum assembled extents %.2f x %.2f x %.2f mm incl. controls / screw heads" % dims
    )
    lines.append(f"VOLUME nominal PA12 solids {printed:.2f} cm^3 before tapping")
    clear = sum(p.shape.Volume() for p in u.items.values() if p.process == "PC sheet") * 0.001
    mass = printed * 0.99 + clear * 1.2
    lines.append(
        f"SUBTOTAL PA12 and PC only, {printed:.3f} + {clear:.3f} cm^3 at 0.99 and 1.20 g/cm^3 = {mass:.2f} g (NOT assembled weight)"
    )
    poses, port = motions(u)
    lines.append(
        f"PASS {poses} sampled motions: two 90 deg cams, 6 deg tilt and 3.5 withdrawal, both plungers; USB overmould 14.2 x 7.30 gap {port:.2f}"
    )
    lines += gaps(u)
    if hasattr(u, "leads"):
        from strands import qualify

        lines += qualify(u.model)
    # No component or hard screw bears on the pack. Adhesive and pigtail are intentional contacts.
    cell = u["PackMax"]
    floor = u["Carrier"]
    require(
        abs(cell.distance(floor) - 0.25) < 0.001 and abs(cell.distance(u["Back"]) - 1.30) < 0.001,
        "pad or swelling space",
    )
    no_hit(box(0, u.h - 17, 46, 28, 5.30, 12.5, 0.5), floor, u["Back"], u["Motor"])
    lines.append(
        "PASS pack max in service incl. PCM/insulation/NTCs 45 x 27 x 6.20, adhesive 0.25, lid reserve 1.30; additional 0.50 radial + 1.00 vertical gauge passes"
    )
    # Top edge of the screen fold and all electrically conductive peripherals.
    exempt = {
        "board",
        "graphics",
        "shell",
        "keys",
        "optics",
        "mount",
        "insert",
        "latch",
        "window",
        "support",
        "rear",
    }
    rf = block(-13, 13, -11.5, 8, 0, 18)
    no_hit(rf, *[i.shape for i in u.items.values() if i.section not in exempt])
    no_hit(rf, u["ScreenLens"])
    require(u["Motor"].distance(u["ModulePCB"]) > 0.55, "motor to panel")
    require(
        abs(u["Motor"].distance(u["Carrier"])) < 0.001 and u["Motor"].distance(u["Back"]) > 0.60,
        "motor shelf/lid",
    )
    require(u["L1"].distance(u["PH8"]) > 0.75, "PH shell over inductor")
    require(u["Fold"].distance(u["U1"]) > 2.9, "display / module gap")
    no_hit(box(0, 36.76 + u.dy, 28.8, 28.8, 10.9, 15), u["Back"])
    lines.append(
        f"PASS antenna-side 26 x 8 secondary keep-out, optical window gauge 28.8, L1/PH gap {u['L1'].distance(u['PH8']):.3f}, motor/EPD gap {u['Motor'].distance(u['ModulePCB']):.3f}"
    )
    # The front card is dropped in vertically with retainers open. Thickness allowance
    # for the example is 6.40 - 5.00 - 1.00 - 0.15 = 0.25 before tolerances.
    for i in ("Diffuser", "Spacer", "Inlay", "Pass"):
        x0, x1, y0, y1, z0, z1 = u.items[i].limits
        gauge = block(x0, x1, y0, y1, -18, z1, 0.42)
        no_hit(gauge, u["Frame"], open_cam(u, 0, 90), open_cam(u, 1, 90))
    require(abs(u["Cover"].distance(u["Pass"]) - 0.25) < 0.001, "card stack")
    for num in [*range(1, 11), 17, 18, 19, 20]:
        name = f"D{num}"
        x, y = u.b.pos[name][:2]
        beam = rod(x - u.a, y, 3.9 if num <= 10 else 2.1, -5.2, -3.1)
        no_hit(beam, u["Frame"])
    lines.append(
        "PASS insert, spacer and backing load path, sample stack play 0.25, 14 optical apertures to diffuser"
    )
    # Faults must produce actual positive intersections. Test combinations that
    # previously produced missed contacts (overlapping primitive compounds).
    mistakes = [
        ("thick pass", u["Cover"], u["Pass"].translate((0, 0, -0.50))),
        ("oversize pack", floor, box(0, u.h - 17, 47.3, 27, 5.30, 11.50)),
        ("shifted cap", u["Frame"], u["Cover"].translate((0, -1.2, 0))),
        ("unseated plunger", u["Key1"].translate((1, 0, 0)), u["Carrier"]),
        ("shifted display", u["PH8"].translate((0, 7.7 + u.dy, -0.10)), u["L1"]),
        ("oversize plug", u["Carrier"], box(0, u.h + 5, 17.2, 7.0, -1.6, 5.7)),
        (
            "compound through arm",
            u["Carrier"],
            cable([(-17.2, 55.5 + u.dy, 2), (-17.2, 55.5 + u.dy, 6), (-17.2, 55.5 + u.dy, 9)], 1.1),
        ),
        ("blocked viewing area", u["Back"], box(0, 36.76 + u.dy, 33, 30, 10.9, 14)),
    ]
    for label, a, b in mistakes:
        require(penetrates(a, b) > LIMIT, ("missed", label))
    lines.append(
        f"PASS rejected {len(mistakes)} deliberately wrong assemblies: "
        + ", ".join(n for n, _, _ in mistakes)
    )
    return lines


if __name__ == "__main__":
    for m in BOARDS:
        print(m, *verify_assembly(make(m)), sep="\n")
