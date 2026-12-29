"""All prop_*.jpg previews, rendered from the exported GLBs. Distances in metres, Blender axes."""
import io
import math
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

from . import stage
from .fields import lin, srgb
from .validate import Glb

SAMPLES = 32
EYE = 1.7


def save(image, path, quality=88):
    image.convert("RGB").save(path, quality=quality, optimize=True)


def row(paths, out):
    """Join panels side by side."""
    images = [Image.open(p).convert("RGB") for p in paths]
    sheet = Image.new("RGB", (sum(i.width for i in images) + 6 * (len(images) - 1), images[0].height), "white")
    x = 0
    for image in images:
        sheet.paste(image, (x, 0))
        x += image.width + 6
    save(sheet, out)


def panel(tmp, name, models, setup, eye, target, fov, size=(760, 560), sheet=None):
    """One render with the standard stage. `setup(objects)` places things."""
    stage.scene(*size, SAMPLES)
    objects = {}
    for path in models:
        objects.update(stage.load(path))
    setup(objects)
    stage.camera(eye, target, fov)
    path = Path(tmp) / f"{name}.png"
    stage.render(path)
    return path


def around(distance, azimuth, height=EYE):
    a = math.radians(azimuth)
    return distance * math.cos(a), distance * math.sin(a), height


def rock_panels(tmp, out, models):
    natural = dict(a=(5.2, 0.6), b=(5.0, 0.35), c=(2.8, 0.25), d=(2.0, 0.1), e=(1.9, 0.05))
    for letter, (distance, aim) in natural.items():
        name = f"rock_{letter}"

        def setup(o):
            stage.ground()
            stage.put(o[name], 0, 0, -0.06)

        views = [(distance, -62), (distance, 118)] + ([(2.85, -20)] if letter in "ab" else [])
        paths = [panel(tmp, f"{name}_{i}", [models / "rocks.glb"], setup, around(d, a), (0, 0, aim),
                       46 if i < 2 else 62) for i, (d, a) in enumerate(views)]
        row(paths, out / f"prop_{name}.jpg")


def group(tmp, out, models):
    def setup(o):
        stage.ground()
        stage.capsule(2.7, 1.7)
        for letter, x, y, z, yaw, scale in (
                ("a", -1.2, 1.0, -0.10, 40, 1.2), ("b", 1.3, -0.3, -0.08, 100, 1.0), ("c", -0.5, -1.4, -0.05, 10, 1.2),
                ("c", 3.3, 0.2, -0.10, 200, 0.9), ("d", 0.5, -2.0, 0, 0, 1.0), ("d", -2.4, -1.4, 0, 120, 1.3),
                ("d", 2.5, -1.7, 0, 230, 0.8), ("d", -3.4, -0.5, 0, 70, 1.0), ("e", 1.2, -2.8, 0, 0, 1.0),
                ("e", -1.3, -2.8, 0, 130, 1.2)):
            stage.put(o[f"rock_{letter}"], x, y, z, yaw, scale)

    row([panel(tmp, "group", [models / "rocks.glb"], setup, (0.8, -7.0, EYE), (0.1, 0, 0.45), 45, (1280, 720))],
        out / "prop_rocks_group.jpg")


def wood_pieces(tmp, out, models):
    props = [models / "props.glb"]

    def log(yaw, player):
        def setup(o):
            stage.ground()
            stage.put(o["log_a"], 0, 0, 0, yaw)
            if player:
                stage.capsule(1.3, 1.9)
        return setup

    row([panel(tmp, "log0", props, log(62, True), (0.4, -4.3, EYE), (0, 0, 0.25), 48),
         panel(tmp, "log1", props, log(110, False), (-1.75, -1.3, EYE), (-1.15, 0.3, 0.2), 60),
         panel(tmp, "log2", props, log(-60, False), (0.9, -2.4, EYE), (0.5, 0.1, 0.2), 60)], out / "prop_log.jpg")

    def stump(yaw, player):
        def setup(o):
            stage.ground()
            stage.put(o["stump_a"], 0, 0, 0, yaw)
            if player:
                stage.capsule(0.9, 1.1)
        return setup

    row([panel(tmp, "stump0", props, stump(30, True), (0.5, -2.8, EYE), (0.1, 0, 0.35), 44),
         panel(tmp, "stump1", props, stump(200, False), (0.4, -1.4, EYE), (0, 0, 0.28), 50)], out / "prop_stump.jpg")


def trench():
    """7 m wide, 1.2 m deep, water 1.0 m below the deck, banks at deck height (4 cm lower: no z-fight)."""
    bank = stage.plain("bank", "#6b7440")
    stage.box("near", (-30, -40, -3), (30, -3.5, -0.04), bank)
    stage.box("far", (-30, 3.5, -3), (30, 40, -0.04), bank)
    stage.box("bed", (-30, -3.5, -3), (30, 3.5, -1.2), stage.plain("bed", "#7d7158"))
    stage.box("water", (-30, -3.49, -1.19), (30, 3.49, -1.0), stage.plain("water", "#2f6d75", 0.12))


