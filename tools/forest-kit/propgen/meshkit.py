"""Small mesh toolbox: numpy arrays in, Blender object with UVs, colours and normals out.

Modelling space is Blender's (+Z up, metres). The exporter maps (x, y, z) to glTF (x, z, -y).
"""
import io
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree
from PIL import Image


def unit(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def fbm(points, scale, octaves, seed):
    """Blender's fractal noise at (N, 3) points, about -1..1. PERLIN_NEW: the default basis has creases
    (same finding as tools/asset-pipeline/blender/asteroids.py, where this function comes from)."""
    offset = np.random.default_rng(seed).uniform(-50, 50, 3)
    return np.array([noise.fractal(Vector(p), 1.0, 2.0, octaves, noise_basis="PERLIN_NEW")
                     for p in points * scale + offset])


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    return bpy.context.scene


def activate(obj):
    bpy.context.view_layer.update()
    for other in bpy.context.view_layer.objects:
        other.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def sphere_rays(count):
    """Evenly spread directions (Fibonacci), so occlusion needs no random numbers."""
    i = np.arange(count) + 0.5
    z = 1 - 2 * i / count
    a = i * math.pi * (3 - math.sqrt(5))
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(a), r * np.sin(a), z], -1)


def occlusion(points, normals, tree, reach=1.5, ground=None, rays=96, lift=0.01):
    """Cosine-weighted openness 0..1 per point; `ground` is an optional horizontal plane height."""
    rays = sphere_rays(rays)
    out = np.ones(len(points))
    for k, (p, n) in enumerate(zip(points, normals)):
        weight = rays @ n
        total = open_ = 0.0
        start = p + n * lift
        for d, w in zip(rays, weight):
            if w <= 0.05:
                continue
            total += w
            if ground is not None and d[2] < 0 and (start[2] - ground) / -d[2] < reach:
                open_ += 0.35 * w  # the ground is bright-ish, not black
                continue
            hit = tree.ray_cast(Vector(start), Vector(d), reach)
            if hit[0] is None:
                open_ += w
            else:
                open_ += w * (hit[3] / reach) ** 1.5
        out[k] = open_ / total
    return out


