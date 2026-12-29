#!/usr/bin/env python3
"""Cycles pictures of third-party / generated nature assets, in the forest kit's preview light.

    PY=/opt/venvs/asset-pipeline/bin/python          (bpy 5.3.1, numpy, Pillow)
    $PY -I render_sheet.py --dl DL sheet megakit out.jpg       contact sheet, every cell with a 1.8 m capsule
    $PY -I render_sheet.py --dl DL grove megakit out.jpg       17 trees and rocks seen from 1.7 m
    $PY -I render_sheet.py --dl DL ground megakit out.jpg      trunk, undergrowth and rocks at arm's length
    $PY -I render_sheet.py --dl . tree out.jpg "label=a.glb*1.0" ...  generated trees: full view on top, trunk from 1.7 m below

DL is the folder fetch.py filled. The camera, field of view, light, ground colour and tree positions of `grove` are
those of tools/forest-kit/treegen/previews.py (`tree_grove_eye.jpg`), so the pictures can be put side by side.

What is changed compared with the files as downloaded (a game would need the same changes):
  * every model is scaled to a stated height, because the packs' own scales are unusable or inconsistent;
  * metallic is set to 0 (the packs carry exporter defaults of 0.4 or 1 that darken everything);
  * Kenney's colours are converted from sRGB to linear (his GLB files store them unconverted, which washes them out;
    after the conversion they match the preview pictures in the pack);
  * most FBX files of the "ultimate" pack are turned upright;
  * alpha is cut at 0.5, which is how both engines will draw foliage;
  * COLOR_0 multiplies the base colour, as Godot and Three.js do (Blender's importer ignores it).
"""
import argparse
import math
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFont

MEGA = "quaternius-megakit/environment/vegetation/polypizza-stylized-nature-gltf/"
ULT = "quaternius-ultimate/ultimate-stylized-nature/sources/FBX/"
KEN = "kenney-nature/assets/kenney/nature-kit/Models/GLTF format/"
KAY = "kaykit-hex/addons/kaykit_medieval_hexagon_pack/Assets/gltf/decoration/nature/"

