"""Does the sword cut the armour, the legs or the ground, is the wrist plausible, can the camera see the blade?

  python clearance.py CHARACTER.glb [clip ...] [--clips CLIPS.glb] [--frames]

Per clip, over all frames: the smallest distance (cm) from any point of the sword to the character's real mesh surface,
split into legs with skirt / torso / head / left arm, and to the ground; the distance from the sword fist to the thigh and
skirt; the range of forearm twist and wrist angles (degrees from rest); and how much of the blade the game camera sees.
Distances are taken to mesh vertices about 1 cm apart, so read them as +-0.5 cm; near 0 means the sword cuts through.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from charlib import gltf_io as g  # noqa: E402
import preview  # noqa: E402

PARTS = {"legs": ("thigh", "shin", "foot", "toe", "hips"), "torso": ("spine", "shoulder", "neck"), "head": ("head",),
         "arm.L": ("upper_arm.L", "forearm.L", "hand.L", "f_", "thumb")}


def groups(figure):
    """{part: vertex indices}, by the bone that moves each vertex most; the sword arm is left out."""
    names = np.array(figure.rig.names)[figure.bone[np.arange(len(figure.v)), figure.weight.argmax(1)]]
    arm = np.array([n.endswith(".R") and any(w in n for w in ("arm", "hand", "f_", "thumb", "shoulder")) for n in names])
    out = {k: np.where(~arm & [any(w in n for w in words) for n in names])[0] for k, words in PARTS.items()}
    out["fist"] = np.where([n.endswith(".R") and any(w in n for w in ("hand", "f_", "thumb")) for n in names])[0]
    return out


def arm_angles(rig, rot):
    """Per frame, right arm, degrees: forearm twist against the upper arm and wrist bend (extension +, ulnar +)."""
    rest = rig.rest_global()[1]
    turn = {b: g.qto_matrix(g.qmul(rot[:, rig.index[f"DEF-{b}.R"]], np.broadcast_to(g.qinv(rest[rig.index[f"DEF-{b}.R"]]), (len(rot), 4))))
            for b in ("upper_arm", "forearm", "hand")}
    p = rig.rest_global()[0]
    axis = p[rig.index["DEF-hand.R"]] - p[rig.index["DEF-forearm.R"]]
    axis /= np.linalg.norm(axis)
    elbow = np.einsum("nji,njk->nik", turn["upper_arm"], turn["forearm"])
    q = g.qfrom_matrix(elbow)
    twist = np.degrees(np.unwrap(2 * np.arctan2(q[:, :3] @ axis, q[:, 3]), period=2 * np.pi))
    twist -= 360 * np.round(np.median(twist) / 360)
    # forearm direction seen from the hand; rest axes of the T-pose: palm down, thumb forward (+Z)
    d = np.einsum("nji,njk,k->ni", turn["hand"], turn["forearm"], axis)
    return twist, np.degrees(np.arcsin(np.clip(-d[:, 1], -1, 1))), np.degrees(np.arctan2(d[:, 2], d @ axis))


def measure(figure, rig, clip, view=True):
    pos, rot = figure.pose(rig, clip)
    part = groups(figure)
    blade = figure.sword[0]
    k = figure.rig.index["weapon_r"]
    rows = []
    for f in range(len(pos)):
        v = figure.skin(pos[f], rot[f])
        s = blade @ g.qto_matrix(rot[f, k]).T + pos[f, k]
        row = {n: 100 * float(cKDTree(v[part[n]]).query(s)[0].min()) for n in PARTS}
        row["ground"] = 100 * float(s[:, 1].min())
        row["fist-legs"] = 100 * float(cKDTree(v[part["legs"]]).query(v[part["fist"]])[0].min())
        if view:
            row.update(preview.blade_view(figure, pos[f], rot[f]))
        rows.append(row)
    out = {n: np.array([r[n] for r in rows]) for n in rows[0]}
    out["twist"], out["extension"], out["ulnar"] = arm_angles(figure.rig, rot)
    return out


def line(name, m, near=("legs", "torso", "head", "arm.L", "ground", "fist-legs")):
    text = f"{name:<11}" + "".join(f" {n} {m[n].min():5.1f} (f{int(m[n].argmin()):02d})" for n in near)
    text += "".join(f"  {n} {m[n].min():.0f}..{m[n].max():.0f}" for n in ("twist", "extension", "ulnar"))
    if "outside" in m:
        text += f"  blade outside outline: mean {m['outside'].mean():.0%}, frames above half {np.mean(m['outside'] >= .5):.0%}; flat {m['flat'].mean():.2f}"
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("character")
    ap.add_argument("names", nargs="*")
    ap.add_argument("--clips")
    ap.add_argument("--sword", default=str(preview.SWORD))
    ap.add_argument("--frames", action="store_true", help="also print every frame")
    a = ap.parse_args()
    figure = preview.Figure(a.character, a.sword)
    rig, clips = preview.load_clips(a.clips or a.character)
    for name in a.names or clips:
        m = measure(figure, rig, clips[name])
        print(line(name, m))
        if a.frames:
            for f in range(len(m["legs"])):
                print(f"   {f:3d} {f / clips[name].fps:.3f} " + " ".join(f"{n} {v[f]:.2f}" if n in ("outside", "seen", "length", "flat")
                                                                         else f"{n} {v[f]:.0f}" for n, v in m.items()))


if __name__ == "__main__":
    main()
