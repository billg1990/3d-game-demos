"""Probe: retarget CMU motion capture (BVH) onto the canonical rig, numpy only.

    python retarget_bvh.py --bvh-dir DIR --out clips_mocap.glb [--no-align]

Writes rig + clips without mesh: `run` (35_26, a real jog) and `attack_1` (cut from 02_08, swordplay).
Not shipped; see README.md for what it showed.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bvh import Bvh  # noqa: E402
from charlib import gltf_io as g, measure, motion, rigdef  # noqa: E402

FPS = 30

# our bone -> CMU joint that drives it, and (where the limb direction is copied too) the joint at its far end
BONES = {"DEF-hips": ("Hips", None), "DEF-spine.001": ("LowerBack", None), "DEF-spine.002": ("Spine", None),
         "DEF-spine.003": ("Spine1", None), "DEF-neck": ("Neck", None), "DEF-head": ("Head", None)}
for ours, theirs in (("L", "Left"), ("R", "Right")):
    BONES.update({f"DEF-shoulder.{ours}": (f"{theirs}Shoulder", None),
                  f"DEF-upper_arm.{ours}": (f"{theirs}Arm", f"{theirs}ForeArm"),
                  f"DEF-forearm.{ours}": (f"{theirs}ForeArm", f"{theirs}Hand"),
                  f"DEF-hand.{ours}": (f"{theirs}Hand", None),
                  f"DEF-thigh.{ours}": (f"{theirs}UpLeg", f"{theirs}Leg"),
                  f"DEF-shin.{ours}": (f"{theirs}Leg", f"{theirs}Foot"),
                  f"DEF-foot.{ours}": (f"{theirs}Foot", None), f"DEF-toe.{ours}": (f"{theirs}ToeBase", None)})
NEXT = {"upper_arm": "forearm", "forearm": "hand", "thigh": "shin", "shin": "foot"}

# loop: search window for the cycle length in seconds; cut: seconds in the take, output length
CLIPS = {"run": {"take": "35_26", "loop": (0.60, 0.85)},
         "attack_1": {"take": "02_08", "cut": (6.35, 7.85)}}


def shortest(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    return g.qnorm(np.append(np.cross(a, b), 1 + a @ b))


def yaw_to_forward(direction):
    """Rotation about +Y that turns a horizontal direction to +Z."""
    return g.qaxis((0, 1, 0), -np.degrees(np.arctan2(direction[0], direction[2])))


def retarget(take, rig, frames, turn, align=True):
    """Global rotation away from the actor's T-pose (frame 0) -> same rotation away from our rest pose."""
    n = len(frames)
    rest_p, rest_q = rig.rest_global()
    rot, q = np.empty((n, len(rig.names), 4)), np.empty((n, len(rig.names), 4))
    base = g.qfrom_matrix(rig.base[:3, :3])
    for j, name in enumerate(rig.names):
        p = rig.parents[j]
        above = np.tile(base, (n, 1)) if p < 0 else rot[:, p]
        if name in BONES:
            joint, far = BONES[name]
            i = take.index[joint]
            rest = rest_q[j]
            if far and align:  # the two T-poses differ: aim our limb along the actor's limb first
                side, kind = name[-2:], name[4:-2]
                ours = rest_p[rig.index[f"DEF-{NEXT[kind]}{side}"]] - rest_p[j]
                rest = g.qmul(shortest(ours, take.pos[0, take.index[far]] - take.pos[0, i]), rest)
            delta = g.qmul(take.rot[frames, i], np.tile(g.qinv(take.rot[0, i]), (n, 1)))
            rot[:, j] = g.qmul(np.tile(turn, (n, 1)), g.qmul(delta, np.tile(rest, (n, 1))))
            q[:, j] = g.qmul(g.qinv(above), rot[:, j])
        else:
            q[:, j] = rig.rest_q[j]
            rot[:, j] = g.qmul(above, q[:, j])
    hips = rig.index["DEF-hips"]
    legs = [rest_p[rig.index[f"DEF-{b}.L"]] for b in ("thigh", "shin", "foot")]
    scale = (np.linalg.norm(legs[1] - legs[0]) + np.linalg.norm(legs[2] - legs[1])) / take.leg_length()
    path = g.qrot(np.tile(turn, (n, 1)), take.pos[frames, take.index["Hips"]] * scale)
    parent_q = rest_q[rig.parents[hips]]
    parent_p = rest_p[rig.parents[hips]]
    return q, path, lambda world: g.qrot(np.tile(g.qinv(parent_q), (len(world), 1)), world - parent_p), scale


def hips_track(rig, path, to_local, count):
    t = np.tile(rig.rest_t, (count, 1, 1))
    t[:, rig.index["DEF-hips"]] = to_local(path)
    return t


def ground(rig, clip_q, path, to_local, percentile=5):
    """Lift or lower the hips so that the lowest sole points rest on y = 0."""
    clip = g.Clip("x", FPS, clip_q, hips_track(rig, path, to_local, len(path)), rig.names)
    low = measure.foot_points(rig, clip)[..., 1].min(axis=(1, 2))
    return path - np.array([0, np.percentile(low, percentile), 0])


