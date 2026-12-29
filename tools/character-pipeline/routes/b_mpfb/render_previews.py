#!/usr/bin/env python3
"""Preview sheets for warrior_b.glb (Cycles CPU, small and denoised). Raw UAL clips are applied without any retargeting.

    python render_previews.py --glb warrior_b.glb --ual AnimationLibrary_Godot_Standard.gltf --out previews/route_b [--only head]
"""
import argparse, math, os, subprocess
import bpy
from mathutils import Matrix, Vector

ap = argparse.ArgumentParser()
ap.add_argument("--glb", required=True); ap.add_argument("--ual", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--only", nargs="*"); ap.add_argument("--samples", type=int, default=10); ap.add_argument("--size", default="400x600")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.glb)
ob = next(o for o in bpy.context.scene.objects if o.type == "MESH" and o.name.startswith("warrior")); arm = ob.parent
bpy.ops.import_scene.gltf(filepath=a.ual)
for o in list(bpy.data.objects):
    if o not in (ob, arm): bpy.data.objects.remove(o)
sc = bpy.context.scene

sc.render.engine = "CYCLES"; sc.cycles.samples = a.samples; sc.cycles.use_denoising = True
sc.render.threads_mode = "FIXED"; sc.render.threads = 2
sc.render.resolution_x, sc.render.resolution_y = map(int, a.size.split("x")); sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (.72, .80, .92, 1); bg.inputs[1].default_value = .7
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sun.data.energy = 3.2; sun.data.angle = .08
sun.rotation_euler = (math.radians(50), 0, math.radians(-35)); sc.collection.objects.link(sun)


def simple(name, verts, faces, color, metal=0.0, rough=.9):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    me.materials.append(m); return o


simple("ground", [(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [(0, 1, 2, 3)], (.25, .30, .16))
V, F = [], []
for x, y, z0, z1 in ((.022, .004, .08, .88), (.09, .012, .06, .085), (.013, .013, -.09, .06), (.02, .02, -.12, -.09)):   # stand-in sword
    n = len(V); V += [(sx * x, sy * y, z) for z in (z0, z1) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    F += [tuple(i + n for i in q) for q in ((0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7), (3, 2, 1, 0))]
sword = simple("sword", V, F, (.7, .7, .72), .9, .3)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam


def pose(clip, frame):
    arm.animation_data_create()
    if clip is None:
        arm.animation_data.action = None
        for p in arm.pose.bones: p.matrix_basis = Matrix()
    else:
        act = bpy.data.actions[clip]; arm.animation_data.action = act; arm.animation_data.action_slot = act.slots[0]
    sc.frame_set(int(frame)); bpy.context.view_layer.update()
    B = lambda n: arm.matrix_world @ arm.pose.bones[n].head
    T = lambda n: arm.matrix_world @ arm.pose.bones[n].tail
    i, p = B("DEF-f_index.02.R"), B("DEF-f_pinky.02.R")
    z = (i - p).normalized(); c = (i + p) / 4 + T("DEF-f_middle.03.R") / 2
    x = T("DEF-f_middle.02.R") - B("DEF-hand.R"); x = (x - z * x.dot(z)).normalized()
    M = Matrix((x, z.cross(x), z)).transposed().to_4x4(); M.translation = c; sword.matrix_world = M; sword.hide_render = clip is None


def shot(path, target, az, dist, el=6, lens=60):
    t = Vector(target); A, E = math.radians(az), math.radians(el); cam.data.lens = lens
    cam.location = t + Vector((math.sin(A) * math.cos(E), -math.cos(A) * math.cos(E), math.sin(E))) * dist
    cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)


def sheet(name, views, tile):
    if a.only and name not in a.only: return
    fs = []
    for i, (clip, frame, z, az, dist, *el) in enumerate(views):
        pose(clip, frame); h = arm.matrix_world @ arm.pose.bones["DEF-hips"].head
        if isinstance(z, str):                               # close-up centred on a bone
            c = arm.matrix_world @ arm.pose.bones[z].head
        else:
            c = Vector((h.x, h.y, z))
        f = os.path.join(a.out, f".{name}.{i}.png"); shot(f, c, az, dist, *(el or [6])); fs.append(f)
    out = os.path.join(a.out, name + ".jpg")
    subprocess.run(["montage", *fs, "-tile", tile, "-geometry", "+2+2", "-quality", "84", out], check=True)
    for f in fs: os.remove(f)
    print(out, os.path.getsize(out) // 1024, "KB")


R = None
sheet("turnaround_rest", [(R, 0, .95, az, 4.0) for az in (0, 40, 90, 180)], "4x")
sheet("turnaround_idle", [("Idle_Loop", 10, .97, az, 3.7) for az in (0, 40, 90, 180)], "4x")
sheet("head", [(R, 0, 1.68, az, 1.15, 3) for az in (0, 40, 90, 165)], "4x")
sheet("poses", [("Walk_Loop", 8, .95, 40, 4), ("Jog_Fwd_Loop", 5, .95, 40, 4), ("Sprint_Loop", 4, .95, -40, 4), ("Sword_Idle", 5, .95, 30, 3.7),
                ("Sword_Attack", 12, .85, 20, 3.9), ("Sword_Attack", 16, .85, -40, 3.9), ("Jump_Start", 8, 1.0, 40, 4), ("Jump_Land", 6, .75, 40, 3.8),
                ("Roll", 10, .5, 70, 4), ("Crouch_Idle_Loop", 5, .75, 40, 3.8), ("Sitting_Idle_Loop", 5, .75, 40, 3.8), ("Jog_Fwd_Loop", 12, .95, 180, 4)], "6x")
sheet("joints", [("Sword_Attack", 16, "DEF-upper_arm.L", 150, 1.5, 15), ("Sword_Attack", 16, "DEF-forearm.R", -60, 1.2, 15), ("Sword_Attack", 12, "DEF-hand.R", 10, 1.0, 20),
                 ("Jog_Fwd_Loop", 5, "DEF-forearm.L", 70, 1.2, 10), ("Jog_Fwd_Loop", 5, "DEF-thigh.R", -35, 1.8, 15), ("Sword_Attack", 16, "DEF-thigh.R", -50, 1.8, 8),
                 ("Crouch_Idle_Loop", 5, "DEF-shin.L", 60, 1.5, 8), ("Jump_Start", 8, "DEF-neck", 60, 1.4, 8)], "4x")
sheet("gamecam", [("Jog_Fwd_Loop", 5, 1.1, 180, 4.2, 20, 35), ("Sword_Attack", 13, 1.0, 180, 4.2, 20, 35), ("Sword_Attack", 13, 1.0, 150, 4.2, 20, 35), ("Jump_Start", 9, 1.1, 180, 4.2, 20, 35)], "4x")
