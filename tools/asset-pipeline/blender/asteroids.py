"""Three asteroid shapes: sculpt at high resolution, decimate, bake back down.

1. Sculpt: a 164k-vertex icosphere is reshaped with numpy (ellipsoid / plane-cut
   hull / spinning top), layered noise and explicit crater profiles.
2. Decimate: Blender's collapse decimation makes the low-poly game mesh.
3. Bake: Cycles bakes the lost detail into a tangent normal map and a procedural
   rock shader into an albedo map, both embedded in the .glb.
"""

import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector, noise

from bl_common import activate, make_material, triangle_count

TEXTURE_SIZE = 512
HIGH_SUBDIVISIONS = 8  # 163,842 vertices


# ------------------------------------------------------------- shape functions


def fbm(points, scale, octaves, seed, roughness=0.5):
    """Blender's own fractal noise, about -1..1, at (N, 3) points.

    PERLIN_NEW on purpose: the default PERLIN_ORIGINAL basis has slope jumps
    (measured about 0.9 per unit) that show up as straight creases.
    """
    offset = np.random.default_rng(seed).uniform(-50, 50, 3)
    return np.array([noise.fractal(Vector(p), 1.0 - math.log2(2 * roughness), 2.0, octaves,
                                    noise_basis="PERLIN_NEW")
                     for p in points * scale + offset])


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def hull_radius(directions, planes, sharpness):
    """Radius of a convex polyhedron with slightly worn edges (soft minimum)."""
    normals, distances = planes
    inverse = np.clip(directions @ normals.T / distances, 0.0, None)
    return 1.0 / np.power(np.power(inverse, sharpness).sum(axis=1), 1.0 / sharpness)


def add_craters(points, directions, craters, wobble_seed):
    """Dent the surface with bowl + raised rim profiles, pushed along `directions`."""
    wobble = fbm(directions, 3.0, 3, wobble_seed)
    offset = np.zeros(len(points))
    for centre_dir, radius, depth in craters:
        centre = points[np.argmax(directions @ centre_dir)]
        t = np.linalg.norm(points - centre, axis=1) / radius * (1.0 + 0.16 * wobble)
        bowl = -depth * np.clip(1.0 - t * t, 0.0, None)
        rim = 0.28 * depth * np.exp(-(((t - 1.06) / 0.20) ** 2))
        offset += radius * (bowl + rim)
    return points + directions * offset[:, None]


def random_craters(seed, count, smallest, largest, depth):
    """Power-law crater sizes: many small, few large."""
    rng = np.random.default_rng(seed)
    centres = unit(rng.normal(size=(count, 3)))
    u = rng.random(count)
    radii = (smallest ** -1.8 + u * (largest ** -1.8 - smallest ** -1.8)) ** (-1 / 1.8)
    return [(c, r, depth * rng.uniform(0.7, 1.1)) for c, r in zip(centres, radii)]


def shape_potato(d):
    """asteroid_01: elongated, bent, two-lobed body with big old craters."""
    p = d * np.array([1.62, 0.92, 0.84])
    waist = 1.0 - 0.24 * np.exp(-(((p[:, 0] - 0.25) / 0.42) ** 2))
    p[:, 1:] *= waist[:, None]
    p[:, 1:] *= (1.0 + 0.16 * p[:, 0:1])
    p[:, 2] += 0.10 * p[:, 0] ** 2
    p += d * (0.17 * fbm(d, 1.3, 3, 101))[:, None]
    p = add_craters(p, d, [
        (unit(np.array([0.35, -0.80, 0.50])), 0.44, 0.27),
        (unit(np.array([-0.80, 0.25, 0.60])), 0.40, 0.34),
        (unit(np.array([0.70, 0.62, -0.30])), 0.36, 0.27),
    ], 102)
    p = add_craters(p, d, random_craters(103, 110, 0.045, 0.24, 0.34), 104)
    return p + d * (0.022 * fbm(p, 5.0, 5, 105))[:, None]


