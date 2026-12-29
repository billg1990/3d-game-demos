"""Write agent_rig.json: a humanoid T-pose skeleton whose joint positions follow from the rules in this file only.

    python3 make_agent_rig.py [--out agent_rig.json] [--compare canonical_ual.json]

Bone NAMES and the parent tree follow Blender's Rigify naming, the convention the clips, the QA tools and the game use.
Every NUMBER comes from a stature, average human proportions as the agent remembered them and a few style choices, all listed below.
Space: Blender (Z up, metres), the character faces -Y, its left is +X, feet on z = 0.

Sources (averages, as fractions of stature or as millimetres). The figures were written from the agent's MEMORY of these
publications; the papers could not be opened here and nothing was checked against them. Treat the numbers as plausible
proportions chosen by the agent, not as citations:
  [DL] de Leva 1996, "Adjustments to Zatsiorsky-Seluyanov's segment inertia parameters": joint-centre distances of the average
       man of 1.741 m: thigh 0.4222, shank 0.4340, upper arm 0.2817, forearm 0.2689 m.
  [DC] Drillis & Contini 1966 (as printed in Winter, "Biomechanics and Motor Control of Human Movement"): ankle height 0.039,
       foot length 0.152, hand length 0.108, biacromial half width 0.129, acromion height 0.818 of stature.
  [BK] Buryanov & Kotiuk 2010, "Proportions of hand segments": metacarpal and phalanx lengths in mm (table FINGERS).
"""
import argparse
import json
from pathlib import Path

import numpy as np

# ---------------------------------------------------------------- design parameters
H = 1.80                      # stature to the crown, no helmet
SOLE = 0.022                  # boot sole added under the bare ankle height
LEG_STYLE = 0.97              # legs a touch shorter than average: armour looks heavier on a compact figure
THIGH, SHANK = 0.4222 / 1.741 * H * LEG_STYLE, 0.4340 / 1.741 * H * LEG_STYLE        # [DL]
UPPER_ARM, FOREARM = 0.2817 / 1.741 * H, 0.2689 / 1.741 * H                          # [DL]
ANKLE_Z = 0.039 * H + SOLE                                                           # [DC]
FOOT = 0.152 * H                                                                     # [DC], heel to longest toe
BALL_AT, ANKLE_AT = 0.73, 0.25  # ball of the foot and ankle, as fractions of the foot from the heel
TOE_Z = 0.010 * H             # toe joint height
HIP_X = 0.052 * H             # half distance of the hip joints; wide enough that two armoured thighs pass each other
SHOULDER_X = (0.129 - 0.020) * H   # [DC] acromion, minus the overhang of the acromion over the joint centre
SHOULDER_Z = (0.818 - 0.018) * H   # [DC] acromion height, minus the same overhang
# side view: distance behind (+) or before (-) the plumb line through the hip joints, fractions of stature
KNEE_Y, ANKLE_Y, SHOULDER_Y, ELBOW_Y, WRIST_Y = -0.002, 0.017, 0.025, 0.028, 0.025
# spine: pelvis root level with the hip joints, neck base (C7) and skull base at these heights, two joints in between
C7_Z, SKULL_Z = 0.830 * H, 0.880 * H
SPINE_SPLIT = (0.0, 0.22, 0.44, 0.70, 1.0)              # hips, spine.001, .002, .003, neck: fraction from pelvis to C7
SPINE_Y = (0.016, 0.008, 0.003, 0.010, 0.021)           # lumbar hollow, thoracic curve; fractions of stature
SKULL_Y, CROWN_Y = 0.012, 0.007
CLAVICLE = (0.012, -0.028, 0.006)                       # inner end: x, y in statures, z above the shoulder joint in statures
# hand
HAND_STYLE = 1.06             # gauntlets read better slightly large
CARPUS = 0.026                # wrist joint to the bases of the metacarpals
FINGERS = {  # name: [BK] metacarpal + phalanges mm, knuckle offset across the palm (m, - = thumb side), splay degrees
    "f_index": ((68.1, 39.8, 22.4, 15.8), -0.031, -4.0),
    "f_middle": ((64.6 + 4, 44.6, 26.3, 17.4), -0.008, -1.0),   # + 4 mm: its metacarpal starts further out on the carpus
    "f_ring": ((58.0 + 4, 41.4, 25.7, 17.3), 0.014, 2.0),
    "f_pinky": ((53.7 + 2, 32.7, 18.1, 16.0), 0.034, 6.0)}
