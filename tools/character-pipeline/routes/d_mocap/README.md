# Route D probe: public motion capture on our skeleton

Question: can agents take real motion capture, retarget it by script and get a usable game clip? **Yes for a jog, within minutes.
Not directly for a sword attack.** This is a probe; nothing here ships and the main build does not use it.

```bash
PY=/opt/venvs/asset-pipeline/bin/python
$PY fetch_cmu.py <dir outside the repo>                             # two takes + usage statement, 1.3 MB
$PY retarget_bvh.py --bvh-dir <dir> --out <out>/clips_mocap.glb     # 1 s; rig + clips `run`, `attack_1`; add --no-align to compare
$PY ../../qa/anim_metrics.py <out>/clips_mocap.glb
$PY preview_mocap.py --mesh knight.glb --clip run --loop --out run.jpg "mocap=<out>/clips_mocap.glb"
```

| file | role |
|---|---|
| `fetch_cmu.py` | pinned download with sha256 check |
| `bvh.py` | BVH reader (numpy) |
| `retarget_bvh.py` | bone table, retargeting, cycle search, loop closing, 30 fps output |
| `preview_mocap.py` | contact sheets, one row per clip source |

How it works:
1. Every capture file starts with a T-pose. For each bone we take the rotation of the actor's joint away from that T-pose, in world
   axes, and apply it to our bone's rest pose. Arms and legs are first aimed along the actor's limbs, because the two T-poses differ.
2. Hip travel is scaled by leg length, turned so that the character moves along +Z, and freed of its steady forward part.
3. For the jog the script tries every start and length between 0.60 and 0.85 s, keeps the one whose two ends match best, and spreads the
   remaining gap (10.8 cm at the worst joint) over the last 40 % of the loop.
4. The right hand gets a closed fist from the library: the capture has no finger data.

Blender is used only for the pictures. Result files are byte-identical between two runs on this machine.

## Licence of the data

CMU Graphics Lab Motion Capture Database, BVH conversion by Bruce Hahne (cgspeed), mirror `una-dinosauria/cmu-mocap`,
commit `09a07f54`. `READMEFIRST.txt` in that repository (sha256 `8e6fe2e6...7930`) says:

> CMU places no restrictions on the use of the original dataset, and I (Bruce) place no additional restrictions on the use of
> this particular BVH conversion.

and quotes mocap.cs.cmu.edu: "Use this data! This data is free for use in research and commercial projects worldwide.", followed by a request
to credit the database ("The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding
from NSF EIA-0196217.").

**This is permissive, but it is not CC0 and not a standard licence.** CMU's own site could not be opened from here. Search excerpts say that
the site also forbids reselling the data itself, even converted. This repository ships only CC0 and public-domain material, so shipping a
clip made from this data needs the owner's yes first, plus the credit line.