def shape_shard(d):
    """asteroid_02: angular collision fragment, planar faces with chipped edges."""
    rng = np.random.default_rng(204)
    stretch = np.array([1.25, 0.78, 1.0])
    normals = unit(rng.normal(size=(17, 3)) / stretch)
    distances = np.linalg.norm(normals * stretch, axis=1) * rng.uniform(0.70, 1.0, 17)
    warped = unit(d + 0.035 * np.stack([fbm(d, 2.2, 3, s) for s in (211, 212, 213)], axis=1))
    p = d * hull_radius(warped, (normals, distances), 60.0)[:, None]
    ridged = 1.0 - np.abs(fbm(p, 2.4, 4, 221))
    p += d * (0.055 * (ridged - 0.75))[:, None]
    # stepped strata, present only in patches: reads as fractured layering
    axis = unit(np.array([0.3, 0.25, 0.9]))
    layer = (p @ axis) * 4.5 + 1.3 * fbm(p, 1.6, 3, 222)
    step = layer - np.floor(layer)
    patch = smoothstep(-0.05, 0.35, fbm(p, 1.1, 2, 226))
    p += d * (0.028 * patch * smoothstep(0.0, 0.8, step) * smoothstep(1.0, 0.88, step))[:, None]
    p = add_craters(p, d, random_craters(223, 14, 0.06, 0.20, 0.26), 224)
    return p + d * (0.020 * fbm(p, 6.0, 5, 225, 0.6))[:, None]


def shape_rubble(d):
    """asteroid_03: spinning-top rubble pile studded with boulders, one big bite."""
    lat = np.arcsin(np.clip(d[:, 2], -1, 1))
    ridge = 0.17 * np.exp(-((np.abs(lat) / 0.33) ** 2))
    p = d * (0.90 + ridge)[:, None] * np.array([1.06, 1.0, 0.90])
    p += d * (0.10 * fbm(d, 1.5, 3, 301))[:, None]
    p = add_craters(p, d, [(unit(np.array([0.55, -0.75, 0.42])), 0.52, 0.36)], 302)
    p = add_craters(p, d, random_craters(303, 26, 0.07, 0.20, 0.28), 304)
    # boulders: truncated pyramids with random polygonal outlines, half buried
    rng = np.random.default_rng(305)
    bump = np.zeros(len(d))
    for c in unit(rng.normal(size=(300, 3))):
        size = 0.030 + 0.15 * rng.random() ** 4
        q = (p - p[np.argmax(d @ c)]) / size
        near = np.linalg.norm(q, axis=1) < 2.5
        east = unit(np.cross(c, rng.normal(size=3)))
        angles = (np.arange(6) + rng.uniform(-0.3, 0.3, 6)) * math.pi / 3
        sides = np.cos(angles)[:, None] * east + np.sin(angles)[:, None] * np.cross(c, east)
        reach = rng.uniform(0.75, 1.15, 6)
        slope = (reach - q[near] @ sides.T).min(axis=1) * rng.uniform(0.9, 1.4)
        tilt = 1.0 + 0.35 * (q[near] @ sides[0])  # sloping top face
        height = np.minimum(slope, tilt * rng.uniform(0.40, 0.70)) * size
        bump[near] = np.maximum(bump[near], height)  # union, so neighbours never stack
    p += d * bump[:, None]
    return p + d * (0.016 * fbm(p, 6.0, 5, 306, 0.6))[:, None]


# dark -> mid -> light albedo stops (linear RGB) for the rock shader
SPECS = {
    "asteroid_01": dict(shape=shape_potato, triangles=3200, seed=1.7,
                        palette=((0.030, 0.026, 0.022), (0.085, 0.073, 0.060), (0.185, 0.160, 0.130))),
    "asteroid_02": dict(shape=shape_shard, triangles=2600, seed=4.2,
                        palette=((0.022, 0.023, 0.026), (0.062, 0.063, 0.067), (0.160, 0.155, 0.150))),
    "asteroid_03": dict(shape=shape_rubble, triangles=3800, seed=8.9,
                        palette=((0.034, 0.023, 0.016), (0.092, 0.064, 0.045), (0.180, 0.135, 0.100))),
}


# ------------------------------------------------------------- Blender stages


def sculpt(name, shape):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=HIGH_SUBDIVISIONS, radius=1.0)
    obj = bpy.context.object
    obj.name = f"{name}_high"
    mesh = obj.data
    flat = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", flat)
    directions = unit(flat.reshape(-1, 3).astype(np.float64))
    points = shape(directions)

    # centre on the centre of mass, then scale to a mean radius of 1 m
    tri = np.empty(len(mesh.polygons) * 3, np.int32)
    mesh.polygons.foreach_get("vertices", tri)
    a, b, c = (points[tri.reshape(-1, 3)[:, i]] for i in range(3))
    volumes = np.einsum("ij,ij->i", a, np.cross(b, c))
    points -= ((a + b + c) / 4 * volumes[:, None]).sum(axis=0) / volumes.sum()
    points /= np.linalg.norm(points, axis=1).mean()

    mesh.vertices.foreach_set("co", points.astype(np.float32).ravel())
    mesh.update()
    mesh.shade_smooth()
    return obj


