"""One texture atlas for the whole rifle: join, cull, unwrap, pack, bake geometry masks with Cycles.

Only facts about the geometry are baked (normal, occlusion, cavities, convex edges, position,
surface id); `paint.py` turns them into textures.  All bakes happen on one mesh whose moving parts
are pulled apart, so the seated magazine does not get a black top and the well keeps its shadow.
"""
import hashlib
import math
import time
from pathlib import Path

import bpy                                           # first: it provides bmesh and mathutils
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import rifle_spec as S

NODES = S.ANIMATED_NODES                             # index = value of the face attribute
NODE_ATTRIBUTE, SURFACE_ATTRIBUTE, DETAIL_ATTRIBUTE, PART_ATTRIBUTE = "node_index", "surface_index", "detail", "part_index"
FACE_ATTRIBUTES = (NODE_ATTRIBUTE, SURFACE_ATTRIBUTE, DETAIL_ATTRIBUTE, PART_ATTRIBUTE)
NORMAL_ATTRIBUTE = "true_normal"                     # corner normals as plain vectors, see keep_normals()
APART = 1.5                                          # metres between the nodes while baking
BAKE_VERSION = 2                                     # raise when the bake recipe changes, to drop caches


def select_only(obj, *others):
    bpy.context.view_layer.update()
    for other in bpy.context.view_layer.objects:
        other.select_set(False)
    for other in (obj, *others):
        other.select_set(True)
    bpy.context.view_layer.objects.active = obj


def join(parts, surface_index):
    """All parts as one mesh; face attributes remember node, surface, texel density and part."""
    for index, part in enumerate(parts):
        mesh = part.obj.data
        count = len(mesh.polygons)
        for name, kind, value in ((NODE_ATTRIBUTE, "INT", NODES.index(part.node)), (SURFACE_ATTRIBUTE, "INT", surface_index[part.surface]),
                                  (DETAIL_ATTRIBUTE, "FLOAT", part.detail), (PART_ATTRIBUTE, "INT", index)):
            mesh.attributes.new(name, kind, "FACE").data.foreach_set("value", [value] * count)
    select_only(*[part.obj for part in parts])
    bpy.ops.object.join()
    whole = parts[0].obj
    whole.name = whole.data.name = "whole"
    return whole


def keep_normals(mesh):
    """Copy the corner normals into an ordinary attribute.

    Blender stores custom normals relative to the surrounding faces.  Deleting a neighbour (culling)
    silently bends the ones that stay, by up to 48 degrees here, so they are carried along as vectors
    and written back with restore_normals() after every edit."""
    values = np.empty(len(mesh.loops) * 3, np.float32)
    mesh.corner_normals.foreach_get("vector", values)
    mesh.attributes.new(NORMAL_ATTRIBUTE, "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", values)


def restore_normals(mesh):
    values = np.empty(len(mesh.loops) * 3, np.float32)
    mesh.attributes[NORMAL_ATTRIBUTE].data.foreach_get("vector", values)
    mesh.normals_split_custom_set(values.reshape(-1, 3))


def _directions(count):
    """Evenly spread unit vectors (Fibonacci sphere)."""
    golden = math.pi * (3 - math.sqrt(5))
    out = []
    for i in range(count):
        z = 1 - 2 * (i + 0.5) / count
        r = math.sqrt(1 - z * z)
        out.append(Vector((r * math.cos(golden * i), r * math.sin(golden * i), z)))
    return out


def cull_and_measure(whole):
    """Delete faces that are buried inside other solids of the same node and triangulate the rest
    (bake, export and engine then agree on the triangles). Stores in the "detail" attribute how much texture each remaining
    face deserves; returns the number of triangles saved."""
    keep_normals(whole.data)
    bm = bmesh.new()
    bm.from_mesh(whole.data)
    node, detail = bm.faces.layers.int[NODE_ATTRIBUTE], bm.faces.layers.float[DETAIL_ATTRIBUTE]
    bm.faces.ensure_lookup_table()
    trees = []
    for index in range(len(NODES)):
        polygons = [[v.index for v in f.verts] for f in bm.faces if f[node] == index]
        trees.append(BVHTree.FromPolygons([v.co for v in bm.verts], polygons))
    rays = _directions(48)

    def look(tree, point, normal):
        """(share of rays that leave the model, share that start inside another solid)"""
        ahead = [ray for ray in rays if ray.dot(normal) > 0.15]
        hits = [tree.ray_cast(point + normal * 2e-5, ray) for ray in ahead]
        inside = sum(1 for hit, ray in zip(hits, ahead) if hit[0] is not None and hit[1].dot(ray) > 0)
        return sum(1 for hit in hits if hit[0] is None) / len(ahead), inside / len(ahead)

    buried, saved = [], 0
    for face in bm.faces:
        tree, normal, centre = trees[face[node]], face.normal, face.calc_center_median()
        openness, inside = look(tree, centre, normal)
        if inside > 0.95 and all(look(tree, centre.lerp(v.co, 0.93), normal)[1] > 0.95 for v in face.verts):
            buried.append(face)
            saved += len(face.verts) - 2
            continue
        facing_away = face[node] == 0 and (normal.x > 0.6 or normal.z < -0.6)         # right side and underside of the body
        face[detail] *= (0.35 + 0.65 * min(openness / 0.25, 1.0)) * (0.65 if facing_away else 1.0)
    bmesh.ops.delete(bm, geom=buried, context="FACES")
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(whole.data)
    bm.free()
    restore_normals(whole.data)
    return saved


