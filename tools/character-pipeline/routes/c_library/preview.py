"""Preview renders for the route C baselines (Blender Cycles, CPU, 2 threads).

    python preview.py sheet   IN.glb OUT.jpg --clip walk [--n 8] [--yaw 60] [--sword S.glb]
    python preview.py turn    IN.glb OUT.jpg [--clip idle --t 0.0] [--sword S.glb]
    python preview.py game    IN.glb OUT.jpg --clip run --t 0.2 [--sword S.glb] [--trees]
    python preview.py closeup IN.glb OUT.jpg --shots "attack_1:0.4:upperarm.r:30:0.5,..." [--sword S.glb]
    python preview.py scale   OUT.jpg A.glb:label:x B.glb:label:x   (beside a 1.8 m reference box and a 6 m tree)

Times are seconds. Blender space: Z up, characters face -Y. yaw 0 = front view, 180 = back view.
"""
import argparse, math, os, subprocess, tempfile
import bpy
from mathutils import Vector, Matrix

FPS = 30


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 12
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.render.threads_mode = "FIXED"
    sc.render.threads = 2
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("w"); sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.70, 0.80, 0.95, 1); bg.inputs[1].default_value = 0.6
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.2; sun.data.angle = 0.05
    sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
    sc.collection.objects.link(sun)
    return sc


