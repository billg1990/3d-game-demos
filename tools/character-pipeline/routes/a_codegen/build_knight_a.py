"""Build knight_a.glb: a full-plate knight whose mesh, skin weights and textures come from code only.

usage: /opt/venvs/asset-pipeline/bin/python build_knight_a.py --out <dir> [--rig rigs/canonical_ual.json] [--palette crimson]
           [--size 2048] [--name knight_a] [--blend]
writes <name>.glb, <name>.json (statistics) and the three textures. No network, no GUI, no third-party mesh or image. The one
input is a rig table (joint names, positions, axes) from tools/character-pipeline/rigs/.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gridparts as gp  # noqa: E402
import paint  # noqa: E402


def part_topology(p):
    """dedupe seam and poles -> (verts, index grid, faces as grid index quads/tris)"""
    nu, nv = p.P.shape[:2]
    key, idx, verts = {}, np.zeros((nu, nv), int), []
    for i in range(nu):
        for j in range(nv):
            k = tuple(np.round(p.P[i, j], 6))
            if k not in key:
                key[k] = len(verts)
                verts.append((i, j))
            idx[i, j] = key[k]
    faces = []
    for i in range(nu - 1):
        for j in range(nv - 1):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            out, seen = [], set()
            for a in q:
                if idx[a] not in seen:
                    seen.add(idx[a])
                    out.append(a)
            if len(out) >= 3:
                faces.append(out[::-1] if p.flip else out)
    return verts, idx, faces


def curvature(p):
    """signed mean curvature proxy per grid vertex, about 1 for a 2 cm radius convex edge"""
    P = p.P
    N = gp.grid_normals(P, p.closed) * (-1 if p.flip else 1)
    acc = np.zeros(P.shape[:2])
    for ax in (0, 1):
        if p.closed and ax == 0:
            a, b = np.concatenate([P[-2:-1], P[:-1]], 0), np.concatenate([P[1:], P[1:2]], 0)
        else:
            a, b = np.roll(P, 1, ax), np.roll(P, -1, ax)
        da, db = a - P, b - P
        la, lb = np.linalg.norm(da, axis=-1) + 1e-5, np.linalg.norm(db, axis=-1) + 1e-5
        k = -(np.sum(da / la[..., None] * N, -1) + np.sum(db / lb[..., None] * N, -1)) / (la + lb) * 2
        if not (p.closed and ax == 0):
            s0, s1 = [slice(None)] * 2, [slice(None)] * 2
            s0[ax], s1[ax] = 0, -1
            k[tuple(s0)] = k[tuple(s1)] = 0
        acc = acc + k
    return np.clip(acc * 0.02, -1, 1)


def bake_ao(parts, topo, rays=48, dist=0.28):
    """vertex ambient occlusion in the arms-down design pose, both sides present"""
    V, F, n = [], [], 0
    posed = []
    for p, (verts, idx, faces) in zip(parts, topo):
        A = gp.repose(p.P, p.W)
        posed.append(A)
        co = np.array([A[a] for a in verts])
        fs = [[idx[a] + n for a in f] for f in faces]
        V += [tuple(c) for c in co]
        F += fs
        n += len(co)
        if p.mirror:
            V += [(-c[0], c[1], c[2]) for c in co]
            F += [[i + len(co) for i in f][::-1] for f in fs]
            n += len(co)
    tree = BVHTree.FromPolygons(V, F)
    g = (np.arange(rays) + 0.5) / rays
    ph = np.pi * (1 + 5 ** 0.5) * np.arange(rays)
    loc = np.stack([np.sqrt(g) * np.cos(ph), np.sqrt(g) * np.sin(ph), np.sqrt(1 - g)], -1)
    for p, A in zip(parts, posed):
        N = gp.grid_normals(A, p.closed) * (-1 if p.flip else 1)
        nu, nv = A.shape[:2]
        ao = np.ones((nu, nv))
        for i in range(nu - (1 if p.closed else 0)):
            for j in range(nv):
                n = N[i, j]
                t = np.cross(n, (0.3, 0.9, 0.31))
                t /= np.linalg.norm(t)
                D = loc @ np.stack([t, np.cross(n, t), n])
                o = Vector(A[i, j] + n * 0.0025)
                occ = 0.0
                for d in D:
                    h = tree.ray_cast(o, Vector(d), dist)
                    if h[3] is not None:
                        occ += (1 - h[3] / dist) ** 0.7
                ao[i, j] = 1 - occ / rays
        if p.closed:
            ao[-1] = ao[0]
        p.ao = np.clip(ao, p.opts.get("ao_min", 0.0), 1)      # layers that part in motion must not carry a black contact shadow


def make_armature():
    rig = gp.RIG
    data = bpy.data.armatures.new(rig["armature"])
    ob = bpy.data.objects.new(rig["armature"], data)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    for b in rig["bones"]:
        e = data.edit_bones.new(b["name"])
        e.head, e.tail = b["head"], b["tail"]
        e.align_roll(Vector(b["z_axis"]))
        if b["parent"]:
            e.parent = data.edit_bones[b["parent"]]
        e.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    return ob


def make_mesh(parts, topo, arm, name):
    V, F, UV, W, sharp, stats = [], [], [], [], [], {}
    for p, (verts, idx, faces) in zip(parts, topo):
        for m in ((0, 1) if p.mirror else (0,)):
            n0 = len(V)
            for a in verts:
                c = p.P[a]
                V.append((-c[0], c[1], c[2]) if m else tuple(c))
                w = {b: float(x[a]) for b, x in p.W.items() if x[a] > 0.004}
                if m:
                    w = {(b[:-2] + ".R" if b.endswith(".L") else b[:-2] + ".L" if b.endswith(".R") else b): x for b, x in w.items()}
                W.append(w)
            for f in faces:
                g = f[::-1] if m else f
                F.append([idx[a] + n0 for a in g])
                UV += [tuple(p.uv[a]) for a in g]
                sharp.append(p.sharp)
            stats[p.name] = stats.get(p.name, 0) + sum(len(f) - 2 for f in faces)
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], F)
    uvl = me.uv_layers.new(name="UVMap")
    uvl.data.foreach_set("uv", np.array(UV, np.float32).ravel())
    me.shade_smooth()
    # sharp edges by angle, per part threshold
    fn = np.array([f.normal for f in me.polygons])
    e2f = {}
    for f in me.polygons:
        for ek in f.edge_keys:
            e2f.setdefault(ek, []).append(f.index)
    flags = np.zeros(len(me.edges), bool)
    for e in me.edges:
        fs = e2f[tuple(sorted(e.vertices))]
        if len(fs) == 2:
            flags[e.index] = np.dot(fn[fs[0]], fn[fs[1]]) < np.cos(np.radians(sharp[fs[0]]))
    me.attributes.new("sharp_edge", "BOOLEAN", "EDGE").data.foreach_set("value", flags)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for b in gp.RIG["bones"]:
        ob.vertex_groups.new(name=b["name"])
    gi = {g.name: g for g in ob.vertex_groups}
    for i, w in enumerate(W):
        for b, x in w.items():
            gi[b].add([i], x, "REPLACE")
    ob.parent = arm
    ob.modifiers.new("Armature", "ARMATURE").object = arm
    return ob, stats


def save_images(tex, out, name):
    """origin bottom -> PNG/JPEG rows from the top. Occlusion is softened because the colour already carries dirt."""
    def u8(a):
        return (np.clip(a[::-1], 0, 1) * 255 + 0.5).astype(np.uint8)
    orm = tex["orm"].copy()
    orm[..., 0] = 0.35 + 0.65 * orm[..., 0]
    paths = {}
    for n, a, q in (("basecolor", tex["color"], 92), ("orm", orm, 90), ("normal", tex["normal"], 93)):
        paths[n] = out / f"{name}_{n}.jpg"
        Image.fromarray(u8(a)).save(paths[n], quality=q, subsampling=0, optimize=True)
    return paths


def make_material(paths, name):
    m = bpy.data.materials.new(name + "_atlas")
    m.use_nodes = True
    m.use_backface_culling = False
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]

    def img(p, data):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(p))
        t.image.colorspace_settings.name = "Non-Color" if data else "sRGB"
        return t
    nt.links.new(img(paths["basecolor"], False).outputs["Color"], bsdf.inputs["Base Color"])
    orm = img(paths["orm"], True)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(img(paths["normal"], True).outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    # glTF occlusion goes through a specially named node group
    g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gn = nt.nodes.new("ShaderNodeGroup")
    gn.node_tree = g
    nt.links.new(sep.outputs["Red"], gn.inputs["Occlusion"])
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=2048)
    ap.add_argument("--rig", type=pathlib.Path, default=gp.RIGS / "canonical_ual.json", help="rig table the knight is fitted to")
    ap.add_argument("--palette", default="crimson", choices=sorted(paint.PALETTES))
    ap.add_argument("--name", default="knight_a", help="file name and prefix of object, material and textures")
    ap.add_argument("--blend", action="store_true")
    a = ap.parse_args()
    gp.use_rig(a.rig)
    paint.use_palette(a.palette)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    import knight_design as kd
    parts = kd.parts
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 24
    topo = [part_topology(p) for p in parts]
    for p in parts:
        p.ridge = curvature(p)
    t1 = time.time()
    bake_ao(parts, topo)
    t2 = time.time()
    tex = paint.paint_atlas(parts, a.size)
    paths = save_images(tex, out, a.name)
    t3 = time.time()
    arm = make_armature()
    ob, stats = make_mesh(parts, topo, arm, a.name)
    ob.data.materials.append(make_material(paths, a.name))
    if a.blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{a.name}.blend"))
    glb = out / f"{a.name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", export_yup=True, export_animations=False, export_skins=True,
                              export_image_format="AUTO", export_influence_nb=4, export_def_bones=False,
                              export_draco_mesh_compression_enable=False)
    info = {"rig": a.rig.name, "palette": a.palette, "triangles": sum(stats.values()), "vertices": len(ob.data.vertices), "parts": stats, "part_count": len(stats),
            "atlas": a.size, "texels_per_metre": round(tex["density"]), "atlas_fill": round(tex["fill"], 3),
            "texture_bytes": {k: p.stat().st_size for k, p in paths.items()}, "glb_bytes": glb.stat().st_size}
    (out / f"{a.name}.json").write_text(json.dumps(info, indent=1))
    print("BUILD", {k: v for k, v in info.items() if k != "parts"})
    print("SECONDS geometry %.1f ao %.1f paint %.1f mesh+export %.1f" % (t1 - t0, t2 - t1, t3 - t2, time.time() - t3))


main()
