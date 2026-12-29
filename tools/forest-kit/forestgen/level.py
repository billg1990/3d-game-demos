"""Puts the pieces together and writes the kit files: height grid, splat, tint, water mesh and map.json."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from . import design as D
from .placement import Placer, load_catalogue
from .splat import grass_weight, make_splat, make_tint
from .terrain import Terrain
from .water_mesh import ribbon, write_glb

FILES = ["map.json", "terrain_height.bin", "terrain_height.png", "terrain_splat.png", "terrain_tint.png", "models/water_surface.glb"]


def R3(v):
    return round(float(v), 3)


def models_section(used, kit=None):
    """Catalogue entry -> schema form. `triangles` and `bounds` are MEASURED from the model files in `kit` (the folder that
    holds models/); a model whose file is not there yet keeps the catalogue's planned numbers and gets "planned": true."""
    from .measure import measure_file
    out = {}
    for mid, c in load_catalogue().items():
        if mid not in used:
            continue
        n = c["nominal"]
        height = n.get("height_m", 2 * n.get("radius_m", 0))
        radius = n.get("crown_radius_m", n.get("radius_m", 0))
        if mid == "log_a":
            radius, height = n["length_m"] / 2, 2 * n["radius_m"]
        if mid == "bridge_a":
            radius, height = R3(math.hypot(n["length_m"] / 2, n["width_m"] / 2)), n["rail_height_m"]
        lods = [{"node": a, "triangles": b} for a, b in zip(c["lods"], c["tri_budget"])]
        bounds = {"radius_m": radius, "height_m": height}
        f = Path(kit) / c["file"] if kit else None
        planned = True
        if f is not None and f.is_file():
            nodes = measure_file(f)
            if all(a in nodes for a in c["lods"]):
                got = [nodes[a] for a in c["lods"]]
                lods = [{"node": a, "triangles": g["triangles"], "materials": g["materials"]} for a, g in zip(c["lods"], got)]
                bounds = {"radius_m": max(g["radius_m"] for g in got), "height_m": max(g["height_m"] for g in got),
                          "min_y_m": min(g["min_y_m"] for g in got)}
                planned = False
        out[mid] = {
            "category": c["category"], "file": c["file"],
            "lods": lods,
            "lod_distances_m": c["lod_distances_m"], "cull_distance_m": c["cull_distance_m"],
            "bounds": bounds,
            "colliders": c["colliders"], "wind": c["wind"], "cast_shadow": c["cast_shadow"],
        }
        if planned:
            out[mid]["planned"] = True
    return out


def layers_section():
    return {k: {"albedo": f"textures/ground_{k}_albedo.jpg", "normal": f"textures/ground_{k}_normal.jpg", "tile_m": t, "roughness": r}
            for k, t, r in (("grass", 4.0, 0.95), ("dirt", 4.0, 0.9), ("rock", 4.0, 0.8), ("sand", 3.0, 0.85))}


def environment_section():
    d = np.array([0.42, 0.67, 0.61])
    d = d / np.linalg.norm(d)
    return {
        "sun": {"direction": [round(float(v), 4) for v in d], "color": "#fff1d6", "intensity": 1.0},
        "ambient": {"sky_color": "#9db8d6", "ground_color": "#4a5a3a", "intensity": 0.5},
        "sky": {"zenith_color": "#3f78c8", "horizon_color": "#bcd6ea", "ground_color": "#3c4a34",
                "texture": "textures/sky_equirect.jpg", "sun_disc_deg": 1.2},
        "fog": {"color": "#b9cfdc", "density": 0.0065, "start_m": 35.0, "end_m": 260.0},
        "wind": {"direction": [0.8, 0.0, 0.6], "strength": 1.0},
        "exposure": 1.0, "tonemap": "filmic",
    }


