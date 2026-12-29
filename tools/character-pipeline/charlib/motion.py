"""Clip editing on plain arrays: resampling, loop closing, time warps, blends, foot IK."""

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator

from . import gltf_io as g


def smoothstep(x, low=0.0, high=1.0):
    x = np.clip((np.asarray(x, float) - low) / (high - low), 0.0, 1.0)
    return x * x * (3 - 2 * x)


def sample(clip, at, period=None, times=None):
    """Poses at arbitrary times (seconds) as (q, t).

    One-shots use shape-preserving (PCHIP) interpolation, which never overshoots a fast swing.
    With `period` the clip repeats, its last key is joined to its first key at t = period, and
    a C2 cubic spline is used: re-sampling the run from 24 to 30 fps this way leaves half the
    foot slide that PCHIP does (0.29 against 0.55 m/s)."""
    at = np.asarray(at, float)
    times = np.arange(len(clip)) / clip.fps if times is None else np.asarray(times, float)
    q, t = clip.q, clip.t
    if period is not None:
        keep = times < period - 1e-4
        times, q, t = times[keep], q[keep], t[keep]
        times = np.concatenate([times - period, times, times + period])
        q, t = np.concatenate([q] * 3), np.concatenate([t] * 3)
        at = np.mod(at, period)
    else:
        at = np.clip(at, times[0], times[-1])
    if len(times) == 1:
        return np.repeat(q, len(at), 0), np.repeat(t, len(at), 0)
    curve = PchipInterpolator if period is None else CubicSpline
    return g.qnorm(curve(times, g.qcontinuous(q))(at)), curve(times, t)(at)


def close_loop(clip, tail=0.4):
    """Spread the small difference between last and first key over the last `tail` of the clip."""
    out = clip.copy()
    w = smoothstep(np.linspace(0, 1, len(clip)), 1 - tail, 1)
    gap = g.qmul(g.qinv(clip.q[-1]), clip.q[0])
    gap = np.where(gap[:, 3:] < 0, -gap, gap)
    ident = np.broadcast_to([0.0, 0, 0, 1], gap.shape)
    for i in np.where(w > 0)[0]:
        out.q[i] = g.qmul(clip.q[i], g.qslerp(ident, gap, np.full(len(gap), w[i])))
        out.t[i] = clip.t[i] + (clip.t[0] - clip.t[-1]) * w[i]
    return out


def resample(clip, name, fps, length=None, loop=False):
    """Uniform keys at `fps`.  For loops `length` is the true period; the last key repeats the first."""
    length = clip.length if length is None else length
    count = int(round(length * fps))
    if abs(count / fps - length) > 1e-6:
        raise ValueError(f"{name}: {length} s is not a whole number of frames at {fps} fps")
    if loop and clip.length > length - 1e-4:
        clip = close_loop(clip)
    q, t = sample(clip, np.arange(count + 1) / fps, period=length if loop else None)
    if loop:
        q[-1], t[-1] = q[0], t[0]
    return g.Clip(name, fps, g.qcontinuous(q), t, clip.bones, loop)


def warp(clip, name, fps, keys):
    """Retimed copy.  `keys` = [(output second, source second), ...], monotone, smooth in between."""
    out, src = np.array(keys, float).T
    at = np.arange(int(round(out[-1] * fps)) + 1) / fps
    q, t = sample(clip, PchipInterpolator(out, src)(at))
    return g.Clip(name, fps, g.qcontinuous(q), t, clip.bones, False)


def rotate_bones(clip, offsets):
    """Post-multiply a constant local rotation: {bone: (axis, degrees)}."""
    out = clip.copy()
    for bone, (axis, degrees) in offsets.items():
        j = out.bones.index(bone)
        out.q[:, j] = g.qmul(out.q[:, j], np.broadcast_to(g.qaxis(axis, degrees), (len(out), 4)))
    return out