# key: (file, height in metres, label). Order = order on the sheet.
SETS = {
    "megakit": {
        "oak1": (MEGA + "Tree.glb", 11.5, "CommonTree"), "oak2": (MEGA + "Tree-QVOop92WmG.glb", 11.5, "CommonTree"),
        "oak3": (MEGA + "Tree-aVOxaHRPWe.glb", 9.5, "CommonTree"), "oak4": (MEGA + "Tree-qZtx0AHhcy.glb", 9, "CommonTree"),
        "oak5": (MEGA + "Tree-t9KbsfYdXz.glb", 9, "CommonTree"),
        "pine1": (MEGA + "Pine.glb", 13, "Pine"), "pine2": (MEGA + "Pine-699sFuLCN2.glb", 11, "Pine"),
        "pine3": (MEGA + "Pine-79gmlLnweB.glb", 14, "Pine"), "pine4": (MEGA + "Pine-Zt62gceKXZ.glb", 11, "Pine"),
        "pine5": (MEGA + "Pine-rfnxJv0Rqa.glb", 11, "Pine"),
        "twist1": (MEGA + "Twisted Tree.glb", 12, "TwistedTree"), "twist2": (MEGA + "Twisted Tree-GVTsMmuzv7.glb", 14, "TwistedTree"),
        "dead1": (MEGA + "Dead Tree-MlmK5488ou.glb", 9, "DeadTree"),
        "rock1": (MEGA + "Rock Medium.glb", 1.5, "Rock Medium"), "rock2": (MEGA + "Rock Medium-JQxF95498B.glb", 1.3, "Rock Medium"),
        "rock3": (MEGA + "Rock Medium-s1OJ3bBzqc.glb", 1.0, "Rock Medium"),
        "bush1": (MEGA + "Bush.glb", 1.3, "Bush"), "bush2": (MEGA + "Bush with Flowers.glb", 1.3, "Bush w. flowers"),
        "fern": (MEGA + "Fern.glb", 0.55, "Fern"), "grass1": (MEGA + "Grass.glb", 0.4, "Grass"),
        "grass2": (MEGA + "Grass Wispy.glb", 0.5, "Grass Wispy"), "grass3": (MEGA + "Tall Grass.glb", 0.6, "Tall Grass"),
        "flower": (MEGA + "Flower Group.glb", 0.5, "Flower Group"), "mushroom": (MEGA + "Mushroom.glb", 0.22, "Mushroom")},
    "ultimate": {
        "birch1": (ULT + "BirchTree_1.fbx", 10, "BirchTree"), "birch2": (ULT + "BirchTree_2.fbx", 12, "BirchTree"),
        "birch3": (ULT + "BirchTree_3.fbx", 11, "BirchTree"),
        "oak1": (ULT + "NormalTree_1.fbx", 11.5, "NormalTree"), "oak2": (ULT + "NormalTree_2.fbx", 11, "NormalTree"),
        "oak3": (ULT + "NormalTree_3.fbx", 9, "NormalTree"), "oak4": (ULT + "NormalTree_4.fbx", 9, "NormalTree"),
        "maple1": (ULT + "MapleTree_1.fbx", 11, "MapleTree"), "maple3": (ULT + "MapleTree_3.fbx", 11, "MapleTree"),
        "pine1": (ULT + "PineTree_1.fbx", 13, "PineTree"), "pine2": (ULT + "PineTree_2.fbx", 14, "PineTree"),
        "pine4": (ULT + "PineTree_4.fbx", 12, "PineTree"),
        "rock1": (ULT + "Rock_3.fbx", 1.4, "Rock"), "rock2": (ULT + "Rock_5.fbx", 1.3, "Rock"), "rock3": (ULT + "Rock_4.fbx", 1.7, "Rock"),
        "bush1": (ULT + "Bush.fbx", 1.2, "Bush"), "bush2": (ULT + "Bush_Large_Flowers.fbx", 1.3, "Bush w. flowers"),
        "grass1": (ULT + "Grass_Small.fbx", 0.4, "Grass Small"), "grass2": (ULT + "Grass_Large.fbx", 0.5, "Grass Large"),
        "flower": (ULT + "Flower_1_Clump.fbx", 0.4, "Flower Clump")},
    "kenney": {
        "oak1": (KEN + "tree_oak.glb", 10, "tree_oak"), "oak2": (KEN + "tree_detailed.glb", 10.5, "tree_detailed"),
        "oak3": (KEN + "tree_default.glb", 11.5, "tree_default"), "oak4": (KEN + "tree_fat.glb", 9, "tree_fat"),
        "oak5": (KEN + "tree_oak_dark.glb", 10, "tree_oak_dark"), "oak6": (KEN + "tree_simple.glb", 9.5, "tree_simple"),
        "pine1": (KEN + "tree_pineTallA_detailed.glb", 14, "pineTallA_det."), "pine2": (KEN + "tree_pineRoundA.glb", 12, "pineRoundA"),
        "pine3": (KEN + "tree_pineRoundC.glb", 11, "pineRoundC"), "pine4": (KEN + "tree_pineDefaultA.glb", 13, "pineDefaultA"),
        "rock1": (KEN + "stone_largeA.glb", 0.9, "stone_largeA"), "rock2": (KEN + "stone_tallA.glb", 1.8, "stone_tallA"),
        "rock3": (KEN + "stone_largeD.glb", 1.2, "stone_largeD"),
        "bush1": (KEN + "plant_bushDetailed.glb", 1.2, "bushDetailed"), "bush2": (KEN + "plant_bush.glb", 1.0, "plant_bush"),
        "grass1": (KEN + "grass.glb", 0.45, "grass"), "grass2": (KEN + "grass_large.glb", 0.5, "grass_large"),
        "flower": (KEN + "flower_yellowA.glb", 0.5, "flower_yellowA"), "log": (KEN + "log_large.glb", 0.6, "log_large"),
        "stump": (KEN + "stump_roundDetailed.glb", 0.5, "stump_rnd_det.")},
    "kaykit": {
        "oak1": (KAY + "tree_single_A.gltf", 11, "tree_single_A"), "pine1": (KAY + "tree_single_B.gltf", 12, "tree_single_B"),
        "rock1": (KAY + "rock_single_A.gltf", 1.2, "rock_single_A"), "rock2": (KAY + "rock_single_C.gltf", 1.2, "rock_single_C"),
        "rock3": (KAY + "rock_single_E.gltf", 1.2, "rock_single_E")},
    # written by try_ez_tree.mjs into DL/gen
    "ez-tree": {
        "oak1": ("gen/ez_oak_budget_lod0.glb", 11, "oak"), "oak2": ("gen/ez_oak_budget_s2_lod0.glb", 9.5, "oak"),
        "pine1": ("gen/ez_pine_budget_lod0.glb", 14, "pine"), "pine2": ("gen/ez_pine_budget_s2_lod0.glb", 11.5, "pine"),
        "birch1": ("gen/ez_aspen_preset_lod0.glb", 11, "aspen"), "birch2": ("gen/ez_aspen_s2_lod0.glb", 10, "aspen")},
}
# The FBX files of the "ultimate" pack reference no textures; the pairing below follows the pack's own Godot materials.
ULT_TEX = "quaternius-ultimate/ultimate-stylized-nature/sources/Textures/"
ULT_LEAF = {"BirchTree_Leaves": "BirchTree_Leaves", "MapleTree_Leaves": "MapleTree_Leaves", "NormalTree_Leaves": "NormalTree_Leaves",
            "PineTree_Leaves": "PineTree_Leaves", "Bush_Leaves": "Bush_Leaves", "Flowers": "Flowers", "Grass": "Grass", "Rock": "Rocks"}

