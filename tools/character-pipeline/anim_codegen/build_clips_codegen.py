"""Builds every code-keyed clip on a rig table and writes one GLB: skeleton + clips, no mesh.

  python build_clips_codegen.py --out DIR [--rig ../rigs/canonical_ual.json]

Input: the rig table and the numbers in motion.py, nothing else (no Blender, no third-party file, no network, no randomness).
Writes clips_codegen.glb and clips_codegen.json.  ../clip_sets/build_clip_sets.py calls the same functions for the shipped sets.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from charlib import gltf_io as g, motion as charmotion  # noqa: E402
import motion  # noqa: E402
import rig_cache  # noqa: E402


# (clip, starts in the idle pose, ends in it, seconds over which the difference is faded out / in)
ONE_SHOTS = (("attack_1", True, True, .20, .35), ("attack_2", False, True, 0, .35), ("land", False, True, 0, .25))


def ease_to(target, clip, pose, start, end, lead, tail):
    """Make a clip start and / or end in exactly `pose` (one frame of another clip).

    The difference between the two poses is measured once per end as one rotation per joint, and that share is faded out over
    `lead` seconds or in over `tail` seconds, so the motion in between is untouched.  Leg IK then puts the ankles back where the
    clip had them (plus the faded difference), so planted feet stay planted."""
    at = np.arange(len(clip)) / clip.fps
    weights = []
    if start:
        weights.append((0, 1 - charmotion.smoothstep(at, 0, lead)))
    if end:
        weights.append((-1, charmotion.smoothstep(at, clip.length - tail, clip.length)))
    q, t = clip.q.copy(), clip.t.copy()
    feet = [target.index[f"DEF-foot.{s}"] for s in "LR"]
    pos, rot = target.fk(clip.q, clip.t)
    goal, turn = pos[:, feet].copy(), rot[:, feet].copy()
    pose_pos, pose_rot = target.fk(pose.q[:1], pose.t[:1])
    one = np.array([0.0, 0, 0, 1])
    for i, w in weights:
        def share(old, new):
            gap = g.qmul(g.qinv(old), new)
            gap = np.where(gap[..., 3:] < 0, -gap, gap)
            return np.stack([g.qslerp(np.broadcast_to(one, gap.shape), gap, np.full(len(gap), x)) for x in w])
        q = g.qmul(q, share(clip.q[i], pose.q[0]))
        t += (pose.t[0] - clip.t[i]) * w[:, None, None]
        goal += (pose_pos[0, feet] - pos[i, feet]) * w[:, None, None]
        turn = g.qmul(turn, share(rot[i, feet], pose_rot[0, feet]))
    for k, side in enumerate("LR"):
        q = charmotion.solve_leg(target, q, t, side, goal[:, k], turn[:, k])
    return g.Clip(clip.name, clip.fps, g.qcontinuous(g.qnorm(q)), t, clip.bones, clip.loop)


def build(rig, names=None, idle=None):
    """(glTF skeleton, its charlib Rig, [clips], [motion.Clip]).

    idle = a clip on the same rig whose first pose replaces our own idle as the start and end of the one-shots."""
    skeleton = rig_cache.skeleton_gltf(rig)
    target = g.Rig.from_gltf(skeleton)
    anchor = None
    if idle is not None:
        D, P = rig_cache.from_clip(rig, idle)
        anchor = rig.channels(dict(zip(rig.names, D[0])), dict(zip(rig.names, P[0])))
    made = [c for n, c in motion.make_clips(rig, anchor).items() if names is None or n in names]
    clips = []
    for c in made:
        s = motion.sample(rig, c)
        clips.append(rig_cache.to_clip(rig, target, c.name, s["D"], s["P"], motion.FPS, c.loop))
    if idle is not None:
        easing = {name: how for name, *how in ONE_SHOTS}
        clips = [ease_to(target, c, idle, *easing[c.name]) if c.name in easing else c for c in clips]
    return skeleton, target, clips, made


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rig", type=Path, default=rig_cache.DEFAULT_RIG)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rig = rig_cache.load_rig(a.rig)
    skeleton, _, clips, made = build(rig)
    for clip in clips:
        g.write_clip(skeleton, clip)
    size = skeleton.save(a.out / "clips_codegen.glb")
    rows = {c.name: dict(length_s=round(c.length, 4), loop=c.loop, markers=c.markers,
                         **({"ground_speed_mps": round(c.speed * rig.scale, 3)} if c.speed else {})) for c in made}
    (a.out / "clips_codegen.json").write_text(json.dumps(rows, indent=1) + "\n")
    print(f"{a.out / 'clips_codegen.glb'}: {size / 1024:.0f} KB,", ", ".join(f"{c.name} {c.length:.3f}" for c in clips))


if __name__ == "__main__":
    main()
