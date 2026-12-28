#!/usr/bin/env python
"""Render one Cycles CPU preview per exported .glb.

    /opt/venvs/asset-pipeline/bin/python tools/asset-pipeline/blender/render_previews.py \
        [--only name,...] [--models dir] [--out dir] [--view front|back|side] [--samples 96]

The shipped .glb is re-imported and rendered, so the preview shows the export,
not the in-memory source. Front views are also combined into models_sheet.png.
"""

import argparse
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parents[2]

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from bl_common import reset_scene  # noqa: E402

# Direction from model to camera in Blender axes (+Y is the model's forward).
VIEWS = {"front": (0.62, 1.0, 0.42), "back": (-0.75, -1.0, 0.45), "side": (1.0, 0.08, 0.12)}


def add_area_light(scene, centre, radius, direction, power, size, color):
    data = bpy.data.lights.new("light", "AREA")
    data.energy = power * radius * radius
    data.size = size * radius
    data.color = color
    light = bpy.data.objects.new("light", data)
    light.location = centre + Vector(direction).normalized() * radius * 4
    light.rotation_euler = (centre - light.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(light)


def frame_camera(scene, camera, points, direction, size):
    """Aim along `direction`, fit every point, and match the image shape to the model."""
    direction = Vector(direction).normalized()
    rotation = (-direction).to_track_quat("-Z", "Y")
    camera.rotation_euler = rotation.to_euler()
    right, up = rotation @ Vector((1, 0, 0)), rotation @ Vector((0, 1, 0))
    slope = math.tan(camera.data.angle / 2) * 0.93
    # smallest distance at which all points are inside, iterating on the centre
    target = sum(points, Vector()) / len(points)
    for _ in range(12):
        xs, ys, need = [], [], 0.0
        for p in points:
            q = p - target
            xs.append(q.dot(right)); ys.append(q.dot(up))
            need = max(need, q.dot(direction) + max(abs(xs[-1]), abs(ys[-1])) / slope)
        target += right * (max(xs) + min(xs)) / 2 + up * (max(ys) + min(ys)) / 2
    camera.location = target + direction * need
    # wide or tall models get a matching image shape of about size x size pixels
    aspect = min(2.0, max(0.5, (max(xs) - min(xs)) / (max(ys) - min(ys))))
    if 0.75 < aspect < 1.34:
        aspect = 1.0
    scene.render.resolution_x = round(size * math.sqrt(aspect))
    scene.render.resolution_y = round(size / math.sqrt(aspect))


def render(glb, png, view, samples, size):
    scene = reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb))
    meshes = [o for o in scene.objects if o.type == "MESH"]
    points = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    centre = sum(points, Vector()) / len(points)
    radius = max((p - centre).length for p in points)

    world = bpy.data.worlds.new("preview")
    scene.world = world
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.055, 0.058, 0.066, 1)
    background.inputs["Strength"].default_value = 1.0
    toward = Vector(VIEWS[view])
    side = toward.cross(Vector((0, 0, 1)))
    add_area_light(scene, centre, radius, toward - side * 1.1 + Vector((0, 0, 1.1)), 330, 1.0, (1, 0.96, 0.9))
    add_area_light(scene, centre, radius, toward * 0.4 + side * 1.3 + Vector((0, 0, 0.1)), 70, 3.0, (0.75, 0.86, 1))

    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.lens = 60
    scene.collection.objects.link(camera)
    scene.camera = camera
    frame_camera(scene, camera, points, toward, size)

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    scene.view_settings.view_transform = "AgX"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 100
    scene.render.filepath = str(png)
    bpy.ops.render.render(write_still=True)


def models_sheet(out):
    """Combine every front-view preview in `out` into models_sheet.png."""
    from PIL import Image, ImageDraw, ImageFont
    height, caption, tiles = 340, 22, []
    for path in sorted(p for p in out.glob("model_*.png") if not p.stem.endswith(("_back", "_side"))):
        with Image.open(path) as image:
            image = image.convert("RGB")
        image = image.resize((round(image.width * height / image.height), height), Image.LANCZOS)
        tile = Image.new("RGB", (image.width, height + caption), (24, 24, 28))
        tile.paste(image, (0, caption))
        ImageDraw.Draw(tile).text((6, 3), path.stem.removeprefix("model_"), fill=(225, 225, 225),
                                  font=ImageFont.load_default(size=14))
        tiles.append(tile)
    rows = [tiles[i:i + 3] for i in range(0, len(tiles), 3)]
    sheet = Image.new("RGB", (max(sum(t.width for t in r) for r in rows), len(rows) * (height + caption)), (24, 24, 28))
    for y, row in enumerate(rows):
        x = 0
        for tile in row:
            sheet.paste(tile, (x, y * (height + caption)))
            x += tile.width
    sheet.save(out / "models_sheet.png", optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="comma-separated model names")
    parser.add_argument("--models", type=Path, default=ROOT / "demos/01-solar-system/assets/models")
    parser.add_argument("--out", type=Path, default=HERE.parent / "previews")
    parser.add_argument("--view", choices=VIEWS, default="front")
    parser.add_argument("--samples", type=int, default=96)
    parser.add_argument("--size", type=int, default=512)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    paths = sorted(args.models.resolve().glob("*.glb"))
    if args.only:
        paths = [args.models.resolve() / f"{name}.glb" for name in args.only.split(",")]
    for glb in paths:
        start = time.time()
        suffix = "" if args.view == "front" else f"_{args.view}"
        png = out / f"model_{glb.stem}{suffix}.png"
        render(glb, png, args.view, args.samples, args.size)
        print(f"{png.name}: {png.stat().st_size / 1024:.0f} KB, {time.time() - start:.1f} s")
    if args.view == "front":
        models_sheet(out)


if __name__ == "__main__":
    main()
