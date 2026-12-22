"""Render a metric CadQuery scene in Blender 4.3. No retouching or manual transforms.
Use --background --factory-startup --python render.py -- --view faces
"""
import argparse
from pathlib import Path
import json, math, sys
import bpy
from mathutils import Vector, Matrix, Euler
from math import radians, pi

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / ".work" / "mcad"
S = 0.025
scene = bpy.context.scene
caches = {}


def as_rgba(s):
    # Convert sRGB artwork swatches to linear light.
    def f(c):
        return c / 12.92 if c < 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return [f(int(s[j : j + 2], 16) / 255) for j in (1, 3, 5)] + [1.0]


def principled(label, swatch, metal=0.0, rough=0.43):
    m = bpy.data.materials.new(label)
    m.use_nodes = True
    n = m.node_tree.nodes
    p = n.get("Principled BSDF")
    p.inputs["Base Color"].default_value = as_rgba(swatch)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    return m, p


def material(part):
    tag = part["mat"]
    if tag in caches:
        return caches[tag]
    metal, rough = {
        "metal": (0.75, 0.29),
        "gold": (0.74, 0.28),
        "screw": (0.42, 0.28),
        "cell": (0.55, 0.33),
        "glass": (0.0, 0.095),
        "nylon": (0.04, 0.54),
        "lid": (0.05, 0.49),
        "card": (0.13, 0.3),
        "jst": (0, 0.38),
        "cap": (0.06, 0.36),
        "pcb": (0.08, 0.40),
        "guide": (0.02, 0.42),
        "epd": (0.16, 0.3),
        "lead": (0.06, 0.32),
        "button": (0.05, 0.48),
    }.get(tag, (0.03, 0.40))
    c = {
        "glass": "#D9F3F3",
        "nylon": "#1C3039",
        "lid": "#2E454F",
        "cap": "#F26127",
        "button": "#EF6727",
        "tp": "#F0EAD8",
        "guide": "#C4DCDB",
        "screw": "#7E939C",
        "jst": "#F9F1D3",
        "ic": "#172028",
        "light": "#E7E3CF",
        "tape": "#BC9161",
        "marker": "#FFE38A",
        "card": "#224C53",
    }.get(tag, part["color"])
    m, p = principled(tag, c, metal, rough)
    tree = m.node_tree
    new = tree.nodes.new
    connect = tree.links.new
    if tag == "glass":
        # Clear flat PC represented by thin reflecting surfaces, avoiding internal caustic noise.
        p.inputs["Base Color"].default_value = as_rgba("#1C4651")
        p.inputs["Specular IOR Level"].default_value = 0.62
        mix = new("ShaderNodeMixShader")
        clear = new("ShaderNodeBsdfTransparent")
        # Thin visualization, without Snell refraction. Use a symmetric angular weight
        # so the second interface does not falsely trap oblique rays in an exploded sheet.
        facing = new("ShaderNodeLayerWeight")
        power = new("ShaderNodeMath")
        power.operation = "POWER"
        power.inputs[1].default_value = 3.0
        connect(facing.outputs["Facing"], power.inputs[0])
        add = new("ShaderNodeMath")
        add.operation = "MULTIPLY_ADD"
        add.inputs[1].default_value = 0.61
        add.inputs[2].default_value = 0.085
        connect(power.outputs[0], add.inputs[0])
        connect(add.outputs[0], mix.inputs[0])
        connect(clear.outputs[0], mix.inputs[1])
        connect(p.outputs[0], mix.inputs[2])
        connect(mix.outputs[0], tree.nodes.get("Material Output").inputs["Surface"])
    if tag in ["lid", "nylon", "cap", "button", "ic", "cell", "coating", "guide", "pcb"]:
        freq = 240 if tag in ["button", "cap"] else 170
        tex = new("ShaderNodeTexCoord")
        noise = new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = freq
        noise.inputs["Detail"].default_value = 2.0
        bump = new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.23 if tag in ("lid", "nylon") else 0.12
        bump.inputs["Distance"].default_value = 0.0007
        connect(tex.outputs["Object"], noise.inputs["Vector"])
        connect(noise.outputs["Fac"], bump.inputs["Height"])
        connect(bump.outputs["Normal"], p.inputs["Normal"])
    caches[tag] = m
    return m


def fixed_mesh(key, verts, faces, mat, transform):
    mesh = bpy.data.meshes.new(key)
    mesh.from_pydata([tuple(S * x for x in pt) for pt in verts], [], faces)
    mesh.update()
    obj = bpy.data.objects.new(key, mesh)
    scene.collection.objects.link(obj)
    obj.matrix_world = transform
    obj.data.materials.append(mat)
    return obj