class Solid:
    """Growing polygon soup with per-corner UV and colour; becomes one Blender mesh."""

    def __init__(self):
        self.points, self.faces, self.uvs, self.colours, self.parts = [], [], [], [], []
        self.part = 0

    def add(self, points, faces, uvs, colours):
        """faces: index tuples (counter-clockwise from outside); uvs/colours: one entry per corner."""
        base = len(self.points)
        self.points += [tuple(map(float, p)) for p in points]
        for face, uv, colour in zip(faces, uvs, colours):
            self.faces.append(tuple(base + i for i in face))
            self.uvs.append([tuple(map(float, c)) for c in uv])
            self.colours.append([tuple(np.broadcast_to(np.asarray(c, float), 3)) for c in colour])
            self.parts.append(self.part)
        self.part += 1

    def loft(self, rings, uv, colour, start=None, end=None):
        """Skin rings of K points each, ordered counter-clockwise when seen from the END looking back.

        uv(ring, k) and colour(ring, k) are called with k = 0..K (K = the seam again).
        start / end: optional cap functions (points of the ring) -> list of corner UVs; fans are flat.
        """
        rings = np.asarray(rings, float)
        count, sides = rings.shape[:2]
        faces, uvs, colours = [], [], []
        for s in range(count - 1):
            for k in range(sides):
                n = (k + 1) % sides
                faces.append((s * sides + k, s * sides + n, (s + 1) * sides + n, (s + 1) * sides + k))
                corners = ((s, k), (s, k + 1), (s + 1, k + 1), (s + 1, k))
                uvs.append([uv(*c) for c in corners])
                colours.append([colour(*c) for c in corners])
        for cap, ring, order in ((start, 0, -1), (end, count - 1, 1)):
            if cap is None:
                continue
            index = list(range(sides))[::order]
            faces.append(tuple(ring * sides + k for k in index))
            flat = cap(rings[ring])
            uvs.append([flat[k] for k in index])
            colours.append([colour(ring, k) for k in index])
        points = rings.reshape(-1, 3)
        outward = 0.0  # a reversed ring order turns a member inside out: caught here, not in a picture
        for face in faces[:(count - 1) * sides]:
            q = points[list(face)]
            axis = rings[[face[0] // sides, face[2] // sides]].mean((0, 1))
            outward += np.cross(q[2] - q[0], q[3] - q[1]) @ (q.mean(0) - axis)
        if outward <= 0:
            raise ValueError("loft rings run clockwise: the surface would face inwards")
        self.add(points, faces, uvs, colours)

    def shade(self, strength=1.0, reach=0.8, floor=0.55, ground=None, only=None, rays=64):
        """Multiply corner colours by ray-cast openness."""
        pts = np.array(self.points)
        tree = BVHTree.FromPolygons([Vector(p) for p in pts], self.faces)
        for f, face in enumerate(self.faces):
            if only is not None and not only(self.parts[f]):
                continue
            corner = pts[list(face)]
            normal = np.zeros(3)
            for i in range(1, len(corner) - 1):
                normal += np.cross(corner[i] - corner[0], corner[i + 1] - corner[0])
            normal = unit(normal)
            middle = corner.mean(0)
            probe = corner + (middle - corner) * 0.08
            ao = occlusion(probe, np.repeat(normal[None], len(corner), 0), tree, reach, ground, rays)
            ao = np.clip(1 - strength * (1 - np.clip(ao * 1.12, 0, 1)), floor, 1)
            self.colours[f] = [tuple(np.array(c) * a) for c, a in zip(self.colours[f], ao)]

    def to_object(self, name, material, smooth_angle):
        """Triangulated object; edges sharper than `smooth_angle` degrees are split."""
        points, faces = self.points, self.faces
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], faces)
        uv = mesh.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.array([c for f in self.uvs for c in f], np.float32).ravel())
        colour = mesh.color_attributes.new("Color", "FLOAT_COLOR", "CORNER")
        rgba = np.ones((len(colour.data), 4), np.float32)
        rgba[:, :3] = np.array([c for f in self.colours for c in f])
        colour.data.foreach_set("color", rgba.ravel())
        mesh.color_attributes.active_color = colour
        mesh.materials.append(material)
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(smooth_angle))
        mesh.validate()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def jpeg_image(rgb, name, folder, quality, colorspace, subsampling):
    """0..1 RGB -> JPEG on disk -> packed Blender image. The exporter copies the packed bytes unchanged."""
    path = Path(folder) / f"{name}.jpg"
    data = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(data).save(buffer, "JPEG", quality=quality, subsampling=subsampling, optimize=True)
    path.write_bytes(buffer.getvalue())
    image = bpy.data.images.load(str(path))
    image.name = name
    image.colorspace_settings.name = colorspace
    image.pack()
    return image


def make_material(name, albedo, normal, roughness):
    """Base colour + normal map + constant roughness; opaque and single-sided."""
    mat = bpy.data.materials.new(name)
    mat.use_backface_culling = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = roughness
    colour_map, normal_tex = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeTexImage")
    colour_map.image, normal_tex.image = albedo, normal
    links.new(colour_map.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nodes.new("ShaderNodeNormalMap")
    links.new(normal_tex.outputs["Color"], bump.inputs["Color"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def export(objects, path):
    bpy.context.view_layer.update()
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj in objects)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_apply=True,
        export_normals=True, export_texcoords=True, export_tangents=False, export_materials="EXPORT",
        export_image_format="AUTO", export_vertex_color="ACTIVE", export_all_vertex_colors=False,
        export_cameras=False, export_lights=False,
        export_animations=False, export_skins=False, export_morph=False, export_extras=False,
        export_draco_mesh_compression_enable=False, export_meshopt_compression_enable=False)
