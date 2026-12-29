"""Cycles previews of the exported plants.glb, lit like the level.

Positions are glTF ones (+Y up); `b()` converts to Blender's +Z up. A path tracer cannot light a card
the way a game does: it blocks sunlight that arrives from behind the card, whatever the authored
normal says, so half of the up-facing grass came out black. Plants are therefore shaded by the
engines' own formula (albedo x (sun x N.L + sky)) written as an emission node, with back faces keeping
the authored normal as in both demos' foliage shaders. Bushes still cast a shadow on the ground,
ground cover does not (catalogue). What this loses: shadows falling ON plants; the Godot check has them.
Studio set-up adapted from ../treegen/previews.py.
"""

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .atlas import coverage_by_mip
from .glb import read_glb
from .validate import mesh_arrays

GROUND, SOIL = "#567f31", "#5b4a33"
NO_SHADOW = {"fern_a", "grass_tuft_a", "grass_tuft_b", "flower_a", "reed_a"}
ORDER = ["bush_a", "bush_b", "fern_a", "grass_tuft_a", "grass_tuft_b", "flower_a", "reed_a"]


def b(p):
    return (p[0], -p[2], p[1])


def linear(text):
    c = [int(text[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


class Studio:
    def __init__(self, files, samples=48):
        """files: {prefix: path}; meshes are stored as prefix + node name."""
        import bpy
        from mathutils import Vector
        self.bpy, self.samples = bpy, samples
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s = self.scene = bpy.context.scene
        s.render.engine = "CYCLES"
        s.cycles.device, s.cycles.use_denoising = "CPU", True
        s.cycles.max_bounces, s.cycles.transparent_max_bounces = 3, 64
        s.render.threads_mode, s.render.threads = "FIXED", 2
        s.render.use_persistent_data = True
        s.view_settings.view_transform = "Standard"
        s.world = world = bpy.data.worlds.new("sky")
        if world.node_tree is None:
            world.use_nodes = True
        bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs[0].default_value, bg.inputs[1].default_value = (*linear("#9db8d6"), 1), 0.6
        sun = bpy.data.lights.new("sun", "SUN")
        sun.energy, sun.color, sun.angle = 3.5, linear("#fff1d6"), math.radians(1.2)
        lamp = bpy.data.objects.new("sun", sun)
        lamp.rotation_euler = Vector(b((0.42, 0.67, 0.61))).to_track_quat("Z", "Y").to_euler()
        s.collection.objects.link(lamp)
        bpy.ops.mesh.primitive_plane_add(size=400)
        self.ground = bpy.context.object
        self.materials = {"flat": self.plain("flat", GROUND), "noisy": self.noisy("noisy", GROUND, "grass"), "soil": self.noisy("soil", SOIL, "dirt"),
                          "bed": self.plain("bed", "#8f8a6c"), "grey": self.plain("grey", "#9a9a9a"), "water": self.plain("water", "#4c8a82", 0.12)}
        self.ground.data.materials.append(self.materials["flat"])
        s.camera = self.cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        s.collection.objects.link(self.cam)
        self.meshes, self.live = {}, []
        for prefix, path in files.items():
            self.load(prefix, path)

    def plain(self, name, color, roughness=1.0):
        m = self.bpy.data.materials.new(name)
        if m.node_tree is None:
            m.use_nodes = True
        p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        p.inputs["Base Color"].default_value, p.inputs["Roughness"].default_value = (*linear(color), 1), roughness
        return m

    def noisy(self, name, color, layer):
        """The kit's ground texture if it has been built, else the same average colour with painterly blotches."""
        m = self.plain(name, color)
        tree = m.node_tree
        p = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
        real = Path(__file__).resolve().parents[3] / f"shared/forest-kit/textures/ground_{layer}_albedo.jpg"
        if real.exists():
            image, where = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeNewGeometry")
            image.image = self.bpy.data.images.load(str(real))
            tile = tree.nodes.new("ShaderNodeVectorMath")
            tile.operation = "SCALE"
            tile.inputs["Scale"].default_value = 1 / 4.0             # 4 m per repeat, as in map.json
            tree.links.new(where.outputs["Position"], tile.inputs[0])
            tree.links.new(tile.outputs[0], image.inputs[0])
            tree.links.new(image.outputs[0], p.inputs["Base Color"])
            return m
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 9.0, 5.0
        coords = tree.nodes.new("ShaderNodeNewGeometry")
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        c = np.array(linear(color))
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.3, 0.7
        ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*(c * 0.62), 1), (*(c * 1.38), 1)
        tree.links.new(coords.outputs["Position"], noise.inputs["Vector"])
        tree.links.new(noise.outputs[0], ramp.inputs[0])
        tree.links.new(ramp.outputs[0], p.inputs["Base Color"])
        return m

    def load(self, prefix, path):
        bpy = self.bpy
        before, had = set(bpy.data.objects), set(bpy.data.materials)
        bpy.ops.import_scene.gltf(filepath=str(path))
        for o in sorted(set(bpy.data.objects) - before, key=lambda o: o.name):
            if o.type == "MESH":
                o.data.transform(o.matrix_world)
                self.meshes[prefix + o.name.split(".")[0]] = o.data
            bpy.data.objects.remove(o)
        for m in set(bpy.data.materials) - had:
            tree = m.node_tree
            bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
            attr = tree.nodes.new("ShaderNodeVertexColor")           # glTF multiplies COLOR_0 in; the importer does not
            attr.layer_name = "Color"
            mix = tree.nodes.new("ShaderNodeMix")
            mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
            mix.inputs[0].default_value = 1.0
            colors = [i for i in mix.inputs if i.type == "RGBA"]
            tree.links.new(bsdf.inputs["Base Color"].links[0].from_socket, colors[0])
            tree.links.new(attr.outputs[0], colors[1])
            tree.links.new([o for o in mix.outputs if o.type == "RGBA"][0], bsdf.inputs["Base Color"])
            geo = tree.nodes.new("ShaderNodeNewGeometry")            # N * (1 - 2 * backfacing)
            sign = tree.nodes.new("ShaderNodeMath")
            sign.operation = "MULTIPLY_ADD"
            sign.inputs[1].default_value, sign.inputs[2].default_value = -2.0, 1.0
            scale = tree.nodes.new("ShaderNodeVectorMath")
            scale.operation = "SCALE"
            tree.links.new(geo.outputs["Backfacing"], sign.inputs[0])
            tree.links.new(geo.outputs["Normal"], scale.inputs[0])
            tree.links.new(sign.outputs[0], scale.inputs["Scale"])
            tree.links.new(scale.outputs[0], bsdf.inputs["Normal"])
            lit = m.copy()
            lit.name = "engine_lit"
            self.engine_shading(lit.node_tree)
            for mesh in self.meshes.values():
                if mesh.materials[0] == m:
                    mesh.materials[0] = lit

    @staticmethod
    def engine_shading(tree):
        bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
        normal, albedo = bsdf.inputs["Normal"].links[0].from_socket, bsdf.inputs["Base Color"].links[0].from_socket

        def vector(op, a, b_):
            n = tree.nodes.new("ShaderNodeVectorMath")
            n.operation = op
            for socket, value in zip(n.inputs, (a, b_)):
                if isinstance(value, tuple):
                    socket.default_value = value
                else:
                    tree.links.new(value, socket)
            return n.outputs["Value" if op == "DOT_PRODUCT" else 0]

        def times(value, factor, plus, clamp):
            n = tree.nodes.new("ShaderNodeMath")
            n.operation, n.use_clamp = "MULTIPLY_ADD", clamp
            tree.links.new(value, n.inputs[0])
            n.inputs[1].default_value, n.inputs[2].default_value = factor, plus
            c = tree.nodes.new("ShaderNodeCombineXYZ")
            for socket in c.inputs:
                tree.links.new(n.outputs[0], socket)
            return c.outputs[0]

        sun = np.array(linear("#fff1d6")) * 3.5 / math.pi
        sky, bounce = np.array(linear("#9db8d6")) * 0.6, np.array(linear("#4a5a3a")) * 0.6
        toward = vector("DOT_PRODUCT", normal, b((0.42, 0.67, 0.61)))
        up = vector("DOT_PRODUCT", normal, (0.0, 0.0, 1.0))
        light = vector("ADD", vector("MULTIPLY", times(toward, 1.0, 0.0, True), tuple(sun)),
                       vector("ADD", vector("MULTIPLY", times(up, 0.5, 0.5, True), tuple(sky - bounce)), tuple(bounce)))
        glow = tree.nodes.new("ShaderNodeEmission")
        tree.links.new(vector("MULTIPLY", albedo, light), glow.inputs[0])
        target = bsdf.outputs[0].links[0].to_socket                  # keeps the importer's alpha cut-out, whatever sits behind
        alpha = bsdf.inputs["Alpha"].links[0].from_socket
        clear, mix = tree.nodes.new("ShaderNodeBsdfTransparent"), tree.nodes.new("ShaderNodeMixShader")
        tree.links.new(alpha, mix.inputs[0])
        tree.links.new(clear.outputs[0], mix.inputs[1])
        tree.links.new(glow.outputs[0], mix.inputs[2])
        tree.links.new(mix.outputs[0], target)

    def shoot(self, out, eye, target, fov, size, plants, people=(), ground="flat", trunks=(), water=None, samples=None):
        """plants: (mesh, x, y, z, yaw, scale); fov is vertical, degrees."""
        from mathutils import Vector
        bpy = self.bpy
        for o in self.live:
            bpy.data.objects.remove(o)
        self.live = []
        for name, x, y, z, yaw, scale in plants:
            o = bpy.data.objects.new(name, self.meshes[name])
            o.location, o.rotation_euler, o.scale = b((x, y, z)), (0, 0, yaw), (scale,) * 3
            o.visible_diffuse = o.visible_glossy = False
            o.visible_shadow = name.split(":")[-1] not in NO_SHADOW
            self.scene.collection.objects.link(o)
            self.live.append(o)
        for x, z in people:                                          # 1.8 m capsule
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, segments=24, ring_count=12)
            o = bpy.context.object
            for v in o.data.vertices:
                v.co.z += 1.52 if v.co.z > 0.001 else 0.28
            o.location = b((x, 0, z))
            self.finish(o, "grey")
        for x, z, r in trunks:
            bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=8, vertices=32, location=b((x, 3.9, z)))
            self.finish(bpy.context.object, "grey")
        if water is not None:
            bpy.ops.mesh.primitive_plane_add(size=1, location=b((0, water, -20)))
            bpy.context.object.scale = (60, 40, 1)
            self.finish(bpy.context.object, "water")
            bpy.ops.mesh.primitive_plane_add(size=1, location=b((0, water + 0.02, 20)))        # the bank, hides the water's edge
            bpy.context.object.scale = (60, 40, 1)
            bpy.context.object.rotation_euler = (math.radians(-1.5), 0, 0)
            bpy.context.object.location.z += 20 * math.sin(math.radians(1.5))
            self.finish(bpy.context.object, "bed")
        self.ground.data.materials[0] = self.materials[ground]
        cam, s = self.cam, self.scene
        cam.location = b(eye)
        cam.rotation_euler = (Vector(b(target)) - Vector(b(eye))).to_track_quat("-Z", "Y").to_euler()
        cam.data.sensor_fit, cam.data.angle = "VERTICAL", math.radians(fov)
        cam.data.clip_start = 0.02
        s.render.resolution_x, s.render.resolution_y = size
        s.cycles.samples = samples or self.samples
        s.render.image_settings.file_format = "PNG"
        s.render.filepath = str(out)
        bpy.ops.render.render(write_still=True)
        return Image.open(out).convert("RGB")

    def finish(self, o, material):
        o.data.materials.append(self.materials[material])
        for poly in o.data.polygons:
            poly.use_smooth = True
        self.live.append(o)


