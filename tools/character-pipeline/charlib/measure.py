"""Numbers about clips: loop wrap error, ground speed, foot slide, sword clearance.

    python -m charlib.measure warrior.glb [clip ...]      (from tools/character-pipeline)
"""

import argparse
import json

import numpy as np

from . import gltf_io as g
from . import rigdef

BLADE = (0.07, 0.83)  # start and tip of the blade on weapon_r's +Y axis, metres
# body volumes for the sword clearance: (bone, end bone, radius)
CAPSULES = [("DEF-spine.001", "DEF-neck", .15), ("DEF-neck", "DEF-head", .06),
            ("DEF-thigh.L", "DEF-shin.L", .085), ("DEF-shin.L", "DEF-foot.L", .06),
            ("DEF-thigh.R", "DEF-shin.R", .085), ("DEF-shin.R", "DEF-foot.R", .06),
            ("DEF-upper_arm.L", "DEF-forearm.L", .055), ("DEF-forearm.L", "DEF-hand.L", .045)]


def loop_error(rig, clip):
    """Largest joint jump between last and first key, next to the ordinary step (cm, degrees)."""
    pos, _ = rig.fk(clip.q, clip.t)
    step = np.linalg.norm(np.diff(pos, axis=0), axis=2)
    return {"wrap_cm": float(100 * np.linalg.norm(pos[-1] - pos[0], axis=1).max()),
            "wrap_deg": float(g.qangle(clip.q[-1], clip.q[0]).max()),
            "median_step_cm": float(100 * np.median(step.max(axis=1))),
            # speed change across the seam compared with the largest one inside the clip
            "seam_accel_ratio": float(np.linalg.norm((pos[1] - pos[0]) - (pos[-1] - pos[-2]), axis=1).max()
                                      / max(1e-9, np.linalg.norm(np.diff(pos, 2, axis=0), axis=2).max()))}


def foot_points(rig, clip):
    """Three sole points per foot, (F, 2, 3 points, xyz): heel, ball, toe tip."""
    rest_p, rest_q = rig.rest_global()
    pos, rot = rig.fk(clip.q, clip.t)
    out = np.empty((len(clip), 2, 3, 3))
    for s, side in enumerate("LR"):
        foot, toe = rig.index[f"DEF-foot.{side}"], rig.index[f"DEF-toe.{side}"]
        x = rest_p[foot][0]
        spots = [(foot, (x, 0, rest_p[foot][2] - .045)), (foot, (x, 0, rest_p[toe][2])),
                 (toe, (x, 0, rest_p[toe][2] + .11))]
        for k, (joint, spot) in enumerate(spots):
            local = g.qrot(g.qinv(rest_q[joint]), np.array(spot) - rest_p[joint])
            out[:, s, k] = pos[:, joint] + g.qrot(rot[:, joint], np.broadcast_to(local, (len(clip), 3)))
    return out


def ground_speed(rig, clip, height=0.012):
    """Speed at which the planted foot does not slide, and the slide that remains.

    Per frame step the support point is the lowest heel or ball point, if lower than
    `height` (the toe tip is ignored: it rolls over at push-off).  Speed = median backward
    speed of the support point; slide = what is left when the character travels that fast."""
    p = foot_points(rig, clip)[:, :, :2].reshape(len(clip), 4, 3)
    middle, v = (p[1:] + p[:-1]) / 2, np.diff(p, axis=0) * clip.fps
    low = middle[..., 1].argmin(axis=1)
    rows = np.arange(len(low))
    planted = middle[rows, low, 1] < height
    v = v[rows, low][planted]
    speed = float(np.median(-v[:, 2]))
    slide = np.hypot(-v[:, 2] - speed, v[:, 0])
    return {"speed_mps": speed, "slide_mps_median": float(np.median(slide)),
            "slide_mps_p90": float(np.percentile(slide, 90)), "planted_share": float(planted.mean()),
            "sole_min_cm": float(100 * p[..., 1].min())}


