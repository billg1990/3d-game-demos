#!/usr/bin/env python
"""Proves the numpy forward kinematics: same bone positions as Blender for the same file.

    /opt/venvs/asset-pipeline/bin/python tests/compare_fk_blender.py warrior.glb [more.glb ...]

Imports each file with bpy, plays every clip at five times and compares all bone heads. Fails above 1 mm.
"""

import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from glblib import Glb  # noqa: E402


def compare(path):
    glb = Glb(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    scene = bpy.context.scene
    rig = next(o for o in scene.objects if o.type == "ARMATURE")
    rate = scene.render.fps / scene.render.fps_base
    joints = [j for j in glb.joints() if glb.names[j] in rig.pose.bones]
    worst, where, compared = 0.0, "", 0
    for name, clip in glb.clips.items():
        action = bpy.data.actions.get(name)
        if action is None:
            print(f"  {name}: Blender has no action of that name, skipped")
            continue
        rig.animation_data.use_nla = False  # the importer parks clips on NLA tracks
        rig.animation_data.action = action
        rig.animation_data.action_slot = action.slots[0]
        times = np.linspace(0, clip.length, 5)
        ours = clip.world(times)
        for i, t in enumerate(times):
            frame = t * rate
            scene.frame_set(int(frame), subframe=frame - int(frame))
            for j in joints:
                p = rig.matrix_world @ rig.pose.bones[glb.names[j]].head
                gap = np.linalg.norm(ours[i, j, :3, 3] - (p.x, p.z, -p.y))
                compared += 1
                if gap > worst:
                    worst, where = gap, f"{glb.names[j]} in {name} at {t:.3f} s"
    print(f"{path}: {compared} bone positions, largest difference {worst * 1000:.4f} mm ({where})")
    return compared > 0 and worst < 0.001


if __name__ == "__main__":
    results = [compare(p) for p in sys.argv[1:]]
    print("PASS" if all(results) else "FAIL")
    sys.exit(0 if all(results) else 1)