class Level:
    def __init__(self, seed, kit=None):
        self.seed = seed
        self.kit = kit
        self.T = Terrain(seed)
        self.P = Placer(self.T, seed)
        self.splat = make_splat(self.T, self.P, seed)
        self.P.understory(grass_weight(self.splat))
        self.tint = make_tint(self.T, self.P, seed)

    def on_ground(self, x, z, up=0.0):
        return [R3(x), R3(self.T.ground(R3(x), R3(z)) + up), R3(z)]

    def instances(self):
        out = []
        n = round(D.SIZE / D.CHUNK)
        cell = lambda v: min(int((v + D.SIZE / 2) // D.CHUNK), n - 1)
        for mid, rows in self.P.items.items():
            if rows:
                rows = sorted(rows, key=lambda r: (cell(r[2]), cell(r[0]), r[0], r[2]))
                out.append({"model": mid, "count": len(rows), "data": [v for r in rows for v in r]})
        return out

    def views(self):
        T, rv, P = self.T, self.T.river, self.P
        E = 1.7
        g = self.on_ground
        v = []

        def add(name, pos, target, fov=70.0):
            v.append({"name": name, "position": [R3(c) for c in pos], "target": [R3(c) for c in target], "fov_deg": fov})

        sx, sz = D.SPAWN
        add("overview_top", [0, 160, 0.01], [0, 0, 0], 64.0)
        add("overview_oblique", [0, 122, 150], [0, -4, -8], 50.0)
        add("spawn_eye", g(sx, sz, E), [sx, T.ground(sx, sz) + 1.2, sz - 20])
        add("spawn_third_person", g(sx, sz + 3.5, 2.3), [sx, T.ground(sx, sz) + 1.35, sz - 1], 65.0)
        p, q = P.trail_stand, rv.bridge
        add("trail_to_bridge", g(*p, E), [q[0], P.deck_y + 0.5, q[1]])
        up = rv.xy[rv.i_bridge - 170]
        add("bridge_eye", [rv.bridge[0], P.deck_y + E, rv.bridge[1]], [up[0], D.WATER + 0.2, up[1]])
        i = rv.i_bridge + 90
        b = P.bank_stand
        q = rv.xy[i + 260]
        add("river_bank_low", g(*b, E), [q[0], D.WATER + 0.3, q[1]])
        b = P.ford_stand
        add("ford_eye", g(*b, E), [rv.ford[0], D.WATER + 0.1, rv.ford[1]])
        fx, fz = self.forest_spot()
        add("forest_interior", g(fx, fz, E), [fx * 0.7, T.ground(fx * 0.7, fz) + 1.6, fz - 16])
        add("outcrop_view", g(*P.outcrop_stand, E), [rv.bridge[0], 1.0, rv.bridge[1]])
        k = P.fire_lines[2]
        add("glade_targets", g(k[0], k[1], E), [k[2], T.ground(k[2], k[3]) + 1.0, k[3]])
        bx, bz = P.border_stand
        add("border_check", g(bx, bz, E), [-D.SIZE / 2, T.ground(-D.SIZE / 2, bz) + 1.0, bz])
        return v

    def forest_spot(self):
        """A typical spot in dense (not the very darkest) forest with a little free space around it, on fairly level ground."""
        T, P = self.T, self.P
        best, spot = -9, None
        trees = np.array([(r[0], r[2]) for m, rows in P.items.items() if P.cat[m]["category"] == "tree" for r in rows])
        for x in np.arange(-70, 71, 2.0):
            for z in np.arange(-74, 71, 2.0):
                d = np.hypot(trees[:, 0] - x, trees[:, 1] - z).min()
                sc = -abs(float(T.sample(P.canopy_wide, x, z)) - 0.80) - (d < 1.6) - 0.2 * (float(T.sample(T.slope, x, z)) > 14) - 0.004 * abs(math.hypot(x + 30, z + 30))
                if sc > best:
                    best, spot = sc, (x, z)
        return spot

    def map(self):
        T, P, rv = self.T, self.P, self.T.river
        g = self.on_ground
        k = np.nonzero(np.abs(rv.xy).max(1) <= D.SIZE / 2 + 0.4)[0]
        k = np.round(np.linspace(k[0], k[-1], int(round((k[-1] - k[0]) * 0.1 / 5)) + 1)).astype(int)
        inst = self.instances()
        paths = []
        for t in T.trails:
            pts = t.xy[np.round(np.linspace(0, len(t.xy) - 1, max(2, int(t.s[-1] / 2.5) + 1))).astype(int)]
            paths.append({"name": t.name, "width_m": t.width, "points": [[R3(a), R3(b)] for a, b in pts]})
        bridge = [R3(rv.bridge[0]), P.deck_y, R3(rv.bridge[1])]
        return {
            "version": 1, "name": "forest_01",
            "generator": {"tool": "tools/forest-kit/build_level.py", "seed": self.seed},
            "world": {"size_m": D.SIZE, "playable_min": [-D.PLAY, -D.PLAY], "playable_max": [D.PLAY, D.PLAY], "chunk_size_m": D.CHUNK},
            "terrain": {
                "samples": D.SAMPLES, "height_file": "terrain_height.bin", "height_preview": "terrain_height.png",
                "height_min_m": T.hmin, "height_max_m": T.hmax,
                "splat_file": "terrain_splat.png", "splat_channels": ["dirt", "rock", "sand"], "base_layer": "grass",
                "tint_file": "terrain_tint.png", "layers": layers_section(),
            },
            "water": {
                "level_m": D.WATER,
                "surface": {"file": "models/water_surface.glb", "node": "water_surface"},
                "river": {"points": [[R3(rv.xy[i, 0]), R3(rv.xy[i, 1]), R3(rv.hw[i])] for i in k],
                          "max_depth_m": R3(D.WATER - T.Hq.min()), "flow_speed_mps": 0.6},
                "appearance": {
                    "shallow_color": "#5fa39a", "deep_color": "#1f4d55", "depth_fade_m": 1.0,
                    "opacity_shallow": 0.35, "opacity_deep": 0.9, "roughness": 0.08,
                    "foam_color": "#eef6f2", "foam_shore_width_m": 0.35, "wave_height_m": 0.03, "wave_length_m": 1.6,
                    "normal_map": "textures/water_normal.jpg", "normal_tile_m": 3.0,
                },
            },
            "models": models_section({e["model"] for e in inst}, self.kit),
            "instances": inst,
            "gameplay": {
                "spawn": {"position": g(*D.SPAWN), "yaw": round(math.pi, 5)},
                "targets": [{"position": g(x, z), "yaw": R3(yaw), "visible_from_spawn": bool(vis)} for x, z, yaw, vis in P.target_list],
                "max_wade_depth_m": 0.4,
                "landmarks": [
                    {"name": "clearing_spawn", "type": "clearing", "position": g(*D.SPAWN), "radius_m": D.SPAWN_RADIUS},
                    {"name": "bridge", "type": "bridge", "position": bridge, "radius_m": 6.0,
                     "note": "y is the top of the bridge deck, not the ground: bridge_a is the only instance that does not stand on the terrain"},
                    {"name": "ford", "type": "ford", "position": g(*rv.ford), "radius_m": 8.0},
                    {"name": "north_glade", "type": "clearing", "position": g(*D.GLADE), "radius_m": D.GLADE_RADIUS},
                    {"name": "outcrop", "type": "viewpoint", "position": g(*D.OUTCROP), "radius_m": 5.0},
                ],
                "paths": paths,
            },
            "environment": environment_section(),
            "views": self.views(),
        }

    def write(self, out):
        out = Path(out)
        (out / "models").mkdir(parents=True, exist_ok=True)
        T = self.T
        T.raw.tofile(out / "terrain_height.bin")
        Image.fromarray(T.raw.astype(np.uint16)).save(out / "terrain_height.png", optimize=True)
        Image.fromarray(self.splat).save(out / "terrain_splat.png", optimize=True)
        Image.fromarray(self.tint).save(out / "terrain_tint.png", optimize=True)
        write_glb(out / "models" / "water_surface.glb", *ribbon(T.river))
        m = self.map()
        (out / "map.json").write_text(dumps(m))
        return m


def dumps(m):
    """Readable JSON: small things on one line each, the long instance arrays on a single compact line."""
    def num(v):
        s = json.dumps(v)
        return s[:-2] if s.endswith(".0") else s

    def enc(v, depth):
        pad = " " * depth
        if isinstance(v, dict) and depth < 3 and any(isinstance(c, (dict, list)) for c in v.values()):
            return "{\n" + ",\n".join(f"{pad} {json.dumps(k)}: {enc(c, depth + 1)}" for k, c in v.items()) + "\n" + pad + "}"
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return "[\n" + ",\n".join(f"{pad} " + (instance(c) if "data" in c else json.dumps(c)) for c in v) + "\n" + pad + "]"
        return json.dumps(v)

    def instance(c):
        return '{"model": %s, "count": %d, "data": [%s]}' % (json.dumps(c["model"]), c["count"], ",".join(num(v) for v in c["data"]))

    return enc(m, 0) + "\n"
