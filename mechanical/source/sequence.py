"""Assembly-order gauges. Stages include rigid travel, servicing and connector access.
The shop must still qualify flexible cable dressing and tool/hand access.
"""
from copy import copy
from math import ceil
from fit import *


def travel(parts, fixed, vec, pitch=0.25):
    """Test moving bodies at a regular pitch after a conservative swept-box test.
    Both the moving and stationary groups are rigid during an individual stroke.
    """
    n = ceil(sqrt(sum(d * d for d in vec)) / pitch)
    if n == 0:
        return 0
    tests = 0
    for key, geom in parts.items():
        x, X, y, Y, z, Z = bounds(geom)
        a, b, c = vec
        b = -b
        ext = (
            x + min(0, a),
            X + max(0, a),
            y + min(0, b),
            Y + max(0, b),
            z + min(0, c),
            Z + max(0, c),
        )
        swept_box = block(*ext)
        for name, target in fixed.items():
            if not overlap(ext, bounds(target)):
                continue
            if penetrates(swept_box, target) < LIMIT:
                continue
            for k in range(n + 1):
                moving = geom.translate(tuple(d * k / n for d in vec))
                v = penetrates(moving, target)
                require(v < LIMIT, (key, name, "assembly contact", k, n, vec, v))
                tests += 1
    return tests


def band(u):
    # No buckle included. A loose loop slumped toward the card is a known trap.
    loose = box(0, -4.43 if hasattr(u, "leads") else -4.75, 15.9, 1.0, -29, 3, 0.18)
    tight = join(
        box(0, -7, 16.0, 1.15, -13.4, 1.72, 0.35),
        box(0, -12.5, 16.0, 11.8, -13.65, -12.5, 0.20),
        box(0, -12.5, 16.0, 11.8, 0.8, 1.95, 0.20),
    )
    no_hit(loose, u["Frame"])
    no_hit(tight, u["Frame"], u["Carrier"], u["Back"])
    for n in range(0, 91, 5):
        for t in [0, 1]:
            no_hit(tight, open_cam(u, t, n))
    for n in range(25):
        no_hit(tight, window_pose(u, n * 0.25))
    for n in range(29):
        no_hit(tight, window_pose(u, 6, n * 0.125))
    for n in range(9):
        no_hit(tight, window_pose(u, 6, 3.5).translate((0, 0, -n * 0.4)))
    require(penetrates(loose, window_pose(u, 6, 3.5)) > 2, "loose strap must obstruct")
    return (
        "PASS folded 16 x 1.15 strap gauge; negative control caught a loose loop in the cover path"
    )


def panel_step(u, stays):
    ef = u.model == "EF47"
    rise = 1.5 if ef else 0.0
    screen = {
        i.name: i.shape
        for i in u.items.values()
        if i.section == "display" and not i.name.startswith("ModuleFix")
    }
    fixed = {
        n: p
        for n, p in stays.items()
        if n not in ("ScreenHarness", "ScreenFan", "PH8Mate") and not n.startswith("LeadZone")
    }
    detailed = hasattr(u, "leads")
    if detailed:
        from strands import guards

        increments = [0.25, 0.50, 0.75, 1, 1.25, 1.50]
        note = "individual lead envelopes"
    else:
        increments = [0.5, 1, 1.5]
        delta = 0.0
        rmin = u.paths["ScreenHarness"][2]
    for lift in increments if ef else [0.0]:
        if detailed:
            temp = guards(u.model, lift > 0)
        else:
            v = copy(u)
            v.items = {}
            v.bends = {}
            v.paths = {}
            screen_loom(v, lift)
            length, radius, bend = v.paths["ScreenHarness"]
            delta = max(delta, length - u.paths["ScreenHarness"][0])
            rmin = min(bend, rmin)
            require(delta < 0.8 and bend > 3.5, ("loom during fit", delta, bend))
            temp = {k: i.shape for k, i in v.items.items()}
            note = f"max extra sampled trunk length {delta:.3f}, min bend {rmin:.3f}"
        temp["PH8Mate"] = u["PH8Mate"].translate((0, 0, lift))
        for name, p in temp.items():
            no_hit(p, *fixed.values())
        for g in screen.values():
            no_hit(g.translate((0, 0, lift)), *temp.values())
    if ef:
        require(penetrates(screen["PH8"].translate((0, 5, 0)), u["L1"]) > LIMIT, "missed inductor")
    # Bring the module down ahead of the plug, then slide toward the port.
    tgt = {k: g.translate((0, 0, rise)) for k, g in screen.items()}
    high = {k: g.translate((0, 6, 0)) for k, g in tgt.items()}
    tests = travel(high, fixed | temp, (0, 0, 12))
    tests += travel(tgt, fixed | temp, (0, 6, 0))
    tests += travel(screen, fixed, (0, 0, rise))
    return (
        tests,
        f"PASS screen preposition 6.0 toward strap, lift {rise:.1f}, insert then seat; {note}"
        + ("; flat approach caught PH8/L1 interference" if ef else ""),
    )


