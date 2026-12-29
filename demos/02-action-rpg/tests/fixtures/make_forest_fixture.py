"""Writes the small forest kit in tests/fixtures/forest/ that the world tests run on.

It has exactly the format of the real kit (shared/forest-kit/map.schema.md, version 1), but its features stand at
round, known coordinates, listed in forest/README.md, so tests can assert on them. Run it from anywhere:

    /opt/venvs/asset-pipeline/bin/python demos/02-action-rpg/tests/fixtures/make_forest_fixture.py

It needs numpy, Pillow and bpy (Blender as a Python module, for the one real model). `--no-glb` leaves the model alone.
"""
from __future__ import annotations

import json
import math
import random
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "forest"

SIZE = 100.0
N = 201                         # 0.5 m cells, like the real kit
CELL = SIZE / (N - 1)
PLAY = 40.0
WATER = -0.6

LAND = 0.38                     # ground beside the river: 2 cm under the bridge deck
SPAWN = (0.0, 20.0)
SPAWN_HEIGHT = 1.0
RIVER_Z = -10.0
DEEP = 1.2                      # water depth of the river, except at the ford
FORD_X, FORD_DEPTH = 25.0, 0.2
BRIDGE = (0.0, 0.4, RIVER_Z)    # origin on top of the deck


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def height_at_grid(x, z):
    # Spawn clearing: flat for 8 m, then blending into the land.
    clearing = 1.0 - smooth(8.0, 14.0, np.hypot(x - SPAWN[0], z - SPAWN[1]))
    h = LAND + (SPAWN_HEIGHT - LAND) * clearing
    # Gentle bumps in the north only, so that every other feature keeps its exact height.
    h = h + 0.5 * np.sin(x / 5.0) * np.cos(z / 4.0) * smooth(-19.0, -24.0, z)
    # A long 20 degree slope: rises towards the west from x = -20 to x = -36, for z = 4 to 36.
    side = smooth(0.0, 4.0, z) * (1.0 - smooth(36.0, 40.0, z))
    h = h + np.clip(-20.0 - x, 0.0, 16.0) * math.tan(math.radians(20.0)) * side
    # A short 50 degree bank: rises towards the east from x = 30 to x = 32.5, for z = 8 to 32.
    side = smooth(4.0, 8.0, z) * (1.0 - smooth(32.0, 36.0, z))
    h = h + np.clip(x - 30.0, 0.0, 2.5) * math.tan(math.radians(50.0)) * side
    # The river: flat bed 2.5 m to each side of the centreline, banks up to 5.5 m.
    ford = 1.0 - smooth(4.0, 9.0, np.abs(x - FORD_X))
    bed = WATER - (DEEP + (FORD_DEPTH - DEEP) * ford)
    bank = smooth(2.5, 5.5, np.abs(z - RIVER_Z))
    h = bed + (h - bed) * bank
    # The rim outside the playable area, left open where the river leaves the map.
    rim = smooth(41.0, 50.0, np.maximum(np.abs(x), np.abs(z))) * smooth(5.0, 12.0, np.abs(z - RIVER_Z))
    return h + 6.0 * rim


def splat_image():
    s = 256
    c = -SIZE / 2 + SIZE * (np.arange(s) + 0.5) / s
    x, z = np.meshgrid(c, c)
    sand = 1.0 - smooth(4.0, 6.5, np.abs(z - RIVER_Z))
    bank = smooth(29.0, 30.0, x) * (1.0 - smooth(32.5, 33.5, x)) * smooth(6.0, 8.0, z) * (1.0 - smooth(32.0, 34.0, z))
    rock = np.maximum(bank, smooth(44.0, 48.0, np.maximum(np.abs(x), np.abs(z)))) * (1.0 - sand)

    # An arrow that points north (-Z, up in the image) from (0, 18) to (0, 4), and an upright N to the east of it.
    ink = Image.new("L", (s, s), 0)
    draw = ImageDraw.Draw(ink)

    def px(wx, wz):
        return ((wx + SIZE / 2) / SIZE * s, (wz + SIZE / 2) / SIZE * s)

    draw.polygon([px(-0.7, 18), px(-0.7, 9), px(-2.5, 9), px(0, 4), px(2.5, 9), px(0.7, 9), px(0.7, 18)], fill=255)
    draw.line([px(5, 10), px(5, 4), px(9, 10), px(9, 4)], fill=255, width=3)
    dirt = np.asarray(ink, dtype=float) / 255.0 * (1.0 - rock) * (1.0 - sand)
    rgb = np.floor(np.stack([dirt, rock, sand], -1) * 255.0).astype(np.uint8)
    return Image.fromarray(rgb, "RGB")


