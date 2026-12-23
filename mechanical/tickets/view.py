"""Blender 4.3. Load the released STL and the extracted print faces unchanged."""
from pathlib import Path
import sys, argparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "preview"))
from render import (
    bpy,
    Matrix,
    Vector,
    scene,
    S,
    principled,
    pose,
    shift,
    softbox,
    studio,
    paint,
    BASE,
    ROOT,
)
from fd2_view import draw
from math import radians
from mathutils import Euler


def material(name, tint, rough=0.53):
    return principled(name, tint, 0.0, rough)[0]


def slab(dims, mat, t, name, rad=0.09):
    bpy.ops.mesh.primitive_cube_add(size=1)
    ob = bpy.context.object
    ob.name = name
    ob.scale = tuple(v * S for v in dims)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    ob.matrix_world = t
    ob.data.materials.append(mat)
    bevel = ob.modifiers.new("edge", "BEVEL")
    bevel.width = S * rad
    bevel.segments = 3
    return ob


def ticket(t, face):
    slab((42, 56, 0.44), material("Stock", "#fff6e0"), t, "Folded " + face, 0.085)
    pts = [[-21, -28, 0.221], [21, -28, 0.221], [21, 28, 0.221], [-21, 28, 0.221]]
    paint("Ink " + face, "T6/" + face, "print", pts, t)


def jacket(t, face="swap", lift=0, rear=False):
    # The frame axes match holder.py. Both gauges have 0.44 mm folded stock.
    t = t @ shift(0, -28, 0)
    bpy.ops.wm.stl_import(filepath=str(BASE / "T6/T6.stl"), use_scene_unit=False, global_scale=1.0)
    ob = bpy.context.object
    ob.name = "T6 / PA12 / single part"
    ob.matrix_world = t @ Matrix.Scale(S, 4)
    ob.data.materials.append(
        material("Sintered finish", "#23424a" if face != "give" else "#a14c2b", 0.64)
    )
    if rear or face != "out":
        ribbon = material("Webbing", "#d77439", 0.8)
        stripe = material("Selvedge", "#fbcb87", 0.7)
        length = 129 if not rear else 86
        for z in (-3.90, -2.75):
            slab((16, length, 1.15), ribbon, t @ shift(0, 28, z), "Flat strap", 0.15)
        for x in [-6.7, -6.2, 6.2, 6.7]:
            for z in (-4.48, -2.17):
                slab(
                    (0.21, length - 0.3, 0.024), stripe, t @ shift(x, 28, z), "Stitch stripe", 0.008
                )
    # Empty indicator stays at rear. The other leaves are in the same
    # thickness budget as the assembly reference.
    ticket(t @ shift(0, 28.52, 0.80), "out")
    if face != "out":
        for i in range(6):
            ticket(
                t @ shift(0, 28.52 + (lift if i == 5 else 0), 1.31 + i * 0.51),
                "swap" if face == "rest" else face,
            )
        if face == "rest":
            ticket(t @ shift(0, 28.52, 6.625), "rest")


def shoot(name, width, target):
    if name == "street":
        span, ratio = 307, 1.80
        draw("AK50D", pose(-102, 0, 9.25, 0, 0, -8, True), "gallery", True)
        jacket(pose(-36, -4, 7.6, 0, 0, 0, False), "swap", 8)
        for i in range(6):
            ticket(
                pose(18 + (i % 3) * 42.05, (0.5 - i // 3) * 56.5, 0.25, 0, 0, 0, False),
                "scene" + str(i),
            )
        tilt = (16, -9, 0)
    elif name == "states":
        span, ratio = 252, 2.12
        for i, face in enumerate(["give", "rest", "out", "swap"]):
            back = i == 3
            jacket(pose(61 * (i - 1.5), 0, 10 if back else 7.25, 0, 0, 0, back), face, 0, back)
        tilt = (21, -15, 0)
    for args in [
        (-140, 105, 262, 135, 187, 540, (1, 0.93, 0.84)),
        (190, 6, 120, 34, 215, 171, (0.82, 0.95, 1)),
        (0, 122, 45, 178, 51, 180, (1, 0.97, 0.92)),
        (-28, -154, 60, 140, 88, 130, (0.85, 0.93, 1)),
    ]:
        softbox(*args)
    bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 0, -0.001))
    bpy.context.object.data.materials.append(material("Stage", "#e0e5da", 0.86))
    rotation = Euler(tuple(radians(a) for a in tilt), "XYZ")
    bpy.ops.object.camera_add(location=rotation.to_matrix() @ Vector((0, 0, S * 520)))
    camera = bpy.context.object
    camera.rotation_euler = rotation
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = span * S
    scene.camera = camera
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width / ratio)
    scene.render.filepath = str(target / ("t6-" + name + ".png"))
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", nargs="+", choices=["street", "states"], default=["street", "states"])
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--samples", type=int, default=10)
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    for name in args.view:
        studio(args.device, args.samples)
        shoot(name, args.width, ROOT / "docs/preview" if args.publish else BASE / "T6")
