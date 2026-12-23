"""Studio views of the PF1 bench fixture. Blender 4.3, no camera photographs."""
import sys, argparse, json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from render import (
    bpy,
    fixed_mesh,
    scene,
    S,
    softbox,
    studio,
    principled,
    BASE,
    ROOT,
    pose,
    shift,
    Vector,
    Matrix,
    pi,
)

mats = {}
styles = {
    "PF_BOARD": ("#125457", 0.13, 0.34),
    "BOARD": ("#152A35", 0.11, 0.39),
    "contact": ("#E9AD4A", 0.66, 0.31),
    "stud": ("#9DABB3", 0.77, 0.32),
    "collar": ("#26444B", 0.48, 0.31),
    "insulator": ("#D3C4A5", 0.04, 0.49),
    "ink": ("#EFF5ED", 0.03, 0.43),
    "chip": ("#192228", 0.1, 0.49),
    "locator": ("#C9B688", 0.02, 0.53),
}


def palette(k, c):
    m = "default"
    if k == "Head":
        m = "PF_BOARD"
    elif k == "DUT":
        m = "BOARD"
    elif k.startswith(("DUT_U1", "DUT_J1", "Washer", "Stud")):
        m = "stud"
    elif k.startswith("Nut"):
        m = "collar"
    elif k.startswith(("Probe", "SWD_post", "SWD_tail")) or k.endswith("_cu"):
        m = "contact"
    elif k.endswith("_art"):
        m = "ink"
    elif k.startswith(("Base", "Spacer")):
        m = "insulator"
    elif k.startswith(("DUT_R", "DUT_U", "PF_R")):
        m = "chip"
    elif k == "Locator":
        m = "locator"
    if (m, c) not in mats:
        mats[m, c] = principled(k, *styles.get(m, (c, 0.06, 0.43)))[0]
    return mats[m, c]


def load(m, x, y, yaw, how, amount=0):
    a = json.loads((BASE / "PF1" / (m + ".json")).read_text())
    t = pose(x, y, 0, 0, 0, yaw, False) @ shift(-a["w"] / 2, a["h"] / 2)
    for k, (points, faces, c) in a["parts"].items():
        top = k == "Head" or k.startswith(("SWD_", "PF_", "Probe_"))
        inside = k.startswith(("DUT", "Harness"))
        nut = k.startswith(("Washer_", "Nut_"))
        if how == "tool":
            if k != "Locator":
                continue
            mat = t
        elif how == "contact":
            if not top:
                continue
            mat = pose(x, y, 13.5, 0, 0, yaw, True) @ shift(-a["w"] / 2, a["h"] / 2)
        elif k == "Locator":
            continue
        elif how == "open" and (top or nut):
            continue
        else:
            dz = amount * (
                1.66
                if nut
                else 1.16
                if top
                else 0.49
                if inside
                else 0.20
                if k.startswith("Spacer")
                else 0
            )
            mat = t @ shift(0, 0, dz)
        ob = fixed_mesh(k, points, faces, palette(k, c), mat)
        if k in ("Base", "Head", "DUT", "Locator") or k.startswith(("Nut_", "Stud_", "Spacer_")):
            b = ob.modifiers.new("Edge", "BEVEL")
            b.width = S * (0.13 if k.startswith(("Base", "Nut_")) else 0.052)
            b.segments = 3
        if k.startswith(("Harness_", "Probe")) and k != "Harness_J2_mated":
            for face in ob.data.polygons:
                face.use_smooth = True


def take(args, view):
    mats.clear()
    studio(args.device, args.samples)
    scene.view_settings.exposure = 0.0
    if view == "pair":
        load("AK50D", -64, 0, -8, "open")
        load("EF47", 64, 5, 8, "complete")
        span, ratio, tilt = 287, 1.58, (52, -175, 345)
    elif view == "study":
        load("EF47D", -80, 6, -7, "contact")
        load("EF47D", -1, 5, -7, "tool")
        load("EF47D", 82, 3, -7, "complete")
        span, ratio, tilt = 303, 1.67, (0, -175, 355)
    else:
        load("AK50", 0, 4, -4, "explode", 40)
        span, ratio, tilt = 220, 1.15, (126, -206, 156)
    for spec in [
        (-132, 106, 250, 147, 250, 606, (1.0, 0.97, 0.9)),
        (170, 60, 137, 48, 190, 209, (0.82, 0.93, 1.0)),
        (14, 151, 40, 170, 68, 243, (1, 0.92, 0.77)),
        (-26, -190, 68, 154, 62, 202, (0.86, 0.95, 1.0)),
    ]:
        softbox(*spec)
    bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 0, -8.04 * S))
    bpy.context.object.data.materials.append(
        principled("surface", "#D2DCDB" if view != "study" else "#283C40", 0, 0.73)[0]
    )
    target = Vector((0, 0, S * (4 if view != "explode" else 30)))
    bpy.ops.object.camera_add(location=Vector(tilt) * S + target)
    cam = bpy.context.object
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = span * S
    scene.camera = cam
    scene.render.resolution_x = args.width
    scene.render.resolution_y = round(args.width / ratio)
    scene.render.filepath = str(
        (ROOT / "docs/preview" if args.publish else BASE) / ("PF1-" + view + ".png")
    )
    bpy.ops.render.render(write_still=True)


p = argparse.ArgumentParser()
p.add_argument("--device", default="CPU")
p.add_argument("--width", type=int, default=1250)
p.add_argument("--samples", type=int, default=28)
p.add_argument("--publish", action="store_true")
p.add_argument("--views", nargs="+", default=["pair", "study", "explode"])
opt = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
for view in opt.views:
    take(opt, view)