# -------------------------------------------------------------------- scenes


def font(size):
    return ImageFont.load_default(size)


def label(img, text, size=22):
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, d.textlength(text, font(size)) + 16, size + 12), fill=(20, 24, 20))
    d.text((8, 4), text, font=font(size), fill=(240, 240, 230))
    return img


def beside(images):
    out = Image.new("RGB", (sum(i.width for i in images), max(i.height for i in images)))
    x = 0
    for i in images:
        out.paste(i, (x, 0))
        x += i.width
    return out


def stacked(images):
    out = Image.new("RGB", (max(i.width for i in images), sum(i.height for i in images)))
    y = 0
    for i in images:
        out.paste(i, (0, y))
        y += i.height
    return out


def scatter(seed, count, tall, flowers, half, prefix="", clear=0.0):
    """Tufts (share `tall` of them the tall kind) and flowers over a square; spacing as in a blue-noise pattern."""
    rng = np.random.default_rng(seed)
    pts = []
    for _ in range(count + flowers):
        options = rng.uniform(-half, half, (8, 2))                   # best of 8: even, but not a grid
        if pts:
            d = np.linalg.norm(options[:, None] - np.array(pts)[None], axis=2).min(1)
            pts.append(options[d.argmax()])
        else:
            pts.append(options[0])
    out = []
    for k, (x, z) in enumerate(pts):
        if np.hypot(x, z) < clear:
            continue
        kind = "flower_a" if k >= count else "grass_tuft_b" if rng.random() < tall else "grass_tuft_a"
        out.append((prefix + kind, x, 0, z, rng.uniform(0, 6.28), rng.uniform(0.8, 1.3) if k < count else rng.uniform(0.8, 1.2)))
    return out