def paint(key, model, face, pts, transform):
    m, p = principled(key, "#ffffff", 0, 0.54 if face == "screen" else 0.36)
    tree = m.node_tree
    p.inputs["Specular IOR Level"].default_value = 0.23 if face == "print" else 0.14
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(BASE / f"{model}-{face}.png"), check_existing=True)
    tex.interpolation = "Closest" if face == "screen" else "Linear"
    if face == "screen":
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = as_rgba("#16222A")
        ramp.color_ramp.elements[1].color = as_rgba("#E7E9D8")
        tree.links.new(tex.outputs[0], ramp.inputs[0])
        tree.links.new(ramp.outputs[0], p.inputs[0])
    else:
        tree.links.new(tex.outputs[0], p.inputs[0])
    o = fixed_mesh(key, pts, [(0, 1, 2, 3)], m, transform)
    layer = o.data.uv_layers.new()
    for i, v in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        layer.data[i].uv = v
    return o


def shift(x=0, y=0, z=0):
    return Matrix.Translation(Vector((x * S, y * S, z * S)))


def pose(x, y, z, rx, ry, rz, front):
    return (
        shift(x, y, z)
        @ Euler([radians(v) for v in (rx, ry, rz)], "XYZ").to_matrix().to_4x4()
        @ Matrix.Rotation(pi if front else 0, 4, "Y")
    )


def explode(k, cat):
    if k.startswith(("Washer", "Pivot")):
        return -141.0
    if k.startswith("BoardFix"):
        return 9
    return dict(
        window=-114,
        latch=-132,
        insert=-87,
        optics=-58,
        shell=-35,
        board=0,
        keys=-12,
        graphics=0,
        loom=19,
        support=41,
        display=82,
        power=82,
        haptic=82,
        rear=128,
        fastener=149,
    )[cat]


VERSION = "FA1"


def device(model, transform, explode_parts=False, pcb_only=False, version=None, looms=False):
    folder = BASE / "FA2" if (version or VERSION) == "FA2" else BASE
    data = json.loads((folder / (model + ".json")).read_text())
    w, h = data["w"], data["h"]
    for k, part in data["parts"].items():
        cat = part["category"]
        if pcb_only and cat not in ("board", "graphics"):
            continue
        if (
            looms
            and cat not in ("board", "graphics", "loom", "haptic", "power")
            and not k.startswith("BoardFix")
        ):
            continue
        if k.startswith("Strand"):
            shade = [
                "#E75731",
                "#1D1D26",
                "#4165E1",
                "#F5CE35",
                "#5BBD7F",
                "#CC592F",
                "#E3DCCB",
                "#8E56B1",
            ][int(k[-1]) - 1]
            part = dict(part, mat=k, color=shade)
        dz = explode(k, cat) if explode_parts else 0.0
        # Keep the two small collars with their respective leads in the drawing.
        matrix = transform @ shift(0, h / 2 - 2.6, dz)
        obj = fixed_mesh(model + " " + k, part["xyz"], part["tri"], material(part), matrix)
        if k.startswith("Strand"):
            for f in obj.data.polygons:
                f.use_smooth = True
        if cat not in ("graphics", "loom") and k not in ("Active", "Pass"):
            for poly in obj.data.polygons:
                poly.use_smooth = True
            if cat in (
                "window",
                "shell",
                "keys",
                "support",
                "latch",
                "rear",
                "board",
                "fastener",
                "power",
                "mount",
                "display",
            ):
                b = obj.modifiers.new("tiny highlight at hard manufacturing edges", "BEVEL")
                b.width = S * (
                    {
                        "board": 0.064,
                        "shell": 0.18,
                        "keys": 0.10,
                        "rear": 0.1,
                        "latch": 0.12,
                        "window": 0.16,
                    }.get(cat, 0.055)
                )
                b.segments = 3
                b.limit_method = "ANGLE"
                b.harden_normals = True
            nm = obj.modifiers.new("normals", "WEIGHTED_NORMAL")
            nm.keep_sharp = True
        if k == "Pass":
            a = w / 2 - 0.05
            z = min(pt[2] for pt in part["xyz"]) - 0.018
            paint(
                "Insert " + model,
                model,
                "print",
                [(a, -h + 0.07, z), (-a, -h + 0.07, z), (-a, -0.07, z), (a, -0.07, z)],
                matrix,
            )
        if k == "Back":
            y = -80 if model == "AK50" else -90
            z = max(pt[2] for pt in part["xyz"]) + 0.06
            paint(
                "Operating label " + model,
                model,
                "label",
                [(-20, y - 19, z), (20, y - 19, z), (20, y + 19, z), (-20, y + 19, z)],
                matrix,
            )
        if k == "Active":
            r = 13.8
            y = -36.76 - data["dy"]
            z = max(pt[2] for pt in part["xyz"]) + 0.023
            paint(
                "Page " + model,
                model,
                "screen",
                [(-r, y - r, z), (r, y - r, z), (r, y + r, z), (-r, y + r, z)],
                matrix,
            )