GROVE_KINDS = ["oak", "pine", "birch", "oak", "pine", "birch", "oak", "pine", "birch", "pine", "oak", "pine", "birch", "oak",
               "pine", "oak", "birch"]                                   # as treegen/previews.py; no birch in a set -> oak


def b(p):
    """glTF axes (+Y up) -> Blender axes (+Z up)"""
    return (p[0], -p[2], p[1])


def linear(text):
    c = [int(text[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


def bsdf_of(material):
    return next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def plain(name, color):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    p = bsdf_of(m)
    p.inputs["Base Color"].default_value, p.inputs["Roughness"].default_value = (*linear(color), 1), 1.0
    return m


class Studio:
    def __init__(self, dl, samples):
        self.dl, self.models, self.live = dl, {}, []
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s = self.scene = bpy.context.scene
        s.render.engine = "CYCLES"
        s.cycles.device, s.cycles.samples, s.cycles.use_denoising = "CPU", samples, True
        s.cycles.max_bounces, s.cycles.transparent_max_bounces = 4, 48
        s.render.threads_mode, s.render.threads = "FIXED", 2
        s.render.use_persistent_data = True
        s.view_settings.view_transform = "Standard"
        s.world = bpy.data.worlds.new("sky")
        if s.world.node_tree is None:
            s.world.use_nodes = True
        bg = next(n for n in s.world.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs[0].default_value, bg.inputs[1].default_value = (*linear("#9db8d6"), 1), 0.6
        sun = bpy.data.lights.new("sun", "SUN")
        sun.energy, sun.color, sun.angle = 3.5, linear("#fff1d6"), math.radians(1.2)
        lamp = bpy.data.objects.new("sun", sun)
        lamp.rotation_euler = Vector(b((0.42, 0.67, 0.61))).to_track_quat("Z", "Y").to_euler()
        s.collection.objects.link(lamp)
        bpy.ops.mesh.primitive_plane_add(size=600)
        bpy.context.object.data.materials.append(plain("ground", "#5f6a3a"))
        self.grey = plain("person", "#9a9a9a")
        self.cam = s.camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        self.cam.data.clip_end = 1000
        s.collection.objects.link(self.cam)

    def load(self, key, path, height=None, factor=None):
        """Import one file; remember its meshes in world space, scaled, standing with the stored pivot at the origin."""
        if key in self.models:
            return self.models[key]
        before, mats_before = set(bpy.data.objects), set(bpy.data.materials)
        if path.suffix.lower() == ".fbx":
            bpy.ops.import_scene.fbx(filepath=str(path))
        else:
            bpy.ops.import_scene.gltf(filepath=str(path))
        bpy.context.view_layer.update()
        new = [o for o in bpy.data.objects if o not in before]
        meshes = [o.data.copy() for o in new if o.type == "MESH"]
        for me, o in zip(meshes, [o for o in new if o.type == "MESH"]):
            me.transform(o.matrix_world)
        for m in [m for m in bpy.data.materials if m not in mats_before]:
            self.fix_material(m)
            p = bsdf_of(m) if m.node_tree else None
            if "kenney-nature" in str(path) and p:                 # sRGB values stored in the linear baseColorFactor field
                c = p.inputs["Base Color"].default_value
                p.inputs["Base Color"].default_value = (*linear("#" + "".join(f"{round(v * 255):02x}" for v in c[:3])), 1)
        for o in new:
            bpy.data.objects.remove(o)
        if path.suffix.lower() == ".fbx":
            self.stand_up(meshes)
        z = [v.co.z for me in meshes for v in me.vertices]
        factor = factor or height / max(z)
        for me in meshes:
            me.transform(Matrix.Scale(factor, 4))
        self.models[key] = dict(meshes=meshes, tris=sum(len(p.vertices) - 2 for me in meshes for p in me.polygons),
                                height=max(z) * factor, factor=factor)
        return self.models[key]

    @staticmethod
    def stand_up(meshes):
        """Most FBX files of the "ultimate" pack arrive lying on their back (in Godot too), a few arrive upright, and one
        grass lies the other way round. Lying = the vertical extent is centred on 0 while a horizontal one starts at 0."""
        co = np.array([v.co for me in meshes for v in me.vertices])
        lo, hi = co.min(0), co.max(0)
        if lo[2] < -0.2 * (hi[2] - lo[2]):
            sign = 1 if -lo[1] > hi[1] else -1                     # which way is "up" pointing: -Y or +Y
            for me in meshes:
                me.transform(Matrix.Rotation(sign * -math.pi / 2, 4, "X"))

    def fix_material(self, m):
        if m.node_tree is None or bsdf_of(m) is None:
            return
        tree, p = m.node_tree, bsdf_of(m)
        base = m.name.split(".")[0]
        if base in ULT_LEAF or base in ("BirchTree_Bark", "MapleTree_Bark", "NormalTree_Bark", "PineTree_Bark"):
            for link in list(p.inputs["Base Color"].links) + list(p.inputs["Alpha"].links):
                tree.links.remove(link)                           # the maple file links to a path on its author's disk
            self.ultimate_textures(m, base)
        for link in list(p.inputs["Metallic"].links):
            tree.links.remove(link)
        p.inputs["Metallic"].default_value = 0.0
        for link in list(p.inputs["Alpha"].links):
            cut = tree.nodes.new("ShaderNodeMath")
            cut.operation, cut.inputs[1].default_value = "GREATER_THAN", 0.5
            source = link.from_socket
            tree.links.new(source, cut.inputs[0])
            tree.links.new(cut.outputs[0], p.inputs["Alpha"])
        if p.inputs["Base Color"].links:
            source = p.inputs["Base Color"].links[0].from_socket
            attr = tree.nodes.new("ShaderNodeVertexColor")        # empty layer name = active colour; black if a mesh has none
            mix = tree.nodes.new("ShaderNodeMix")
            mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
            colors = [i for i in mix.inputs if i.type == "RGBA"]
            users = [me for me in bpy.data.meshes if m.name in me.materials]
            if users and all(me.color_attributes for me in users):
                attr.layer_name = users[0].color_attributes[0].name
                mix.inputs[0].default_value = 1.0
                tree.links.new(source, colors[0])
                tree.links.new(attr.outputs[0], colors[1])
                tree.links.new([o for o in mix.outputs if o.type == "RGBA"][0], p.inputs["Base Color"])

    def ultimate_textures(self, m, base):
        tree, p, folder = m.node_tree, bsdf_of(m), self.dl / ULT_TEX

        def image(name, data=False):
            n = tree.nodes.new("ShaderNodeTexImage")
            n.image = bpy.data.images.load(str(folder / f"{name}.png"), check_existing=True)
            if max(n.image.size) > 1024:
                n.image.scale(1024, 1024)                          # the originals are 4096 px, about 22 MB each
            if data:
                n.image.colorspace_settings.name = "Non-Color"
            return n
        color = image(ULT_LEAF.get(base, base))
        tree.links.new(color.outputs[0], p.inputs["Base Color"])
        if base.endswith("Bark"):
            bump = tree.nodes.new("ShaderNodeNormalMap")
            tree.links.new(image(base + "_Normal", True).outputs[0], bump.inputs["Color"])
            tree.links.new(bump.outputs[0], p.inputs["Normal"])
        elif base != "Rock":
            tree.links.new(color.outputs[1], p.inputs["Alpha"])
        p.inputs["Roughness"].default_value = 0.9

    def place(self, key, x, z, yaw=0.0, scale=1.0):
        for me in self.models[key]["meshes"]:
            o = bpy.data.objects.new(key, me)
            o.location, o.rotation_euler, o.scale = b((x, 0, z)), (0, 0, yaw), (scale,) * 3
            self.scene.collection.objects.link(o)
            self.live.append(o)

    def person(self, x, z):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, segments=24, ring_count=12)
        o = bpy.context.object
        for v in o.data.vertices:                                  # a sphere pulled apart = capsule, 1.8 m
            v.co.z += 1.52 if v.co.z > 0.001 else 0.28
        o.location = b((x, 0, z))
        o.data.materials.append(self.grey)
        for poly in o.data.polygons:
            poly.use_smooth = True
        self.live.append(o)

    def shoot(self, eye, target, fov, size):
        """fov is vertical, in degrees. Renders what was placed since the last picture and clears it."""
        s, cam = self.scene, self.cam
        cam.location = b(eye)
        cam.rotation_euler = (Vector(b(target)) - Vector(b(eye))).to_track_quat("-Z", "Y").to_euler()
        cam.data.sensor_fit, cam.data.angle = "VERTICAL", math.radians(fov)
        s.render.resolution_x, s.render.resolution_y = size
        s.render.image_settings.file_format = "PNG"
        with tempfile.TemporaryDirectory() as tmp:
            s.render.filepath = str(Path(tmp) / "a.png")
            bpy.ops.render.render(write_still=True)
            img = Image.open(s.render.filepath).convert("RGB")
        for o in self.live:
            bpy.data.objects.remove(o)
        self.live = []
        return img


def label(img, text, size=14):
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size)
    x0, y0, x1, y1 = d.multiline_textbbox((6, 5), text, font=font)
    d.rectangle((0, 0, x1 + 6, y1 + 5), fill=(25, 28, 24))
    d.multiline_text((6, 5), text, font=font, fill=(240, 240, 235))
    return img


def grid(cells, cols):
    w, h = cells[0].size
    out = Image.new("RGB", (cols * w, math.ceil(len(cells) / cols) * h), (25, 28, 24))
    for i, c in enumerate(cells):
        out.paste(c, (i % cols * w, i // cols * h))
    return out


def sheet(st, models, cols=6):
    cells = []
    for key, (file, height, text) in models.items():
        m = st.load(key, st.dl / file, height)
        st.place(key, 0, 0, 0.4)
        big = height > 4
        st.person(height * 0.36 if big else 1.0, 0.5 if big else -0.4)
        view = height * 1.16 if big else 2.7
        img = st.shoot([0, view * 0.42 + (0 if big else 0.5), view * 2.35], [0, view * 0.52, 0], 27, (300, 330))
        cells.append(label(img, f"{text}\n{m['tris']} tris, shown {height:g} m"))
    return grid(cells, cols)


def grove(st, models):
    """Same positions, yaw, scale and camera as treegen/previews.py grove()."""
    rng = np.random.default_rng(77)
    spots = []
    while len(spots) < len(GROVE_KINDS):
        p = rng.uniform([-13, -21], [13, 3])
        if all(np.hypot(*(p - q)) > 4.6 for q in spots) and np.hypot(p[0], p[1] - 1) > 3.0 and abs(p[0]) > 1.4 + 0.05 * -p[1]:
            spots.append(p)
    turn = {}
    for kind, (x, z) in zip(GROVE_KINDS, spots):
        yaw, scale = rng.uniform(0, 6.28), rng.uniform(0.85, 1.2)
        keys = [k for k in models if k.startswith(kind) or (kind == "oak" and k.startswith("maple"))] or \
               [k for k in models if k.startswith(("twist", "oak"))]
        key = keys[turn.get(kind, 0) % len(keys)]
        turn[kind] = turn.get(kind, 0) + 1
        st.load(key, st.dl / models[key][0], models[key][1])
        st.place(key, x, z, yaw, scale)
    for key, x, z, yaw, scale in (("rock1", -1.5, -5.4, 0.7, 1.0), ("rock2", 5.7, -2.2, 2.0, 1.1), ("rock3", 2.1, 0.4, 4.0, 0.7),
                                  ("rock2", -3.4, -9.8, 5.0, 1.2), ("rock3", -3.3, 1.3, 1.0, 0.9)):
        if key not in models:
            continue
        st.load(key, st.dl / models[key][0], models[key][1])
        st.place(key, x, z, yaw, scale)
    st.person(0.9, -3.0)
    return st.shoot([0, 1.7, 5.0], [0, 3.6, -8], 68, (1280, 720))


def ground(st, models):
    """A trunk at 1.6 m, a rock, bushes and grass in front of a player who looks slightly down."""
    rng = np.random.default_rng(5)
    small = [k for k in models if k.startswith(("grass", "fern", "flower", "mushroom"))]
    use = ["oak1", "pine1", "rock1", "rock2", "bush1", "bush2", *small]
    for k in (k for k in use if k in models):
        st.load(k, st.dl / models[k][0], models[k][1])
    st.place("oak1", -0.75, 0.0, 0.4)
    st.place("pine1", 2.9, -4.2, 0.4)
    st.place("rock1", 1.5, -0.9, 0.7)
    st.place("rock2", -3.2, -4.5, 2.0)
    if "bush1" in models:
        st.place("bush1", 0.6, -3.4, 0.3)
        st.place("bush2", -2.2, -2.2, 1.3)
    grasses = [k for k in small if k.startswith("grass")]
    for i in range(170 if small else 0):
        key = grasses[i % len(grasses)] if i % 6 else small[(i // 6) % len(small)]
        x, z = rng.uniform(-4.5, 4.5), rng.uniform(-8, 1.2)
        st.place(key, x, z, rng.uniform(0, 6.28), rng.uniform(0.8, 1.25))
    return st.shoot([0.1, 1.7, 2.3], [0.1, 1.05, -0.6], 65, (1280, 720))


def trees(st, specs):
    """specs: label=file[*factor]. One column per tree."""
    top, bottom = [], []
    for i, spec in enumerate(specs):
        text, rest = spec.split("=", 1)
        file, _, factor = rest.partition("*")
        m = st.load(f"t{i}", Path(file), factor=float(factor or 1))
        h = m["height"]
        st.place(f"t{i}", 0, 0, 0.4)
        st.person(h * 0.28, 1.5)
        top.append(label(st.shoot([0, h * 0.42, h * 1.75], [0, h * 0.5, 0], 42, (370, 480)), f"{text}\n{m['tris']} tris, {h:.1f} m"))
        st.place(f"t{i}", 0, 0, 0.4)
        bottom.append(label(st.shoot([0.35, 1.7, 2.3], [0, 2.3, 0], 65, (370, 370)), "eye height 1.7 m, 2.3 m away"))
    a, c = grid(top, len(top)), grid(bottom, len(bottom))
    out = Image.new("RGB", (a.width, a.height + c.height))
    out.paste(a, (0, 0))
    out.paste(c, (0, a.height))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["sheet", "grove", "ground", "tree"])
    ap.add_argument("args", nargs="+", help="SET OUT, or for `tree`: OUT label=file*factor ...")
    ap.add_argument("--dl", type=Path, default=Path("."))
    ap.add_argument("--samples", type=int, default=48)
    a = ap.parse_args()
    st = Studio(a.dl.resolve(), a.samples)
    if a.mode == "tree":
        out, img = a.args[0], trees(st, a.args[1:])
    else:
        name, out = a.args
        img = {"sheet": sheet, "grove": grove, "ground": ground}[a.mode](st, SETS[name])
    img.save(out, quality=88, optimize=True)
    print(f"{out}: {img.width}x{img.height}, {Path(out).stat().st_size // 1024} KB")


if __name__ == "__main__":
    sys.exit(main())