def ground(size=30.0, z=0.0, grid=0.5):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
    o = bpy.context.object
    m = bpy.data.materials.new("ground"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = 1
    tc = nt.nodes.new("ShaderNodeTexCoord"); ch = nt.nodes.new("ShaderNodeTexChecker")
    ch.inputs["Scale"].default_value = 1 / grid
    ch.inputs["Color1"].default_value = (0.30, 0.42, 0.22, 1); ch.inputs["Color2"].default_value = (0.36, 0.49, 0.27, 1)
    nt.links.new(tc.outputs["Object"], ch.inputs["Vector"]); nt.links.new(ch.outputs["Color"], b.inputs["Base Color"])
    o.data.materials.append(m)
    return o


def load(path):
    before = set(bpy.data.objects); ba = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in [o for o in new if o.name.startswith("Icosphere")]:
        new.remove(o); bpy.data.objects.remove(o)
    arm = next((o for o in new if o.type == "ARMATURE"), None)
    acts = {a.name.split(".")[0] if a.name[-4:-3] == "." else a.name: a for a in bpy.data.actions if a not in ba}
    if arm and arm.animation_data:
        for t in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(t)
        arm.animation_data.action = None
    return arm, new, acts


def attach(sword, arm, bone="weapon_r"):
    """What a game engine does: glTF-space sword under the joint with an identity transform."""
    _, objs, _ = load(sword)
    fix = Matrix.Rotation(math.radians(-90), 4, "X")      # undo the importer's Y-up -> Z-up conversion
    for o in objs:
        if o.parent is None:
            basis = o.matrix_world.copy()
            o["basis"] = [c for r in (fix @ basis) for c in r]
    tops = [o for o in objs if o.parent is None]

    def update():
        pb = arm.pose.bones[bone]
        for o in tops:
            b = Matrix([list(o["basis"])[i * 4:i * 4 + 4] for i in range(4)])
            o.matrix_world = arm.matrix_world @ pb.matrix @ b
    return update


def pose(arm, acts, clip, t):
    sc = bpy.context.scene
    if clip is None:
        arm.animation_data_create().action = None
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix()
        sc.frame_set(0)
        return
    a = acts[clip]
    ad = arm.animation_data_create(); ad.action = a; ad.action_slot = a.slots[0]
    f = t * FPS
    sc.frame_set(int(f), subframe=f - int(f))


def camera(target, yaw, dist, height=0.0, lens=60, ortho=None):
    sc = bpy.context.scene
    cam = bpy.data.objects.get("cam")
    if cam is None:
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    a = math.radians(yaw)
    cam.location = Vector(target) + Vector((math.sin(a) * dist, -math.cos(a) * dist, height))
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.type = "ORTHO" if ortho else "PERSP"
    if ortho: cam.data.ortho_scale = ortho
    return cam


def shoot(path, w, h):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def join(frames, out, cols, labels=None, quality=86):
    cmd = ["montage", "-font", "DejaVu-Sans", "-pointsize", "15", "-background", "#20242a", "-fill", "white"]
    for i, f in enumerate(frames):
        cmd += ["-label", labels[i] if labels else "", f]
    cmd += ["-tile", f"{cols}x", "-geometry", "+3+3", "-quality", str(quality), out]
    subprocess.run(cmd, check=True)
    for f in frames: os.remove(f)
    os.rmdir(os.path.dirname(frames[0]))


def height_of(objs):
    dg = bpy.context.evaluated_depsgraph_get(); z = 0
    for o in objs:
        if o.type == "MESH":
            z = max(z, max((o.evaluated_get(dg).matrix_world @ Vector(c)).z for c in o.evaluated_get(dg).bound_box))
    return z


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode"); ap.add_argument("files", nargs="+")
    ap.add_argument("--clip"); ap.add_argument("--t", type=float, default=0.0)
    ap.add_argument("--n", type=int, default=8); ap.add_argument("--yaw", type=float, default=60)
    ap.add_argument("--sword"); ap.add_argument("--shots", default=""); ap.add_argument("--w", type=int, default=230)
    ap.add_argument("--h", type=int, default=300); ap.add_argument("--room", type=float, default=1.35)
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="routec_")
    sc = reset(); ground()
    if a.mode == "scale":
        out, specs = a.files[0], a.files[1:]
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.9)); b = bpy.context.object; b.scale = (0.45, 0.3, 1.8)
        x0 = 0
        for s in specs:
            p, _, x = s.split(":")
            arm, objs, acts = load(p); arm.location.x = float(x); pose(arm, acts, "idle", 0)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.18, depth=2.4, location=(2.6, 1.5, 1.2))
        tr = bpy.context.object; mt = bpy.data.materials.new("t"); mt.diffuse_color = (.2, .1, .05, 1); mt.use_nodes = True
        mt.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.16, .09, .05, 1); tr.data.materials.append(mt)
        for i in range(3):
            bpy.ops.mesh.primitive_cone_add(radius1=1.3 - i * .3, depth=2.0, location=(2.6, 1.5, 2.6 + i * 1.2))
            c = bpy.context.object; mc = bpy.data.materials.new("c"); mc.use_nodes = True
            mc.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.06, .20, .07, 1); c.data.materials.append(mc)
        camera((0.6, 0, 1.6), 8, 9, 1.2, lens=50); sc.cycles.samples = 24
        shoot(tmp + "/a.png", 900, 560); subprocess.run(["convert", tmp + "/a.png", "-quality", "88", out], check=True)
        return
    arm, objs, acts = load(a.files[0]); out = a.files[1]
    upd = attach(a.sword, arm) if a.sword else (lambda: None)
    pose(arm, acts, None, 0); H = height_of(objs)
    frames, labels = [], []

    def snap(name, w, h):
        upd(); bpy.context.view_layer.update()
        p = f"{tmp}/{len(frames):02d}.png"; shoot(p, w, h); frames.append(p); labels.append(name)

    if a.mode == "sheet":
        L = acts[a.clip].frame_range[1] / FPS
        sc.cycles.samples = 8
        for i in range(a.n):
            t = L * i / (a.n - 1)
            pose(arm, acts, a.clip, t)
            camera((0, 0, H * 0.52), a.yaw, 8, 1.2, ortho=H * a.room)
            snap(f"{a.clip} {t:.2f}s", a.w, a.h)
        if a.clip in ("idle", "walk", "run", "fall"):          # frame 0 again next to the last one: shows a loop pop
            pose(arm, acts, a.clip, 0); snap("0.00s again", a.w, a.h)
        join(frames, out, len(frames), labels)
    elif a.mode == "turn":
        for y in (0, 40, 90, 180):
            pose(arm, acts, a.clip, a.t)
            camera((0, 0, H * 0.5), y, H * 3.0, H * 0.12, lens=62 if a.clip else 46)
            sc.cycles.samples = 20
            snap(f"{a.clip or 'rest pose'}  yaw {y}", 380, 520)
        join(frames, out, 4, labels)
    elif a.mode == "game":
        pose(arm, acts, a.clip, a.t); sc.cycles.samples = 24
        cam = camera((0, 0, H * 0.62), 180, 4.0, 1.5 + H * 0.25, lens=28)
        snap(f"game camera, {a.clip}", 860, 500)
        join(frames, out, 1, labels)
    elif a.mode == "closeup":
        sc.cycles.samples = 20
        for s in a.shots.split(","):
            clip, t, bone, yaw, span = s.split(":")
            pose(arm, acts, clip, float(t))
            p = arm.matrix_world @ arm.pose.bones[bone].head
            camera(p, float(yaw), 6, 0.6, ortho=float(span))
            snap(f"{clip} {t}s {bone}", 380, 380)
        join(frames, out, min(4, len(frames)), labels)


main()
