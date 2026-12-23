"""Assembly renders made directly from the FD2 CAD meshes and local UI artwork."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render import *


def layer(key, cat):
    if key.startswith(("Washer", "Pivot")):
        return -154
    if key.startswith("BoardFix"):
        return 9
    if key.startswith("BackFix"):
        return 146
    if key in ("Carrier",):
        return 38
    if key in ("Ribbon", "Stiffener", "Fingers", "TabAllowance") or cat == "display":
        return 75
    if key in ("HapticBracket",) or key.startswith("CoinFix"):
        return 62
    if key in ("LensBond", "ScreenLens"):
        return 144
    if key == "Back":
        return 116
    return dict(
        board=0,
        keys=-16,
        cell=62,
        loom=62,
        haptic=62,
        graphics=0,
        optics=-71,
        shell=-40,
        window=-128,
        latch=-149,
        insert=-101,
    )[cat]


def draw(model, transform, view, illum=False):
    data = json.loads((BASE / "FD2" / (model + ".json")).read_text())
    w, h = data["w"], data["h"]
    for k, p in data["parts"].items():
        cat = p["category"]
        if view == "inside" and (k.startswith("Back") or k in ("LensBond", "ScreenLens", "Cover")):
            continue
        if view == "board" and cat not in ("board", "graphics"):
            continue
        if view == "board" and k == "Fingers":
            continue
        if view == "flex" and (
            cat not in ("board", "graphics", "display", "loom") or k.startswith("Pack")
        ):
            continue
        if view == "rear" and k == "Cover":
            continue
        offset = layer(k, cat) if view == "explode" else 0.0
        m = transform @ shift(0, h / 2 - 4.0, offset)
        if p["mat"] == "shell":
            p = dict(p, mat="nylon")
        if illum and k.startswith("Prism"):
            palette = ["#FE8052", "#FFC164", "#B7EFE4", "#85D9DD", "#5BCCCD"]
            j = int(k[5:]) - 1
            color = palette[j if j < 5 else 9 - j]
            mat, bsdf = principled(model + k, color, 0.0, 0.31)
            bsdf.inputs["Emission Color"].default_value = as_rgba(color)
            bsdf.inputs["Emission Strength"].default_value = 0.88
        else:
            mat = material(p)
        obj = fixed_mesh(model + " " + k, p["xyz"], p["tri"], mat, m)
        if k.startswith(("LRA", "Pack")):
            for face in obj.data.polygons:
                face.use_smooth = True
        elif cat not in ("graphics", "loom") and k not in ("EPD", "Pass", "Glass", "TabAllowance"):
            for face in obj.data.polygons:
                face.use_smooth = True
            if cat not in ("optics", "cell") and not k.endswith("Bond"):
                b = obj.modifiers.new("machining highlight", "BEVEL")
                b.width = S * {
                    "board": 0.055,
                    "shell": 0.155,
                    "keys": 0.10,
                    "latch": 0.10,
                    "window": 0.063,
                }.get(cat, 0.055)
                b.segments = 3
                b.limit_method = "ANGLE"
                b.harden_normals = True
            nm = obj.modifiers.new("normal consistency", "WEIGHTED_NORMAL")
            nm.keep_sharp = True
        z = max(pt[2] for pt in p["xyz"]) + 0.026
        card = model
        if k == "Pass":
            a = w / 2 - 0.05
            y = 14.0 - h + 0.07
            low = min(pt[2] for pt in p["xyz"]) - 0.018
            paint(
                "Pass " + model,
                card,
                "print",
                [(a, y, low), (-a, y, low), (-a, -0.07, low), (a, -0.07, low)],
                m,
            )
        if k == "Back":
            y = -74 if card == "AK50D" else -86
            paint(
                "Keys " + model,
                card,
                "label",
                [(-20, y - 19, z), (20, y - 19, z), (20, y + 19, z), (-20, y + 19, z)],
                m,
            )
        if k == "EPD":
            x, y, r = -5.46, -23.0, 13.49
            paint(
                "EPD " + model,
                card,
                "screen",
                [(x - r, y - r, z), (x + r, y - r, z), (x + r, y + r, z), (x - r, y + r, z)],
                m,
            )


def compose(view, width, out):
    floor = -47
    if view == "gallery":
        ratio, span = 1.92, 377
        for x, y, model, front in [
            (-130, -6, "AK50D", True),
            (-44, 4, "EF47D", True),
            (44, -6, "AK50D", False),
            (130, 3, "EF47D", False),
        ]:
            draw(model, pose(x, y, 0, -15, -17, -8, front), "gallery", True)
    elif view == "open":
        ratio, span = 1.56, 268
        draw("AK50D", pose(-85, -7, 0, -13, -17, -7, False), "inside")
        draw("EF47D", pose(-1, 3, 0, -13, -17, -7, False), "inside")
        draw("AK50D", pose(85, -6, 0, -13, -17, -7, True), "board")
    elif view in ("layers", "guide"):
        ratio, span, floor = 1.78, 415, -133
        front = view == "guide"
        draw(
            "EF47D" if front else "AK50D",
            pose(0, 0, 0, -14, -62 if front else 62, 2, front),
            "explode",
        )
    elif view == "fold":
        ratio, span, floor = 1.80, 95, -50
        # Two views focused on the bare frame. Translate the local screen centre before rotating.
        draw("AK50D", pose(-24, 0, 0, -9, -29, 0, False) @ shift(-3, -30, 0), "flex")
        draw("AK50D", pose(25, 0, 0, 0, -73, 0, False) @ shift(-12, -30, 0), "flex")
    elif view == "compare":
        ratio, span = 1.54, 265
        for x, ver in [(-102, "FA2"), (-45, "FD2"), (33, "FA2"), (89, "FD2")]:
            model = "AK50" if x < 0 else "EF47"
            mat = pose(x, 5 if ver == "FD2" else -1, 0, 0, -75, 0, True)
            if ver == "FA2":
                device(model, mat, version="FA2")
            else:
                draw(model + "D", mat, "gallery", True)
    else:
        raise ValueError(view)
    for args in [
        (-130, 92, 253, 142, 215, 650, (1.0, 0.96, 0.88)),
        (185, 4, 117, 34, 215, 176, (0.82, 0.95, 1.0)),
        (10, 122, 37, 178, 51, 270, (1.0, 0.96, 0.86)),
        (-28, -144, 50, 140, 88, 145, (0.83, 0.93, 1.0)),
    ]:
        softbox(*args)
    bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 0, floor * S))
    bpy.context.object.data.materials.append(principled("stage", "#CBD8D8", 0.0, 0.87)[0])
    bpy.ops.object.camera_add(location=(0, 0, 20))
    cam = bpy.context.object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = span * S
    scene.camera = cam
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width / ratio)
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", nargs="+", default=["gallery"])
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--samples", type=int, default=12)
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    for name in args.view:
        studio(args.device, args.samples)
        compose(
            name,
            args.width,
            (ROOT / "docs/preview" if args.publish else BASE / "FD2") / f"fd2-{name}.png",
        )