def make_low_poly(name, high, triangles):
    low = high.copy()
    low.data = high.data.copy()
    low.name = low.data.name = name
    bpy.context.scene.collection.objects.link(low)
    activate(low)
    modifier = low.modifiers.new("Decimate", "DECIMATE")
    modifier.ratio = triangles / len(low.data.polygons)
    modifier.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.012)
    bpy.ops.object.mode_set(mode="OBJECT")
    low.data.shade_smooth()
    return low


def rock_shader(palette, seed):
    """Procedural source material: only ever baked, never exported."""
    mat = bpy.data.materials.new("rock_source")
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    coords = nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def noise_node(scale, detail, rough, w):
        node = nodes.new("ShaderNodeTexNoise")
        node.noise_dimensions = "4D"
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        node.inputs["Roughness"].default_value = rough
        node.inputs["W"].default_value = w
        links.new(coords, node.inputs["Vector"])
        return node.outputs["Factor"] if "Factor" in node.outputs else node.outputs[0]

    def math_node(operation, a, b, c=None):
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        for socket, value in zip(node.inputs, (a, b, c)):
            if isinstance(value, (int, float)):
                socket.default_value = value
            elif value is not None:
                links.new(value, socket)
        return node.outputs[0]

    broad = noise_node(1.6, 4.0, 0.55, seed)
    grain = noise_node(9.0, 8.0, 0.68, seed + 1)
    # Pointiness is ~0.5 on flats, higher on crests: worn rims go lighter, pits darker
    crest = nodes.new("ShaderNodeNewGeometry").outputs["Pointiness"]
    tone = math_node("MULTIPLY_ADD", broad, 0.55, math_node("MULTIPLY", grain, 0.45))
    tone = math_node("ADD", tone, math_node("MULTIPLY", math_node("SUBTRACT", crest, 0.5), 2.2))
    ramp = nodes.new("ShaderNodeValToRGB")
    elements = ramp.color_ramp.elements
    elements[0].position, elements[1].position = 0.34, 0.68
    elements[0].color, elements[1].color = (*palette[0], 1), (*palette[2], 1)
    middle = elements.new(0.50)
    middle.color = (*palette[1], 1)
    links.new(tone, ramp.inputs[0])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.03
    links.new(noise_node(14.0, 7.0, 0.6, seed + 2), bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def bake(low, high, work_dir):
    """Selected-to-active bake; returns (albedo, normal) packed JPEG images."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.seed = 0
    scene.render.threads_mode, scene.render.threads = "FIXED", 2

    target = bpy.data.materials.new("bake_target")
    slot = target.node_tree.nodes.new("ShaderNodeTexImage")
    target.node_tree.nodes.active = slot
    low.data.materials.clear()
    low.data.materials.append(target)
    activate(low, high)

    baked = []
    for kind, samples, passes, colorspace, quality in (
        ("DIFFUSE", 8, {"COLOR"}, "sRGB", 86),
        ("NORMAL", 8, set(), "Non-Color", 90),
    ):
        image = bpy.data.images.new(f"{low.name}_{kind.lower()}", TEXTURE_SIZE, TEXTURE_SIZE)
        image.colorspace_settings.name = colorspace
        slot.image = image
        scene.cycles.samples = samples
        bpy.ops.object.bake(
            type=kind, pass_filter=passes, use_selected_to_active=True,
            cage_extrusion=0.08, max_ray_distance=0.0, margin=8,
            normal_space="TANGENT",
        )
        suffix = "albedo" if kind == "DIFFUSE" else "normal"
        path = Path(work_dir) / f"{low.name}_{suffix}.jpg"
        settings = scene.render.image_settings
        settings.file_format, settings.color_mode, settings.quality = "JPEG", "RGB", quality
        image.file_format = "JPEG"
        image.save(filepath=str(path), quality=quality)
        packed = bpy.data.images.load(str(path))
        packed.colorspace_settings.name = colorspace
        packed.pack()
        baked.append(packed)
    return baked


def build(name, work_dir):
    spec = SPECS[name]
    high = sculpt(name, spec["shape"])
    high.data.materials.append(rock_shader(spec["palette"], spec["seed"]))
    low = make_low_poly(name, high, spec["triangles"])
    albedo, normal = bake(low, high, work_dir)
    low.data.materials.clear()
    low.data.materials.append(make_material(
        f"{name}_rock", (1, 1, 1), 0.0, 0.94, color_image=albedo, normal_image=normal))
    print(f"  {name}: high {len(high.data.polygons)} tris -> low {triangle_count(low)} tris")
    bpy.data.objects.remove(high, do_unlink=True)
    return low
