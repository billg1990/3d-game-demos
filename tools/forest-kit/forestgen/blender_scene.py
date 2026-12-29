"""Builds the finished map as a Blender scene and renders its `views` with Cycles. The only module here that imports bpy.

    python tools/forest-kit/forestgen/blender_scene.py --map shared/forest-kit --out tools/forest-kit/previews [view ...]
           [--models] [--samples 40] [--size 960x540] [--png]

From code:  build_scene(map_dir, use_models=False) -> Scene;  scene.render(view, path)
With use_models=True every model whose GLB exists is drawn with its real mesh; missing ones fall back to placeholders.
Axes: glTF/map (x, y up, z south) -> Blender (x, -z, y). A yaw about map +Y is the same angle about Blender +Z.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "forestgen"

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image

from .mapio import _split, height_at, iter_instances, load_heights, load_map
from .previews import ground_colour, rgb

THREADS = 2


def lin(c):
    """sRGB '#rrggbb' or 0..255 array -> linear 0..1"""
    c = (rgb(c) if isinstance(c, str) else np.asarray(c, float)) / 255
    return np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)


def to_blender(p):
    p = np.asarray(p, float)
    return np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)


# ---- small mesh kit (map axes: y up) -------------------------------------------------------------------------------------
def icosphere(level):
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    v = [tuple(np.array(p) / np.linalg.norm(p)) for p in v]
    for _ in range(level):
        mid, g = {}, []

        def m(a, b):
            k = (min(a, b), max(a, b))
            if k not in mid:
                p = np.array(v[a]) + np.array(v[b])
                v.append(tuple(p / np.linalg.norm(p)))
                mid[k] = len(v) - 1
            return mid[k]
        for a, b, c in f:
            x, y, z = m(a, b), m(b, c), m(c, a)
            g += [(a, x, z), (b, y, x), (c, z, y), (x, y, z)]
        f = g
    return np.array(v, float), np.array(f)


def cone(r0, r1, y0, y1, n=9):
    a = np.arange(n) * 2 * np.pi / n
    c, s = np.cos(a), np.sin(a)
    v = np.concatenate([np.stack([c * r0, 0 * c + y0, s * r0], 1), np.stack([c * r1, 0 * c + y1, s * r1], 1)])
    k = np.arange(n)
    q = (k + 1) % n
    f = np.concatenate([np.stack([k, k + n, q], 1), np.stack([q, k + n, q + n], 1)])
    return v, f


def box(cx, cy, cz, sx, sy, sz):
    v = np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) * [sx, sy, sz] + [cx, cy, cz]
    f = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
    return v, f


def lumpy(v, amount, seed):
    r = np.random.Generator(np.random.PCG64(seed))
    k = r.normal(size=(5, 3)) * 2.2
    ph = r.random(5) * 6.28
    return v * (1 + amount * np.sin(v @ k.T + ph).mean(1, keepdims=True) * 2.2)


def join(parts):
    """parts: [(verts, faces, colour)] -> verts, faces, per-vertex linear colour"""
    V, F, C, o = [], [], [], 0
    for v, f, c in parts:
        V.append(v)
        F.append(f + o)
        C.append(np.broadcast_to(lin(c), v.shape) * np.clip(0.75 + 0.25 * (v[:, 1:2] - v[:, 1].min()) / max(1e-6, np.ptp(v[:, 1])) * 1.6, 0.6, 1.15))
        o += len(v)
    return np.concatenate(V), np.concatenate(F), np.concatenate(C)


def placeholder(mid, model):
    """Simple stand-in with the nominal size: good enough to judge density, sight lines and scale."""
    R, H = model["bounds"]["radius_m"], model["bounds"]["height_m"]
    ico2, ico1 = icosphere(2), icosphere(1)
    r = np.random.Generator(np.random.PCG64(sum(map(ord, mid))))
    if model["category"] == "tree":
        tr = model["colliders"][0]["radius"] * 0.9
        if "pine" in mid:
            parts = [(*cone(tr * 1.15, 0.05, -0.3, H * 0.95), "#6b4a36")]
            y0 = H * (0.27 if mid.endswith("_a") else 0.2)
            n = 7
            for k in range(n):
                y = y0 + (H - y0) * k / n
                v, f = cone(R * (1 - k / n) ** 0.8 + 0.15, 0.05, y - 0.35, y + (H - y0) / n * 1.9, 11)
                parts.append((v * [1, 1, 1] + r.normal(size=v.shape) * 0.08, f, ["#2f5d3a", "#386a3f", "#2a5434"][k % 3]))
            return join(parts)
        bark, leaf = ("#d9d6c8", ["#7aa63a", "#88b043", "#6b9834"]) if "birch" in mid else ("#5a4634", ["#4f8a2e", "#5f9a36", "#437a2a"])
        first = H * (0.32 if "birch" in mid else 0.26)
        parts = [(*cone(tr * 1.25, tr * 0.35, -0.3, H * 0.75), bark)]
        n = 6 if "birch" in mid else 9
        for k in range(n):
            a, u = k * 2.4, (k + 0.5) / n
            rad = R * (0.62 if "birch" in mid else 0.55)
            off = R * 0.48 * math.sin(math.pi * min(1, 0.25 + u * 0.75))
            c = [math.cos(a) * off, first + (H - first) * (0.16 + 0.68 * u), math.sin(a) * off]
            v = lumpy(ico2[0], 0.16, k + 3) * [rad, (H - first) * (0.22 if "birch" in mid else 0.27), rad] + c
            parts.append((v, ico2[1], leaf[k % 3]))
        return join(parts)
    if model["category"] == "rock":
        v = lumpy(ico2[0], 0.22, sum(map(ord, mid)))
        v = np.sign(v) * np.abs(v) ** 0.85
        return join([(v * [R, H * 0.62, R] + [0, H * 0.36, 0], ico2[1], "#a8a08c" if mid == "rock_e" else "#8a8a82")])
    if model["category"] == "bush":
        return join([(lumpy(ico2[0], 0.2, k) * [R * 0.62, H * 0.5, R * 0.62] + [math.cos(k * 2.1) * R * 0.38, H * 0.42, math.sin(k * 2.1) * R * 0.38], ico2[1],
                      "#5c8c34" if mid == "bush_a" else "#6f8f3a") for k in range(4)])
    if model["category"] == "groundcover":
        n, w, col, lean = {"fern_a": (11, 0.09, "#4f8a35", 0.95), "flower_a": (6, 0.05, "#e9e2a4", 0.4), "reed_a": (9, 0.035, "#8c9a48", 0.22),
                           "grass_tuft_b": (9, 0.035, "#a8a24e", 0.4)}.get(mid, (10, 0.035, "#6f9a3c", 0.6))
        P = []
        for k in range(n):
            a, q = k * 2.4 + 0.3, 0.6 + 0.4 * r.random()
            d, s = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)])
            b = d * R * 0.15
            t = d * R * lean * q + np.array([0, H * q, 0])
            m = (b + t) / 2 + np.array([0, H * 0.13, 0])
            v = np.array([b - s * w, b + s * w, m - s * w * 0.8, m + s * w * 0.8, t])
            P.append((v, np.array([(0, 1, 3), (0, 3, 2), (2, 3, 4)]), col))
        return join(P)
    if mid == "log_a":
        v, f = cone(0.3, 0.26, -2, 2, 12)
        return join([(np.stack([v[:, 0], v[:, 2] + 0.26, v[:, 1]], 1), f[:, ::-1], "#5d5a34"),
                     (np.array([[math.cos(a) * 0.26, math.sin(a) * 0.26 + 0.26, 2.0] for a in np.arange(12) * 2 * math.pi / 12]), np.array([(0, k, k + 1) for k in range(1, 11)]), "#b79a6c")])
    if mid == "stump_a":
        v, f = cone(0.48, 0.36, -0.2, 0.5, 12)
        return join([(v, f, "#5a4634"), (np.array([[math.cos(a) * 0.36, 0.5, math.sin(a) * 0.36] for a in np.arange(12) * 2 * math.pi / 12]), np.array([(0, k + 1, k) for k in range(1, 11)]), "#b79a6c")])
    if mid == "bridge_a":
        P = [(*box(0, -0.1, -5.9 + 0.4 * k, 2.4, 0.16, 0.36), ["#8b6b47", "#7d5f3f", "#96764f"][k % 3]) for k in range(30)]
        P += [(*box(sx * 0.85, -0.27, 0, 0.18, 0.2, 12), "#6a4f33") for sx in (-1, 1)]
        P += [(*box(sx * 1.1, -0.75, z, 0.16, 3.5, 0.16), "#6a4f33") for sx in (-1, 1) for z in (-3, 0, 3)]
        P += [(*box(sx * 1.1, 0.4, z, 0.14, 1.2, 0.14), "#6a4f33") for sx in (-1, 1) for z in (-5.8, 5.8)]
        P += [(*box(sx * 1.1, y, 0, 0.1, 0.1, 11.8), "#8b6b47") for sx in (-1, 1) for y in (0.5, 0.95)]
        return join(P)
    return join([(ico1[0] * [R, H / 2, R] + [0, H / 2, 0], ico1[1], "#999999")])


def make_mesh(name, V, F, col=None, uv=None, smooth=True):
    """V in map axes. Triangles only."""
    me = bpy.data.meshes.new(name)
    P = to_blender(V).astype(np.float32)
    me.vertices.add(len(P))
    me.vertices.foreach_set("co", P.ravel())
    me.loops.add(F.size)
    me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(F), smooth))
    if col is not None:
        a = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.concatenate([col, np.ones((len(col), 1))], 1).astype(np.float32).ravel())
    if uv is not None:
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv[F.ravel()].astype(np.float32).ravel())
    me.update()
    me.validate()
    return me


def instance_all(V, F, C, rows, seed=0):
    """One big mesh from many placed copies."""
    n, k = len(rows), len(V)
    c, s = np.cos(rows[:, 3]), np.sin(rows[:, 3])
    P = V[None] * rows[:, 4][:, None, None]
    W = np.stack([P[..., 0] * c[:, None] + P[..., 2] * s[:, None], P[..., 1], -P[..., 0] * s[:, None] + P[..., 2] * c[:, None]], -1) + rows[:, None, :3]
    r = np.random.Generator(np.random.PCG64(seed))
    tone = 1 + 0.22 * (r.random((n, 1, 1)) - 0.5) + 0.10 * (r.random((n, 1, 3)) - 0.5)
    return W.reshape(-1, 3), (F[None] + np.arange(n)[:, None, None] * k).reshape(-1, 3), np.clip(C[None] * tone, 0, 1).reshape(-1, 3)


class Scene:
    def __init__(self, map_dir, use_models=False, samples=40, size=(960, 540)):
        self.folder, _ = _split(map_dir)
        self.m = load_map(map_dir)
        self.H = load_heights(self.m, map_dir)
        self.use_models = use_models
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = self.sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        sc.cycles.device = "CPU"
        sc.cycles.samples = samples
        sc.cycles.use_denoising = True
        sc.cycles.denoising_prefilter = "FAST"
        sc.cycles.max_bounces = 3
        sc.cycles.transparent_max_bounces = 48 if use_models else 8     # many leaf cards behind each other; too few show as black specks
        sc.cycles.seed = 1
        sc.render.threads_mode, sc.render.threads = "FIXED", THREADS
        sc.render.resolution_x, sc.render.resolution_y = size
        sc.render.use_persistent_data = True
        sc.view_settings.view_transform = "AgX"
        try:
            sc.view_settings.look = "AgX - Medium High Contrast"
        except TypeError:
            pass
        sc.view_settings.exposure = 0.25
        cam = bpy.data.cameras.new("cam")
        cam.sensor_fit, cam.clip_start, cam.clip_end = "VERTICAL", 0.05, 2000
        self.cam = bpy.data.objects.new("cam", cam)
        sc.collection.objects.link(self.cam)
        sc.camera = self.cam
        self.fog_group()
        self.sky_and_sun()
        self.mat = self.material("placeholder", self.attr_colour, 0.9)
        self.terrain()
        self.water()
        self.objects()
        self.markers()
        self.cover = []

    # -- materials
    def fog_group(self):
        """Exponential fog as the last step of every material (cheaper and cleaner than a volume)."""
        f = self.m["environment"]["fog"]
        g = bpy.data.node_groups.new("fog", "ShaderNodeTree")
        g.interface.new_socket("Shader", in_out="INPUT", socket_type="NodeSocketShader")
        g.interface.new_socket("Alpha", in_out="INPUT", socket_type="NodeSocketFloat").default_value = 1.0
        g.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
        N, L = g.nodes, g.links
        i, o = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
        cam, lp = N.new("ShaderNodeCameraData"), N.new("ShaderNodeLightPath")
        mul, ex, sub, only = (N.new("ShaderNodeMath") for _ in range(4))
        mul.operation, ex.operation, sub.operation, only.operation = "MULTIPLY", "EXPONENT", "SUBTRACT", "MULTIPLY"
        mul.inputs[1].default_value = -f["density"]
        sub.inputs[0].default_value = 1.0
        em, mix = N.new("ShaderNodeEmission"), N.new("ShaderNodeMixShader")
        em.inputs[0].default_value = (*lin(f["color"]), 1)
        em.inputs[1].default_value = 0.85
        L.new(cam.outputs["View Distance"], mul.inputs[0])
        L.new(mul.outputs[0], ex.inputs[0])
        L.new(ex.outputs[0], sub.inputs[1])
        L.new(sub.outputs[0], only.inputs[0])
        L.new(lp.outputs["Is Camera Ray"], only.inputs[1])
        cut = N.new("ShaderNodeMath")                # no fog on the cut-out parts of leaf cards, or they show as a grey haze
        cut.operation = "MULTIPLY"
        L.new(only.outputs[0], cut.inputs[0])
        L.new(i.outputs["Alpha"], cut.inputs[1])
        L.new(cut.outputs[0], mix.inputs[0])
        L.new(i.outputs[0], mix.inputs[1])
        L.new(em.outputs[0], mix.inputs[2])
        L.new(mix.outputs[0], o.inputs[0])
        self.fog, self.fog_mul = g, mul

    def add_fog(self, mat):
        nt = mat.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        src = out.inputs["Surface"].links[0].from_socket
        g = nt.nodes.new("ShaderNodeGroup")
        g.node_tree = self.fog
        nt.links.new(src, g.inputs[0])
        g.inputs["Alpha"].default_value = 1.0
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and bsdf.inputs["Alpha"].links:
            nt.links.new(bsdf.inputs["Alpha"].links[0].from_socket, g.inputs["Alpha"])
        nt.links.new(g.outputs[0], out.inputs["Surface"])

    def material(self, name, colour, rough):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Roughness"].default_value = rough
        b.inputs["Specular IOR Level"].default_value = 0.25
        colour(m.node_tree, b)
        self.add_fog(m)
        return m

    @staticmethod
    def attr_colour(nt, b):
        a = nt.nodes.new("ShaderNodeVertexColor")
        a.layer_name = "Col"
        nt.links.new(a.outputs[0], b.inputs["Base Color"])

    def link(self, name, me, mat):
        me.materials.clear()
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me)
        self.sc.collection.objects.link(o)
        return o

    # -- parts
    def sky_and_sun(self):
        e = self.m["environment"]
        w = bpy.data.worlds.new("sky")
        self.sc.world = w
        w.use_nodes = True
        nt = w.node_tree
        N, L = nt.nodes, nt.links
        bg = N["Background"]
        tc, sep, ramp = N.new("ShaderNodeTexCoord"), N.new("ShaderNodeSeparateXYZ"), N.new("ShaderNodeValToRGB")
        r = ramp.color_ramp
        r.elements[0].position, r.elements[0].color = 0.0, (*lin(e["sky"]["horizon_color"]), 1)
        r.elements[1].position, r.elements[1].color = 0.65, (*lin(e["sky"]["zenith_color"]), 1)
        L.new(tc.outputs["Generated"], sep.inputs[0])
        L.new(sep.outputs["Z"], ramp.inputs[0])
        L.new(ramp.outputs[0], bg.inputs[0])
        lp, mx = N.new("ShaderNodeLightPath"), N.new("ShaderNodeMix")
        mx.data_type = "FLOAT"
        mx.inputs[2].default_value, mx.inputs[3].default_value = 1.15, 0.95     # light strength, visible sky
        L.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
        L.new(mx.outputs[0], bg.inputs[1])
        sun = bpy.data.lights.new("sun", "SUN")
        sun.energy, sun.angle, sun.color = 4.2 * e["sun"]["intensity"], math.radians(1.2), lin(e["sun"]["color"])
        o = bpy.data.objects.new("sun", sun)
        o.rotation_euler = Vector(to_blender(e["sun"]["direction"])).to_track_quat("Z", "Y").to_euler()
        self.sc.collection.objects.link(o)

    def terrain(self):
        m, n = self.m, self.m["terrain"]["samples"]
        size = m["world"]["size_m"]
        c = -size / 2 + size / (n - 1) * np.arange(n)
        X, Z = np.meshgrid(c, c)
        V = np.stack([X, self.H, Z], -1).reshape(-1, 3)
        i = (np.arange(n - 1)[:, None] * n + np.arange(n - 1)).ravel()
        F = np.concatenate([np.stack([i, i + n, i + n + 1], 1), np.stack([i, i + n + 1, i + 1], 1)])
        px = 2048
        q = -size / 2 + size * (np.arange(px) + 0.5) / px
        col = np.clip(ground_colour(m, self.folder, *np.meshgrid(q, q)), 0, 255).astype(np.uint8)
        im = bpy.data.images.new("ground", px, px)
        im.pixels.foreach_set(np.concatenate([col[::-1] / 255.0, np.ones((px, px, 1))], -1).astype(np.float32).ravel())
        im.pack()

        def colour(nt, b):
            N, L = nt.nodes, nt.links
            t = N.new("ShaderNodeTexImage")
            t.image = im
            tc = N.new("ShaderNodeTexCoord")
            col = t.outputs[0]
            for scale, lo, hi in ((0.9, 0.80, 1.20), (9.0, 0.72, 1.28)):
                nz, mr, mu = N.new("ShaderNodeTexNoise"), N.new("ShaderNodeMapRange"), N.new("ShaderNodeVectorMath")
                nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = scale, 4
                mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.3, 0.7
                mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = lo, hi
                mu.operation = "SCALE"
                L.new(tc.outputs["Object"], nz.inputs["Vector"])
                L.new(nz.outputs[0], mr.inputs["Value"])
                L.new(col, mu.inputs[0])
                L.new(mr.outputs[0], mu.inputs["Scale"])
                col = mu.outputs[0]
            L.new(col, b.inputs["Base Color"])
            bp, nz = N.new("ShaderNodeBump"), N.new("ShaderNodeTexNoise")
            nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 7, 5
            bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 0.35, 0.08
            L.new(tc.outputs["Object"], nz.inputs["Vector"])
            L.new(nz.outputs[0], bp.inputs["Height"])
            L.new(bp.outputs[0], b.inputs["Normal"])
        uv = np.stack([(V[:, 0] + size / 2) / size, 1 - (V[:, 2] + size / 2) / size], 1)
        self.link("terrain", make_mesh("terrain", V, F, uv=uv), self.material("ground", colour, 0.95))

    def water(self):
        """Surface cells over the river, coloured by the real depth (what a game shader does)."""
        m, n = self.m, self.H.shape[0]
        lvl, a = m["water"]["level_m"], m["water"]["appearance"]
        size = m["world"]["size_m"]
        c = -size / 2 + size / (n - 1) * np.arange(n)
        X, Z = np.meshgrid(c, c)
        wet = self.H < lvl
        cell = wet[:-1, :-1] | wet[1:, :-1] | wet[:-1, 1:] | wet[1:, 1:]
        j, i = np.nonzero(cell)
        k = j * n + i
        F = np.concatenate([np.stack([k, k + n, k + n + 1], 1), np.stack([k, k + n + 1, k + 1], 1)])
        used, F = np.unique(F, return_inverse=True)
        V = np.stack([X.ravel()[used], np.full(len(used), lvl), Z.ravel()[used]], 1)
        d = np.clip((lvl - self.H.ravel()[used]) / a["depth_fade_m"], 0, 1)[:, None]
        col = lin(a["shallow_color"]) * (1 - d) + lin(a["deep_color"]) * d
        me = make_mesh("water", V, F.reshape(-1, 3), col=col)
        op = me.attributes.new("opacity", "FLOAT", "POINT")
        op.data.foreach_set("value", (a["opacity_shallow"] * (1 - d) + a["opacity_deep"] * d).astype(np.float32).ravel())

        def colour(nt, b):
            self.attr_colour(nt, b)
            N, L = nt.nodes, nt.links
            at = N.new("ShaderNodeAttribute")
            at.attribute_name = "opacity"
            L.new(at.outputs["Fac"], b.inputs["Alpha"])
            b.inputs["Specular IOR Level"].default_value = 0.5
            tc, nz, bp = N.new("ShaderNodeTexCoord"), N.new("ShaderNodeTexNoise"), N.new("ShaderNodeBump")
            nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 1.6, 2
            bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 0.25, 0.05
            L.new(tc.outputs["Object"], nz.inputs["Vector"])
            L.new(nz.outputs[0], bp.inputs["Height"])
            L.new(bp.outputs[0], b.inputs["Normal"])
        self.link("water", me, self.material("water", colour, a["roughness"]))

    def real_meshes(self, mid):
        """Meshes of all LODs of a model from its GLB, or None when the file or a node is missing."""
        mo = self.m["models"][mid]
        path = self.folder / mo["file"]
        if not self.use_models or not path.exists():
            return None
        if not hasattr(self, "library"):
            self.library = {}
        if mo["file"] not in self.library:
            before = set(bpy.data.objects)
            mats = set(bpy.data.materials)
            bpy.ops.import_scene.gltf(filepath=str(path))
            new = [o for o in bpy.data.objects if o not in before]
            for mt in set(bpy.data.materials) - mats:
                if mt.node_tree:
                    self.add_fog(mt)
            self.library[mo["file"]] = {o.name: o.data for o in new if o.type == "MESH"}
            for o in new:
                self.sc.collection.objects.unlink(o) if o.name in self.sc.collection.objects else None
        lib = self.library[mo["file"]]
        got = [lib.get(l["node"]) for l in mo["lods"]]
        return got if got[0] is not None else None

    def place(self, mid, rows, store, eye=None):
        mo = self.m["models"][mid]
        real = self.real_meshes(mid)
        if real is None:
            V, F, C = placeholder(mid, mo)
            store.append(self.link(mid, make_mesh(mid, *instance_all(V, F, C, rows, len(rows))), self.mat))
            return
        for x, y, z, yaw, s in rows:
            d = 0 if eye is None else math.hypot(x - eye[0], z - eye[2])
            k = int(np.searchsorted(mo["lod_distances_m"], d))
            o = bpy.data.objects.new(mid, real[min(k, len(real) - 1)] or real[0])
            o.matrix_world = Matrix.Translation((x, -z, y)) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(s, 4)
            self.sc.collection.objects.link(o)
            store.append(o)

    def objects(self):
        for mid, rows in iter_instances(self.m):
            if self.m["models"][mid]["category"] != "groundcover":
                self.place(mid, rows, [])

    def ground_cover(self, eye):
        """Tufts, ferns, flowers, reeds near the camera only."""
        for o in self.cover:
            bpy.data.objects.remove(o)
        self.cover = []
        for mid, rows in iter_instances(self.m):
            mo = self.m["models"][mid]
            if mo["category"] != "groundcover":
                continue
            d = np.hypot(rows[:, 0] - eye[0], rows[:, 2] - eye[2])
            rows = rows[d < (mo["cull_distance_m"] or 60)]
            if len(rows) and eye[1] < 60:
                self.place(mid, rows, self.cover, eye)

    def markers(self):
        g = self.m["gameplay"]
        v, f = icosphere(2)
        cap = v * 0.3
        cap[:, 1] = np.where(v[:, 1] > 0, cap[:, 1] + 1.5, cap[:, 1] + 0.3)
        parts = [(cap + g["spawn"]["position"], f, "#c8c8cc")]
        self.player = self.link("player", make_mesh("player", *join(parts)), self.mat)
        P = []
        for t in g["targets"]:
            x, y, z = t["position"]
            c, s = math.cos(t["yaw"]), math.sin(t["yaw"])

            def put(vv):
                return np.stack([vv[:, 0] * c + vv[:, 2] * s, vv[:, 1], -vv[:, 0] * s + vv[:, 2] * c], 1) + [x, y, z]
            a, b = box(0, 0.45, -0.05, 0.08, 1.1, 0.08)
            P.append((put(a), b, "#6a4f33"))
            for r, col, dz in ((0.45, "#e8e0d0", 0.0), (0.3, "#c03028", 0.015), (0.14, "#e8e0d0", 0.03)):
                k = np.arange(20) * 2 * math.pi / 20
                disc = np.stack([np.cos(k) * r, 1.25 + np.sin(k) * r, 0 * k + dz], 1)
                P.append((put(disc), np.array([(0, q, q + 1) for q in range(1, 19)]), col))
        if P:
            self.link("targets", make_mesh("targets", *join(P), smooth=False), self.mat)

    def render(self, view, path, quality=88):
        eye, tgt = np.array(view["position"], float), np.array(view["target"], float)
        self.ground_cover(eye)
        self.fog_mul.inputs[1].default_value = -self.m["environment"]["fog"]["density"] * (0.1 if eye[1] > 60 else 1)   # look through the haze from above
        self.player.hide_render = math.dist(eye[[0, 2]], self.m["gameplay"]["spawn"]["position"][::2]) < 1.0
        self.cam.data.angle_y = math.radians(view["fov_deg"])
        a, b = Vector(to_blender(eye)), Vector(to_blender(tgt))
        self.cam.location = a
        self.cam.rotation_euler = (b - a).to_track_quat("-Z", "Y").to_euler()
        png = str(Path(path).with_suffix(".tmp.png"))
        self.sc.render.filepath = png
        self.sc.render.image_settings.file_format = "PNG"
        bpy.ops.render.render(write_still=True)
        Image.open(png).convert("RGB").save(path, quality=quality, optimize=True)
        Path(png).unlink()


def build_scene(map_dir, use_models=False, **kw):
    return Scene(map_dir, use_models, **kw)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="views to render (default: all)")
    ap.add_argument("--map", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--models", action="store_true")
    ap.add_argument("--samples", type=int, default=40)
    ap.add_argument("--size", default="960x540")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    s = build_scene(a.map, a.models, samples=a.samples, size=tuple(int(v) for v in a.size.split("x")))
    for v in s.m["views"]:
        if not a.names or v["name"] in a.names:
            s.render(v, a.out / f"level_view_{v['name']}.jpg")
            print("rendered", v["name"], flush=True)


if __name__ == "__main__":
    main()
