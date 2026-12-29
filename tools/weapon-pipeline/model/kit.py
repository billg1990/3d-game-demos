"""Small hard-surface modelling kit on top of bpy: closed solids from outlines, booleans, bevels.

Every function works on ordinary Blender objects in metres and Blender axes (+X right, +Y forward,
+Z up).  Shapes are described by 2D outlines, so a part reads like a drawing:

    side = fillet([(y, z), ...], 0.003)          round the corners of a side view
    body = extrude("lower", side, "x", -w, w)    give it thickness
    cut(body, extrude(...), extrude(...))        boolean difference, EXACT solver
    bevel(body, 0.0008)                          rounded edges, then clean shading normals

Only modifiers and explicit vertex lists are used, because those give the same element order in
every run (`bmesh.ops.bevel` and iteration over sets of bmesh elements do not).
"""
import math

import bpy                                           # first: it provides bmesh and mathutils
import bmesh
from mathutils import Matrix, Vector

SMOOTH_ANGLE = math.radians(50)     # sharper edges keep split normals; 45 degree chamfers blend


# ------------------------------------------------------------------ 2D outlines


def fillet(points, radius, segments=3):
    """Round the corners of a closed outline. `radius` is one number or one per corner."""
    count = len(points)
    radii = radius if isinstance(radius, (list, tuple)) else [radius] * count
    out = []
    for i, r in enumerate(radii):
        p = Vector(points[i])
        a, b = Vector(points[i - 1]) - p, Vector(points[(i + 1) % count]) - p
        if r <= 0:
            out.append(tuple(p))
            continue
        half = a.angle(b) / 2
        reach = min(r / math.tan(half), a.length * 0.49, b.length * 0.49)
        r = reach * math.tan(half)
        centre = p + (a.normalized() + b.normalized()).normalized() * (r / math.sin(half))
        start, end = p + a.normalized() * reach - centre, p + b.normalized() * reach - centre
        sweep = start.angle(end)
        turn = 1 if start.x * end.y - start.y * end.x > 0 else -1
        for k in range(segments + 1):
            t = turn * sweep * k / segments
            out.append((centre.x + start.x * math.cos(t) - start.y * math.sin(t),
                        centre.y + start.x * math.sin(t) + start.y * math.cos(t)))
    return out


def rect(a, b, radius=0.0, segments=3):
    """Rectangle outline from corner a to corner b, optionally with round corners."""
    points = [(a[0], a[1]), (b[0], a[1]), (b[0], b[1]), (a[0], b[1])]
    return fillet(points, radius, segments) if radius else points


def ngon(radius, segments, centre=(0.0, 0.0), phase=0.0):
    return [(centre[0] + radius * math.cos(phase + 2 * math.pi * i / segments),
             centre[1] + radius * math.sin(phase + 2 * math.pi * i / segments)) for i in range(segments)]


def slanted(centre, length, height, lean, radius=0.0, segments=2):
    """Leaning parallelogram, the rifle's recurring "feather" motif (lean = shift of the top edge)."""
    (u, v), h, w, s = centre, height / 2, length / 2, lean / 2
    points = [(u - w - s, v - h), (u + w - s, v - h), (u + w + s, v + h), (u - w + s, v + h)]
    return fillet(points, radius, segments) if radius else points


# ------------------------------------------------------------------------ solids


