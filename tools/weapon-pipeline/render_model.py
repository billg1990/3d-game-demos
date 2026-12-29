"""Cycles preview renders of an exported rifle .glb (what is in the file, not the build scene).

    python render_model.py MODEL.glb OUT_DIR [--views fp_cycles,left,...] [--samples 64] [--three HARNESS] [--textures WORK_DIR]

Views: fp_cycles (the game's first-person camera from rifle_spec), left, right, top, rear34, receiver, under,
exploded (magazine out, bolt and handle back, trigger pulled), clay (rear34 without materials).
"""
import argparse
import math
import subprocess
import sys
import time
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import rifle_spec as S

# view: (azimuth, elevation, distance, target, focal length); azimuth 0 = from behind, 90 = from the right, 270 = from the left
VIEWS = {
    "left": (270, 4, 1.62, (0, 0.120, 0.000), 60),
    "right": (90, 4, 1.62, (0, 0.120, 0.000), 60),
    "top": (270, 80, 1.62, (0, 0.120, 0.020), 60),
    "rear34": (322, 24, 0.50, (-0.005, 0.085, 0.060), 40),
    "under": (250, -22, 0.55, (0, 0.110, -0.010), 40),
    "receiver": (285, 12, 0.36, (0, 0.110, 0.055), 40),
    "exploded": (296, 14, 0.62, (-0.020, 0.115, -0.010), 40),
}
SHEET = ("fp_three", "fp_cycles", "left", "right", "rear34", "exploded", "top", "clay", "atlas")


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    for obj in bpy.context.scene.objects:
        obj.rotation_mode = "QUATERNION"
    return {obj.name: obj for obj in bpy.context.scene.objects}


def explode(nodes):
    """Magazine pulled out and turned to show its top round; bolt and charging handle at full travel."""
    magazine = nodes[S.MAGAZINE]
    magazine.location += Vector((-0.115, 0.020, -0.040))
    magazine.rotation_quaternion = Quaternion((1, 0, 0), math.radians(20)) @ Quaternion((0, 1, 0), math.radians(-28))
    nodes[S.BOLT].location.y -= S.BOLT_TRAVEL
    nodes[S.CHARGING_HANDLE].location.y -= S.HANDLE_TRAVEL
    nodes[S.TRIGGER].rotation_quaternion = Quaternion((1, 0, 0), math.radians(-S.TRIGGER_PULL_DEG))