def assembly_order(u):
    base = {"Frame": u["Frame"]}

    def take(*names):
        return {name: u[name] for name in names}

    def section(k):
        return {p.name: p.shape for p in u.items.values() if p.section == k}

    def pref(k):
        return {n: u[n] for n in u.items if n.startswith(k)}

    def driver(points, z):
        for x, y in points:
            no_hit(rod(x, y, 3, z, 23), *base.values())

    def stage(moving, rise):
        nonlocal tests
        tests += travel(moving, base, (0, 0, rise))
        base.update(moving)

    tests = 0
    stage(section("keys") | section("board"), 12)
    stage(pref("BoardFix"), 7)
    driver(u.seats, 1.2)
    tests += travel(take("J3Mate"), base, (0, -3.5, 0))
    if hasattr(u, "leads"):
        from strands import guards

        zones = guards(u.model)
        for g in zones.values():
            no_hit(
                g,
                *[
                    i.shape
                    for i in u.items.values()
                    if i.section != "graphics" and not i.name.startswith("Strand")
                ],
            )
        base.update(take("J3Mate", "PH8Mate") | zones)
    else:
        base.update(take("J3Mate", "ScreenHarness", "ScreenFan", "PH8Mate"))
    # Motor is soldered first. Hold the insulated motor clear of the lower arm.
    # The two loose strands are deliberately not treated as a rigid body.
    x = 17.9
    y = 44 if u.model == "AK50" else 69
    park = rod(x, y, 10.4, 7.15, 10.39)
    no_hit(park, *base.values())
    base.update(Park=park)
    stage(take("Carrier"), 15)
    base.pop("Park")
    tests += travel({"Park": park}, base, (0, 0, 2.0))
    q = park.translate((0, 0, 2.0))
    tests += travel({"Park": q}, base, (u.mx - x, -(u.h - 38.4 - y), 0))
    stage(take("Motor"), 0.2)
    base.update(take("MotorLeads"))
    require(
        penetrates(u["Carrier"].translate((0, 0, 2)), u["Motor"]) > 1.0,
        "pre-seated motor should block shelf",
    )
    n, report = panel_step(u, base)
    tests += n
    base.update({k: v for k, v in section("display").items() if not k.startswith("ModuleFix")})
    stage(pref("ModuleFix"), 9)
    driver(u.panel, 10.73)
    stage(take("PackMax", "PackPad"), 12)
    tests += travel(take("J2Mate"), base, (0, 3.5, 0))
    base.update(take("J2Mate", "PackHarness"))
    stage(section("rear"), 4)
    stage(pref("CaseFix"), 20)
    driver(u.fix, u.items["CaseFix1"].limits[-1] + 0.02)
    return [
        band(u),
        f"PASS staged assembly, motor parked at ({x},{y}) bottom 7.15; caught motor placed before carrier; J3/J2 body stroke 3.5; driver diameter 3.0; {tests} narrow-phase steps at <=0.25 pitch",
        report,
    ]


if __name__ == "__main__":
    for m in BOARDS:
        print(m, *assembly_order(make(m)), sep="\n")
