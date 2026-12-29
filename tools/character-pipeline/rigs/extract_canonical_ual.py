"""One-off: snapshot the canonical CC0 Quaternius UAL skeleton (names, parents, rest matrices) to canonical_ual.json.

usage: python extract_canonical_ual.py <AnimationLibrary_Godot_Standard.gltf>
Only joint names and rest transforms are kept. No mesh data is read or stored.
"""
import json
import pathlib
import sys

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=sys.argv[1])
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
bones = []
for b in arm.data.bones:
    bones.append({
        "name": b.name,
        "parent": b.parent.name if b.parent else None,
        "head": [float(v) for v in b.head_local],
        "tail": [float(v) for v in b.tail_local],
        "z_axis": [float(v) for v in b.matrix_local.to_3x3().col[2]],
    })
out = pathlib.Path(__file__).with_name("canonical_ual.json")
out.write_text(json.dumps({
    "source": "Quaternius Universal Animation Library (standard), CC0, github.com/J-Ponzo/gltf-universal-animation-library @ e24c23cf",
    "armature": arm.name, "bones": bones}, indent=1))
print("wrote", out, len(bones), "bones")
