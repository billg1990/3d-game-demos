#!/usr/bin/env python3
"""Writes canonical_rig.json from the Quaternius UAL glTF. Run once; the result is committed.

    python3 make_canonical_rig.py .../AnimationLibrary_Godot_Standard.gltf
"""

import hashlib
import json
import sys
from pathlib import Path

from glblib import HERE, Glb


def main():
    source = Path(sys.argv[1])
    glb = Glb(source)
    world = glb.global_matrices()
    joints = [i for i in glb.order if i in set(glb.joints())]
    bones = [{
        "name": glb.names[i],
        "parent": glb.names[glb.parent[i]] if glb.parent[i] in joints else None,
        "translation": [round(v, 6) for v in glb.rest_t[i].tolist()],
        "rotation": [round(v, 6) for v in glb.rest_r[i].tolist()],
        "position": [round(v, 6) for v in world[i, :3, 3].tolist()],
    } for i in joints]
    out = {
        "source": "Quaternius Universal Animation Library, standard edition (CC0), " + source.name,
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "space": "glTF: +Y up, metres, character faces +Z; quaternions x, y, z, w; position = world rest position",
        "bones": bones,
    }
    lines = ",\n  ".join(json.dumps(b) for b in out.pop("bones"))
    head = json.dumps(out, indent=1)[:-2]
    (HERE / "canonical_rig.json").write_text(f'{head},\n "bones": [\n  {lines}\n ]\n}}\n')
    print(f"{len(bones)} bones")


if __name__ == "__main__":
    main()