def set_pose(clip, bones, q):
    """Overwrite the local rotations of `bones` in every frame with one pose (J, 4)."""
    out = clip.copy()
    for bone in bones:
        out.q[:, out.bones.index(bone)] = q[clip.bones.index(bone)]
    return out


def solve_leg(rig, q, t, side, ankle, foot_rot):
    """Two-bone IK: turn thigh and shin so that the ankle reaches `ankle` (F, 3); keep the
    knee's bending plane; give the foot the global rotation `foot_rot` (F, 4)."""
    thigh, shin, foot = (rig.index[f"DEF-{b}.{side}"] for b in ("thigh", "shin", "foot"))
    pos, rot = rig.fk(q, t)
    hip, knee, old = pos[:, thigh], pos[:, shin], pos[:, foot]
    la, lb = np.linalg.norm(knee - hip, axis=1), np.linalg.norm(old - knee, axis=1)
    reach = ankle - hip
    dist = np.clip(np.linalg.norm(reach, axis=1), np.abs(la - lb) + 1e-4, la + lb - 1e-4)
    # bend the knee to the needed length, about the knee's present hinge axis
    a, b = hip - knee, old - knee
    hinge = np.cross(a, b)
    size = np.linalg.norm(hinge, axis=1, keepdims=True)
    fallback = g.qrot(rot[:, thigh], np.broadcast_to([1.0, 0, 0], hinge.shape))
    hinge = np.where(size > 1e-6, hinge / np.maximum(size, 1e-9), fallback)
    now = np.arccos(np.clip(np.sum(a * b, 1) / (la * lb), -1, 1))
    want = np.arccos(np.clip((la ** 2 + lb ** 2 - dist ** 2) / (2 * la * lb), -1, 1))
    half = (want - now) / 2
    bend = np.concatenate([hinge * np.sin(half)[:, None], np.cos(half)[:, None]], axis=1)
    shin_rot = g.qmul(bend, rot[:, shin])
    new = knee + g.qrot(bend, b)
    # swing the whole leg from the old ankle direction to the target
    u, v = new - hip, reach
    u, v = u / np.linalg.norm(u, axis=1, keepdims=True), v / np.linalg.norm(v, axis=1, keepdims=True)
    swing = g.qnorm(np.concatenate([np.cross(u, v), 1 + np.sum(u * v, 1, keepdims=True)], axis=1))
    thigh_rot, shin_rot = g.qmul(swing, rot[:, thigh]), g.qmul(swing, shin_rot)
    q = q.copy()
    q[:, thigh] = g.qmul(g.qinv(rot[:, rig.parents[thigh]]), thigh_rot)
    q[:, shin] = g.qmul(g.qinv(thigh_rot), shin_rot)
    q[:, foot] = g.qmul(g.qinv(shin_rot), foot_rot)
    return q


def mix(rig, a, b, weight, feet=True):
    """Blend two pose tracks (q, t).  `weight` (F,) is the share of b.

    Joint rotations are slerped; with `feet` the ankles then follow the straight blend of both
    tracks' ankle positions, so feet that stand on the ground in both stay on the ground."""
    (qa, ta), (qb, tb) = a, b
    frames = len(weight)
    qa, qb = (np.broadcast_to(x, (frames,) + x.shape[1:]) for x in (qa, qb))
    ta, tb = (np.broadcast_to(x, (frames,) + x.shape[1:]) for x in (ta, tb))
    w = np.asarray(weight, float)
    q = g.qslerp(qa, qb, w[:, None])
    t = ta + (tb - ta) * w[:, None, None]
    if feet:
        pa, ra = rig.fk(qa, ta)
        pb, rb = rig.fk(qb, tb)
        for side in "LR":
            f = rig.index[f"DEF-foot.{side}"]
            q = solve_leg(rig, q, t, side, pa[:, f] + (pb[:, f] - pa[:, f]) * w[:, None],
                          g.qslerp(ra[:, f], rb[:, f], w))
    return g.qnorm(q), t
