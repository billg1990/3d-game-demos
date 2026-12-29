"""Convert the KayKit Knight (CC0) into a contract-shaped warrior.glb + sword.glb. See README.md.

    python -I build_kaykit.py --src Knight.glb --out DIR [--height 1.5] [--recolour crimson] [--no-cape]
"""
import argparse, colorsys, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # -I drops the script dir from sys.path
import bpy
import numpy as np
from mathutils import Matrix, Vector
import cc0lib as L

NOTE = "KayKit Adventurers Knight by Kay Lousberg (www.kaylousberg.com), CC0 1.0; converted by script"
# contract name: (source clip, start s, end s). None = to the end.
CLIPS = {
    "idle": ("Idle", 0, None),
    "walk": ("Walking_B", 0, None),
    "run": ("Running_A", 0, None),
    "jump_start": ("Jump_Start", 9 / 30, 15 / 30),     # skip the 0.3 s crouch: the game leaves the ground on key press
    "fall": ("Jump_Idle", 0, None),
    "land": ("Jump_Land", 3 / 30, 17 / 30),
    "attack_1": ("1H_Melee_Attack_Slice_Diagonal", 0, None),
    "attack_2": ("1H_Melee_Attack_Chop", 0, None),
}
LOC = ["hips"]
# The source also slides the shoulder and hip joints up to 6 cm (squash and stretch). The contract allows translation
# tracks on root and hips only, `root` must stay put, and dropping the slide moves the soles by less than 1 cm. --keep-stretch restores it.
STRETCH = ["upperarm.l", "upperarm.r", "upperleg.l", "upperleg.r"]


def recolour(img, kind):
    """Atlas of 128x256 px gradient swatches: repaint the leather swatches crimson, two steel ones brass."""
    w, h = img.size
    px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(h, w, 4)[::-1].copy()   # top-down
    def swatch(row, col, hue, sat, gain=1.0):
        s = px[row * 256:(row + 1) * 256, col * 128:(col + 1) * 128, :3]
        v = s.max(axis=2) * gain
        rgb = np.array([colorsys.hsv_to_rgb(hue, sat, 1.0)], np.float32)
        s[:] = np.clip(v[..., None] * rgb, 0, 1)
    for rc in ((0, 5), (0, 6), (1, 5), (2, 3)):
        swatch(*rc, 0.975, 0.86)
    img.pixels.foreach_set(px[::-1].ravel()); img.update(); img.pack()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--height", type=float, default=1.5); ap.add_argument("--recolour", default="")
    ap.add_argument("--no-cape", action="store_true"); ap.add_argument("--keep-stretch", action="store_true")
    ap.add_argument("--name", default="kaykit")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    loc = LOC + (STRETCH if a.keep_stretch else [])
    print("source sha256", L.sha256(a.src))
    L.fresh(); arm, meshes, clips = L.import_glb(a.src)
    by = {m.name: m for m in meshes}

    frames = {n: L.sample(arm, clips[c], t0, t1) for n, (c, t0, t1) in CLIPS.items()}      # before touching the rig
    L.clear_pose(arm)

    # sword: express its vertices in a new hand frame with +Y along the blade and +X along the cross-guard
    sword = by["1H_Sword"]; mw = sword.matrix_world.copy()
    pts = np.array([mw @ v.co for v in sword.data.vertices])
    grip = arm.matrix_world @ arm.data.bones["handslot.r"].head_local
    c = pts.mean(0); u, s, vt = np.linalg.svd(pts - c)
    ends = (pts - np.array(grip)) @ vt[0]
    blade = Vector(vt[0]) if ends.max() > -ends.min() else -Vector(vt[0])      # the longer side is the blade
    guard = Vector(vt[1]); guard = (guard - blade * guard.dot(blade)).normalized()
    flat = guard.cross(blade).normalized()
    # snap to the source's own axes so the frame is exact, not a least-squares estimate
    snap = lambda v: Vector([round(x) for x in v]) if max(abs(x) for x in v) > 0.98 else v
    blade, guard = snap(blade), snap(guard); flat = guard.cross(blade)
    W = Matrix((guard, blade, flat)).transposed().to_4x4(); W.translation = grip
    # the source turns the hand slot relative to the hand in most clips, so weapon_r has to inherit that motion
    C = arm.data.bones["handslot.r"].matrix_local.inverted() @ W
    for fr in (f for clip in frames.values() for f in clip):
        fr["weapon_r"] = C.inverted() @ fr["handslot.r"] @ C
    # Running_A bobs the root bone 3 cm; move that into the hips so that `root` never moves
    Lh = arm.data.bones["root"].matrix_local.inverted() @ arm.data.bones["hips"].matrix_local
    for fr in (f for clip in frames.values() for f in clip):
        fr["hips"] = Lh.inverted() @ fr["root"] @ Lh @ fr["hips"]; fr["root"] = Matrix()
    print("weapon_r frame (armature space): X guard", tuple(guard), "Y blade", tuple(blade), "Z flat", tuple(flat))

    keep = [by[n] for n in ("Knight_Body", "Knight_Head", "Knight_ArmLeft", "Knight_ArmRight", "Knight_LegLeft", "Knight_LegRight")]
    acc = {"Knight_Helmet": "head"}
    if not a.no_cape: acc["Knight_Cape"] = "chest"
    for n, b in acc.items():
        L.rigid_skin(by[n], arm, b); keep.append(by[n])
    sword.parent = None; sword.data.transform(W.inverted() @ mw)      # now in glTF-style bone space (Y = blade)
    sword.matrix_world = Matrix.Rotation(np.pi / 2, 4, "X")            # exporter's Z-up -> Y-up undoes this
    for m in meshes:
        if m not in keep and m is not sword: bpy.data.objects.remove(m)

    body = L.join(keep, "Warrior"); L.bind(body, arm)
    zmax = max(v.co.z for v in body.data.vertices); s = a.height / zmax
    print(f"native height {zmax:.3f}, scale {s:.4f}")

    L.edit(arm)                                                        # drop IK/control bones, then add weapon_r
    ebs = arm.data.edit_bones
    for n in [b.name for b in ebs if "IK" in b.name or b.name.startswith("control") or b.name.startswith("handslot")]:
        ebs.remove(ebs[n])
    bpy.ops.object.mode_set(mode="OBJECT")
    bones = [b.name for b in arm.data.bones]
    L.add_bone(arm, "weapon_r", "hand.r", W)
    S = Matrix.Scale(s, 4)
    arm.data.transform(S); body.data.transform(S); sword.data.transform(S)
    for o in (arm, body, sword): o.data.update_tag()

    for n, fr in frames.items():
        L.write_clip(arm, n, fr, bones + ["weapon_r"], loc, scale=s)
    if a.recolour: recolour(bpy.data.images[0], a.recolour)
    bpy.context.view_layer.update()
    p = os.path.join(a.out, f"warrior_{a.name}.glb")
    L.export(p, [arm, body]); L.tidy_glb(p, loc, NOTE); L.report(p)
    sword.data.transform(sword.matrix_world); sword.matrix_world = Matrix(); sword.name = "Sword"; sword.data.name = "Sword"
    p = os.path.join(a.out, f"sword_{a.name}.glb")
    L.export(p, [sword], animations=False); L.tidy_glb(p, [], NOTE); L.report(p)
    ys = [v.co.z for v in sword.data.vertices]; print(f"sword: pommel {min(ys):.3f} m, tip {max(ys):.3f} m along glTF +Y")


main()
