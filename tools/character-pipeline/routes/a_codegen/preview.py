"""Look at a rigged GLB: turnarounds, posed close-ups from real clips, game-camera views (Cycles CPU, 2 threads).

usage: preview.py <char.glb> <out.png|jpg> [--clips <ual.gltf>] SHOT [SHOT ...]
SHOT = clip:frame:azimuth[:zoom[:bone[:elev]]]   clip "rest" = rest pose; azimuth 0 = front, 90 = the character's left, 180 = back
       game:clip:frame                            third-person camera 4 m behind, 1.5 m above
options: --size WxH  --samples N  --sword (0.9 m stand-in on the right hand)  --cols N
"""
import math
import pathlib
import subprocess
import sys
import tempfile

import bpy
from mathutils import Matrix, Vector

args = sys.argv[1:]
glb, out = args[:2]
clips, size, samples, sword, cols, shots = None, (400, 600), 16, False, 0, []
i = 2
while i < len(args):
    if args[i] == "--clips": clips = args[i + 1]; i += 2
    elif args[i] == "--size": size = tuple(map(int, args[i + 1].split("x"))); i += 2
    elif args[i] == "--samples": samples = int(args[i + 1]); i += 2
    elif args[i] == "--cols": cols = int(args[i + 1]); i += 2
    elif args[i] == "--sword": sword = True; i += 1
    else: shots.append(args[i]); i += 1

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
if clips:
    bpy.ops.import_scene.gltf(filepath=clips)
    for o in list(sc.objects):
        bpy.data.objects.remove(o)
before = set(sc.objects)
bpy.ops.import_scene.gltf(filepath=glb)
arm = next(o for o in sc.objects if o.type == "ARMATURE")
for o in list(sc.objects):
    if o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o)
if sword:
    bpy.ops.mesh.primitive_cube_add(size=1)
    s = bpy.context.object
    s.scale = (0.02, 0.055, 0.95)
    m = bpy.data.materials.new("standin"); m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.3
    s.data.materials.append(m)
    hb = arm.data.bones["DEF-hand.R"]
    grip = Vector((-0.835, 0.070, 1.398))   # inside the curled fingers, rest pose; blade towards the thumb (-Y)
    s.matrix_world = Matrix.Translation(grip + Vector((0, -0.36, 0))) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Diagonal((0.02, 0.05, 0.92, 1))
    mw = s.matrix_world.copy()
    s.parent, s.parent_type, s.parent_bone = arm, "BONE", "DEF-hand.R"
    s.matrix_parent_inverse = Matrix.Identity(4)
    bpy.context.view_layer.update()
    base = arm.matrix_world @ arm.pose.bones["DEF-hand.R"].matrix @ Matrix.Translation((0, hb.length, 0))
    s.matrix_basis = base.inverted() @ mw

sc.render.engine = "CYCLES"
sc.cycles.samples = samples
sc.cycles.device = "CPU"
sc.cycles.use_denoising = False
sc.cycles.max_bounces = 4
sc.cycles.caustics_reflective = sc.cycles.caustics_refractive = False
sc.cycles.sample_clamp_indirect = 2.0
sc.render.threads_mode = "FIXED"
sc.render.threads = 2
sc.render.resolution_x, sc.render.resolution_y = size
sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
nt = w.node_tree
# simple forest-clearing environment so metal has something to reflect: green horizon, bright sky, brown ground
tc = nt.nodes.new("ShaderNodeTexCoord"); sx = nt.nodes.new("ShaderNodeSeparateXYZ"); cr = nt.nodes.new("ShaderNodeValToRGB")
mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = -1
nt.links.new(tc.outputs["Generated"], sx.inputs[0]); nt.links.new(sx.outputs["Z"], mr.inputs["Value"]); nt.links.new(mr.outputs[0], cr.inputs[0])
e = cr.color_ramp.elements
e[0].position, e[0].color = 0.0, (0.10, 0.085, 0.05, 1)
e[1].position, e[1].color = 1.0, (0.35, 0.55, 0.95, 1)
for p, c in ((0.47, (0.16, 0.15, 0.08, 1)), (0.52, (0.12, 0.17, 0.08, 1)), (0.60, (0.35, 0.42, 0.32, 1)), (0.68, (0.95, 1.0, 1.05, 1))):
    k = e.new(p); k.color = c
nt.links.new(cr.outputs[0], nt.nodes["Background"].inputs[0])
nt.nodes["Background"].inputs[1].default_value = 0.85
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle, sun.data.color = 3.6, 0.05, (1, 0.95, 0.86)
sc.collection.objects.link(sun)
bpy.ops.mesh.primitive_plane_add(size=60)
gm = bpy.data.materials.new("ground"); gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.18, 0.09, 1)
bpy.context.object.data.materials.append(gm)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam

tmp = pathlib.Path(tempfile.mkdtemp())
files = []
for k, shot in enumerate(shots):
    f = shot.split(":")
    game = f[0] == "game"
    if game:
        f = f[1:]
    clip, frame = f[0], int(f[1]) if len(f) > 1 else 0
    if clip == "rest":
        if arm.animation_data:
            arm.animation_data.action = None
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
    else:
        arm.animation_data_create()
        act = bpy.data.actions[clip]
        arm.animation_data.action = act
        arm.animation_data.action_slot = act.slots[0]
    sc.frame_set(frame)
    bpy.context.view_layer.update()
    hips = arm.matrix_world @ arm.pose.bones["DEF-hips"].head
    if game:
        tgt = Vector((hips.x, hips.y, 1.25))
        cam.location = tgt + Vector((0.0, 4.0, 1.5))
        cam.data.lens = 36
        sun.rotation_euler = (math.radians(48), 0, math.radians(150))
    else:
        az = math.radians(float(f[2] or 0)) if len(f) > 2 else 0
        zoom = float(f[3] or 1) if len(f) > 3 else 1.0
        bone = f[4] if len(f) > 4 else ""
        el = math.radians(float(f[5] or 8)) if len(f) > 5 else math.radians(8)
        tgt = arm.matrix_world @ arm.pose.bones[bone].head if bone else Vector((hips.x, hips.y, 0.95 if clip == "rest" else hips.z))
        if bone == "DEF-head":
            tgt += Vector((0, 0, 0.12))
        d = 5.2 / zoom
        cam.location = tgt + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * d
        cam.data.lens = 62
        cam.location.z = max(cam.location.z, 0.05)
        sun.rotation_euler = (math.radians(50), 0, az + math.radians(-40))
    cam.data.sensor_fit = "VERTICAL"
    cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    p = tmp / f"{k:02d}.png"
    sc.render.filepath = str(p)
    bpy.ops.render.render(write_still=True)
    files.append(str(p))
cols = cols or len(files)
subprocess.run(["montage", *files, "-tile", f"{cols}x", "-geometry", "+0+0", "-quality", "88", out], check=True)
for p in files:
    pathlib.Path(p).unlink()
tmp.rmdir()
print("wrote", out)