# --- the one real model -------------------------------------------------------------------------------------------

def leaf_png(path):
    """A 64 x 64 cut-out leaf cluster; the colour also fills the transparent part, so edges get no dark rim."""
    img = Image.new("RGBA", (64, 64), (86, 140, 48, 0))
    draw = ImageDraw.Draw(img)
    rng = random.Random(5)
    for _ in range(14):
        cx, cy, r = rng.uniform(12, 52), rng.uniform(12, 52), rng.uniform(5, 10)
        shade = rng.randint(-14, 14)
        draw.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6], fill=(86 + shade, 140 + shade, 48 + shade // 2, 255))
    img.save(path)


def make_glb(path):
    """Two LOD nodes of a 5 m "tree": a bark trunk and leaf cards, with baked colours and wind weights in UV 2."""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    png = path.with_suffix(".leaf.png")
    leaf_png(png)

    bark = bpy.data.materials.new("bark_fixture")
    bark.use_nodes = True
    bsdf = bark.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.10, 0.062, 0.037, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9

    leaves = bpy.data.materials.new("leaves_fixture")
    leaves.use_nodes = True
    tree = leaves.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.8
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(str(png))
    image.image.pack()
    tree.links.new(image.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(image.outputs["Alpha"], bsdf.inputs["Alpha"])

    def build(name, sides, cards):
        # Blender axes: z up, model front -y. Each vertex: position, uv, bend, flutter, shade, normal
        verts, uvs, winds, cols, normals, faces, mats = [], [], [], [], [], [], []

        def vertex(p, uv, bend, flutter, shade, normal):
            verts.append(p)
            uvs.append(uv)
            winds.append((bend, flutter))
            cols.append(shade)
            normals.append(normal)
            return len(verts) - 1

        rings = [(-0.2, 0.26), (1.5, 0.2), (3.6, 0.09)]
        for k, (h, r) in enumerate(rings):
            for s in range(sides + 1):
                a = 2 * math.pi * s / sides
                n = (math.cos(a), math.sin(a), 0.0)
                vertex((n[0] * r, n[1] * r, h), (s / sides * 2, h / 2), max(h, 0) / 5, 0.0, 0.8 if k == 0 else 1.0, n)
        for k in range(len(rings) - 1):
            for s in range(sides):
                i = k * (sides + 1) + s
                faces.append((i, i + 1, i + sides + 2, i + sides + 1))
                mats.append(0)
        rng = random.Random(11)
        for c in range(cards):
            # Card centres on a sphere around (0, 0, 3.6); normals point out of the crown, as in the real kit.
            up = 1 - 2 * (c + 0.5) / cards
            a = c * 2.399963
            out = (math.sqrt(1 - up * up) * math.cos(a), math.sqrt(1 - up * up) * math.sin(a), up)
            centre = [out[0] * 1.05, out[1] * 1.05, 3.6 + out[2] * 1.0]
            t, half = rng.uniform(0, math.pi), 0.75 if cards > 20 else 1.0
            ax = (math.cos(t), math.sin(t), 0.0)
            ay = (-math.sin(t) * 0.5, math.cos(t) * 0.5, 0.866)
            quad = []
            for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
                p = tuple(centre[i] + ax[i] * (u - 0.5) * 2 * half + ay[i] * (v - 0.5) * 2 * half for i in range(3))
                d = (p[0], p[1], p[2] - 3.4)
                length = math.sqrt(sum(q * q for q in d)) or 1.0
                quad.append(vertex(p, (u, v), p[2] / 5, v, 0.75 + 0.25 * min(length / 2, 1), tuple(q / length for q in d)))
            faces.append(tuple(quad))
            mats.append(1)

        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, [], faces)
        mesh.materials.append(bark)
        mesh.materials.append(leaves)
        uv0 = mesh.uv_layers.new(name="UVMap")
        uv1 = mesh.uv_layers.new(name="wind")
        col = mesh.color_attributes.new(name="Color", type="FLOAT_COLOR", domain="POINT")
        for i, shade in enumerate(cols):
            col.data[i].color = (shade, shade, shade, 1.0)
        for poly, mat in zip(mesh.polygons, mats):
            poly.material_index = mat
            poly.use_smooth = True
            for loop in poly.loop_indices:
                v = mesh.loops[loop].vertex_index
                uv0.data[loop].uv = uvs[v]
                uv1.data[loop].uv = (winds[v][0], 1.0 - winds[v][1])     # the exporter flips V of every UV set
        mesh.normals_split_custom_set_from_vertices(normals)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new(name, mesh))

    build("tree_fixture_lod0", 10, 48)
    build("tree_fixture_lod1", 5, 14)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", export_vertex_color="ACTIVE",
                              export_all_vertex_colors=True, export_yup=True, export_animations=False)
    png.unlink()
    force_mask(path)


