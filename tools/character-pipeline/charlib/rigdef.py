"""The canonical skeleton: Quaternius UAL rig + one extra bone, `weapon_r`.

Bones keep the names and rest orientation of the source file.  In the frame of
`DEF-hand.R` (glTF joint space): +Y runs from the wrist to the knuckles, +Z
points to the thumb side of the fist, -X is the palm.
"""

from pathlib import Path

import numpy as np

from . import gltf_io as g

DATA = Path(__file__).resolve().parent.parent / "data"
RIG_FILE = DATA / "ual_subset.glb"

HAND, WEAPON = "DEF-hand.R", "weapon_r"
FINGERS_R = tuple(f"DEF-{f}.0{k}.R" for f in ("f_index", "f_middle", "f_ring", "f_pinky", "thumb") for k in (1, 2, 3))
LEGS = ("DEF-thigh.{}", "DEF-shin.{}", "DEF-foot.{}", "DEF-toe.{}")

# Centre of the closed fist, metres, in DEF-hand.R space.
GRIP_POINT = (-0.030, 0.098, -0.003)
# Blade direction in the same space: out of the fist on the thumb side, leaning
# 13 degrees towards the knuckles, which is the line through the finger loops.
BLADE_DIR = (0.0, 0.225, 0.974)


def weapon_rotation():
    """Rest rotation of weapon_r relative to DEF-hand.R.

    weapon_r axes: +Y along the blade, +X towards the knuckles (the leading
    cutting edge), +Z out of the back of the hand (the flat of the blade)."""
    y = np.array(BLADE_DIR) / np.linalg.norm(BLADE_DIR)
    x = np.array([0.0, 1.0, 0.0])
    x = x - y * x.dot(y)
    x /= np.linalg.norm(x)
    return g.qfrom_matrix(np.stack([x, y, np.cross(x, y)], axis=1))


def ensure_weapon_bone(gltf):
    """Add weapon_r to a file that lacks it.  Returns True when it was added.

    Works in the global rest pose, so a hand bone with other local axes is fine too."""
    if gltf.node(WEAPON) is not None:
        return False
    point, turn = np.array(GRIP_POINT), weapon_rotation()
    hands = []
    for f in (gltf, g.Gltf.load(RIG_FILE)):
        rig = g.Rig.from_gltf(f)
        hands.append(rig.rest_global()[1][rig.index[HAND]])
    if g.qangle(*hands) > 0.05:
        delta = g.qmul(g.qinv(hands[0]), hands[1])
        point, turn = g.qrot(delta, point), g.qmul(delta, turn)
    g.add_joint(gltf, WEAPON, HAND, point, turn)
    return True