def blade(rig, clip):
    """Blade start and tip per frame plus the leading-edge direction (weapon_r, or where it belongs)."""
    pos, rot = rig.fk(clip.q, clip.t)
    w = rig.index.get(rigdef.WEAPON)
    if w is not None:
        base, q = pos[:, w], rot[:, w]
    else:
        h = rig.index[rigdef.HAND]
        base = pos[:, h] + g.qrot(rot[:, h], np.broadcast_to(np.array(rigdef.GRIP_POINT), (len(clip), 3)))
        q = g.qmul(rot[:, h], np.broadcast_to(rigdef.weapon_rotation(), (len(clip), 4)))
    y = g.qrot(q, np.broadcast_to([0., 1, 0], (len(clip), 3)))
    x = g.qrot(q, np.broadcast_to([1., 0, 0], (len(clip), 3)))
    return base + y * BLADE[0], base + y * BLADE[1], x


def sword_clearance(rig, clip):
    """Smallest gap blade-to-body and blade-to-ground (cm; negative = cuts through)."""
    pos, _ = rig.fk(clip.q, clip.t)
    start, tip, _ = blade(rig, clip)
    along = np.linspace(0, 1, 24)[None, :, None]
    edge = start[:, None] * (1 - along) + tip[:, None] * along  # F, S, 3
    worst = {}
    for a, b, radius in CAPSULES:
        p, q = pos[:, rig.index[a]][:, None], pos[:, rig.index[b]][:, None]
        d = q - p
        s = np.clip(np.sum((edge - p) * d, -1, keepdims=True) / np.sum(d * d, -1, keepdims=True), 0, 1)
        gap = np.linalg.norm(edge - (p + s * d), axis=-1) - radius
        worst[a] = (float(100 * gap.min()), int(gap.min(axis=1).argmin()))
    head = pos[:, rig.index["DEF-head"]][:, None] + np.array([0, .12, .02])
    gap = np.linalg.norm(edge - head, axis=-1) - .13
    worst["head"] = (float(100 * gap.min()), int(gap.min(axis=1).argmin()))
    part = min(worst, key=lambda k: worst[k][0])
    return {"body_cm": worst[part][0], "body_part": part, "at_s": worst[part][1] / clip.fps,
            "ground_cm": float(100 * min(start[:, 1].min(), tip[:, 1].min()))}


def swing(rig, clip):
    """Per frame: tip speed (m/s), tip position, cosine between tip velocity and the +X edge."""
    _, tip, edge = blade(rig, clip)
    v = np.gradient(tip, 1 / clip.fps, axis=0)
    speed = np.linalg.norm(v, axis=1)
    return speed, tip, np.sum(v * edge, 1) / np.maximum(speed, 1e-6)


def report(path, names=None, loops=("idle", "walk", "run", "fall", "sprint", "sword_idle")):
    gltf = g.Gltf.load(path)
    rig = g.Rig.from_gltf(gltf)
    out = {}
    for name in names or g.clip_names(gltf):
        clip = g.read_clip(gltf, name, rig)
        row = {"length_s": round(clip.length, 4), "fps": clip.fps, "keys": len(clip)}
        if name in loops:
            row.update(loop_error(rig, clip))
        if name in ("walk", "run", "sprint"):
            row.update(ground_speed(rig, clip))
        else:
            row["sole_min_cm"] = float(100 * foot_points(rig, clip)[..., 1].min())
        if rigdef.HAND in rig.index:
            row["sword"] = sword_clearance(rig, clip)
        out[name] = row
    return out


def _round(x):
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    return round(x, 3) if isinstance(x, float) else x


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("glb")
    parser.add_argument("clips", nargs="*")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    rows = _round(report(args.glb, args.clips))
    if args.json:
        print(json.dumps(rows, indent=1))
    else:
        for name, row in rows.items():
            print(name)
            print("   " + "  ".join(f"{k}={v}" for k, v in row.items()))


if __name__ == "__main__":
    main()