def bridge(tmp, out, models):
    def setup(player):
        def run(o):
            trench()
            stage.put(o["bridge_a"], 0, 0)
            if player:
                stage.capsule(0, -1.0)
        return run

    for name, player, eye, target, fov in (
            ("side", True, (11.0, -5.0, 2.4), (0, 0, -0.35), 42),
            ("eye", False, (0.05, -5.7, EYE), (0.0, -2.2, 0.45), 65),
            ("under", False, (4.6, -4.2, 0.35), (0, 0.2, -0.75), 55)):
        row([panel(tmp, name, [models / "props.glb"], setup(player), eye, target, fov, (1280, 720))],
            out / f"prop_bridge_{name}.jpg")


def lit_tile(glb, albedo, normal):
    """Texture pair under a slanted light, no geometry."""
    read = lambda i: np.asarray(Image.open(io.BytesIO(glb.view(glb.json["images"][i]["bufferView"]))).convert("RGB")) / 255.0
    colour, n = read(albedo), read(normal) * 2 - 1
    light = np.array([-0.45, 0.50, 0.74]) / np.linalg.norm([-0.45, 0.50, 0.74])
    shaded = lin(colour) * (0.35 + 1.0 * np.clip(n @ light, 0, None))[..., None]
    return Image.fromarray((srgb(shaded) * 255 + 0.5).astype(np.uint8))


def image_pair(glb):
    material = glb.json["materials"][0]
    source = lambda t: glb.json["textures"][t["index"]]["source"]
    return source(material["pbrMetallicRoughness"]["baseColorTexture"]), source(material["normalTexture"])


def sheet(tmp, out, models):
    size = (1600, 760)
    stage.scene(*size, SAMPLES)
    stage.ground()
    objects = {**stage.load(models / "rocks.glb"), **stage.load(models / "props.glb")}
    places = dict(rock_a=(-5.6, 0.0, 25), rock_b=(-1.7, -0.2, 20), rock_c=(1.3, -0.3, 30), rock_d=(3.0, -0.6, 20),
                  rock_e=(4.5, -0.8, 10), stump_a=(6.4, -0.3, 30), log_a=(5.0, 2.4, 78), bridge_a=(-1.5, 7.2, 90))
    for name, (x, y, yaw) in places.items():
        stage.put(objects[name], x, y, 0.0 if name[:4] != "brid" else 1.2, yaw)
    stage.capsule(2.4, 1.7)
    camera = stage.camera((0.4, -11.5, 4.6), (0.4, 1.6, 0.5), 38)
    path = Path(tmp) / "sheet.png"
    stage.render(path)
    render = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(render)
    font = ImageFont.load_default(20)
    for name, (x, y, _) in places.items():
        obj = objects[name]
        obj.data.calc_loop_triangles()
        spot = Vector((x, y - (1.0 if name[:4] != "brid" else 1.6), 0.0 if name[:4] != "brid" else 0.6))
        uv = world_to_camera_view(bpy.context.scene, camera, spot)
        text = f"{name}  {len(obj.data.loop_triangles)} tris"
        x0 = uv.x * size[0] - draw.textlength(text, font) / 2
        x0, y0 = min(max(x0, 6), size[0] - 6 - draw.textlength(text, font)), (1 - uv.y) * size[1] + 14
        draw.text((x0, y0), text, "white", font, stroke_width=2, stroke_fill="black")

    rock, wood = Glb(models / "rocks.glb"), Glb(models / "props.glb")
    tile = lit_tile(rock, *image_pair(rock))
    twice = Image.new("RGB", (2 * tile.width, 2 * tile.height))
    for i in range(4):
        twice.paste(tile, ((i % 2) * tile.width, (i // 2) * tile.height))
    atlas = lit_tile(wood, *image_pair(wood))
    wide = Image.new("RGB", (2 * atlas.width, atlas.height))
    wide.paste(atlas, (0, 0))
    wide.paste(atlas, (atlas.width, 0))
    page = Image.new("RGB", (1600, 760 + 806), "white")
    page.paste(render, (0, 0))
    page.paste(twice.resize((797, 797), Image.LANCZOS), (0, 768))
    page.paste(wide.resize((797, 797), Image.LANCZOS), (803, 768))
    save(page, out / "prop_sheet.jpg", 86)


def render_all(models, out, only=None):
    import tempfile
    models, out = Path(models), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for step in (rock_panels, group, wood_pieces, bridge, sheet):
            if only is None or step.__name__ in only:
                step(tmp, out, models)
                print("previews:", step.__name__, flush=True)