def camera(view):
    data = bpy.data.cameras.new("camera")
    cam = bpy.data.objects.new("camera", data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    data.clip_start = 0.01
    if view == "fp_cycles":
        to_blender = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
        turn = Euler([math.radians(a) for a in S.VIEW_ROTATION_DEG_GLTF], "XYZ").to_matrix().to_4x4()
        root_in_camera = Matrix.Translation(S.VIEW_POSITION_GLTF) @ turn
        cam.matrix_world = to_blender @ root_in_camera.inverted()
        data.sensor_fit, data.angle_y = "VERTICAL", math.radians(S.VIEW_FOV_DEG)
        return
    azimuth, elevation, distance, target, data.lens = VIEWS["rear34" if view == "clay" else view]
    a, e = math.radians(azimuth), math.radians(elevation)
    offset = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    cam.location = Vector(target) + offset * distance
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (-offset).to_track_quat("-Z", "Y")


def light():
    """Soft studio: grey surroundings, a warm key from the upper left, a cool rim from the right."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("studio")
    scene.world = world
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value, background.inputs["Strength"].default_value = (0.42, 0.47, 0.52, 1), 0.55
    for position, energy, size, color in (((-0.9, -0.3, 1.1), 16, 0.5, (1.0, 0.93, 0.84)), ((1.0, 0.9, 0.7), 12, 0.6, (0.80, 0.90, 1.0)),
                                          ((-0.8, 0.9, -0.3), 4, 0.8, (1.0, 1.0, 1.0))):
        data = bpy.data.lights.new("area", "AREA")
        data.energy, data.size, data.color = energy, size, color
        lamp = bpy.data.objects.new("area", data)
        scene.collection.objects.link(lamp)
        lamp.location, lamp.rotation_mode = position, "QUATERNION"
        lamp.rotation_quaternion = (Vector((0, 0.1, 0.03)) - lamp.location).to_track_quat("-Z", "Y")


def clay():
    material = bpy.data.materials.new("clay")
    bsdf = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value, bsdf.inputs["Roughness"].default_value = (0.32, 0.33, 0.34, 1), 0.5
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and obj.name != "optic_glass":
            obj.data.materials.clear()
            obj.data.materials.append(material)


def render(glb, view, path, samples=64, width=1280):
    nodes = load(glb)
    if view == "exploded":
        explode(nodes)
    if view == "clay":
        clay()
    light()
    camera(view)
    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", samples
    scene.cycles.use_denoising, scene.cycles.seed = False, 1
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    scene.render.resolution_x, scene.render.resolution_y = width, width * 9 // 16
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.filepath = str(path)
    start = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"rendered {path} in {time.time() - start:.1f} s")


def three_view(glb, path, harness, extra=""):
    """The same first-person view in Three.js, the engine of the game."""
    place, turn = (",".join(str(v) for v in values) for values in (S.VIEW_POSITION_GLTF, S.VIEW_ROTATION_DEG_GLTF))
    query = f"pos={place}&rot={turn}&fov={S.VIEW_FOV_DEG}&w=1280&h=720{extra}"
    subprocess.run(["node", f"{harness}/shot.js", str(glb), str(path.with_suffix("")), query], check=True, stdout=subprocess.DEVNULL)


def save_small(image, path, limit=500_000):
    """PNG with as many palette colours as fit into `limit` bytes."""
    for colors in (None, 256, 128, 64):
        (image if colors is None else image.quantize(colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)).save(path, optimize=True)
        if path.stat().st_size <= limit:
            return


def compose(out, textures, prefix):
    """Texture strip and contact sheet; then shrink every preview below the size limit."""
    strip = Image.new("RGB", (3 * 640 + 20, 640), "white")
    for i, name in enumerate(("color", "normal", "orm")):
        strip.paste(Image.open(textures / f"rifle_{name}.jpg").resize((640, 640), Image.Resampling.LANCZOS), (i * 650, 0))
    strip.save(out / f"{prefix}atlas.png")
    names = [n for n in SHEET if (out / f"{prefix}{n}.png").exists()]
    sheet = Image.new("RGB", (2 * 800, (len(names) + 1) // 2 * 450), (30, 32, 35))
    for i, name in enumerate(names):
        tile = Image.open(out / f"{prefix}{name}.png").convert("RGB")
        tile.thumbnail((790, 440), Image.Resampling.LANCZOS)
        sheet.paste(tile, (i % 2 * 800 + (800 - tile.width) // 2, i // 2 * 450 + (450 - tile.height) // 2))
    save_small(sheet, out / f"{prefix}sheet.png")
    for name in names:
        path = out / f"{prefix}{name}.png"
        save_small(Image.open(path).convert("RGB"), path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("glb", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--views", default="fp_cycles,left,right,top,rear34,exploded,clay")
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--prefix", default="model_")
    parser.add_argument("--three", metavar="HARNESS", help="directory of shot.js: also render the first-person view in Three.js")
    parser.add_argument("--textures", type=Path, help="work directory with rifle_*.jpg: also write the atlas strip and the contact sheet")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for name in filter(None, args.views.split(",")):
        render(args.glb.resolve(), name, out / f"{args.prefix}{name}.png", args.samples, args.width)
    if args.three:
        three_view(args.glb.resolve(), out / f"{args.prefix}fp_three.png", args.three)
    if args.textures:
        compose(out, args.textures, args.prefix)
