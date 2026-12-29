"""Route D: game clips made from the CC0 Quaternius Universal Animation Library (UAL).

    python build_clips.py [folder]        default: this folder

Reads the vendored subsets in ../data (no network) and writes skeleton + clips, no mesh:
  clips_ual.glb   UAL 1 from the 24 fps mirror; attack_1 = Sword_Attack.  Used by the placeholder.
  clips_ual2.glb  the same clips from the 30 fps mirror (less foot slide), and the UAL 2 cuts as
                  attack_1 / attack_2, which need the game to move the character forward.
Each has a .json sidecar: lengths, loop flags, ground speeds, attack markers, travel curves.
What is ours: the trims, retiming, blends, sword-carry offsets and measurements.
What is theirs: the underlying motion (every pose comes from their keys).
"""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from charlib import gltf_io as g, measure, motion, rigdef  # noqa: E402

FPS = 30

# clip -> (source clip, true period in seconds)
# The source was animated at 30 fps but exported at 24 fps.  Periods that are not a whole
# number of 24 fps frames lost their end: Jog_Fwd_Loop is really 28/30 = 0.9333 s long, its
# file stops at 0.9167 s, and looping it there makes a 3 cm hitch.  (Checked with the mirror
# symmetry of the gait: half a cycle is 11.2 source frames, not 11.0.)
LOOPS = {
    "idle": ("Idle_Loop", 75 / 30),
    "walk": ("Walk_Loop", 40 / 30),
    "run": ("Jog_Fwd_Loop", 28 / 30),
    "fall": ("Jump_Loop", 75 / 30),
    "sprint": ("Sprint_Loop", 20 / 30),
    "sword_idle": ("Sword_Idle", 50 / 30),
}

# Constant wrist/forearm offsets so that the blade is carried low and forward.  Without them
# the blade is level in idle and passes 6 cm from the face at the front of every run step.
# hand: turn about -X tips the blade towards the ground; forearm: +Y turns it away from the body;
# upper arm: -Z spreads the arm, which leaves room for thigh armour beside the crossguard
CARRY = {
    "idle": {"DEF-hand.R": ((-1, 0, 0), 24), "DEF-forearm.R": ((0, 1, 0), 8), "DEF-upper_arm.R": ((0, 0, -1), 7)},
    "walk": {"DEF-hand.R": ((-1, 0, 0), 24), "DEF-forearm.R": ((0, 1, 0), 8), "DEF-upper_arm.R": ((0, 0, -1), 5)},
    "run": {"DEF-hand.R": ((-1, 0, 0), 24), "DEF-forearm.R": ((0, 1, 0), 12)},
    "sprint": {"DEF-hand.R": ((-1, 0, 0), 24), "DEF-forearm.R": ((0, 1, 0), 12)},
}

FALL_LIFT = 0.12  # raise the airborne pose so the dangling foot stays near the capsule's base

# time maps: (output second, source second)
JUMP_START = [(0, .070), (.10, .170), (.20, .300), (.30, .420)]
LAND = [(0, 0), (.0667, .080), (.1667, .200), (.30, .480), (.50, .900)]
ATTACK = [(0, .040), (.20, .300), (.2667, .375), (.40, .505), (.50, .700), (.80, 1.100), (1.0, 1.330)]

# UAL 2: cut plus its separate recovery clip, joined, strike at its native speed
ATTACK_A = [(0, 0), (.4333, .4333), (.80, .950), (1.0, 1.300)]
ATTACK_B = [(0, 0), (.4333, .4333), (.5333, .620), (.90, 1.150), (1.1, 1.500)]


def join(first, second):
    """Append `second`, whose first key repeats the last key of `first`."""
    return g.Clip(first.name, first.fps, np.concatenate([first.q, second.q[1:]]),
                  np.concatenate([first.t, second.t[1:]]), first.bones)


def in_place(clip):
    """Take the travel out of the root bone; returns it as metres forward per key."""
    travel = clip.t[:, clip.bones.index("root"), 2] - clip.t[0, clip.bones.index("root"), 2]
    clip.t[:, clip.bones.index("root")] = 0
    return travel


