"""Writes the tiny hand-made sample map in shared/forest-kit/sample/.

It exists so that the two game loaders can be written and tested before the real level
generator has run. Layout and fields follow shared/forest-kit/map.schema.md, version 1.
Run:  /opt/venvs/asset-pipeline/bin/python tools/forest-kit/sample/make_sample.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[3] / "shared" / "forest-kit" / "sample"
SIZE = 200.0
N = 41                       # coarse on purpose: loaders must not assume 401
CELL = SIZE / (N - 1)
WATER = -0.6


def river_z(x):
    """Centreline of the sample river: runs west -> east, north of the spawn."""
    return -20.0 + 12.0 * np.sin(x / 30.0)


def height_fn(x, z):
    h = 1.2 * np.sin(x / 23.0) * np.cos(z / 31.0) + 0.6 * np.sin((x + z) / 11.0)
    d = np.abs(z - river_z(x))                                   # distance to the river (approx.)
    valley = np.clip(d / 14.0, 0.0, 1.0)
    h = h * valley + (1.0 - valley) * 0.2                        # flatten near the river
    h -= 2.2 * np.clip(1.0 - d / 7.0, 0.0, 1.0) ** 1.5           # channel, about 1.4 m deep
    edge = np.maximum(np.abs(x), np.abs(z))
    h += 14.0 * np.clip((edge - 84.0) / 16.0, 0.0, 1.0) ** 2     # border ridge
    r_spawn = np.hypot(x - 0.0, z - 30.0)
    flat = np.clip(1.0 - (r_spawn - 8.0) / 8.0, 0.0, 1.0)
    return h * (1.0 - flat) + 0.8 * flat                         # level clearing at the spawn


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    xs = -SIZE / 2 + CELL * np.arange(N)
    X, Z = np.meshgrid(xs, xs)                                   # row = z index, column = x index
    H = height_fn(X, Z)
    hmin, hmax = round(float(np.floor(H.min() * 10) / 10 - 0.1), 1), round(float(np.ceil(H.max() * 10) / 10 + 0.1), 1)
    q = np.round((H - hmin) / (hmax - hmin) * 65535).astype("<u2")
    q.tofile(OUT / "terrain_height.sample.bin")
    Hq = hmin + q.astype(np.float64) / 65535 * (hmax - hmin)     # what a loader reconstructs

    def ground(x, z):
        fx, fz = (x + SIZE / 2) / CELL, (z + SIZE / 2) / CELL
        i, j = min(int(fx), N - 2), min(int(fz), N - 2)
        tx, tz = fx - i, fz - j
        a = Hq[j, i] * (1 - tx) + Hq[j, i + 1] * tx
        b = Hq[j + 1, i] * (1 - tx) + Hq[j + 1, i + 1] * tx
        return round(float(a * (1 - tz) + b * tz), 3)

    # splat: R = dirt, G = rock, B = sand, remainder = grass
    S = 64
    ss = -SIZE / 2 + SIZE * (np.arange(S) + 0.5) / S
    SX, SZ = np.meshgrid(ss, ss)
    d = np.abs(SZ - river_z(SX))
    sand = np.clip(1.0 - (d - 5.0) / 3.0, 0, 1)
    rock = np.clip((np.maximum(np.abs(SX), np.abs(SZ)) - 88.0) / 8.0, 0, 1) * (1 - sand)
    dirt = np.clip(1.0 - np.abs(SX) / 1.5, 0, 1) * (SZ < 32) * (1 - sand) * (1 - rock)   # a north-south trail
    rgb = np.stack([dirt, rock, sand], -1)
    Image.fromarray(np.round(rgb * 255).astype(np.uint8), "RGB").save(OUT / "terrain_splat.sample.png")

    def inst(model, items):
        data = []
        for x, z, yaw, s in items:
            data += [x, ground(x, z), z, yaw, s]
        return {"model": model, "count": len(items), "data": data}

    tree = lambda node, tris0, tris1, r, h, tr: {
        "category": "tree", "file": "models/tree_%s.glb" % node.split("_")[1],
        "lods": [{"node": node + "_lod0", "triangles": tris0}, {"node": node + "_lod1", "triangles": tris1}],
        "lod_distances_m": [32.0], "cull_distance_m": None,
        "bounds": {"radius_m": r, "height_m": h},
        "colliders": [{"type": "cylinder", "center": [0, 2.0, 0], "radius": tr, "height": 4.0}],
        "wind": "tree", "cast_shadow": True}

    doc = {
        "version": 1,
        "name": "sample",
        "generator": {"tool": "tools/forest-kit/sample/make_sample.py", "seed": 0},
        "world": {"size_m": SIZE, "playable_min": [-86.0, -86.0], "playable_max": [86.0, 86.0], "chunk_size_m": 25.0},
        "terrain": {
            "samples": N,
            "height_file": "terrain_height.sample.bin",
            "height_min_m": hmin, "height_max_m": hmax,
            "splat_file": "terrain_splat.sample.png",
            "splat_channels": ["dirt", "rock", "sand"], "base_layer": "grass",
            "layers": {
                "grass": {"albedo": "textures/ground_grass_albedo.jpg", "normal": "textures/ground_grass_normal.jpg", "tile_m": 4.0, "roughness": 0.95},
                "dirt": {"albedo": "textures/ground_dirt_albedo.jpg", "normal": "textures/ground_dirt_normal.jpg", "tile_m": 4.0, "roughness": 0.9},
                "rock": {"albedo": "textures/ground_rock_albedo.jpg", "normal": "textures/ground_rock_normal.jpg", "tile_m": 5.0, "roughness": 0.8},
                "sand": {"albedo": "textures/ground_sand_albedo.jpg", "normal": "textures/ground_sand_normal.jpg", "tile_m": 3.0, "roughness": 0.85},
            },
        },
        "water": {
            "level_m": WATER,
            "river": {"points": [[float(x), round(float(river_z(x)), 3), 4.5] for x in range(-100, 101, 10)],
                      "max_depth_m": 1.4, "flow_speed_mps": 0.6},
            "appearance": {"shallow_color": "#5fa39a", "deep_color": "#1f4d55", "depth_fade_m": 1.0,
                           "opacity_shallow": 0.35, "opacity_deep": 0.9, "roughness": 0.08,
                           "foam_color": "#eef6f2", "foam_shore_width_m": 0.35,
                           "wave_height_m": 0.03, "wave_length_m": 1.6},
        },
        "models": {
            "tree_oak_a": tree("tree_oak_a", 4800, 520, 4.5, 11.0, 0.34),
            "tree_pine_a": tree("tree_pine_a", 4200, 420, 2.6, 15.0, 0.28),
            "rock_a": {"category": "rock", "file": "models/rocks.glb", "lods": [{"node": "rock_a", "triangles": 700}],
                       "lod_distances_m": [], "cull_distance_m": None, "bounds": {"radius_m": 1.3, "height_m": 1.6},
                       "colliders": [{"type": "cylinder", "center": [0, 0.7, 0], "radius": 1.1, "height": 1.6}],
                       "wind": "none", "cast_shadow": True},
            "bush_a": {"category": "bush", "file": "models/plants.glb", "lods": [{"node": "bush_a", "triangles": 600}],
                       "lod_distances_m": [], "cull_distance_m": 90.0, "bounds": {"radius_m": 0.9, "height_m": 1.4},
                       "colliders": [], "wind": "plant", "cast_shadow": True},
            "grass_tuft_a": {"category": "groundcover", "file": "models/plants.glb", "lods": [{"node": "grass_tuft_a", "triangles": 40}],
                             "lod_distances_m": [], "cull_distance_m": 45.0, "bounds": {"radius_m": 0.3, "height_m": 0.35},
                             "colliders": [], "wind": "plant", "cast_shadow": False},
            "bridge_a": {"category": "prop", "file": "models/props.glb", "lods": [{"node": "bridge_a", "triangles": 1800}],
                         "lod_distances_m": [], "cull_distance_m": None, "bounds": {"radius_m": 6.2, "height_m": 1.6},
                         "colliders": [{"type": "box", "center": [0, 0.05, 0], "size": [2.4, 0.3, 12.0], "walkable": True},
                                       {"type": "box", "center": [-1.15, 0.6, 0], "size": [0.12, 1.0, 12.0]},
                                       {"type": "box", "center": [1.15, 0.6, 0], "size": [0.12, 1.0, 12.0]}],
                         "wind": "none", "cast_shadow": True},
        },
        "instances": [
            inst("tree_oak_a", [(-14, 44, 0.4, 1.0), (16, 40, 2.1, 1.1), (-22, 18, 4.0, 0.9), (24, 10, 5.5, 1.05), (-30, -40, 1.2, 1.0), (12, -48, 3.3, 1.15)]),
            inst("tree_pine_a", [(-40, 30, 0.0, 1.0), (38, 34, 1.0, 0.95), (-36, -52, 2.0, 1.1), (30, -60, 3.0, 1.0), (-60, 0, 4.0, 1.05), (62, -30, 5.0, 0.9)]),
            inst("rock_a", [(9, 20, 0.7, 1.0), (-8, -34, 2.9, 1.4)]),
            inst("bush_a", [(-6, 38, 0.0, 1.0), (7, 41, 1.9, 0.8), (18, 22, 3.1, 1.1)]),
            inst("grass_tuft_a", [(round(4 * math.cos(k * 0.7), 3), round(30 + 5 * math.sin(k * 1.3), 3), round(k * 1.1 % 6.283, 3), 1.0) for k in range(24)]),
        ],
        "gameplay": {
            "spawn": {"position": [0.0, ground(0, 30), 30.0], "yaw": round(math.pi, 5)},   # faces north (-Z), towards the river
            "targets": [{"position": [-10.0, ground(-10, 8), 8.0], "yaw": 0.0},
                        {"position": [14.0, ground(14, -2), -2.0], "yaw": 0.0},
                        {"position": [3.0, ground(3, -44), -44.0], "yaw": 0.0}],
            "max_wade_depth_m": 0.4,
            "landmarks": [{"name": "clearing_spawn", "type": "clearing", "position": [0.0, ground(0, 30), 30.0], "radius_m": 12.0},
                          {"name": "bridge", "type": "bridge", "position": [0.0, 0.4, -20.0], "radius_m": 6.0}],
            "paths": [{"name": "main", "width_m": 1.6, "points": [[0, 30], [0, 0], [0, -20], [0, -40]]}],
        },
        "environment": {
            "sun": {"direction": [0.42, 0.67, 0.61], "color": "#fff1d6", "intensity": 1.0},
            "ambient": {"sky_color": "#9db8d6", "ground_color": "#4a5a3a", "intensity": 0.5},
            "sky": {"zenith_color": "#3f78c8", "horizon_color": "#bcd6ea", "ground_color": "#3c4a34", "sun_disc_deg": 1.2},
            "fog": {"color": "#b9cfdc", "density": 0.012, "start_m": 30.0, "end_m": 170.0},
            "wind": {"direction": [0.8, 0.0, 0.6], "strength": 1.0},
            "exposure": 1.0, "tonemap": "filmic",
        },
        "views": [
            {"name": "spawn_eye", "position": [0.0, round(ground(0, 30) + 1.7, 3), 30.0], "target": [0.0, 1.5, -20.0], "fov_deg": 70.0},
            {"name": "overview", "position": [0.0, 160.0, 0.01], "target": [0.0, 0.0, 0.0], "fov_deg": 64.0},
        ],
    }
    # the bridge instance sits on the centreline at x = 0, spanning north-south (its length is local Z)
    doc["instances"].append({"model": "bridge_a", "count": 1, "data": [0.0, 0.4, round(float(river_z(0.0)), 3), 0.0, 1.0]})
    n = np.array(doc["environment"]["sun"]["direction"]); n = n / np.linalg.norm(n)
    doc["environment"]["sun"]["direction"] = [round(float(v), 4) for v in n]
    (OUT / "map.sample.json").write_text(json.dumps(doc, indent=1) + "\n")
    print("wrote", OUT, "height range", hmin, hmax, "samples", N)


if __name__ == "__main__":
    main()