def make(glb, sheet, out, variants=None, only=None, scale=1.0, samples=64):
    """variants: {"cards": path, "blades": path} for the grass comparison. only: names without plant_ and suffix."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = {"": glb, **{f"{k}:": v for k, v in (variants or {}).items()}}
    st = Studio(files, samples)
    tmp = out / ".plant_tmp.png"
    doc, blob = read_glb(glb)
    tris = {n["name"]: len(mesh_arrays(doc, blob, n)["idx"]) for n in doc["nodes"]}
    px = lambda w, h: (int(w * scale), int(h * scale))
    todo = lambda name: only is None or name in only

    def save(img, name):
        img.save(out / f"plant_{name}.jpg", quality=88)
        print("  plant_" + name, flush=True)

    for name in ORDER:
        if not todo(name):
            continue
        h = {"bush_a": 1.4, "bush_b": 0.8, "reed_a": 1.3, "grass_tuft_b": 0.65}.get(name, 0.4)
        r = max(h, 0.55)
        ground = "soil" if name == "fern_a" else "flat"
        lift = 0.0
        near = st.shoot(tmp, (r * 1.5, h * 0.9 + r * 0.55, r * 1.9), (0, h * 0.42, 0), 38, px(800, 720), [(name, 0, lift, 0, 0.3, 1)], ground=ground)
        dist = 3.0 if h > 1 else 2.2 if h > 0.6 else 1.5
        eye = st.shoot(tmp, (0, 1.7, dist), (0, h * 0.5, 0), 34, px(800, 720), [(name, 0, lift, 0, 1.4, 1)], ground=ground)
        save(beside([label(near, f"{name}: {tris[name]} triangles"), label(eye, f"eye 1.7 m, {dist} m away")]), name)

    if todo("grass_compare") and variants:
        rows = []
        for title in variants:
            prefix = title + ":"
            row = []
            count = {k: len(mesh_arrays(*read_glb(variants[title]), n)["idx"]) for n in read_glb(variants[title])[0]["nodes"] for k in [n["name"]]}
            field = scatter(5, 900, 0.0, 0, 5.0, prefix)
            for dist in (1, 4, 15):
                if dist == 15:
                    plants = [(m, x * 1.0, y, z - 15, a, s) for m, x, y, z, a, s in field]
                else:
                    plants = [(m, x, y, z - dist, a, s) for m, x, y, z, a, s in scatter(6, 140 if dist == 1 else 420, 0.0, 0, 2.0 if dist == 1 else 3.4, prefix)]
                img = st.shoot(tmp, (0, 1.7, 0), (0, 0.1, -dist), {1: 50, 4: 36, 15: 24}[dist], px(620, 420), plants, ground="noisy")
                row.append(label(img, f"{title} ({count['grass_tuft_a']} triangles), {dist} m", 18))
            rows.append(beside(row))
        save(stacked(rows), "grass_compare")

    meadow = scatter(11, 600, 0.2, 40, 5.0)
    if todo("meadow_eye"):
        save(st.shoot(tmp, (0, 1.7, 5.6), (0, 0.55, 0), 50, px(1280, 720), meadow, people=[(0.9, -2.2)], ground="noisy"), "meadow_eye")
    if todo("meadow_third"):
        save(st.shoot(tmp, (0, 2.3, 4.5), (0, 0.9, 0), 55, px(1280, 720), meadow, people=[(0, 1.0)], ground="noisy"), "meadow_third")
    if todo("meadow_flat"):
        save(st.shoot(tmp, (0, 1.7, 5.6), (0, 0.55, 0), 50, px(1280, 720), meadow, people=[(0.9, -2.2)], ground="flat"), "meadow_flat")
    if todo("forest_floor"):
        plants = [("bush_a", -1.7, 0, -1.6, 0.4, 1.05), ("bush_b", 1.5, 0, -0.2, 1.0, 1.0), ("bush_a", 2.9, 0, -3.4, 2.0, 0.85), ("bush_b", -3.0, 0, 0.2, 3.0, 0.9),
                  ("fern_a", -0.5, 0, 0.5, 0.0, 1.0), ("fern_a", 0.35, 0, -0.9, 1.3, 1.2), ("fern_a", -1.2, 0, 1.2, 2.2, 0.85), ("fern_a", 0.9, 0, 1.3, 4.0, 0.95),
                  ("fern_a", 0.0, 0, -2.9, 5.0, 1.3), ("fern_a", 2.6, 0, 0.9, 0.7, 1.1), ("fern_a", -2.4, 0, -3.6, 3.7, 1.2), ("fern_a", 1.4, 0, -4.4, 2.7, 1.3)]
        save(st.shoot(tmp, (0, 1.7, 4.2), (0, 0.55, -0.6), 52, px(1280, 720), plants, ground="soil", trunks=[(-0.75, -2.2, 0.28), (2.0, -2.0, 0.2)]), "forest_floor")
    if todo("reeds_water"):
        plants = [("reed_a", -0.9, 0, -0.4, 0.5, 1.0), ("reed_a", 0.35, 0, -0.9, 2.0, 1.15), ("reed_a", 1.3, 0, -0.35, 4.0, 0.9)]
        save(st.shoot(tmp, (0, 1.9, 2.9), (0.2, 0.62, -0.7), 46, px(1280, 720), plants, ground="bed", water=0.15), "reeds_water")
    if todo("sheet"):
        cells = []
        for name in ORDER:
            h = {"bush_a": 1.4, "bush_b": 0.85, "reed_a": 1.35, "grass_tuft_b": 0.7}.get(name, 0.48)
            r = max(h, 0.6)
            img = st.shoot(tmp, (r * 0.9, h * 0.62 + r * 0.5, r * 2.2), (0, h * 0.46, 0), 36, px(440, 440), [(name, 0, 0, 0, 0.8, 1)], ground="flat" if name != "fern_a" else "soil")
            cells.append(label(img, f"{name}  {tris[name]} tris", 18))
        blank = Image.new("RGB", cells[0].size, (32, 36, 32))
        d = ImageDraw.Draw(blank)
        d.multiline_text((24, 60), "plants.glb\n7 models, 1 material each\n1 shared atlas, 1024 x 1024\n\nEach cell has its own scale.", font=font(int(22 * scale) or 8), fill=(230, 230, 220), spacing=10)
        save(stacked([beside(cells[:4]), beside(cells[4:] + [blank])]), "sheet")
    if tmp.exists():
        tmp.unlink()
    if todo("atlas"):
        atlas_check(sheet, out / "plant_atlas.png")


def atlas_check(sheet, path):
    """Colour behind the mask, the cut-out on grey and magenta, and small mips thresholded at 0.5."""
    rgb, a = sheet[..., :3].astype(float), sheet[..., 3].astype(float)
    def half(x):
        return x.reshape(512, 2, 512, 2, -1).mean((1, 3))
    solid = (a >= 128)[..., None]
    grey, magenta = (half(np.where(solid, rgb, np.array(c, float))) for c in ((128, 128, 128), (255, 0, 255)))
    cells = [("colour under the mask", half(rgb)), ("cut-out on grey", grey), ("on magenta", magenta)]
    for f in (4, 8):
        n = 1024 // f
        # premultiplication is not used by the engines: colour and alpha are averaged separately
        c = rgb.reshape(n, f, n, f, 3).mean((1, 3))
        m = a.reshape(n, f, n, f).mean((1, 3))[..., None] >= 127.5
        cells.append((f"1/{f} size, alpha cut at 0.5", np.where(m, c, 128.0).repeat(f // 2, 0).repeat(f // 2, 1)))
    images = [label(Image.fromarray(np.rint(c).astype(np.uint8)), t, 18) for t, c in cells]
    images.append(Image.new("RGB", (512, 512), (32, 36, 32)))
    d = ImageDraw.Draw(images[-1])
    d.text((16, 14), "visible share per tile: full, 1/2, 1/4, 1/8, 1/16", font=font(17), fill=(230, 230, 220))
    for k, (name, row) in enumerate(coverage_by_mip(sheet).items()):
        d.text((16, 44 + k * 25), name, font=font(17), fill=(200, 210, 190))
        d.text((170, 44 + k * 25), "   ".join(f"{v:.2f}" for v in row), font=font(17), fill=(230, 230, 220))
    sheet_img = stacked([beside(images[:3]), beside(images[3:])])
    sheet_img.quantize(200, dither=Image.Dither.NONE).save(path, optimize=True)
    print("  plant_atlas")
