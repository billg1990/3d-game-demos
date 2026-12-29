"""Do armour parts run into each other? Poses the knight's parts with every frame of every clip and measures the gaps.

usage: part_clearance.py <assembled character.glb> [--rig rigs/canonical_ual.json] [--only walk,run] [--json out.json]
The clips and the skeleton come from the assembled file (assemble_character.py); the parts, with their names and weights, from
knight_design.py. A gap is the distance of a vertex of A from the surface of B, along B's normal: negative = A has passed
through B. Vertices only, so a sharp corner can be up to about 5 mm worse than the number. No Blender needed, a few seconds.
"""
import argparse
import json
import pathlib
import sys

import numpy as np
from scipy.spatial import cKDTree

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import gridparts as gp  # noqa: E402
from charlib import gltf_io as g  # noqa: E402

FIST = ("palm", "index", "middle", "ring", "pinky", "thumb", "hand_plate")
HELM = ("skull", "nape", "visor", "brow", "visor_pivot")
SHOULDER = ("pauldron_cap", "pauldron_lame_0", "pauldron_lame_1", "pauldron_lame_2")
# (label, parts A, side of A, parts B, side of B, +1: A belongs outside B, -1: A belongs inside B)
PAIRS = [(f"{n} fist outside {b}", FIST, s, (b,), s, 1) for n, s in (("right", "R"), ("left", "L")) for b in ("tasset", "skirt_front", "skirt_side", "cuisse")]
PAIRS += [(f"{n} cuff outside tasset", ("vambrace",), s, ("tasset",), s, 1) for n, s in (("right", "R"), ("left", "L"))]
PAIRS += [(f"helm outside {n} pauldron", HELM, None, SHOULDER, s, 1) for n, s in (("right", "R"), ("left", "L"))]
PAIRS += [("left leg outside right leg", ("greave", "sabaton", "poleyn", "poleyn_fan", "cuisse"), "L", ("greave", "sabaton", "poleyn", "cuisse"), "R", 1)]
PAIRS += [(f"cuisse under {b}", ("cuisse",), "L", (b,), "L", -1) for b in ("skirt_front", "skirt_back", "skirt_side", "tasset")]
PAIRS += [("skirt under tasset", ("skirt_front",), "L", ("tasset",), "L", -1)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("glb")
    ap.add_argument("--rig", type=pathlib.Path, default=gp.RIGS / "canonical_ual.json")
    ap.add_argument("--only")
    ap.add_argument("--json", type=pathlib.Path)
    a = ap.parse_args()
    gp.use_rig(a.rig)
    import knight_design as kd
    model = g.Gltf.load(a.glb)
    rig = g.Rig.from_gltf(model)
    rest_p, rest_q = rig.rest_global()
    head = np.array([gp.RIG_HEAD[n] for n in gp.RIG_HEAD]) @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
    off = np.abs(head - np.array([rest_p[rig.index[n]] for n in gp.RIG_HEAD])).max()
    if off > 0.001:
        raise SystemExit(f"the character is not built on {a.rig.name}: a joint is {off * 100:.1f} cm away")
    to_gltf = lambda P: np.stack([P[..., 0], P[..., 2], -P[..., 1]], -1)
    by_name = {p.name: p for p in kd.parts}
    want = {(n, s if by_name[n].mirror else None) for _, A, sa, B, sb, _ in PAIRS for names, s in ((A, sa), (B, sb)) for n in names}
    cache = {}
    for n, s in want:
        p = by_name[n]
        P, ed, W = p.P, p.rimflag == 0, p.W
        N = gp.grid_normals(P, p.closed) * (-1 if p.flip else 1)
        if s == "R":
            swap = lambda b: b[:-2] + (".R" if b.endswith(".L") else ".L") if b[-2:] in (".L", ".R") else b
            P, N, W = P * [-1, 1, 1], N * [-1, 1, 1], {swap(b): w for b, w in W.items()}
        cache[n, s] = to_gltf(P[ed]), to_gltf(N[ed]), [(rig.index[b], w[ed]) for b, w in W.items()]
    names = [c for c in g.clip_names(model) if not a.only or c in a.only.split(",")]
    result = {}
    for clip_name in names:
        clip = g.read_clip(model, clip_name, rig)
        pos, rot = rig.fk(clip.q, clip.t)
        worst = {}
        for f in range(len(clip)):
            turn = np.array([g.qto_matrix(g.qmul(rot[f, j], g.qinv(rest_q[j]))) for j in range(len(rig.names))])
            posed = {}

            def pose(key):
                if key not in posed:
                    P, N, W = cache[key]
                    A = sum(w[:, None, None] * turn[j] for j, w in W)
                    t = sum(w[:, None] * (pos[f, j] - turn[j] @ rest_p[j]) for j, w in W)
                    n = np.einsum("nij,nj->ni", A, N)
                    posed[key] = np.einsum("nij,nj->ni", A, P) + t, n / np.linalg.norm(n, axis=1, keepdims=True)
                return posed[key]
            for label, A, sa, B, sb, sign in PAIRS:
                pa = np.concatenate([pose((n, sa if by_name[n].mirror else None))[0] for n in A])
                qb = [pose((n, sb if by_name[n].mirror else None)) for n in B]
                pb, nb = np.concatenate([q[0] for q in qb]), np.concatenate([q[1] for q in qb])
                d, i = cKDTree(pb).query(pa)
                v = pa - pb[i]
                s = np.sum(v * nb[i], 1)
                side = np.sqrt(np.maximum(d ** 2 - s ** 2, 0))
                gap = np.where((side < 0.016) & (s * sign > -0.10), s * sign, np.where((s * sign > 0) | (side > 0.03), d, 9.0))
                m = float(gap.min())
                if label not in worst or m < worst[label][0]:
                    worst[label] = (m, f / clip.fps)
        result[clip_name] = {k: {"gap_cm": round(v * 100, 1), "at_s": round(t, 2)} for k, (v, t) in worst.items()}
    print("smallest gap in cm (negative = through)".ljust(40) + " ".join(n[:9].rjust(10) for n in names))
    for label, *_ in PAIRS:
        print(label.ljust(40) + " ".join(f"{result[n][label]['gap_cm']:10.1f}" for n in names))
    if a.json:
        a.json.write_text(json.dumps(result, indent=1) + "\n")


main()
