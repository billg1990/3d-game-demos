"""Builds every code-keyed clip and exports it on the canonical rig.

  /opt/venvs/asset-pipeline/bin/python build_clips_codegen.py --out <dir>

Writes clips_codegen.glb (rig + mannequin + clips), clips_codegen_rig_only.glb (rig + clips) and clips_codegen.json
(lengths, loop flags, ground speeds, markers). The UAL gltf supplies the skeleton and the preview mannequin only: its
actions are deleted right after the import and no keyframe of them is read. No network, no randomness.
"""
import argparse
import json
import os
import struct
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motion
import rig_cache

import bpy


def bake(arm, rig, clip):
    s = motion.sample(rig, clip)
    n = len(s["D"])
    quats = {b: np.zeros((n, 4)) for b in rig.names}
    loc = np.zeros((n, 3))
    for i in range(n):
        D = dict(zip(rig.names, s["D"][i]))
        P = dict(zip(rig.names, s["P"][i]))
        for b, q in rig.local_quats(D).items():
            if i and quats[b][i - 1] @ q < 0:
                q = -q   # keep neighbouring samples in one hemisphere
            quats[b][i] = q
        loc[i] = rig.hips_location(P)
    act = bpy.data.actions.new(clip.name)
    slot = act.slots.new(id_type="OBJECT", name=arm.name)
    bag = act.layers.new("Layer").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    frames = np.arange(n, dtype=float)

    def curve(path, idx, vals, group):
        fc = bag.fcurves.new(path, index=idx, group_name=group)
        fc.keyframe_points.add(n)
        fc.keyframe_points.foreach_set("co", np.column_stack([frames, vals]).ravel())
        fc.keyframe_points.foreach_set("interpolation", [1] * n)  # linear between baked samples
        fc.update()
    for b in rig.names:
        for k in range(4):
            curve(f'pose.bones["{b}"].rotation_quaternion', k, quats[b][:, k], b)
    for k in range(3):
        curve('pose.bones["DEF-hips"].location', k, loc[:, k], "DEF-hips")
    tr = arm.animation_data.nla_tracks.new()
    tr.name = clip.name
    st = tr.strips.new(clip.name, 0, act)
    st.name = clip.name
    st.action_slot = slot
    st.extrapolation = "NOTHING"
    tr.mute = True


def clean_tracks(path):
    """Contract hygiene: keep rotation tracks for every joint and translation for DEF-hips only; drop the rest."""
    data = open(path, "rb").read()
    jl = struct.unpack("<I", data[12:16])[0]
    g = json.loads(data[20:20 + jl])
    rest = data[20 + jl:]
    names = [n.get("name") for n in g["nodes"]]
    for a in g["animations"]:
        keep = [c for c in a["channels"] if c["target"]["path"] == "rotation" and names[c["target"]["node"]] in RIG_NAMES
                or c["target"]["path"] == "translation" and names[c["target"]["node"]] == "DEF-hips"]
        used = sorted({c["sampler"] for c in keep})
        a["samplers"] = [a["samplers"][i] for i in used]
        for c in keep:
            c["sampler"] = used.index(c["sampler"])
        a["channels"] = keep
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    out = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + len(rest)) + struct.pack("<I4s", len(js), b"JSON") + js + rest
    open(path, "wb").write(out)
    return g


def export(path, objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
                              export_optimize_animation_size=False, export_optimize_animation_keep_anim_armature=True,
                              export_rest_position_armature=True, export_def_bones=False, export_skins=True,
                              export_all_influences=False, export_draco_mesh_compression_enable=False)
    return clean_tracks(path)


def main():
    global RIG_NAMES
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rig, _ = rig_cache.load_rig()
    RIG_NAMES = set(rig.names)
    arm, me = rig_cache.import_ual()
    arm.animation_data_clear()
    for act in list(bpy.data.actions):
        bpy.data.actions.remove(act)
    sc = bpy.context.scene
    sc.render.fps, sc.render.fps_base = motion.FPS, 1.0
    arm.animation_data_create()
    for c in motion.CLIPS.values():
        bake(arm, rig, c)
    sc.frame_start, sc.frame_end = 0, max(c.frames for c in motion.CLIPS.values())
    full = os.path.join(a.out, "clips_codegen.glb")
    only = os.path.join(a.out, "clips_codegen_rig_only.glb")
    g = export(full, [arm, me])
    export(only, [arm])
    meta = {c.name: dict(length=round(c.length, 4), fps=motion.FPS, loop=c.loop, ground_speed=c.speed, markers=c.markers)
            for c in motion.CLIPS.values()}
    json.dump(meta, open(os.path.join(a.out, "clips_codegen.json"), "w"), indent=1)
    # the exporter must agree with the source on names, lengths and tracks
    acc = g["accessors"]
    for an in g["animations"]:
        c = motion.CLIPS[an["name"]]
        t = max(acc[s["input"]]["max"][0] for s in an["samplers"])
        rot = sum(ch["target"]["path"] == "rotation" for ch in an["channels"])
        ok = abs(t - c.length) < 1e-3 and rot == len(rig.names)
        print(f"{'OK  ' if ok else 'FAIL'} {an['name']:<11} {t:.4f}s rotation tracks {rot} translation {len(an['channels']) - rot}")
        assert ok
    assert {x["name"] for x in g["animations"]} == set(motion.CLIPS)
    for p in (full, only):
        print(p, os.path.getsize(p) // 1024, "KB")


if __name__ == "__main__":
    main()