# -------------------------------------------------------------------- UV layout


def unwrap(whole, texture_size):
    """Smart projection, islands scaled by importance, packed with a pixel margin."""
    mesh = whole.data
    select_only(whole)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, area_weight=0.0, correct_aspect=False, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    _scale_islands(mesh)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(udim_source="CLOSEST_UDIM", rotate=True, rotate_method="CARDINAL", scale=True, margin_method="FRACTION",
                            margin=4.0 / 2048, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    return layout_stats(mesh, texture_size)


def _scale_islands(mesh):
    """Multiply every UV island by the area-weighted mean of its faces' "detail"."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv, detail = bm.loops.layers.uv.active, bm.faces.layers.float[DETAIL_ATTRIBUTE]
    bm.faces.ensure_lookup_table()
    seen = [False] * len(bm.faces)
    for seed in bm.faces:
        if seen[seed.index]:
            continue
        seen[seed.index], stack, island = True, [seed], []
        while stack:
            face = stack.pop()
            island.append(face)
            for loop in face.loops:
                for other in loop.edge.link_loops:
                    if other.face is face or seen[other.face.index]:
                        continue
                    ends = (loop[uv].uv, loop.link_loop_next[uv].uv), (other.link_loop_next[uv].uv, other[uv].uv)
                    if (ends[0][0] - ends[1][0]).length < 1e-6 and (ends[0][1] - ends[1][1]).length < 1e-6:
                        seen[other.face.index] = True
                        stack.append(other.face)
        area = sum(f.calc_area() for f in island) or 1e-12
        scale = sum(f[detail] * f.calc_area() for f in island) / area
        for face in island:
            for loop in face.loops:
                loop[uv].uv *= scale
    bm.to_mesh(mesh)
    bm.free()


def layout_stats(mesh, texture_size):
    """Atlas fill and texel density in pixels per millimetre (area-weighted median and per surface)."""
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    loops = np.empty(count * 3, np.int64)
    mesh.loop_triangles.foreach_get("loops", loops)
    verts = np.empty(count * 3, np.int64)
    mesh.loop_triangles.foreach_get("vertices", verts)
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    t = uv.reshape(-1, 2)[loops].reshape(-1, 3, 2).astype(float)
    p = co.reshape(-1, 3)[verts].reshape(-1, 3, 3).astype(float)
    e, f = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    area_uv = np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]) / 2
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
    density = np.sqrt(area_uv / np.maximum(area, 1e-14)) * texture_size / 1000
    order = np.argsort(density)
    share = np.cumsum(area[order]) / area.sum()
    pick = lambda q: round(float(density[order][np.searchsorted(share, q)]), 2)
    return {"fill": round(float(area_uv.sum()), 3), "px_per_mm_p10": pick(0.1), "px_per_mm_median": pick(0.5), "px_per_mm_p90": pick(0.9)}


# ----------------------------------------------------------------------- baking


def node_offset(index):
    """Where a node's geometry sits while baking."""
    return Vector((index * APART, 0.0, 0.0))


def _fingerprint(mesh):
    """Hash of everything the bake depends on: positions, UVs, corner normals, attributes."""
    digest = hashlib.sha256(str(BAKE_VERSION).encode())
    for data, key, width, kind in ((mesh.vertices, "co", 3, np.float32), (mesh.uv_layers.active.data, "uv", 2, np.float32),
                                   (mesh.corner_normals, "vector", 3, np.float32), (mesh.loops, "vertex_index", 1, np.int32),
                                   (mesh.attributes[SURFACE_ATTRIBUTE].data, "value", 1, np.int32), (mesh.attributes[PART_ATTRIBUTE].data, "value", 1, np.int32)):
        values = np.empty(len(data) * width, kind)
        data.foreach_get(key, values)
        digest.update(values.tobytes())
    return digest.hexdigest()


def bake(whole, work_dir, texture_size, quality):
    """Return {name: float32 array (H, W, 3), row 0 = top}; cached in `work_dir` by mesh hash.

    normal     tangent-space normal with rounded edges (Bevel node), 0..1
    masks      R occlusion within 5 cm, G occlusion within 4 mm (cavities), B convexity (edges)
    position   object space, metres, at rest pose            facing   object-space geometric normal
    ids        R surface index, G node index, B part index   (-1 where the atlas is empty)
    """
    key = f"{_fingerprint(whole.data)[:16]}_{texture_size}_{quality}"
    folder = Path(work_dir) / "bake"
    folder.mkdir(parents=True, exist_ok=True)
    cache = folder / f"{key}.npz"
    if cache.exists():
        with np.load(cache) as stored:
            return {name: stored[name] for name in stored.files}

    stage, mesh = _spread_copy(whole)
    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device, scene.cycles.seed = "CYCLES", "CPU", 7
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    settings = scene.render.bake
    settings.use_clear, settings.margin, settings.margin_type = True, max(4, texture_size // 256), "EXTEND"
    settings.normal_space = "TANGENT"
    samples = {"draft": (4, 12)}.get(quality, (8, 32))
    maps = {}
    for name, kind, spp in (("normal", "NORMAL", samples[0]), ("masks", "EMIT", samples[1]), ("position", "EMIT", 1), ("facing", "EMIT", 1), ("ids", "EMIT", 1)):
        start = time.time()
        maps[name] = _bake_pass(stage, mesh, name, kind, spp, texture_size)
        if float(maps[name].std()) < 1e-4:
            raise RuntimeError(f"bake pass '{name}' is constant: the image was not written")
        print(f"baked {name:9s} {texture_size}px {spp:3d} spp {time.time() - start:6.1f} s", flush=True)
    bpy.data.objects.remove(stage)
    for name in ("position", "facing"):
        maps[name] -= 1.0
    maps["ids"] = np.rint(maps["ids"]) - 1
    shift = np.array([tuple(node_offset(i)) for i in range(len(NODES))], np.float32)
    maps["position"] = maps["position"] - shift[np.maximum(maps["ids"][..., 1], 0).astype(int)]
    np.savez(cache, **maps)
    return maps


def _spread_copy(whole):
    mesh = whole.data.copy()
    stage = bpy.data.objects.new("stage", mesh)
    bpy.context.scene.collection.objects.link(stage)
    whole.hide_render = True
    corner = np.empty(len(mesh.loops), np.int64)
    mesh.loops.foreach_get("vertex_index", corner)
    per_face = np.empty(len(mesh.polygons), np.int32)
    mesh.attributes[NODE_ATTRIBUTE].data.foreach_get("value", per_face)
    totals = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_total", totals)
    owner = np.zeros(len(mesh.vertices), np.int32)
    owner[corner] = np.repeat(per_face, totals)
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) + np.array([tuple(node_offset(i)) for i in range(len(NODES))], np.float32)[owner]
    mesh.vertices.foreach_set("co", co.ravel())
    mesh.update()
    return stage, mesh


def _bake_pass(stage, mesh, name, kind, samples, size):
    """One Cycles bake into a float image through a throw-away material."""
    image = bpy.data.images.new(name, size, size, alpha=False, float_buffer=True, is_data=True)
    material = bpy.data.materials.new(name)
    nodes, links = material.node_tree.nodes, material.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    if kind == "NORMAL":
        shader = nodes.new("ShaderNodeBsdfPrincipled")
        bevel = nodes.new("ShaderNodeBevel")
        bevel.samples, bevel.inputs["Radius"].default_value = 8, 0.0006
        links.new(bevel.outputs["Normal"], shader.inputs["Normal"])
        links.new(shader.outputs[0], output.inputs["Surface"])
    else:
        emission = nodes.new("ShaderNodeEmission")
        links.new(_mask_source(name, nodes, links), emission.inputs["Color"])
        links.new(emission.outputs[0], output.inputs["Surface"])
    target = nodes.new("ShaderNodeTexImage")
    target.image = image
    nodes.active = target
    mesh.materials.clear()
    mesh.materials.append(material)
    mesh.polygons.foreach_set("material_index", np.zeros(len(mesh.polygons), np.int32))
    bpy.context.scene.cycles.samples = samples
    select_only(stage)
    bpy.ops.object.bake(type=kind)
    pixels = np.empty(size * size * 4, np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    bpy.data.materials.remove(material)
    return pixels.reshape(size, size, 4)[::-1, :, :3].copy()


def _mask_source(name, nodes, links):
    if name in ("position", "facing"):               # +1, because emission cannot carry negative values
        shift = nodes.new("ShaderNodeVectorMath")
        shift.inputs[1].default_value = (1.0, 1.0, 1.0)
        links.new(nodes.new("ShaderNodeNewGeometry").outputs["Position" if name == "position" else "True Normal"], shift.inputs[0])
        return shift.outputs[0]
    combine = nodes.new("ShaderNodeCombineColor")
    for i, channel in enumerate(("Red", "Green", "Blue")):
        if name == "ids":                            # +1, so that 0 means "no surface here"
            source = nodes.new("ShaderNodeAttribute")
            source.attribute_name = (SURFACE_ATTRIBUTE, NODE_ATTRIBUTE, PART_ATTRIBUTE)[i]
            add = nodes.new("ShaderNodeMath")
            add.inputs[1].default_value = 1.0
            links.new(source.outputs["Fac"], add.inputs[0])
            links.new(add.outputs[0], combine.inputs[channel])
        else:
            source = nodes.new("ShaderNodeAmbientOcclusion")
            source.samples, source.inside = 1, i == 2
            source.inputs["Distance"].default_value = (0.05, 0.004, 0.0014)[i]       # the last one is shorter than any wall is thick
            links.new(source.outputs["AO"], combine.inputs[channel])
    return combine.outputs["Color"]
