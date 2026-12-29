"""Quaternius outfit + base-character head + UAL clips -> warrior_quaternius.glb on the canonical rig. See README.md.

    python -I build_quaternius.py --src DIR --out DIR [--fit orient|canonical|rename] [--dye crimson|none] [--no-hood]

--src is the folder written by fetch_sources.py.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # -I drops the script dir from sys.path
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Quaternion, Vector
import cc0lib as L

NOTE = ("Quaternius (quaternius.com), CC0 1.0: Modular Character Outfits - Fantasy, Universal Base Characters, "
        "Universal Animation Library 1+2, standard editions; assembled by script")
F = L.FPS
# contract name: [(library, source clip, start s, end s, speed)], pieces are joined end to end
CLIPS = {
    "idle": [(1, "Idle_Loop", 0, None, 1)],
    "walk": [(1, "Walk_Loop", 0, None, 1)],
    "run": [(1, "Jog_Fwd_Loop", 0, None, 1)],
    "jump_start": [(1, "Jump_Start", 2 / F, 11 / F, 1)],
    "fall": [(1, "Jump_Loop", 0, None, 1)],
    "land": [(1, "Jump_Land", 0, 24 / F, 1.6)],
    "attack_1": [(2, "Sword_Regular_A", 0, None, 1), (2, "Sword_Regular_A_Rec", 0, 24 / F, 1.2)],
    "attack_2": [(2, "Sword_Regular_B", 0, None, 1), (2, "Sword_Regular_B_Rec", 5 / F, 28 / F, 1.2)],
}
SETTLE = {"jump_start": ("fall", 6), "land": ("idle", 7), "attack_1": ("idle", 9), "attack_2": ("idle", 9)}   # ease the last n frames into a pose
LEAVE = {"land": ("fall", 3)}              # ease the first n frames out of a pose
FALL_LIFT = 0.14                            # metres: the source hangs the feet 17 cm below the origin while airborne

NAMES = {"root": "root", "pelvis": "DEF-hips", "spine_01": "DEF-spine.001", "spine_02": "DEF-spine.002",
         "spine_03": "DEF-spine.003", "neck_01": "DEF-neck", "Head": "DEF-head"}
for s, S in (("l", "L"), ("r", "R")):
    for u, g in (("clavicle", "shoulder"), ("upperarm", "upper_arm"), ("lowerarm", "forearm"), ("hand", "hand"),
                 ("thigh", "thigh"), ("calf", "shin"), ("foot", "foot"), ("ball", "toe")):
        NAMES[f"{u}_{s}"] = f"DEF-{g}.{S}"
    for f in ("index", "middle", "ring", "pinky", "thumb"):
        for i in (1, 2, 3):
            NAMES[f"{f}_0{i}_{s}"] = f"DEF-{'' if f == 'thumb' else 'f_'}{f}.0{i}.{S}"
FINGERS_R = [v for v in NAMES.values() if v.endswith(".R") and ("f_" in v or "thumb" in v)]


def canonical(name):
    """UE-style name -> canonical name; `*_leaf_*` end bones fold into their parent."""
    if "leaf" in name:
        name = "ball_" + name[-1] if name.startswith("ball") else name.replace("_04_leaf_", "_03_")
    return NAMES[name]


def rename_groups(o):
    """Rename vertex groups to canonical names, adding leaf-bone weights to the parent joint."""
    want = {}
    for v in o.data.vertices:
        for g in v.groups:
            n = canonical(o.vertex_groups[g.group].name)
            want.setdefault(n, {}).setdefault(v.index, 0.0); want[n][v.index] += g.weight
    o.vertex_groups.clear()
    for n, w in want.items():
        vg = o.vertex_groups.new(name=n)
        for i, x in w.items(): vg.add([i], x, "REPLACE")


def keep_head(o, zmin, wmin=0.75):
    """Keep only what shows above the outfit's collar: faces driven by the head and neck joints, above zmin."""
    want = {o.vertex_groups[n].index for n in ("DEF-head", "DEF-neck")}
    w = [sum(g.weight for g in v.groups if g.group in want) for v in o.data.vertices]
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if min(w[v.index] for v in f.verts) < wmin or min(v.co.z for v in f.verts) < zmin], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(o.data); bm.free()


def refit(o, src, dst):
    """Move a mesh from one rest pose to another by linear blend skinning with per-bone (rotate, move, stretch)."""
    X = {}
    for b in dst.data.bones:
        s = src.data.bones[{v: k for k, v in NAMES.items()}[b.name]]
        k = 1.0
        if any(t in b.name for t in ("upper_arm", "forearm", "thigh", "shin")):
            k = (b.children[0].head_local - b.head_local).length / (
                [c for c in s.children if canonical(c.name) != b.name][0].head_local - s.head_local).length
        X[b.name] = np.array(b.matrix_local @ Matrix.Diagonal((1, k, 1, 1)) @ s.matrix_local.inverted())
    names = [g.name for g in o.vertex_groups]
    for v in o.data.vertices:
        p = np.array([*v.co, 1.0]); acc = np.zeros(4); tot = 0
        for g in v.groups:
            acc += g.weight * (X[names[g.group]] @ p); tot += g.weight
        v.co = Vector(acc[:3] / tot)