def best_cycle(take, low, high):
    """Start frame and length (in capture frames) whose two ends match best in pose and velocity."""
    joints = [take.index[n] for n in ("LeftFoot", "RightFoot", "LeftLeg", "RightLeg", "LeftHand", "RightHand", "Head")]
    x = take.pos[:, joints] - take.pos[:, take.index["Hips"]][:, None]
    v = np.gradient(x, axis=0) * 8
    best = None
    for length in range(int(low * take.fps), int(high * take.fps) + 1):
        for start in range(2, len(take) - length - 1):
            gap = np.linalg.norm(x[start] - x[start + length], axis=1).max()
            gap += np.linalg.norm(v[start] - v[start + length], axis=1).max()
            if best is None or gap < best[0]:
                best = gap, start, length
    return best


def loop_clip(name, spec, take, rig, args):
    gap, start, length = best_cycle(take, *spec["loop"])
    frames = np.arange(start, start + length + 1)
    travel = (take.pos[frames[-1]] - take.pos[frames[0]])[take.index["Hips"]] * [1, 0, 1]
    q, path, to_local, scale = retarget(take, rig, frames, yaw_to_forward(travel), not args.no_align)
    seconds = length / take.fps
    ramp = np.linspace(0, 1, len(path))[:, None]
    path = path - ramp * ((path[-1] - path[0]) * [1, 0, 1])  # in place: remove the steady travel only
    path = path - [path[:, 0].mean(), 0, path[:, 2].mean()]
    path = ground(rig, q, path, to_local)
    raw = g.Clip(name, take.fps, q, hips_track(rig, path, to_local, len(path)), rig.names, True)
    raw_gap = measure.loop_error(rig, raw)
    count = int(round(seconds * FPS))
    closed = motion.close_loop(raw, tail=0.4)
    q, t = motion.sample(closed, np.arange(count + 1) / count * seconds, period=seconds)
    q[-1], t[-1] = q[0], t[0]
    clip = g.Clip(name, FPS, g.qcontinuous(q), t, rig.names, True)
    return clip, {"take": spec["take"], "frames": [int(start), int(start + length)], "captured_s": round(seconds, 4),
                  "stretch": round(count / FPS / seconds, 4), "actor_speed_mps": float(np.linalg.norm(travel) * scale / seconds),
                  "seam_before_closing_cm": raw_gap["wrap_cm"], "scale_m_per_unit": float(scale)}


def shot_clip(name, spec, take, rig, args):
    a, b = (int(round(s * take.fps)) for s in spec["cut"])
    frames = np.arange(a, b + 1)
    # face where the hips face on average (the T-pose faces +Z)
    facing = g.qrot(take.rot[frames, take.index["Hips"]], np.tile([0.0, 0, 1], (len(frames), 1))).mean(0) * [1, 0, 1]
    q, path, to_local, scale = retarget(take, rig, frames, yaw_to_forward(facing), not args.no_align)
    path = path - [path[0, 0], 0, path[0, 2]]
    path = ground(rig, q, path, to_local)
    raw = g.Clip(name, take.fps, q, hips_track(rig, path, to_local, len(path)), rig.names)
    q, t = motion.sample(raw, np.arange(int((b - a) / take.fps * FPS) + 1) / FPS)
    return g.Clip(name, FPS, g.qcontinuous(q), t, rig.names), {"take": spec["take"], "frames": [a, b],
                                                             "hips_drift_m": float(np.abs(path[:, [0, 2]]).max())}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bvh-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--no-align", action="store_true", help="skip the limb direction match (shows the T-pose difference)")
    args = p.parse_args()
    gltf = g.Gltf.load(rigdef.DATA / "ual30_subset.glb")
    fist = g.read_clip(gltf, "Sword_Idle", g.Rig.from_gltf(gltf))
    g.strip_meshes(gltf)
    rigdef.ensure_weapon_bone(gltf)
    rig, info = g.Rig.from_gltf(gltf), {}
    for name, spec in CLIPS.items():
        take = Bvh(args.bvh_dir / f"{spec['take']}.bvh")
        clip, facts = (loop_clip if "loop" in spec else shot_clip)(name, spec, take, rig, args)
        for bone in rigdef.FINGERS_R:  # the capture has no fingers: borrow one closed fist
            clip.q[:, rig.index[bone]] = fist.q[0, fist.bones.index(bone)]
        if "loop" in spec:
            facts.update(measure.ground_speed(rig, clip))
        facts["length_s"] = round(clip.length, 4)
        g.write_clip(gltf, clip)
        info[name] = facts
    gltf.save(args.out)
    args.out.with_suffix(".json").write_text(json.dumps(info, indent=1) + "\n")
    print(json.dumps(measure._round(info), indent=1))


if __name__ == "__main__":
    main()