FINGER_TIP = 0.004            # flesh beyond the last bone
THUMB = (46.2, 31.6, 21.7)    # [BK] metacarpal, two phalanges
THUMB_BASE = (0.024, -0.024, -0.006)                    # from the wrist: along the hand, thumb side, down
THUMB_DIRS = ((0.66, -0.64, -0.39), (0.80, -0.50, -0.33), (0.88, -0.38, -0.28))

# ---------------------------------------------------------------- roll rule
# A bone's Y axis runs from head to tail. Its Z axis is the direction below, made perpendicular to Y; X = Y x Z.
# So X is always the hinge: knees, elbows, knuckles and spine all bend about their own X axis.
FORWARD, UP = (0.0, -1.0, 0.0), (0.0, 0.0, 1.0)
ROLL = {"root": UP, "hips": FORWARD, "spine": FORWARD, "neck": FORWARD, "head": FORWARD, "thigh": FORWARD, "shin": FORWARD,
        "foot": UP, "toe": UP, "shoulder": UP, "upper_arm": UP, "forearm": UP, "hand": UP, "f_": UP,
        "thumb": (0.0, -0.62, 0.78)}                    # the thumb's hinge is turned towards the fingers


def joints():
    """name -> (parent, head, tail) for the centre line and the left side"""
    B = {}

    def bone(name, parent, head, tail):
        B[name] = (parent, np.array(head, float), np.array(tail, float))

    hip_z = ANKLE_Z + SHANK + THIGH
    zs = [hip_z + (C7_Z - hip_z) * f for f in SPINE_SPLIT]
    sp = [(0.0, y * H, z) for y, z in zip(SPINE_Y, zs)]
    skull, crown = (0.0, SKULL_Y * H, SKULL_Z), (0.0, CROWN_Y * H, H)
    bone("root", None, (0, 0, 0), (0, 0.25, 0))
    chain = ["DEF-hips", "DEF-spine.001", "DEF-spine.002", "DEF-spine.003", "DEF-neck", "DEF-head"]
    pts = sp + [skull, crown]
    for k, n in enumerate(chain):
        bone(n, chain[k - 1] if k else "root", pts[k], pts[k + 1])
    # arm, horizontal
    sh = np.array([SHOULDER_X, SHOULDER_Y * H, SHOULDER_Z])
    el = np.array([SHOULDER_X + UPPER_ARM, ELBOW_Y * H, SHOULDER_Z])
    wr = np.array([el[0] + FOREARM, WRIST_Y * H, SHOULDER_Z])
    cl = np.array([CLAVICLE[0] * H, CLAVICLE[1] * H, SHOULDER_Z + CLAVICLE[2] * H])
    s = HAND_STYLE
    bone("DEF-shoulder.L", "DEF-spine.003", cl, sh)
    bone("DEF-upper_arm.L", "DEF-shoulder.L", sh, el)
    bone("DEF-forearm.L", "DEF-upper_arm.L", el, wr)
    bone("DEF-hand.L", "DEF-forearm.L", wr, wr + [(CARPUS + 0.040) * s, 0, 0])
    for f, (mm, across, splay) in FINGERS.items():
        a = np.radians(splay)
        d = np.array([np.cos(a), np.sin(a), 0.0])
        p = wr + np.array([(CARPUS + mm[0] / 1000) * s, across * s, 0.0])
        parent = "DEF-hand.L"
        for k in (1, 2, 3):
            q = p + d * (mm[k] / 1000 + (FINGER_TIP if k == 3 else 0)) * s
            bone(f"DEF-{f}.0{k}.L", parent, p, q)
            p, parent = q, f"DEF-{f}.0{k}.L"
    p, parent = wr + np.array(THUMB_BASE) * s, "DEF-hand.L"
    for k, (mm, d) in enumerate(zip(THUMB, THUMB_DIRS), 1):
        d = np.array(d) / np.linalg.norm(d)
        q = p + d * (mm / 1000 + (FINGER_TIP if k == 3 else 0)) * s
        bone(f"DEF-thumb.0{k}.L", parent, p, q)
        p, parent = q, f"DEF-thumb.0{k}.L"
    # leg
    hip = np.array([HIP_X, 0.0, hip_z])
    knee = np.array([HIP_X, KNEE_Y * H, hip_z - THIGH])
    ankle = np.array([HIP_X, ANKLE_Y * H, ANKLE_Z])
    heel_y = ankle[1] + ANKLE_AT * FOOT
    ball = np.array([HIP_X, heel_y - BALL_AT * FOOT, TOE_Z])
    tip = np.array([HIP_X, heel_y - FOOT, TOE_Z])
    bone("DEF-thigh.L", "DEF-hips", hip, knee)
    bone("DEF-shin.L", "DEF-thigh.L", knee, ankle)
    bone("DEF-foot.L", "DEF-shin.L", ankle, ball)
    bone("DEF-toe.L", "DEF-foot.L", ball, tip)
    return B


