"""Measures the EXPORTED clips (re-imported from the GLB) next to their UAL counterparts and prints a markdown table.

  python measure.py <dir with clips_codegen.glb> [--md table.md]

wrap     largest gap between the last and first frame of hands, feet, head (cm), and that gap / the median frame step
kink     largest change of joint speed across the loop seam / largest ordinary frame-to-frame change (<= 1 is seamless)
slide    drift of a planted heel or ball (cm per stance) when the body moves at the stated ground speed
low      lowest skinned vertex over the clip (cm; negative = below the ground)
float    loops with ground contact: highest value of the lowest vertex while a foot should be down (cm)
spin     largest rotation of one joint relative to its parent (deg/s) and which joint
"""
import argparse
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motion
import rig_cache

KEY = ["DEF-hand.L", "DEF-hand.R", "DEF-foot.L", "DEF-foot.R", "DEF-head"]


def sample_glb(path, rig):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = motion.FPS
    bpy.ops.import_scene.gltf(filepath=path)
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    err = max((arm.data.bones[n].head_local - __import__("mathutils").Vector(rig.head[n])).length for n in rig.names)
    axes = max(np.abs(np.array(arm.data.bones[n].matrix_local.to_3x3()) - rig.rest[n]).max() for n in rig.names)
    print(os.path.basename(path), "rest pose vs canonical: joints %.2e m, axes %.2e" % (err, axes))
    out = {}
    for name, c in motion.CLIPS.items():
        a = bpy.data.actions[name]
        arm.animation_data_create()
        for t in arm.animation_data.nla_tracks:
            t.mute = True
        arm.animation_data.action = a
        arm.animation_data.action_slot = a.slots[0]
        lo, hi = a.frame_range
        assert round(hi - lo) == c.frames, (name, lo, hi)
        Ds, Ps = [], []
        for f in range(int(round(lo)), int(round(hi)) + 1):
            bpy.context.scene.frame_set(f)
            Ds.append([np.array(arm.pose.bones[n].matrix.to_3x3().normalized())
                       @ np.array(arm.data.bones[n].matrix_local.to_3x3().normalized()).T for n in rig.names])
            Ps.append([list(arm.pose.bones[n].matrix.translation) for n in rig.names])
        out[name] = dict(fps=motion.FPS, D=np.array(Ds), P=np.array(Ps), source="codegen")
        s = motion.sample(rig, c)
        d = np.linalg.norm(s["P"] - out[name]["P"], axis=2).max()
        assert d < 1e-3, f"{name}: exported joints differ from the source motion by {d} m"
    return out


def contacts(rig, s, foot):
    """Heel and ball positions; planted = within 1 cm of their height in the flat rest pose."""
    ix = {n: i for i, n in enumerate(rig.names)}
    a, b = ix["DEF-foot." + foot], ix["DEF-toe." + foot]
    from rigpose import HEEL
    heel = s["P"][:, a] + s["D"][:, a] @ HEEL
    ball = s["P"][:, b]
    return [(heel, heel[:, 2] < .001 + .012), (ball, ball[:, 2] < rig.head["DEF-toe." + foot][2] + .012)]


def natural_speed(rig, s):
    v = []
    for f in "LR":
        p, on = contacts(rig, s, f)[1]
        both = on[1:] & on[:-1]
        v += list((np.diff(p[:, 1]) * s["fps"])[both])
    return float(np.median(v))


def slide(rig, s, speed):
    worst = 0.0
    for f in "LR":
        for p, on in contacts(rig, s, f):
            q = p[:, :2].copy()
            q[:, 1] -= speed * np.arange(len(q)) / s["fps"]      # body moves towards -Y
            i = 0
            while i < len(q):
                if on[i]:
                    j = i
                    while j + 1 < len(q) and on[j + 1]:
                        j += 1
                    seg = q[i:j + 1]
                    worst = max(worst, float(np.linalg.norm(seg.max(0) - seg.min(0))))
                    i = j
                i += 1
    return worst * 100


def metrics(rig, mesh, name, s):
    c = motion.CLIPS[name]
    fps, P, D = s["fps"], s["P"], s["D"]
    ix = {n: i for i, n in enumerate(rig.names)}
    r = dict(clip=name, set=s["source"], length=round((len(P) - 1) / fps, 3), fps=int(fps), frames=len(P) - 1)
    K = P[:, [ix[k] for k in KEY]]
    if c.loop:
        step = np.linalg.norm(np.diff(K, axis=0), axis=2)
        gap = np.linalg.norm(K[-1] - K[0], axis=1).max()
        r["wrap"] = "%.2f / %.2f" % (gap * 100, gap / max(np.median(step.max(1)), 1e-9))
        v = np.diff(K, axis=0)
        acc = np.linalg.norm(np.diff(v, axis=0), axis=2).max()
        r["kink"] = "%.2f" % (np.linalg.norm(v[0] - v[-1], axis=1).max() / max(acc, 1e-9))
    if c.speed:
        v = c.speed if s["source"] == "codegen" else natural_speed(rig, s)
        r["speed"] = "%.2f" % v
        r["slide"] = "%.2f" % slide(rig, s, v)
    elif name in ("idle", "land"):
        r["slide"] = "%.2f" % slide(rig, s, 0)
    low = np.array([rig_cache.skin(rig, mesh, D[i], P[i])[:, 2].min() for i in range(len(P))]) * 100
    r["low"] = "%.1f" % low.min()
    if name in ("idle", "walk", "land", "attack_1", "attack_2"):
        r["float"] = "%.1f" % low.max()
    best = (0, "")
    for n in rig.names[1:]:
        if "f_" in n or "thumb" in n:
            continue
        p = ix[rig.parent[n]]
        L = np.einsum("tji,tjk->tik", D[:, p], D[:, ix[n]])
        R = np.einsum("tji,tjk->tik", L[:-1], L[1:])
        w = np.degrees(np.arccos(np.clip((np.trace(R, axis1=1, axis2=2) - 1) / 2, -1, 1))) * fps
        if w.max() > best[0]:
            best = (float(w.max()), n.replace("DEF-", "") + " f%d" % w.argmax())
    r["spin"] = "%d (%s)" % best
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir"); ap.add_argument("--md")
    a = ap.parse_args()
    rig, mesh = rig_cache.load_rig()
    ours = sample_glb(os.path.join(a.dir, "clips_codegen.glb"), rig)
    sample_glb(os.path.join(a.dir, "clips_codegen_rig_only.glb"), rig)
    ref = rig_cache.load_reference()
    cols = ["clip", "set", "length", "fps", "wrap", "kink", "speed", "slide", "low", "float", "spin"]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for n in motion.CLIPS:
        for s in (ours[n], ref.get(n)):
            if s:
                r = metrics(rig, mesh, n, s)
                lines.append("| " + " | ".join(str(r.get(k, "-")) for k in cols) + " |")
    print("\n".join(lines))
    if a.md:
        open(a.md, "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