def _link(name, bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def loft(name, rings, matrix=None):
    """Closed solid through equally long rings of 3D points (capped at both ends)."""
    bm = bmesh.new()
    matrix = matrix or Matrix.Identity(4)
    made = [[bm.verts.new(matrix @ Vector(p)) for p in ring] for ring in rings]
    for a, b in zip(made, made[1:]):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(made[0])
    bm.faces.new(made[-1])
    return _link(name, bm)


def extrude(name, outline, axis, lo, hi, matrix=None):
    """Extrude an outline along x (outline = y, z), y (outline = x, z) or z (outline = x, y)."""
    lift = {"x": lambda p, d: (d, p[0], p[1]), "y": lambda p, d: (p[0], d, p[1]), "z": lambda p, d: (p[0], p[1], d)}[axis]
    return loft(name, [[lift(p, d) for p in outline] for d in (lo, hi)], matrix)


def box(name, lo, hi, matrix=None):
    return extrude(name, rect((lo[0], lo[1]), (hi[0], hi[1])), "z", lo[2], hi[2], matrix)


def lathe(name, profile, centre=(0, 0, 0), axis="y", segments=24, matrix=None):
    """Revolve (radius, distance along axis) pairs; a radius of 0 closes the solid at a point."""
    bm = bmesh.new()
    matrix = matrix or Matrix.Identity(4)
    turn = {"x": lambda c, s, r, d: (d, r * c, r * s), "-x": lambda c, s, r, d: (-d, r * c, r * s),
            "y": lambda c, s, r, d: (r * c, d, r * s), "z": lambda c, s, r, d: (r * c, r * s, d)}[axis]
    centre = Vector(centre)
    rings = []
    for radius, d in profile:
        angles = [2 * math.pi * (i + 0.5) / segments for i in range(segments)] if radius > 1e-7 else [0.0]
        rings.append([bm.verts.new(matrix @ (centre + Vector(turn(math.cos(a), math.sin(a), radius, d)))) for a in angles])
    for a, b in zip(rings, rings[1:]):
        for i in range(segments):
            j = (i + 1) % segments
            if len(a) == 1 and len(b) > 1:
                bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1 and len(a) > 1:
                bm.faces.new((a[i], a[j], b[0]))
            elif len(a) > 1:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    for ring in (rings[0], rings[-1]):
        if len(ring) > 1:
            bm.faces.new(ring)
    return _link(name, bm)


# --------------------------------------------------------------------- operations


def apply_modifiers(obj):
    """Replace the mesh by the evaluated one (bpy.ops-free, so no selection state is involved)."""
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), depsgraph=graph)
    old = obj.data
    obj.modifiers.clear()
    obj.data = mesh
    bpy.data.meshes.remove(old)


def remove(obj):
    mesh = obj.data
    bpy.data.objects.remove(obj)
    if mesh is not None and mesh.users == 0:
        bpy.data.meshes.remove(mesh)


def _boolean(obj, tools, operation):
    for i, tool in enumerate(tools):
        mod = obj.modifiers.new(f"b{i}", "BOOLEAN")
        mod.solver, mod.operation, mod.object = "EXACT", operation, tool
    bpy.context.view_layer.update()
    apply_modifiers(obj)
    for tool in tools:
        remove(tool)
    # booleans leave coplanar splits; dissolving them keeps shading and bevels clean
    mod = obj.modifiers.new("tidy", "DECIMATE")
    mod.decimate_type, mod.angle_limit = "DISSOLVE", math.radians(0.2)
    apply_modifiers(obj)
    return obj


def cut(obj, *tools):
    return _boolean(obj, tools, "DIFFERENCE")


def intersect(obj, *tools):
    return _boolean(obj, tools, "INTERSECT")


def union(obj, *tools):
    return _boolean(obj, tools, "UNION")


def bevel(obj, width, segments=1, angle=30.0):
    """Round all edges sharper than `angle` degrees."""
    mod = obj.modifiers.new("bevel", "BEVEL")
    mod.width, mod.segments, mod.limit_method, mod.angle_limit = width, segments, "ANGLE", math.radians(angle)
    mod.use_clamp_overlap = True
    mod.miter_outer = "MITER_ARC" if segments > 1 else "MITER_SHARP"
    apply_modifiers(obj)
    return obj


def _drop_slivers(obj):
    """Collapse the zero-length edges and zero-area faces that booleans and clamped bevels leave."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.dissolve_degenerate(bm, dist=2e-6, edges=bm.edges[:])
    bm.to_mesh(obj.data)
    bm.free()


def shade(obj):
    """Smooth shading with face-weighted normals: big flats stay flat, bevels carry the rounding."""
    _drop_slivers(obj)
    mesh = obj.data
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=SMOOTH_ANGLE)
    mod = obj.modifiers.new("weighted", "WEIGHTED_NORMAL")
    mod.mode, mod.weight, mod.keep_sharp = "FACE_AREA", 50, True
    apply_modifiers(obj)
    return obj


def triangles(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)