def softbox(x, y, z, w, h, power, colour):
    bpy.ops.object.light_add(type="AREA", location=(x * S, y * S, z * S))
    lamp = bpy.context.object
    lamp.data.shape = "RECTANGLE"
    lamp.data.size = w * S
    lamp.data.size_y = h * S
    lamp.data.energy = power
    lamp.data.color = colour
    lamp.rotation_euler = (-lamp.location).to_track_quat("-Z", "Y").to_euler()


def studio(dev, quality):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene.render.engine = "CYCLES"
    if dev != "CPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.refresh_devices()
        active = [d for d in prefs.devices if d.type == "OPTIX" and dev in d.name]
        if not active:
            raise RuntimeError(
                "Requested GPU unavailable: " + str([(d.type, d.name) for d in prefs.devices])
            )
        for d in prefs.devices:
            d.use = d == active[0]
            if d.use:
                print("Device", d.name)
        scene.cycles.device = "GPU"
    scene.cycles.samples = quality
    scene.cycles.max_bounces = 6
    scene.cycles.transparent_max_bounces = 14
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.017 if quality > 20 else 0.075
    scene.cycles.seed = 102
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.53, 0.66, 0.80, 1)
    bg.inputs[1].default_value = 0.53
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.12
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100


def shoot(view, m, width, out):
    ratio = 1.28
    span = 220
    floor = -43
    backdrop = "#CFDAD7"
    if view == "gallery":
        ratio = 1.98
        span = 390
        device("AK50", pose(-132, -5, 0, -15, -16, -8, True))
        device("EF47", pose(-45, 1, 0, -15, -16, -8, True))
        device("AK50", pose(45, -8, 0, -15, -16, -8, False))
        device("EF47", pose(132, 4, 0, -15, -16, -8, False))
    elif view in ("faces", "backs"):
        device("AK50", pose(-48, -7, 0, -19, -24, -8, view == "faces"))
        device("EF47", pose(44, 8, 0, -19, -24, -8, view == "faces"))
    elif view in ("stack", "layers"):
        ratio = 1.85
        span = 447 if m == "EF47" else 413
        floor = -139
        front = view == "layers"
        device(m, pose(0, 0, 0, -13, -58 if front else 58, 2, front), True)
    elif view == "wires":
        span = 137
        ratio = 1.33
        floor = -18
        device("AK50", pose(-34, 8, 0, 4, -8, 0, False), looms=True)
        device("EF47", pose(34, 15, 0, 4, -8, 0, False), looms=True)
    elif view == "profiles":
        span = 270
        ratio = 1.60
        floor = -46
        for x, ver in [(-100, "FA1"), (-45, "FA2"), (33, "FA1"), (88, "FA2")]:
            device("AK50" if x < 0 else "EF47", pose(x, 0, 0, 0, -75, 0, True), version=ver)
    elif view == "board":
        span = 174
        ratio = 1.20
        floor = -26
        device(m, pose(-36, -4, 0, -12, -18, -5, True), False, True)
        device(m, pose(34, 5, 0, -12, -18, -5, False), False, True)
    else:
        raise ValueError(view)
    for x, y, z, w, h, p, c in [
        (-130, 92, 253, 142, 215, 650, (1.0, 0.96, 0.88)),
        (185, 4, 117, 34, 215, 176, (0.82, 0.95, 1.0)),
        (10, 122, 37, 178, 51, 270, (1.0, 0.96, 0.86)),
        (-28, -144, 50, 140, 88, 145, (0.83, 0.93, 1.0)),
    ]:
        softbox(x, y, z, w, h, p, c)
    bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 0, floor * S))
    bpy.context.object.data.materials.append(principled("stage", backdrop, 0.0, 0.87)[0])
    bpy.ops.object.camera_add(location=(0, 0, 20))
    cam = bpy.context.object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = span * S
    scene.camera = cam
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width / ratio)
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)


def main():
    ap = argparse.ArgumentParser()
    global VERSION
    ap.add_argument("--design", choices=["FA1", "FA2"], default="FA1")
    ap.add_argument("--model", default="AK50")
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--width", type=int, default=1000)
    ap.add_argument("--view", default="faces")
    ap.add_argument("--out")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    VERSION = args.design
    studio(args.device, args.samples)
    shoot(
        args.view,
        args.model,
        args.width,
        (ROOT / args.out).resolve() if args.out else BASE / (args.view + ".png"),
    )


if __name__ == "__main__":
    main()
