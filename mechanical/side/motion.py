"""FD2 user access. Mechanical interlocks are checked with both covers in place."""
from layout import *
from fit import open_cam, window_pose, penetrates, no_hit, LIMIT
from review import obstacles


def service(u):
    tight = join(
        box(0, -7, 16.0, 1.15, -13.4, 1.72, 0.35),
        box(0, -12.5, 16.0, 11.8, -13.65, -12.5, 0.20),
        box(0, -12.5, 16.0, 11.8, 0.8, 1.95, 0.20),
    )
    loose = box(0, -4.43, 15.9, 1.0, -29, 3, 0.18)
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
    stops = [u["Frame"], u["Pass"], u["Pivot1"], u["Pivot2"], tight, *cams]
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
    for i in ("Spacer", "Inlay", "Pass"):
        x0, x1, y0, y1, z0, z1 = u.items[i].limits
        gauge = block(x0, x1, y0, y1, -18, z1, 0.36)
        no_hit(gauge, u["Frame"], *cams)
    u.add_gap("Pass to removable front cover", u["Cover"].distance(u["Pass"]), 0.25)
    for i, s in [(1, 1), (2, -1)]:
        cap = u[f"Key{i}"]
        sw = u[f"SW{i}"]
        require(abs(cap.distance(sw) - 0.22) < 1e-4, "key gap")
        for n in range(13):
            distance = n * 0.05
            moving = cap.translate((-s * distance, 0, 0))
            obstacles(u, moving, "key sweep", {f"Key{i}", f"SW{i}"})
            require((penetrates(moving, sw) > LIMIT) == (distance > 0.22), "switch contact")
        for name in ("Frame", "Back"):
            for move in (-0.635, 0.29):
                require(
                    penetrates(cap.translate((s * move, 0, 0)), u[name]) > LIMIT,
                    ("key stop", move, name),
                )
    u.log.append(
        "PASS both plungers at 13 positions each. Switch gap 0.22, blocked at 0.635 in and 0.29 out."
    )
    plug = box(0, u.h + 10.575, 14.20, 20.0, -1.92, 5.38, 1.30)
    obstacles(u, plug, "USB-C overmould", {"J1"})
    u.add_gap("USB-C overmould to case", min(plug.distance(u[k]) for k in ("Back", "Frame")), 0.37)
    require(penetrates(plug.translate((1.12, 0, 0)), u["Back"]) > LIMIT, "oversize control")
    require(penetrates(u["Cover"], u["Pass"].translate((0, 0, -0.5))) > LIMIT, "oversize control")


if __name__ == "__main__":
    from back import make

    for model in BOARDS:
        u = make(model)
        service(u)
        print(model, *u.log, sep="\n", flush=True)
