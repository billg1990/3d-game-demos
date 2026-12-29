"""Game clips cut from the CC0 Quaternius Universal Animation Library, 30 fps copy (../data/ual30_subset.glb).

Every pose comes from Quaternius' keys.  Ours: which stretch is used and how fast, the constant turns of the sword arm, the
closed fist, the blends into `idle` and `fall`, and a repair of the one frame in the gaits where a stretched leg snaps bent.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from charlib import gltf_io as g, motion, rigdef  # noqa: E402

SOURCE = rigdef.DATA / "ual30_subset.glb"
FPS = 30

# source clip -> its true length in seconds (the last key repeats the first)
LENGTH = {"Idle_Loop": 75 / 30, "Walk_Loop": 40 / 30, "Jog_Fwd_Loop": 28 / 30, "Sprint_Loop": 20 / 30, "Jump_Loop": 75 / 30, "Sword_Idle": 50 / 30}

# Sword carriage: constant extra turns of the right arm, as local rotation vectors in degrees (x, y, z).  They bring the empty
# library hand into the low trailing guard of the code-keyed clips (blade out to the right, down and back, flat to the camera).
# Found by least squares on blade direction, place of the fist, wrist limits and distance to the legs; see README.md.
ARM = ("DEF-upper_arm.R", "DEF-forearm.R", "DEF-hand.R")
CARRY = {
    "Idle_Loop": [(26.6, 30.5, -4.0), (-31.0, 45.1, 3.0), (-53.8, 45.0, -27.1)],
    "Walk_Loop": [(7.5, 11.5, -8.1), (-20.7, 55.9, -14.7), (-47.7, 44.6, -19.4)],
    "Jog_Fwd_Loop": [(-2.3, 28.8, 30.2), (-22.3, 25.5, -25.1), (-59.6, 48.1, -15.8)],
    "Sprint_Loop": [(-8.5, 56.5, 27.1), (-31.8, 36.4, -8.0), (-59.5, 37.2, -17.3)],
    "Jump_Loop": [(14.3, 27.4, 17.2), (-8.1, 46.8, 29.4), (-41.0, 45.3, -32.9)],
}
KNEE_STEP = 24.0  # degrees per frame: the fastest a knee may bend or stretch in a repaired gait
FALL_LIFT = 0.12  # metres: raises the airborne pose so that the dangling foot stays near the capsule's base

# time maps: (second in our clip, second in the source)
JUMP_START = [(0, .070), (.10, .170), (.20, .300), (.30, .420)]
LAND = [(0, 0), (.0667, .080), (.1667, .200), (.30, .480), (.50, .900)]
ATTACK = [(0, .040), (.20, .300), (.2667, .375), (.40, .505), (.50, .700), (.80, 1.100), (1.0, 1.330)]


def turn(clip, name):
    """Add the constant sword-arm turns of `name`."""
    offsets = {}
    for bone, v in zip(ARM, np.array(CARRY[name], float)):
        angle = float(np.linalg.norm(v))
        offsets[bone] = (v / angle, angle)
    return motion.rotate_bones(clip, offsets)


def calm_knees(rig, clip, most=KNEE_STEP):
    """Repair for run cycles: Jog_Fwd_Loop and Sprint_Loop hold the leg dead straight for a frame and bend (or stretch) the knee
    by 53 to 80 degrees in the next one.  Knees are bent a little earlier (or kept bent a little longer) until no step is larger than
    `most`.  A knee is only ever bent more, never stretched, so the foot is lifted by a few centimetres for a frame or two
    and cannot go into the ground.  The foot keeps its direction and orientation."""
    out = clip.copy()
    n = len(clip) - 1
    pos, rot = rig.fk(clip.q[:n], clip.t[:n])
    q, lifted = clip.q[:n].copy(), 0.0
    for side in "LR":
        hip, knee, foot = (pos[:, rig.index[f"DEF-{b}.{side}"]] for b in ("thigh", "shin", "foot"))
        a, b = np.linalg.norm(knee - hip, axis=1), np.linalg.norm(foot - knee, axis=1)
        reach = np.linalg.norm(foot - hip, axis=1)
        bend = 180 - np.degrees(np.arccos(np.clip((a ** 2 + b ** 2 - reach ** 2) / (2 * a * b), -1, 1)))
        gap = np.abs(np.arange(n)[:, None] - np.arange(n)[None])
        gap = np.minimum(gap, n - gap)
        wanted = (bend[None] - most * gap).max(axis=1)
        new = np.sqrt(a ** 2 + b ** 2 + 2 * a * b * np.cos(np.radians(wanted)))
        target = np.where((wanted > bend + 1e-6)[:, None], hip + (foot - hip) * (new / reach)[:, None], foot)
        lifted = max(lifted, float((reach - new).max()))
        q = motion.solve_leg(rig, q, clip.t[:n], side, target, rot[:, rig.index[f"DEF-foot.{side}"]])
    out.q[:n], out.q[n] = q, q[0]
    return out, lifted


def build(names=None):
    """(charlib Rig of the source, {our name: Clip}, {our name: "library:<source clip>"}, notes)"""
    source = g.Gltf.load(SOURCE)
    rigdef.ensure_weapon_bone(source)
    rig = g.Rig.from_gltf(source)
    src = {name: g.read_clip(source, name, rig) for name in g.clip_names(source)}
    clips, notes = {}, {}

    def loop(name, origin, repair=False):
        clip = motion.resample(src[origin], name, FPS, LENGTH[origin], loop=True)
        if repair:
            clip, lifted = calm_knees(rig, clip)
            notes[name] = f"knee snap of the source repaired, foot moved by at most {100 * lifted:.1f} cm"
        clips[name] = turn(clip, origin) if origin in CARRY else clip

    loop("idle", "Idle_Loop")
    loop("walk", "Walk_Loop")
    loop("run", "Jog_Fwd_Loop", repair=True)
    loop("sprint", "Sprint_Loop", repair=True)
    loop("fall", "Jump_Loop")
    loop("sword_idle", "Sword_Idle")
    clips["fall"].t[:, rig.index["DEF-hips"], 2] += FALL_LIFT  # hips translation is in root space: Z is up
    fall0, idle0 = ((clips[n].q[:1], clips[n].t[:1]) for n in ("fall", "idle"))

    def cut(name, origin, keys):
        clip = motion.warp(src[origin], name, FPS, keys)
        return clip, np.arange(len(clip)) / FPS

    def guard(clip, share):
        """The sword arm goes straight from the pose it has in `idle` (share 0) to the one in `fall` (share 1)."""
        for j in (rig.index[b] for b in ARM):
            clip.q[:, j] = g.qslerp(np.broadcast_to(idle0[0][0, j], (len(clip), 4)), np.broadcast_to(fall0[0][0, j], (len(clip), 4)), share)

    # launch: push-off and tucked knees, arriving exactly in the first pose of `fall`
    clip, at = cut("jump_start", "Jump_Start", JUMP_START)
    clip.q, clip.t = motion.mix(rig, (clip.q, clip.t), fall0, motion.smoothstep(at, .10, .30), feet=False)
    guard(clip, motion.smoothstep(at, 0, .30))
    clips["jump_start"] = clip
    # landing: leaves the first pose of `fall`, about half the source's crouch, ends in the first pose of `idle`
    clip, at = cut("land", "Jump_Land", LAND)
    clip.q, clip.t = motion.mix(rig, fall0, (clip.q, clip.t), motion.smoothstep(at, 0, .10))
    share = np.maximum(.45 * motion.smoothstep(at, 0, .15), motion.smoothstep(at, .20, .50))
    clip.q, clip.t = motion.mix(rig, (clip.q, clip.t), idle0, share)
    guard(clip, 1 - motion.smoothstep(at, 0, .30))
    clips["land"] = clip
    # attack: the source starts and ends in its own guard; ours ends in the first pose of `idle`
    clip, at = cut("attack_1", "Sword_Attack", ATTACK)
    clip.q, clip.t = motion.mix(rig, (clip.q, clip.t), idle0, motion.smoothstep(at, .62, 1.0))
    clips["attack_1"] = clip

    fist = src["Sword_Idle"].q[0]
    for name, clip in clips.items():
        clip = motion.set_pose(clip, rigdef.FINGERS_R, fist)
        clip.q, clip.name = g.qcontinuous(clip.q), name
        clips[name] = clip
    origin = {"idle": "Idle_Loop", "walk": "Walk_Loop", "run": "Jog_Fwd_Loop", "sprint": "Sprint_Loop", "fall": "Jump_Loop",
              "sword_idle": "Sword_Idle", "jump_start": "Jump_Start", "land": "Jump_Land", "attack_1": "Sword_Attack"}
    keep = [n for n in clips if names is None or n in names]
    return rig, {n: clips[n] for n in keep}, {n: "library:" + origin[n] for n in keep}, notes
