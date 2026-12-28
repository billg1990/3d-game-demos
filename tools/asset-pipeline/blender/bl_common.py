"""Shared helpers for the scripted-Blender model builders (bpy as a Python module).

Modelling space is Blender's: +Z up, metres, and "forward" is +Y.  The glTF
exporter converts to +Y up, which maps Blender (x, y, z) to glTF (x, z, -y), so
Blender +Y ends up as glTF/Godot -Z (Godot's forward).
"""

import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


# ------------------------------------------------------------------ scene / IO


def reset_scene():
    """Start from a truly empty file so models never leak into each other."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def activate(obj, *also_selected):
    """Select `obj` (active) plus `also_selected`; most bpy.ops depend on this."""
    bpy.context.view_layer.update()  # objects removed earlier linger as None
    for other in bpy.context.view_layer.objects:
        other.select_set(False)
    for other in also_selected:
        other.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def export_glb(obj, path):
    """Export one object as a self-contained, uncompressed, Y-up .glb."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    activate(obj)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=True,
        export_tangents=False,  # Godot derives MikkTSpace tangents on import
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_skins=False,
        export_morph=False,
        export_extras=False,
        export_draco_mesh_compression_enable=False,
        export_meshopt_compression_enable=False,
    )


# ------------------------------------------------------------------- materials