def force_mask(path):
    """Blender writes alpha-textured materials as BLEND; the kit's contract is MASK."""
    data = path.read_bytes()
    size, _ = struct.unpack_from("<II", data, 12)
    doc = json.loads(data[20:20 + size])
    for material in doc["materials"]:
        if material["name"].startswith("leaves"):
            material.update(alphaMode="MASK", alphaCutoff=0.5, doubleSided=True)
        else:
            material.pop("doubleSided", None)
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    rest = data[20 + size:]
    path.write_bytes(struct.pack("<IIIII", 0x46546C67, 2, 20 + len(text) + len(rest), len(text), 0x4E4F534A) + text + rest)


# --- the map ------------------------------------------------------------------------------------------------------

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "models").mkdir(exist_ok=True)
    line = -SIZE / 2 + CELL * np.arange(N)
    x, z = np.meshgrid(line, line)                      # row = z index (row 0 = north), column = x index
    h = height_at_grid(x, z)
    low, high = -2.0, 14.0
    assert low < h.min() and h.max() < high, (h.min(), h.max())
    grid = np.round((h - low) / (high - low) * 65535).astype("<u2")
    grid.tofile(OUT / "terrain_height.bin")
    metres = low + grid.astype(float) / 65535 * (high - low)

    def ground(px, pz):
        fx, fz = (px + SIZE / 2) / CELL, (pz + SIZE / 2) / CELL
        i, j = min(int(fx), N - 2), min(int(fz), N - 2)
        tx, tz = fx - i, fz - j
        a = metres[j, i] * (1 - tx) + metres[j, i + 1] * tx
        b = metres[j + 1, i] * (1 - tx) + metres[j + 1, i + 1] * tx
        return round(float(a * (1 - tz) + b * tz), 3)

    splat_image().save(OUT / "terrain_splat.png")

    rng = random.Random(20)
    chunk = 25.0

    def free(px, pz, spacing, taken):
        """Not in the river, the clearing, on the bank or the bridge ends, and not on top of another one."""
        if abs(pz - RIVER_Z) < 7.5 or math.hypot(px - SPAWN[0], pz - SPAWN[1]) < 9.0 or 28 < px < 35:
            return False
        if abs(px) < 11 and 2 < pz < 20:
            return False
        return all(math.hypot(px - a, pz - b) > spacing for a, b in taken)

    trunks = []

    def scatter(count, spacing, low_scale, high_scale, taken, fixed=(), limit=47.0):
        items = [tuple(f) for f in fixed]
        taken.extend((f[0], f[1]) for f in fixed)
        while len(items) < count:
            px, pz = round(rng.uniform(-limit, limit), 3), round(rng.uniform(-limit, limit), 3)
            if free(px, pz, spacing, taken):
                taken.append((px, pz))
                items.append((px, pz, round(rng.uniform(0, 2 * math.pi), 3), round(rng.uniform(low_scale, high_scale), 3)))
        return items

    def entry(model, items):
        items = sorted(items, key=lambda q: (math.floor((q[1] + SIZE / 2) / chunk), math.floor((q[0] + SIZE / 2) / chunk), q[0]))
        data = []
        for px, pz, yaw, scale in items:
            data += [px, ground(px, pz), pz, yaw, scale]
        return {"model": model, "count": len(items), "data": data}

    # Fixed ones first: tests know these positions (see README.md).
    instances = [
        entry("tree_fixture", scatter(26, 5.0, 0.9, 1.3, trunks, [(12.0, 14.0, 0.0, 1.0), (-12.0, 14.0, 1.5, 1.25)])),
        entry("tree_oak_x", scatter(24, 5.0, 0.8, 1.2, trunks, [(14.0, 26.0, 0.0, 1.0)])),
        entry("tree_pine_x", scatter(24, 5.0, 0.8, 1.2, trunks)),
        entry("rock_x", scatter(16, 4.0, 0.6, 1.4, trunks, [(-8.0, 26.0, 0.7, 1.0)])),
        entry("bush_x", scatter(24, 2.0, 0.7, 1.3, trunks)),
        entry("log_x", [(16.0, 4.0, round(math.pi / 2, 5), 1.0)]),
        entry("grass_x", scatter(420, 0.3, 0.8, 1.3, []) +
              [(round(-6 + 0.45 * (k % 12), 3), round(24 + 0.45 * (k // 12), 3), round(k * 1.1 % 6.283, 3), 1.0) for k in range(96)]),
        {"model": "bridge_x", "count": 1, "data": [BRIDGE[0], BRIDGE[1], BRIDGE[2], 0.0, 1.0]},
    ]

    def model(category, file, lods, distances, cull, radius, height, colliders, wind, shadow=True):
        return {"category": category, "file": file, "lods": [{"node": n, "triangles": t} for n, t in lods],
                "lod_distances_m": distances, "cull_distance_m": cull, "bounds": {"radius_m": radius, "height_m": height},
                "colliders": colliders, "wind": wind, "cast_shadow": shadow}

    def trunk(radius):
        return [{"type": "cylinder", "center": [0, 2.0, 0], "radius": radius, "height": 4.0}]

    layer = lambda name, tile, rough: {"albedo": f"textures/ground_{name}_albedo.jpg", "normal": f"textures/ground_{name}_normal.jpg",
                                       "tile_m": tile, "roughness": rough}
    doc = {
        "version": 1,
        "name": "fixture",
        "generator": {"tool": "demos/02-action-rpg/tests/fixtures/make_forest_fixture.py", "seed": 20},
        "world": {"size_m": SIZE, "playable_min": [-PLAY, -PLAY], "playable_max": [PLAY, PLAY], "chunk_size_m": chunk},
        "terrain": {"samples": N, "height_file": "terrain_height.bin", "height_min_m": low, "height_max_m": high,
                    "splat_file": "terrain_splat.png", "splat_channels": ["dirt", "rock", "sand"], "base_layer": "grass",
                    "layers": {"grass": layer("grass", 4.0, 0.95), "dirt": layer("dirt", 4.0, 0.9),
                               "rock": layer("rock", 5.0, 0.8), "sand": layer("sand", 3.0, 0.85)}},
        "water": {"level_m": WATER,
                  "river": {"points": [[float(px), RIVER_Z, 4.0] for px in range(-50, 51, 10)], "max_depth_m": DEEP, "flow_speed_mps": 0.6},
                  "appearance": {"shallow_color": "#5fa39a", "deep_color": "#1f4d55", "depth_fade_m": 1.0,
                                 "opacity_shallow": 0.35, "opacity_deep": 0.9, "roughness": 0.08, "foam_color": "#eef6f2",
                                 "foam_shore_width_m": 0.35, "wave_height_m": 0.03, "wave_length_m": 1.6}},
        "models": {
            "tree_fixture": model("tree", "models/tree_fixture.glb", [("tree_fixture_lod0", 136), ("tree_fixture_lod1", 48)], [24.0], None,
                                  2.0, 5.4, trunk(0.25), "tree"),
            "tree_oak_x": model("tree", "models/missing.glb", [("oak_lod0", 5000), ("oak_lod1", 600)], [32.0], None, 3.6, 8.0, trunk(0.3), "tree"),
            "tree_pine_x": model("tree", "models/missing.glb", [("pine_lod0", 5000), ("pine_lod1", 600)], [32.0], None, 2.2, 11.0, trunk(0.25), "tree"),
            "rock_x": model("rock", "models/missing.glb", [("rock_x", 700)], [], None, 1.4, 1.6,
                            [{"type": "cylinder", "center": [0, 0.7, 0], "radius": 1.1, "height": 1.6}], "none"),
            "bush_x": model("bush", "models/missing.glb", [("bush_x", 600)], [], 90.0, 0.9, 1.3, [], "plant"),
            "grass_x": model("groundcover", "models/missing.glb", [("grass_x", 40)], [], 45.0, 0.3, 0.45, [], "plant", False),
            "log_x": model("prop", "models/missing.glb", [("log_x", 500)], [], None, 2.0, 0.6,
                           [{"type": "box", "center": [0, 0.28, 0], "size": [0.6, 0.56, 4.0]}], "none"),
            "bridge_x": model("prop", "models/missing.glb", [("bridge_x", 2500)], [], None, 6.2, 1.0,
                              [{"type": "box", "center": [0, -0.1, 0], "size": [2.4, 0.2, 12.0], "walkable": True},
                               {"type": "box", "center": [-1.1, 0.5, 0], "size": [0.12, 1.0, 12.0]},
                               {"type": "box", "center": [1.1, 0.5, 0], "size": [0.12, 1.0, 12.0]}], "none"),
        },
        "instances": instances,
        "gameplay": {
            "spawn": {"position": [SPAWN[0], ground(*SPAWN), SPAWN[1]], "yaw": round(math.pi, 5)},    # faces north
            # The second one hangs 3 m too high on purpose: the game has to put it on the ground.
            "targets": [{"position": [-15.0, ground(-15, -25), -25.0], "yaw": 0.0},
                        {"position": [6.0, round(ground(6, 27) + 3.0, 3), 27.0], "yaw": 2.5}],
            "max_wade_depth_m": 0.4,
            "landmarks": [{"name": "clearing_spawn", "type": "clearing", "position": [SPAWN[0], ground(*SPAWN), SPAWN[1]], "radius_m": 8.0},
                          {"name": "bridge", "type": "bridge", "position": list(BRIDGE), "radius_m": 6.0},
                          {"name": "ford", "type": "ford", "position": [FORD_X, ground(FORD_X, RIVER_Z), RIVER_Z], "radius_m": 4.0}],
            "paths": [{"name": "main", "width_m": 1.4, "points": [[0, 18], [0, 4]]}],
        },
        "environment": {
            "sun": {"direction": [0.42, 0.67, 0.612], "color": "#fff1d6", "intensity": 1.0},
            "ambient": {"sky_color": "#9db8d6", "ground_color": "#4a5a3a", "intensity": 0.5},
            "sky": {"zenith_color": "#3f78c8", "horizon_color": "#bcd6ea", "ground_color": "#3c4a34", "sun_disc_deg": 1.2},
            "fog": {"color": "#b9cfdc", "density": 0.012, "start_m": 30.0, "end_m": 170.0},
            "wind": {"direction": [0.8, 0.0, 0.6], "strength": 1.0},
            "exposure": 1.0, "tonemap": "filmic"},
        "views": [
            {"name": "spawn_eye", "position": [0.0, 2.7, 24.0], "target": [0.0, 1.0, 0.0], "fov_deg": 70.0},
            {"name": "river_bank", "position": [-9.0, 1.9, -3.5], "target": [2.0, -0.6, -11.0], "fov_deg": 65.0},
            {"name": "ford", "position": [19.0, 1.6, -3.0], "target": [27.0, -0.6, -11.0], "fov_deg": 65.0}],
    }
    (OUT / "map.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    if "--no-glb" not in sys.argv:
        make_glb(OUT / "models" / "tree_fixture.glb")


if __name__ == "__main__":
    main()
