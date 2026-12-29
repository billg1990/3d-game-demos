"""Research data point, not part of the kit: rock_a with a unique BAKED texture instead of the tile.

The 164k-vertex sculpt gets the same tiling texture (blended box projection) plus the same moss, AO
and edge paint, but per sculpt vertex; albedo and tangent normals are then baked onto the same
860-triangle mesh with its own unwrap. Writes rock_a_baked.glb next to nothing else.

  python -m propgen.bake_experiment OUT_DIR [texture size]
"""
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import meshkit, rock_texture, rocks


def high_material(albedo, normal):
    """Blended box projection of the tile, multiplied by the vertex paint; albedo also as emission."""
    mat = bpy.data.materials.new("high")
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    coords, scale = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeMapping")
    scale.inputs["Scale"].default_value = (1 / rock_texture.TILE,) * 3
    links.new(coords.outputs["Object"], scale.inputs["Vector"])
    textures = []
    for image in (albedo, normal):
        node = nodes.new("ShaderNodeTexImage")
        node.image, node.projection, node.projection_blend = image, "BOX", 0.3
        links.new(scale.outputs["Vector"], node.inputs["Vector"])
        textures.append(node)
    paint = nodes.new("ShaderNodeVertexColor")
    paint.layer_name = "Color"
    mix = nodes.new("ShaderNodeVectorMath")
    mix.operation = "MULTIPLY"
    links.new(textures[0].outputs["Color"], mix.inputs[0])
    links.new(paint.outputs["Color"], mix.inputs[1])
    links.new(mix.outputs["Vector"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0
    # height for the bump comes from the tile's blue channel: steep = low
    bump, blue = nodes.new("ShaderNodeBump"), nodes.new("ShaderNodeSeparateColor")
    bump.inputs["Distance"].default_value = 0.02
    links.new(textures[0].outputs["Color"], blue.inputs["Color"])
    links.new(blue.outputs["Green"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def bake(low, high, kind, size, name):
    image = bpy.data.images.new(name, size, size, float_buffer=False)
    image.colorspace_settings.name = "sRGB" if kind == "EMIT" else "Non-Color"
    node = low.data.materials[0].node_tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    low.data.materials[0].node_tree.nodes.active = node
    meshkit.activate(low)
    high.select_set(True)
    bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=0.08, margin=8)
    pixels = np.empty(size * size * 4, np.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(size, size, 4)[::-1, :, :3]
    assert pixels.std() > 0.01, "constant bake"
    return pixels


def main(out, size=1024):
    scene = meshkit.reset_scene()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    spec, seed = rocks.SPECS["rock_a"], 100 + ord("a")
    tile = [meshkit.jpeg_image(t, f"tile_{k}", out, 92, "sRGB" if k == "a" else "Non-Color", 0)
            for k, t in zip("an", rock_texture.build())]
    high, points, crack = rocks.sculpt("rock_a", spec)
    low = rocks.decimate("rock_a", high, spec["triangles"])
    normals = np.empty(len(points) * 3, np.float32)
    high.data.vertices.foreach_get("normal", normals)
    # paint a thinned set of sculpt vertices, then spread to all of them
    some = np.arange(0, len(points), 9)
    tree = BVHTree.FromPolygons([Vector(v.co) for v in low.data.vertices], [tuple(p.vertices) for p in low.data.polygons])
    normal = normals.reshape(-1, 3).astype(float)
    painted = rocks.vertex_colours(points[some], normal[some], points[::4], crack[::4], tree, spec, seed)
    from scipy.spatial import cKDTree
    distance, index = cKDTree(points[some]).query(points, k=4)
    weight = 1 / (distance + 1e-4)
    colour = (painted[index] * weight[..., None]).sum(1) / weight.sum(1, keepdims=True)
    layer = high.data.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    layer.data.foreach_set("color", np.c_[colour, np.ones(len(colour))].astype(np.float32).ravel())
    high.data.materials.clear()
    high.data.materials.append(high_material(*tile))

    meshkit.activate(low)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.008)
    bpy.ops.object.mode_set(mode="OBJECT")
    low.data.materials.clear()
    low.data.materials.append(bpy.data.materials.new("target"))
    low.data.shade_smooth()

    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    start = time.time()
    albedo = bake(low, high, "EMIT", size, "albedo")
    normal_map = bake(low, high, "NORMAL", size, "normal")
    print(f"bake: {time.time() - start:.0f} s at {size} px")
    images = [meshkit.jpeg_image(albedo, "rock_a_albedo", out, 90, "sRGB", 1),
              meshkit.jpeg_image(normal_map, "rock_a_normal", out, 80, "Non-Color", 0)]
    low.data.materials.clear()
    low.data.materials.append(meshkit.make_material("rock", *images, 0.88))
    corner = np.empty(len(low.data.loops) * 2, np.float32)
    low.data.uv_layers.active.data.foreach_get("uv", corner)
    uv = corner.reshape(-1, 3, 2)
    a, b = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    used = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() / 2
    surface = sum(p.area for p in low.data.polygons)
    print(f"surface {surface:.1f} m2, atlas use {used:.0%}, {size * math.sqrt(used / surface):.0f} px/m")
    low.name = "rock_a"
    meshkit.export([low], out / "rock_a_baked.glb")
    print("bytes", (out / "rock_a_baked.glb").stat().st_size)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1024)
