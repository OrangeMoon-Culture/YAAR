"""FE1 user access. Mechanical interlocks are checked with both covers in place."""
from housing import *
from plunger import STOP, classify, part
from fit import open_cam, window_pose, penetrates, no_hit, LIMIT
from review import obstacles


def service(u):
    card = "Inlay" if u.daily else "Pass"
    z = u.rim - 2.90
    tight = join(
        box(0, -7, 16.0, 1.15, z - 0.85, 1.72, 0.35),
        box(0, -12.5, 16.0, 11.8, z - 1.15, z, 0.20),
        box(0, -12.5, 16.0, 11.8, 0.8, 1.95, 0.20),
    )
    tight = tight.translate((0, -u.dy, 0))
    loose = box(0, u.dy - 4.43, 15.9, 1.0, -29, 3, 0.18)
    no_hit(loose, u["Frame"])
    no_hit(tight, u["Frame"], u["Back"], u["Carrier"])
    samples = 0
    for i in range(2):
        for angle in range(0, 91, 5):
            moving = open_cam(u, i, angle)
            no_hit(moving, u["Frame"], u["Cover"], u[f"Washer{i+1}"], u[f"Pivot{i+1}"], tight)
            samples += 1
        require(
            penetrates(u[f"Cam{i+1}"], u["Cover"].translate((0, 0, -0.50))) > 1, "no engagement"
        )
    cams = [open_cam(u, i, 90) for i in range(2)]
    stops = [u["Frame"], u[card], u["Pivot1"], u["Pivot2"], tight, *cams]
    stops.extend(u[k] for k in u.items if k.startswith(("Prism", "Signals")))
    for n in range(25):
        no_hit(window_pose(u, n * 0.25), *stops)
        samples += 1
    for n in range(1, 29):
        no_hit(window_pose(u, 6, n * 0.125), *stops)
        samples += 1
    for n in range(1, 9):
        no_hit(window_pose(u, 6, 3.5).translate((0, 0, -n * 0.4)), *stops)
        samples += 1
    require(penetrates(loose, window_pose(u, 6, 3.5)) > 2, "loose loop")
    u.log.append(
        f"PASS {samples} strap, cam, window poses. Folded 16 x 1.15 strap. Loose loop rejected."
    )
    for i in ("Inlay",) if u.daily else ("Spacer", "Inlay", "Pass"):
        x0, x1, y0, y1, z0, z1 = u.items[i].limits
        gauge = block(x0, x1, y0, y1, -18, z1, 0.36)
        no_hit(gauge, u["Frame"], *cams)
    u.add_gap("Insert to removable front cover", u["Cover"].distance(u[card]), 0.25)
    for i, s in [(1, 1), (2, -1)]:
        cap = u[f"Key{i}"]
        sw = u[f"SW{i}"]
        require(abs(cap.distance(sw) - 0.22) < 1e-4, "key gap")
        for n in range(24):
            distance = n * 0.02
            moving = cap.translate((-s * distance, 0, 0))
            obstacles(u, moving, "key sweep", {f"Key{i}", f"SW{i}"})
            require((penetrates(moving, sw) > LIMIT) == (distance > 0.22), "switch contact")
        for name in ("Frame", "Back"):
            for move in (-(STOP + 0.01), 0.29):
                require(
                    penetrates(cap.translate((s * move, 0, 0)), u[name]) > LIMIT,
                    ("key stop", move, name),
                )
            require(
                penetrates(part(u, i, 0.34).translate((-s * 0.36, 0, 0)), u[name]) > LIMIT,
                "early stop",
            )
        for n in range(14):
            delta = n * 0.02
            moving = cap.translate((s * delta, 0, 0))
            if delta <= 0.26:
                obstacles(u, moving, "rest", {f"Key{i}"})
        require(
            classify(0.22, STOP) == "trial"
            and classify(0.22, 0.61) == "excess"
            and classify(0.22, 0.34) == "early-stop"
            and classify(0.05, 0.29) == "preload-risk",
            "switch threshold",
        )
    modes = {}
    for gap in (0.15, 0.18, 0.20, 0.22, 0.24, 0.26, 0.29):
        for touch in (0.16, 0.18, 0.20, 0.22, 0.24):
            for stop in (0.42, 0.44, 0.46, 0.48, 0.50):
                state = classify(gap, stop, touch)
                modes[state] = modes.get(state, 0) + 1
    require(set(modes) == {"trial", "excess", "early-stop"}, "tolerance sensitivity")
    u.log.append(
        "PASS both key caps at 24 inward poses plus 14 outward poses. Free 0.22 then nominal 0.20, 0.04 additional displacement to hard stop. Real force and overtravel unverified."
    )
    u.log.append(
        f"HOLD individual key selection. 175 hypothetical stacks incl. early and late stops {modes}. No yield claim."
    )
    plug = box(0, u.h + 10.575, 14.20, 20.0, -1.92, 5.38, 1.30)
    obstacles(u, plug, "USB-C overmould", {"J1"})
    u.add_gap("USB-C overmould to case", min(plug.distance(u[k]) for k in ("Back", "Frame")), 0.37)
    require(penetrates(plug.translate((1.12, 0, 0)), u["Back"]) > LIMIT, "oversize control")
    require(penetrates(u["Cover"], u[card].translate((0, 0, -0.5))) > LIMIT, "oversize control")


if __name__ == "__main__":
    u = make(*sys.argv[1:])
    service(u)
    print(*u.log, sep="\n")