def build_clips(rig, source, cuts=False):
    src = {name: g.read_clip(source, name, rig) for name in g.clip_names(source)}
    hips = rig.index["DEF-hips"]
    clips = {}
    for name, (origin, period) in LOOPS.items():
        clip = motion.resample(src[origin], name, FPS, period, loop=True)
        clips[name] = motion.rotate_bones(clip, CARRY.get(name, {}))
    clips["fall"].t[:, hips, 2] += FALL_LIFT  # hips translation is in root space: Z is up
    fall0 = clips["fall"].q[:1], clips["fall"].t[:1]
    idle0 = clips["idle"].q[:1], clips["idle"].t[:1]

    # launch: push-off and tucked knees, arriving exactly in the first pose of `fall`
    jump = motion.warp(src["Jump_Start"], "jump_start", FPS, JUMP_START)
    at = np.arange(len(jump)) / FPS
    jump.q, jump.t = motion.mix(rig, (jump.q, jump.t), fall0, motion.smoothstep(at, .10, .30), feet=False)

    # landing: leaves the first pose of `fall`, about half the source's crouch depth,
    # ends in the first pose of `idle`
    land = motion.warp(src["Jump_Land"], "land", FPS, LAND)
    at = np.arange(len(land)) / FPS
    land.q, land.t = motion.mix(rig, fall0, (land.q, land.t), motion.smoothstep(at, 0, .10))
    share = np.maximum(.45 * motion.smoothstep(at, 0, .15), motion.smoothstep(at, .20, .50))
    land.q, land.t = motion.mix(rig, (land.q, land.t), idle0, share)

    clips["jump_start"], clips["land"] = jump, land
    travel = {}
    if cuts:
        for name, cut, keys in (("attack_1", "Sword_Regular_A", ATTACK_A), ("attack_2", "Sword_Regular_B", ATTACK_B)):
            clips[name] = motion.warp(join(src[cut], src[cut + "_Rec"]), name, FPS, keys)
            travel[name] = in_place(clips[name])
    else:
        clips["attack_1"] = motion.warp(src["Sword_Attack"], "attack_1", FPS, ATTACK)
    clips["roll"] = motion.resample(src["Roll"], "roll", FPS, 43 / 30)

    fist = src["Sword_Idle"].q[0]
    for name, clip in clips.items():
        clip = motion.set_pose(clip, rigdef.FINGERS_R, fist)
        clip.q = g.qcontinuous(clip.q)
        clip.name = name
        clips[name] = clip
    order = ["idle", "walk", "run", "jump_start", "fall", "land", "attack_1", "attack_2", "sprint", "sword_idle", "roll"]
    return [clips[n] for n in order if n in clips], travel


def attack_markers(rig, clip, cancel):
    """Seconds, derived from the blade: the hit window is the unbroken stretch around the peak
    in which the tip is faster than 15 m/s and moves edge first.  `cancel` = earliest moment to
    leave the clip, chosen by eye."""
    speed, _, edge = measure.swing(rig, clip)
    at = np.arange(len(clip)) / clip.fps
    good = (speed > 15) & (edge > .4)
    first = last = int(np.where(good, speed, 0).argmax())
    while good[first - 1]:
        first -= 1
    while good[last + 1]:
        last += 1
    hot = (first, last)
    return {"windup_end": round(float(at[hot[0]] - 1 / clip.fps), 3), "hit_start": round(float(at[hot[0]]), 3),
            "hit_end": round(float(at[hot[-1]]), 3), "cancel_from": cancel,
            "peak_tip_speed_mps": round(float(speed.max()), 1)}


def build(data_file, out, cuts=False):
    source = g.Gltf.load(data_file)
    rig = g.Rig.from_gltf(source)
    clips, travel = build_clips(rig, source, cuts)
    g.strip_meshes(source)
    source.data["asset"]["generator"] = "3d-game-demos character-pipeline/clips_ual/build_clips.py"
    rigdef.ensure_weapon_bone(source)
    for clip in clips:
        g.write_clip(source, clip)
    size = source.save(out)
    rows = measure.report(out)
    for clip in clips:
        rows[clip.name]["loop"] = clip.loop
        if clip.name.startswith("attack"):
            rows[clip.name]["markers"] = attack_markers(rig, clip, .45 if cuts else .55)
        if clip.name in travel:
            rows[clip.name]["travel_m"] = [round(float(v), 3) for v in travel[clip.name]]
    text = json.dumps(measure._round(rows), indent=1)
    out.with_suffix(".json").write_text(text + "\n")
    print(f"{out.name}: {size / 1024:.0f} KB, " + ", ".join(f"{c.name} {c.length:.3f}" for c in clips))


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    build(rigdef.RIG_FILE, folder / "clips_ual.glb")
    build(rigdef.DATA / "ual30_subset.glb", folder / "clips_ual2.glb", cuts=True)


if __name__ == "__main__":
    main()