def make_material(name, color, metallic, roughness, emission=None, strength=1.0,
                  normal_image=None, normal_strength=1.0, color_image=None):
    """Principled BSDF limited to the inputs that the glTF exporter understands."""
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:  # always present from Blender 5.x on
        mat.use_nodes = True
    mat.use_backface_culling = True  # exported as doubleSided = false
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    if color_image is not None:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = color_image
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if normal_image is not None:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = normal_image
        nmap = nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_strength
        links.new(tex.outputs["Color"], nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def image_from_array(rgb, path, colorspace, quality=88):
    """Save float RGB (H, W, 3; row 0 = top) as JPEG/PNG and load it packed."""
    from PIL import Image

    path = Path(path)
    data = (np.clip(rgb, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    if path.suffix == ".jpg":
        Image.fromarray(data).save(path, quality=quality, subsampling=0, optimize=True)
    else:
        Image.fromarray(data).save(path, optimize=True)
    image = bpy.data.images.load(str(path))
    image.colorspace_settings.name = colorspace
    image.pack()
    return image


def foil_normal_map(size=256, seed=7):
    """Tileable crinkled-foil tangent normal map: random tilted Voronoi facets."""
    from scipy.spatial import cKDTree

    rng = np.random.default_rng(seed)
    grid = (np.arange(size) + 0.5) / size
    uv = np.stack(np.meshgrid(grid, grid), axis=-1).reshape(-1, 2)
    tilt = np.zeros((size * size, 2))
    for cells, amount in ((60, 0.26), (240, 0.16)):
        # boxsize=1 makes the nearest-neighbour search periodic, hence tileable
        _, index = cKDTree(rng.random((cells, 2)), boxsize=1.0).query(uv)
        tilt += rng.normal(0.0, amount, (cells, 2))[index]
    normal = np.concatenate([tilt, np.ones((size * size, 1))], axis=1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    return (normal * 0.5 + 0.5).reshape(size, size, 3)


# ------------------------------------------------------------- hard-surface kit


def basis(axis, up=(0, 0, 1)):
    """Rotation whose local +Z is `axis` and whose local +Y is as close to `up`."""
    z = Vector(axis).normalized()
    up = Vector(up)
    if abs(z.dot(up.normalized())) > 0.99:
        up = Vector((0, 1, 0)) if abs(z.y) < 0.9 else Vector((1, 0, 0))
    x = up.cross(z).normalized()
    y = z.cross(x)
    return Matrix((x, y, z)).transposed()


def place(origin, axis=(0, 0, 1), up=(0, 0, 1)):
    return Matrix.Translation(Vector(origin)) @ basis(axis, up).to_4x4()


class Kit:
    """Accumulates primitive parts with material slots into one mesh.

    Every part is a closed solid, so outward normals can be verified from the
    signed volume of each connected piece (see validate_glb.py).
    """

    def __init__(self, materials):
        self.bm = bmesh.new()
        self.materials = list(materials.values())
        self.slot = {name: i for i, name in enumerate(materials)}

    def _finish(self, verts, faces, material):
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        for face in faces:
            face.material_index = self.slot[material]
        return verts, faces

    def solid(self, points, polygons, material, matrix=None):
        """Closed polyhedron from explicit points and polygon index lists."""
        matrix = matrix or Matrix.Identity(4)
        verts = [self.bm.verts.new(matrix @ Vector(p)) for p in points]
        faces = [self.bm.faces.new([verts[i] for i in poly]) for poly in polygons]
        return self._finish(verts, faces, material)

    def loft(self, rings, material, matrix=None, close=False, caps=True):
        """Skin a list of equally sized point rings.

        close=True joins the last ring to the first (shells such as the dish).
        A ring holding a single point becomes a pole.
        """
        matrix = matrix or Matrix.Identity(4)
        bm = self.bm
        made = [[bm.verts.new(matrix @ Vector(p)) for p in ring] for ring in rings]
        pairs = list(zip(made, made[1:]))
        if close:
            pairs.append((made[-1], made[0]))
        faces = []
        for a, b in pairs:
            count = max(len(a), len(b))
            for i in range(count):
                j = (i + 1) % count
                if len(a) == 1:
                    faces.append(bm.faces.new((a[0], b[j], b[i])))
                elif len(b) == 1:
                    faces.append(bm.faces.new((a[i], a[j], b[0])))
                else:
                    faces.append(bm.faces.new((a[i], a[j], b[j], b[i])))
        if caps and not close:
            for ring in (made[0], made[-1]):
                if len(ring) > 1:
                    faces.append(bm.faces.new(ring))
        return self._finish([v for ring in made for v in ring], faces, material)

    def lathe(self, profile, material, matrix=None, segments=16, close=False, phase=0.0):
        """Revolve (radius, height) pairs around local +Z."""
        rings = []
        for radius, height in profile:
            if radius < 1e-6:
                rings.append([(0.0, 0.0, height)])
                continue
            angles = [phase + 2 * math.pi * i / segments for i in range(segments)]
            rings.append([(radius * math.cos(a), radius * math.sin(a), height) for a in angles])
        return self.loft(rings, material, matrix, close=close)

    def tube(self, start, end, radius, material, segments=6, end_radius=None):
        start, end = Vector(start), Vector(end)
        length = (end - start).length
        profile = [(radius, 0.0), (radius if end_radius is None else end_radius, length)]
        return self.lathe(profile, material, place(start, end - start), segments)

    def box(self, size, material, matrix=None, bevel=0.0):
        """Box centred on the matrix origin; optional chamfered edges.

        The chamfer is explicit geometry because bmesh.ops.bevel returns its
        elements in a different order on every run, which breaks reproducibility.
        """
        half = [s / 2 for s in size]
        signs = [(sx, sy, sz) for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)]
        index = {s: i for i, s in enumerate(signs)}
        quad = ((-1, -1), (1, -1), (1, 1), (-1, 1))

        def corner(axis, side, pair):
            """Corner on the face `axis`/`side`; pair holds the other two signs."""
            return index[tuple(np.insert(pair, axis, side).tolist())]

        if bevel <= 0:
            points = [[s * h for s, h in zip(sign, half)] for sign in signs]
            polygons = [[corner(axis, side, p) for p in quad] for axis in range(3) for side in (-1, 1)]
            return self.solid(points, polygons, material, matrix)

        # three points per corner, the k-th lying on the face perpendicular to axis k
        points = [[s * (h if axis == k else h - bevel) for axis, (s, h) in enumerate(zip(sign, half))]
                  for sign in signs for k in range(3)]
        polygons = [[3 * corner(axis, side, p) + axis for p in quad] for axis in range(3) for side in (-1, 1)]
        polygons += [[3 * i, 3 * i + 1, 3 * i + 2] for i in range(8)]
        for axis in range(3):  # edge strips parallel to `axis`
            b, c = [k for k in range(3) if k != axis]
            for pair in quad:
                low, high = corner(axis, -1, pair), corner(axis, 1, pair)
                polygons.append([3 * low + b, 3 * low + c, 3 * high + c, 3 * high + b])
        return self.solid(points, polygons, material, matrix)

    def truss(self, start, end, width, bays, tube_radius, material, up=(0, 0, 1), sides=3):
        """Lattice boom: `sides` longerons, battens at each bay, one diagonal per face."""
        start, end = Vector(start), Vector(end)
        frame = basis(end - start, up)
        spokes = [frame @ Vector((math.cos(a), math.sin(a), 0)) * (width / math.sqrt(3))
                  for a in (math.pi / 2 + 2 * math.pi * i / sides for i in range(sides))]
        for spoke in spokes:
            self.tube(start + spoke, end + spoke, tube_radius, material, 5)
        for bay in range(bays + 1):
            here = start.lerp(end, bay / bays)
            for i in range(sides):
                j = (i + 1) % sides
                self.tube(here + spokes[i], here + spokes[j], tube_radius * 0.7, material, 3)
                if bay < bays:
                    ahead = start.lerp(end, (bay + 1) / bays)
                    a, b = (i, j) if bay % 2 else (j, i)
                    self.tube(here + spokes[a], ahead + spokes[b], tube_radius * 0.6, material, 3)

    def box_uv(self, tile):
        """World-scale box projection: one texture repeat every `tile` metres."""
        layer = self.bm.loops.layers.uv.new("UVMap")
        for face in self.bm.faces:
            face.normal_update()
            n = [abs(c) for c in face.normal]
            axis = n.index(max(n))
            u, v = [(1, 2), (0, 2), (0, 1)][axis]
            for loop in face.loops:
                loop[layer].uv = (loop.vert.co[u] / tile, loop.vert.co[v] / tile)

    def to_object(self, name, smooth_angle=35.0, uv_tile=1.0):
        self.box_uv(uv_tile)
        bmesh.ops.triangulate(self.bm, faces=[f for f in self.bm.faces if len(f.verts) > 4])
        for face in self.bm.faces:
            face.smooth = True
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for material in self.materials:
            mesh.materials.append(material)
        mesh.set_sharp_from_angle(angle=math.radians(smooth_angle))
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def triangle_count(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)