def z_axis(name, head, tail):
    ref = np.array(next(v for k, v in ROLL.items() if name.removeprefix("DEF-").startswith(k)))
    y = (tail - head) / np.linalg.norm(tail - head)
    z = ref - y * (ref @ y)
    return z / np.linalg.norm(z)


def build():
    B = joints()
    left = [n for n in B if n.endswith(".L")]
    order = [n for n in B if n not in left] + left
    bones = [{"name": n, "parent": B[n][0], "head": B[n][1], "tail": B[n][2], "z_axis": z_axis(n, B[n][1], B[n][2])} for n in order]
    flip = np.array([-1.0, 1.0, 1.0])
    for b in [b for b in bones if b["name"] in left]:
        swap = lambda n: n[:-2] + ".R" if n.endswith(".L") else n
        bones.append({"name": swap(b["name"]), "parent": swap(b["parent"]), **{k: b[k] * flip for k in ("head", "tail", "z_axis")}})
    return {"source": "authored by this repository's agents (rigs/make_agent_rig.py); no third-party data",
            "armature": "Rig", "stature": H,
            "bones": [{**b, **{k: [round(float(v), 6) + 0.0 for v in b[k]] for k in ("head", "tail", "z_axis")}} for b in bones]}


def compare(rig, path):
    ref = {b["name"]: b for b in json.loads(Path(path).read_text())["bones"]}
    print("bone                   head here              head there             distance cm   axis angle deg (Y, Z)")
    for b in rig["bones"]:
        if b["name"].endswith(".R"):
            continue
        r = ref[b["name"]]
        a, c = np.array(b["head"]), np.array(r["head"])
        ang = []
        for f in (lambda q: np.subtract(q["tail"], q["head"]), lambda q: np.array(q["z_axis"])):
            u, v = f(b), f(r)
            ang.append(np.degrees(np.arccos(np.clip(u @ v / np.linalg.norm(u) / np.linalg.norm(v), -1, 1))))
        print(f"{b['name']:20s} {np.round(a, 3)!s:22s} {np.round(c, 3)!s:22s} {np.linalg.norm(a - c) * 100:6.1f}       {ang[0]:5.1f} {ang[1]:6.1f}")
    names = [b["name"] for b in rig["bones"]]
    print("same names and parents:", {n: b["parent"] for n, b in zip(names, rig["bones"])} == {n: b["parent"] for n, b in ref.items()})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path(__file__).with_name("agent_rig.json"))
    ap.add_argument("--compare", type=Path, help="print the distance to another table (reporting only, never used to choose numbers)")
    a = ap.parse_args()
    rig = build()
    a.out.write_text(json.dumps(rig, indent=1) + "\n")
    print("wrote", a.out, len(rig["bones"]), "bones")
    if a.compare:
        compare(rig, a.compare)