def shrink(img, size, quality=90):
    if max(img.size) > size:
        img.scale(size, size)
    img.pack()


def dye(img):
    """Green cloth -> crimson, dark green trousers -> charcoal; leather and metal untouched (hue test in HSV)."""
    w, h = img.size
    px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(-1, 4)
    r, g, b = px[:, 0].copy(), px[:, 1].copy(), px[:, 2].copy()
    mx = px[:, :3].max(1); mn = px[:, :3].min(1)
    green = np.clip((g - np.maximum(r, b)) / np.maximum(mx, 1e-4) / 0.14 - 0.75, 0, 1)      # 0..1 how green; greyish metal stays
    dark = np.clip((0.20 - mx) / 0.06, 0, 1)
    crimson = np.stack([mx * 1.15, mx * 0.16, mx * 0.20], 1)
    char = np.stack([mx * 0.95 + .02, mx * 0.85 + .02, mx * 0.85 + .02], 1)
    new = crimson * (1 - dark[:, None]) + char * dark[:, None]
    px[:, :3] = np.clip(px[:, :3] * (1 - green[:, None]) + new * green[:, None], 0, 1)
    img.pixels.foreach_set(px.ravel()); img.update(); img.pack()


def tint(img, rgb):
    """The pack's hair texture is neutral grey: the paid edition colours it in a shader, we multiply it."""
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(-1, 4)
    px[:, :3] = np.clip(px[:, :3] * np.array(rgb, np.float32), 0, 1)
    img.pixels.foreach_set(px.ravel()); img.update(); img.pack()


def strip_layers(o):
    """Only the first UV set is used. Parts without vertex colours would turn black after joining, so drop them all."""
    for c in list(o.data.color_attributes): o.data.color_attributes.remove(c)
    for u in list(o.data.uv_layers)[1:]: o.data.uv_layers.remove(u)
    o.data.uv_layers[0].name = "UVMap"


def blend(a, b, t):
    m = a.to_quaternion().slerp(b.to_quaternion(), t).to_matrix().to_4x4()
    m.translation = a.translation.lerp(b.translation, t)
    return m


