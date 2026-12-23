"""Assembly renders made directly from the FE1 CAD meshes and local UI artwork."""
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
    if key.startswith("Shade"):
        return 14
    if key == "Spacer":
        return -79
    if key in ("SkyLens", "SkyBond"):
        return 116
    if key == "Inlay":
        return -89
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


def draw(model, transform, view, illum=False, profile="Daily"):
    data = json.loads((BASE / "FE1" / profile / (model + ".json")).read_text())
    w, h = data["w"], data["h"]
    for k, p in data["parts"].items():
        cat = p["category"]
        if view == "inside" and (
            k.startswith("Back") or k in ("LensBond", "ScreenLens", "Cover", "SkyLens", "SkyBond")
        ):
            continue
        if view == "board" and cat not in ("board", "graphics"):
            continue
        if view == "board" and k == "Fingers":
            continue
        if view == "flex" and (
            cat not in ("board", "graphics", "display", "loom") or k.startswith("Pack")
        ):
            continue
        if view == "port" and (
            cat not in ("board", "graphics", "optics", "window")
            or k in ("ScreenLens", "LensBond", "Cover")
        ):
            continue
        if view == "port" and k.startswith("Sky"):
            # Separate the protective sheet and the adhesive ring for the close-up.
            transform_part = transform @ shift(-14 if k == "SkyLens" else -7, 0, 0)
        else:
            transform_part = transform
        if view == "rear" and k == "Cover":
            continue
        offset = layer(k, cat) if view == "explode" else 0.0
        m = transform_part @ shift(0, h / 2 - 3.0 + data["dy"] / 2, offset)
        if p["mat"] == "shell":
            p = dict(p, mat="nylon")
        if k == "Pass":
            p = dict(p, mat="glass")
        if view == "port" and k.startswith("Prism"):
            p = dict(p, mat="tint", color="#47B7AA")
        if view == "port" and k == "U15":
            p = dict(p, mat="sensor", color="#464054")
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
        elif cat not in ("graphics", "loom") and k not in (
            "Inlay",
            "EPD",
            "Pass",
            "Glass",
            "TabAllowance",
        ):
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
        if k == "Inlay" and profile == "Daily":
            # Shade the actual perforated face instead of placing a quad over the holes.
            low = min(pt[2] for pt in p["xyz"])
            tag = paint(
                "Inlay " + model,
                card,
                "print",
                [(1, -1, low), (-1, -1, low), (-1, 0, low), (1, 0, low)],
                m,
            )
            obj.data.materials.append(tag.data.materials[0])
            bpy.data.objects.remove(tag, do_unlink=True)
            uv = obj.data.uv_layers.new()
            for f in obj.data.polygons:
                if all(abs(p["xyz"][i][2] - low) < 1e-6 for i in f.vertices):
                    f.material_index = 1
                    for l in f.loop_indices:
                        x, y, _ = p["xyz"][obj.data.loops[l].vertex_index]
                        uv.data[l].uv = (0.5 - x / w, 1 + y / h)
        if k == "Back":
            y = -h + 31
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
            (-130, -6, "AK50E", True),
            (-44, 4, "EF47E", True),
            (44, -6, "AK50E", False),
            (130, 3, "EF47E", False),
        ]:
            draw(model, pose(x, y, 0, -15, -17, -8, front), "gallery", True)
    elif view == "open":
        ratio, span = 1.56, 268
        draw("AK50E", pose(-85, -7, 0, -13, -17, -7, False), "inside")
        draw("EF47E", pose(-1, 3, 0, -13, -17, -7, False), "inside")
        draw("AK50E", pose(85, -6, 0, -13, -17, -7, True), "board")
    elif view in ("layers", "guide"):
        ratio, span, floor = 1.78, 415, -133
        front = view == "guide"
        draw(
            "EF47E" if front else "AK50E",
            pose(0, 0, 0, -14, -62 if front else 62, 2, front),
            "explode",
        )
    elif view == "port":
        ratio, span, floor = 1.79, 46, -65
        # Sensors are at x=-24.375, y=+26.45, z=1.95 after centring.
        draw("AK50E", pose(4, 0, 0, -25, 49, -7, False) @ shift(24.375, -26.45, -1.95), "port")
    elif view == "compare":
        ratio, span, floor = 1.49, 256, -65
        for x, version in [(-99, "Daily"), (-45, "Vault"), (30, "Daily"), (86, "Vault")]:
            model = "AK50E" if x < 0 else "EF47E"
            mat = pose(x, -5 if x < 0 else 3, 0, 0, -68, 0, True)
            draw(model, mat, "gallery", True, version)
    elif view == "vault":
        ratio, span, floor = 1.85, 424, -155
        draw("AK50E", pose(0, 0, 0, -12, -62, 2, True), "explode", False, "Vault")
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
            (ROOT / "docs/preview" if args.publish else BASE / "FE1") / f"fe1-{name}.png",
        )
