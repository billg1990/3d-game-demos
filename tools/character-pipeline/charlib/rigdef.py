"""The canonical skeleton: Quaternius UAL rig + one extra bone, `weapon_r`.

Bones keep the names and rest orientation of the source file.  In the frame of
`DEF-hand.R` (glTF joint space): +Y runs from the wrist to the knuckles, +Z
points to the thumb side of the fist, -X is the palm.

Nothing here reads a file at run time: `weapon_r` is placed from the numbers below, so
a character built on our own skeleton table has no third-party input.
"""

from pathlib import Path

import numpy as np

from . import gltf_io as g

DATA = Path(__file__).resolve().parent.parent / "data"
RIG_FILE = DATA / "ual_subset.glb"  # the CC0 skeleton with its mannequin; only the self-test and the README use it

HAND, WEAPON = "DEF-hand.R", "weapon_r"
FINGERS_R = tuple(f"DEF-{f}.0{k}.R" for f in ("f_index", "f_middle", "f_ring", "f_pinky", "thumb") for k in (1, 2, 3))
LEGS = ("DEF-thigh.{}", "DEF-shin.{}", "DEF-foot.{}", "DEF-toe.{}")

# Centre of the closed fist, metres, in DEF-hand.R space.  0.098 along the hand fits the library hand; see grip_distance().
GRIP_POINT = (-0.030, 0.098, -0.003)
KNUCKLES = tuple(f"DEF-f_{f}.01.R" for f in ("index", "middle", "ring", "pinky"))
KNUCKLES_TO_GRIP = 0.0205
# Rest rotation of the hand frame above in a T-pose, glTF space: fingers to -X, thumb to +Z, palm to -Y.
HAND_REST = (0.0, 0.0, 0.5 ** 0.5, 0.5 ** 0.5)
# Blade direction in the same space: out of the fist on the thumb side, leaning
# 13 degrees towards the knuckles, which is the line through the finger loops.
BLADE_DIR = (0.0, 0.225, 0.974)


def grip_distance(wrist, knuckles):
    """Distance of the grip from the wrist along the hand: 9.8 cm at most, less for a shorter hand.

    The handle must lie inside the curled fingers, about 2 cm short of the knuckles.  Both values were compared in Godot:
    9.8 cm on the library hand (knuckles 12.0 cm from the wrist), 7.8 cm on rigs/agent_rig.json (9.85 cm)."""
    reach = float(np.mean(np.linalg.norm(np.asarray(knuckles, float) - wrist, axis=1)))
    return min(GRIP_POINT[1], round(reach - KNUCKLES_TO_GRIP, 3))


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
    rig = g.Rig.from_gltf(gltf)
    pos, rot = rig.rest_global()
    hand = rig.index[HAND]
    point, turn = np.array(GRIP_POINT), weapon_rotation()
    if all(k in rig.index for k in KNUCKLES):
        point[1] = grip_distance(pos[hand], pos[[rig.index[k] for k in KNUCKLES]])
    if g.qangle(rot[hand], np.array(HAND_REST)) > 0.05:
        delta = g.qmul(g.qinv(rot[hand]), np.array(HAND_REST))
        point, turn = g.qrot(delta, point), g.qmul(delta, turn)
    g.add_joint(gltf, WEAPON, HAND, point, turn)
    return True
