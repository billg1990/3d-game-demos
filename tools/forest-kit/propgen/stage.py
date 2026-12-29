"""Preview stage: the level's sun and sky in Cycles, a ground plane, and the exported GLBs re-imported
(so every picture also proves the files). Camera positions are Blender axes, metres."""
import math
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from .fields import lin

SUN = Vector((0.42, -0.61, 0.67))


def scene(width, height, samples=48, exposure=0.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = samples
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 5
    s.cycles.seed = 1
    s.render.threads_mode, s.render.threads = "FIXED", 2
    s.render.resolution_x, s.render.resolution_y = width, height
    s.view_settings.view_transform = "Standard"
    s.view_settings.exposure = exposure
    world = bpy.data.worlds.new("sky")
    s.world = world
    if world.node_tree is None:
        world.use_nodes = True
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (*lin("#9db8d6"), 1)
    background.inputs["Strength"].default_value = 0.6
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy, sun.angle, sun.color = 3.5, math.radians(1.2), tuple(lin("#fff1d6"))
    lamp = bpy.data.objects.new("sun", sun)
    lamp.rotation_mode = "QUATERNION"
    lamp.rotation_quaternion = SUN.to_track_quat("Z", "Y")
    s.collection.objects.link(lamp)
    return s


def plain(name, colour, roughness=0.95):
    mat = bpy.data.materials.new(name)
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*lin(colour), 1)
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def box(name, low, high, material):
    x0, y0, z0 = low
    x1, y1, z1 = high
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(v, [], f)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def ground(colour="#6b7440", size=40):
    """Grass-green-brown plane with soft mottling."""
    mat = plain("ground", colour)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    noise, ramp = nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeValToRGB")
    noise.inputs["Scale"].default_value = 2.5 * size
    noise.inputs["Detail"].default_value = 6
    ramp.color_ramp.elements[0].color = (*lin("#5b5a34"), 1)
    ramp.color_ramp.elements[1].color = (*lin("#718046"), 1)
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.35, 0.65
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return box("ground", (-size, -size, -0.5), (size, size, 0), mat)


def capsule(x, y, z=0.0):
    """The 1.8 m player stand-in."""
    mat = plain("player", "#8c8c8c", 0.7)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.28, depth=1.24, location=(x, y, z + 0.9))
    parts = [bpy.context.object]
    for h in (0.28, 1.52):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, location=(x, y, z + h))
        parts.append(bpy.context.object)
    for part in parts:
        part.data.materials.append(mat)
        part.data.shade_smooth()


def load(path):
    """Import a GLB; returns {name: object}, hidden from render until placed."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    objects = {o.name: o for o in bpy.data.objects if o not in before}
    for o in objects.values():
        o.hide_render = True
    return objects


def put(source, x, y, z=0.0, yaw=0.0, scale=1.0):
    obj = source.copy()
    obj.hide_render = False
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(yaw), 4, "Z") \
        @ Matrix.Scale(scale, 4)
    return obj


def camera(eye, target, fov=50.0):
    cam = bpy.data.cameras.new("cam")
    cam.sensor_fit = "VERTICAL"
    cam.angle = math.radians(fov)
    cam.clip_start = 0.02
    obj = bpy.data.objects.new("cam", cam)
    obj.location = eye
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y")
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.scene.camera = obj
    return obj


def render(path, quality=88):
    s = bpy.context.scene
    s.render.filepath = str(Path(path))
    jpeg = str(path).endswith(".jpg")
    s.render.image_settings.file_format = "JPEG" if jpeg else "PNG"
    if jpeg:
        s.render.image_settings.quality = quality
    bpy.ops.render.render(write_still=True)