def build_clips(lib, src):
    """Sample UAL on its own rig (identical rest pose to the canonical rig) under canonical bone names."""
    out = {}
    for name, parts in CLIPS.items():
        fr = []
        for k, clip, t0, t1, speed in parts:
            arm, acts = lib[k]; full = L.sample(arm, acts[clip], t0, t1)
            n = round((len(full) - 1) / speed)
            piece = []
            for i in range(n + 1):
                x = min(i * speed, len(full) - 1); j = min(int(x), len(full) - 2); u = x - j
                piece.append({NAMES[b]: blend(full[j][b], full[j + 1][b], u) for b in NAMES})
            fr += piece[1:] if fr else piece
        out[name] = fr
    arm, acts = lib[1]
    fist = {NAMES[b]: m for b, m in L.sample(arm, acts["Sword_Idle"], 0, 1 / F)[0].items() if b in NAMES}
    up = arm.data.bones["pelvis"].matrix_local.to_3x3().inverted() @ Vector((0, 0, FALL_LIFT))
    for f in out["fall"]:
        f["DEF-hips"] = Matrix.Translation(up) @ f["DEF-hips"]
    for name, (frm, n) in LEAVE.items():
        for i in range(n):
            t = i / n; out[name][i] = {b: blend(out[frm][0][b], out[name][i][b], t * t * (3 - 2 * t)) for b in out[name][i]}
    for name, (to, n) in SETTLE.items():
        fr = out[name]
        for i in range(n + 1):
            t = i / n; t = t * t * (3 - 2 * t); k = len(fr) - 1 - n + i
            fr[k] = {b: blend(fr[k][b], out[to][0][b], t) for b in fr[k]}
    for fr in out.values():
        for f in fr:
            for b in FINGERS_R: f[b] = fist[b]                            # a closed fist round the sword in every clip
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--rig", help="canonical rig, default SRC/AnimationLibrary_Godot_Standard.gltf")
    ap.add_argument("--fit", default="orient", choices=("orient", "canonical", "rename"))
    ap.add_argument("--dye", default="crimson"); ap.add_argument("--no-hood", action="store_true")
    ap.add_argument("--name", default="quaternius")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); S = lambda p: os.path.join(a.src, p)
    L.fresh()
    rig, junk, _ = L.import_glb(a.rig or S("AnimationLibrary_Godot_Standard.gltf"))
    lib = {}
    for k, f in ((1, "UAL1.glb"), (2, "UAL2.glb")):
        arm, ms, acts = L.import_glb(S(f)); lib[k] = (arm, acts); junk += ms
    clips = build_clips(lib, a.src)
    for o in junk + [lib[1][0], lib[2][0]]: bpy.data.objects.remove(o)

    oarm, parts, _ = L.import_glb(S("Male_Ranger.gltf"))
    barm, bparts, _ = L.import_glb(S("Superhero_Male_FullBody.gltf"))
    harm, hparts, _ = L.import_glb(S("Hair_Beard.gltf"))
    if a.no_hood:
        parts = [p for p in parts if "Hood" not in p.name]
        _, extra, _ = L.import_glb(S("Hair_SimpleParted.gltf")); hparts += extra
    # drop duplicate hair/skin materials from the separate files
    hair = next(m for p in bparts for m in p.data.materials if m.name.startswith("MI_Hair"))
    for p in hparts: p.data.materials[0] = hair
    mats = {}
    for p in parts:
        for i, m in enumerate(p.data.materials):
            p.data.materials[i] = mats.setdefault(m.name.split(".")[0], m)

    # rest-pose fit: the outfit rig has the same bones as ours but other joint positions (up to 7.7 cm) and axes (up to 13 deg)
    group = parts + bparts + hparts
    for o in group: rename_groups(o); strip_layers(o)
    for p in bparts:
        if p.name.startswith("SuperHero"): keep_head(p, 1.50)
    src_leg = sum((oarm.data.bones[x].head_local - oarm.data.bones[y].head_local).length for x, y in (("thigh_l", "calf_l"), ("calf_l", "foot_l")))
    dst_leg = sum((rig.data.bones[x].head_local - rig.data.bones[y].head_local).length
                  for x, y in (("DEF-thigh.L", "DEF-shin.L"), ("DEF-shin.L", "DEF-foot.L")))
    hip_scale = 1.0
    inv = {v: k for k, v in NAMES.items()}
    hand_local = rig.data.bones["DEF-hand.R"].matrix_local.copy()
    if a.fit == "canonical":
        for o in group: refit(o, oarm, rig)
    else:
        L.edit(rig)                                                      # keep the mesh as modelled, move our joints to it
        for eb in rig.data.edit_bones: eb.use_connect = False
        rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
        for eb in rig.data.edit_bones:
            sb = oarm.data.bones[inv[eb.name]]
            m = sb.matrix_local.copy() if a.fit == "rename" else rest[eb.name].copy()
            m.translation = sb.head_local; ln = eb.length
            eb.matrix = m; eb.length = ln
        bpy.ops.object.mode_set(mode="OBJECT"); hip_scale = src_leg / dst_leg
    print(f"fit={a.fit}: leg length source {src_leg:.3f} m, canonical {dst_leg:.3f} m, hips translation scale {hip_scale:.3f}")

    # weapon_r: same place and axes in the fist as brief 01's canonical rig (tools/character-pipeline/charlib/rigdef.py)
    y = Vector((0, 0.225, 0.974)).normalized(); x = Vector((0, 1, 0)); x = (x - y * x.dot(y)).normalized()
    W = Matrix((x, y, x.cross(y))).transposed().to_4x4(); W.translation = Vector((-0.030, 0.098, -0.003))
    L.add_bone(rig, "weapon_r", "DEF-hand.R", rig.data.bones["DEF-hand.R"].matrix_local @ W)

    body = L.join(group, "Warrior"); L.bind(body, rig)
    seen = {}                                                            # merge identical material slots after the join
    for s in body.material_slots: seen.setdefault(s.material.name, s.material)
    keep_imgs = {n.image for m in seen.values() for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}
    for im in keep_imgs:
        if "Ranger_BaseColor" in im.name:
            shrink(im, 2048)
            if a.dye == "crimson": dye(im)
        elif "Ranger" in im.name: shrink(im, 2048 if "Normal" in im.name else 1024)
        else: shrink(im, 512 if "Roughness" in im.name or "Hair" in im.name else 1024)
        if "Hair_1_BaseColor" in im.name: tint(im, (0.42, 0.27, 0.17))
        im.file_format = "JPEG"
    bones = [b.name for b in rig.data.bones if b.name != "weapon_r"]
    for n, fr in clips.items():
        L.write_clip(rig, n, fr, bones, ("root", "DEF-hips"), scale=hip_scale)
    for o in (oarm, barm, harm): o.hide_set(True)
    p = os.path.join(a.out, f"warrior_{a.name}.glb")
    L.export(p, [rig, body], image_format="JPEG"); L.tidy_glb(p, ("root", "DEF-hips"), NOTE); L.report(p)


main()
