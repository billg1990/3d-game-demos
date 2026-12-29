"""Blade-versus-body check: distance between the stand-in blade and capsules around the limbs and torso (cm, < 0 = cuts in).

  python clearance.py attack_1 [attack_2 ...]
"""
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motion
import rig_cache
import rigpose

CAPS = [("thigh.L", "DEF-thigh.L", "DEF-shin.L", .078), ("shin.L", "DEF-shin.L", "DEF-foot.L", .055),
        ("thigh.R", "DEF-thigh.R", "DEF-shin.R", .078), ("shin.R", "DEF-shin.R", "DEF-foot.R", .055),
        ("belly", "DEF-hips", "DEF-spine.003", .125), ("chest", "DEF-spine.003", "DEF-neck", .15), ("head", "DEF-head", None, .11),
        ("uarm.L", "DEF-upper_arm.L", "DEF-forearm.L", .055), ("farm.L", "DEF-forearm.L", "DEF-hand.L", .045)]


def seg_dist(p, a, b):
    ab = b - a
    t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(p - (a + t[:, None] * ab), axis=1)


def clearance(rig, D, P):
    ix = {n: i for i, n in enumerate(rig.names)}
    h = ix["DEF-hand.R"]
    o = P[h] + D[h] @ rigpose.GRIP_OFFSET
    s = np.linspace(.08, .80, 40)[:, None]
    blade = o + s * (D[h] @ rigpose.BLADE_REST)
    out = {"ground": float(blade[:, 2].min() * 100)}
    for n, a, b, r in CAPS:
        A = P[ix[a]]
        B = P[ix[b]] if b else A + D[ix[a]] @ np.array([0, -.02, .15])
        out[n] = float((seg_dist(blade, A, B).min() - r) * 100)
    g = np.array([o])
    out["fist-body"] = float(min(seg_dist(g, P[ix[a]], P[ix[b]]).min() - r for n, a, b, r in CAPS[:6]) * 100)
    return out


if __name__ == "__main__":
    rig, _ = rig_cache.load_rig()
    for n in sys.argv[1:] or list(motion.CLIPS):
        s = motion.sample(rig, motion.CLIPS[n])
        rows = [clearance(rig, d, p) for d, p in zip(s["D"], s["P"])]
        worst = {k: (round(min(r[k] for r in rows), 1), int(np.argmin([r[k] for r in rows]))) for k in rows[0]}
        print(n, "min clearance cm (frame):", {k: v for k, v in worst.items() if v[0] < 4})
        for i, r in enumerate(rows):
            bad = {k: round(v, 1) for k, v in r.items() if v < 0}
            if bad:
                print("   frame", i, bad)
