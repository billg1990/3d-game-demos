"""Stage 1: a parametric human from MPFB2, morphed, then moved onto the canonical UAL skeleton (T-pose).

Everything after `mpfb_human()` is plain numpy, so the rest of the pipeline does not depend on MPFB.
"""
import importlib, os, sys
import numpy as np
import bpy
from mathutils import Matrix, Vector, Quaternion

# ---------------------------------------------------------------- recipe (every slider value is recorded here)
MACRO = dict(gender=1.0, age=0.56, muscle=0.80, weight=0.56, height=0.62, proportions=0.80,
             african=0.0, asian=0.0, caucasian=1.0)
# <folder>/<target name>: weight.  "l-"/"r-" twins are written once with "*-".
TARGETS = {
    "torso/torso-vshape-incr": 0.45,
    "torso/measure-shoulder-dist-incr": 0.35,
    "neck/neck-scale-horiz-incr": 0.35,
    "arms/*-lowerarm-muscle-incr": 0.35,
    # face: strong, readable from 4 m, slightly heroic
    "head/head-square": 0.45,
    "head/head-angle-in": 0.15,
    "chin/chin-width-incr": 0.35,
    "chin/chin-prominent-incr": 0.35,
    "chin/chin-bones-incr": 0.40,
    "nose/nose-hump-incr": 0.35,
    "nose/nose-scale-vert-incr": 0.25,
    "nose/nose-scale-depth-incr": 0.20,
    "cheek/*-cheek-bones-incr": 0.55,
    "cheek/*-cheek-inner-decr": 0.35,
    "eyebrows/eyebrows-trans-forward": 0.70,
    "eyebrows/eyebrows-trans-down": 0.35,
    "eyebrows/eyebrows-angle-down": 0.45,
    "eyes/*-eye-scale-incr": 0.45,
    "mouth/mouth-scale-horiz-incr": 0.15,
}
HEAD_SCALE = 1.09     # stylisation: a slightly larger head and hands read better from the game camera
HAND_SCALE = 1.10
TORSO_DY = 0.045      # chest shift in depth: the canonical shoulder joints sit 8.6 cm further back than MakeHuman's
HEAD_DY = -0.010      # head shift in depth relative to the chest

GE2CAN = {"Root": "root", "pelvis": "DEF-hips", "spine_01": "DEF-spine.001", "spine_02": "DEF-spine.002",
          "spine_03": "DEF-spine.003", "neck_01": "DEF-neck", "head": "DEF-head"}
for s, S in (("l", "L"), ("r", "R")):
    GE2CAN.update({f"clavicle_{s}": f"DEF-shoulder.{S}", f"upperarm_{s}": f"DEF-upper_arm.{S}",
                   f"lowerarm_{s}": f"DEF-forearm.{S}", f"hand_{s}": f"DEF-hand.{S}",
                   f"thigh_{s}": f"DEF-thigh.{S}", f"calf_{s}": f"DEF-shin.{S}",
                   f"foot_{s}": f"DEF-foot.{S}", f"ball_{s}": f"DEF-toe.{S}"})
    for i in (1, 2, 3):
        GE2CAN[f"thumb_0{i}_{s}"] = f"DEF-thumb.0{i}.{S}"
        for f in ("index", "middle", "ring", "pinky"):
            GE2CAN[f"{f}_0{i}_{s}"] = f"DEF-f_{f}.0{i}.{S}"


def _dyn(suffix, key):
    for m in list(sys.modules):
        if m.endswith(suffix):
            return getattr(importlib.import_module(m), key)
    raise ImportError(suffix)


def mpfb_human():
    """Run MPFB and return plain arrays: verts, faces, uvs, weights, group membership, bone table."""
    import addon_utils
    addon_utils.enable("bl_ext.user_default.mpfb", default_set=True, persistent=True)
    HumanService = _dyn("mpfb.services.humanservice", "HumanService")
    TargetService = _dyn("mpfb.services.targetservice", "TargetService")
    LocationService = _dyn("mpfb.services.locationservice", "LocationService")
    HOP = _dyn("mpfb.entities.objectproperties", "HumanObjectProperties")
    bm = HumanService.create_human()
    for k, v in MACRO.items():
        HOP.set_value(k, v, entity_reference=bm)
    TargetService.reapply_macro_details(bm)
    root = LocationService.get_mpfb_data("targets")
    for name, w in TARGETS.items():
        folder, t = name.split("/")
        for n in ([t.replace("*-", "l-"), t.replace("*-", "r-")] if "*" in t else [t]):
            p = os.path.join(root, folder, n + ".target.gz")
            assert os.path.exists(p), p
            TargetService.load_target(bm, p, weight=w)
    rig = HumanService.add_builtin_rig(bm, "game_engine")
    me = bm.data
    n = len(me.vertices)
    # evaluated shape-key mix (no modifiers)
    base = np.zeros(n * 3); me.shape_keys.reference_key.data.foreach_get("co", base)
    co = base.copy()
    for k in me.shape_keys.key_blocks:
        if k == me.shape_keys.reference_key or k.mute:
            continue
        d = np.zeros(n * 3); k.data.foreach_get("co", d)
        r = np.zeros(n * 3); k.relative_key.data.foreach_get("co", r)
        co += k.value * (d - r)
    co = co.reshape(-1, 3)
    M = np.array(bm.matrix_world); co = co @ M[:3, :3].T + M[:3, 3]
    faces = [tuple(p.vertices) for p in me.polygons]
    luv = np.zeros(len(me.loops) * 2); me.uv_layers[0].data.foreach_get("uv", luv); luv = luv.reshape(-1, 2)
    uvs = [luv[list(p.loop_indices)] for p in me.polygons]
    names = [g.name for g in bm.vertex_groups]
    W = {nm: np.zeros(n) for nm in names}
    for v in me.vertices:
        for g in v.groups:
            W[names[g.group]][v.index] = g.weight
    RM = rig.matrix_world
    bones = {b.name: (np.array(RM @ b.head_local), np.array(RM @ b.tail_local), b.parent.name if b.parent else None)
             for b in rig.data.bones}
    for o in (bm, rig):
        bpy.data.objects.remove(o)
    return dict(co=co, faces=faces, uvs=uvs, W=W, bones=bones)


def canonical_bones(arm):
    return {b.name: (np.array(b.head_local), np.array(b.tail_local), b.parent.name if b.parent else None)
            for b in arm.data.bones}


def _rot(a, b):
    return np.array(Vector(a).rotation_difference(Vector(b)).to_matrix())


def _frame(x, up):
    x = x / np.linalg.norm(x); z = up - x * (up @ x); z /= np.linalg.norm(z)
    return np.stack([x, np.cross(z, x), z], 1)


def fit_to_canonical(H, can):
    """Linear-blend-skin the MPFB body from its A-pose onto the canonical joints.

    Per bone: a rotation (rest direction -> canonical direction), a stretch along the bone so the next joint lands
    exactly, and a translation joint -> joint.  Limb joints therefore coincide exactly; torso bones only translate
    (their directions differ by rig convention, not by anatomy)."""
    src = {GE2CAN[k]: v for k, v in H["bones"].items()}
    report = {}
    X = {}
    # hand frames from knuckles: x along the hand, z = back of the hand
    def handframe(B, S):
        w = B[f"DEF-hand.{S}"][0]; i = B[f"DEF-f_index.01.{S}"][0]; p = B[f"DEF-f_pinky.01.{S}"][0]
        m = B[f"DEF-f_middle.01.{S}"][0]
        side = i - p
        up = np.cross(side, m - w) * (1 if S == "R" else -1)
        return _frame(m - w, up)
    child = {"DEF-upper_arm": "DEF-forearm", "DEF-forearm": "DEF-hand", "DEF-thigh": "DEF-shin", "DEF-shin": "DEF-foot",
             "DEF-foot": "DEF-toe"}
    # The two rigs put spine/neck/head joints at different anatomical heights, so matching those would crush the chest.
    # Match only the anatomical landmarks: hip joints and shoulder joints; interpolate in between.
    hip_s, hip_c = src["DEF-thigh.L"][0], can["DEF-thigh.L"][0]
    sho_s, sho_c = src["DEF-upper_arm.L"][0], can["DEF-upper_arm.L"][0]
    for name, (h, t, par) in can.items():
        sh, st, _ = src[name]
        S = name[-1]
        R = np.eye(3); scale = 1.0; axis = None
        stem = name[:-2]
        th = h.copy()
        if stem in child:
            c = child[stem] + "." + S
            a, b = src[c][0] - sh, can[c][0] - h
            if stem == "DEF-foot":       # keep soles flat: rotate about z only
                a2, b2 = a.copy(), b.copy(); a2[2] = b2[2] = 0
                R = _rot(a2, b2); scale = 1.0
            else:
                R = _rot(a, b); scale = np.linalg.norm(b) / np.linalg.norm(a)
                axis = a / np.linalg.norm(a)
            report[name] = (np.linalg.norm(a), np.linalg.norm(b))
        elif stem == "DEF-toe":
            R = X[f"DEF-foot.{S}"][0]
        elif stem == "DEF-hand" or "DEF-f_" in stem or "thumb" in stem:
            F0, F1 = handframe(src, S), handframe(can, S)
            R = F1 @ F0.T
            if stem != "DEF-hand":
                last = stem.endswith("03")
                nxt = name.replace(".01.", ".02.") if ".01." in name else name.replace(".02.", ".03.")
                a = (st if last else src[nxt][0]) - sh
                b = (t if last else can[nxt][0]) - h
                R = _rot(R @ a, b) @ R
                report[name] = (np.linalg.norm(a), np.linalg.norm(b))
                if not last:
                    scale = np.linalg.norm(b) / np.linalg.norm(a); axis = a / np.linalg.norm(a)
        elif stem == "DEF-shoulder":
            th = sh + (can[f"DEF-upper_arm.{S}"][0] - src[f"DEF-upper_arm.{S}"][0])
        A = R.copy()
        if axis is not None and scale != 1.0:
            A = R @ (np.eye(3) + (scale - 1) * np.outer(axis, axis))
        if name in ("root", "DEF-hips", "DEF-spine.001", "DEF-spine.002", "DEF-spine.003", "DEF-neck", "DEF-head"):
            f = np.clip((sh[2] - hip_s[2]) / (sho_s[2] - hip_s[2]), 0, 1)
            th = sh + (1 - f) * np.array([0, hip_c[1] - hip_s[1], hip_c[2] - hip_s[2]]) \
                + f * np.array([0, TORSO_DY, sho_c[2] - sho_s[2]])
            if name in ("DEF-neck", "DEF-head"):
                th[1] += HEAD_DY * (0.5 if name == "DEF-neck" else 1.0)
        X[name] = (R, A, sh, th)
    co = H["co"]
    out = np.zeros_like(co); tot = np.zeros(len(co))
    inv = {v: k for k, v in GE2CAN.items()}
    W = {c: H["W"].get(inv[c], np.zeros(len(co))) for c in can if c in X}
    for name, (R, A, sh, th) in X.items():
        w = W[name]; m = w > 0
        p = (co[m] - sh) @ A.T + th
        out[m] += w[m, None] * p; tot[m] += w[m]
    m = tot > 1e-6
    out[m] /= tot[m, None]
    out[~m] = co[~m]
    WW = {k: np.where(m, v / np.where(m, tot, 1), 0) for k, v in W.items()}
    return out, WW, report, ~m


def scale_about(co, w, pivot, s):
    """Scale the region with weight field w around a joint (stylisation)."""
    return co + (co - pivot) * (s - 1) * w[:, None]


def finish_body(H, can):
    """Fit, restyle (head/hands), re-band the spine weights; returns co, W (canonical names), landmarks."""
    co, W, report, _ = fit_to_canonical(H, can)
    gw = H["W"]
    # spine: MPFB's bands sit at other heights than the canonical joints, so re-band by height
    chain = ["DEF-hips", "DEF-spine.001", "DEF-spine.002", "DEF-spine.003"]
    s = sum(W[c] for c in chain); z = co[:, 2]
    sm = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
    S = [np.ones_like(z)] + [sm(can[c][0][2] - 0.06, can[c][0][2] + 0.06, z) for c in chain[1:]] + [np.zeros_like(z)]
    for i, c in enumerate(chain):
        W[c] = s * (S[i] - S[i + 1])
    W["DEF-neck"] = W["DEF-neck"]
    co = scale_about(co, W["DEF-head"] + 0.5 * W["DEF-neck"], can["DEF-head"][0] + [0, 0, 0.0], HEAD_SCALE)
    for S_ in "LR":
        w = sum(W[k] for k in W if k.endswith(S_) and any(t in k for t in ("hand", "f_", "thumb")))
        co = scale_about(co, w, can[f"DEF-hand.{S_}"][0], HAND_SCALE)
    eye = {S_: co[gw[f"helper-{S_.lower()}-eye"] > 0].mean(0) for S_ in "LR"}
    face = (gw["body"] > 0) & (W["DEF-head"] > 0.8)
    f = co[face]; nose = f[np.argmin(f[:, 1])]
    ez = eye["L"][2]
    mid = f[np.abs(f[:, 0]) < 0.012]
    bz = ez + 0.024
    brow = mid[(np.abs(mid[:, 2] - bz) < 0.008) & (mid[:, 1] < 0)]; brow = brow[np.argmin(brow[:, 1])]
    chin = f[np.abs(f[:, 0]) < 0.01]; chin = chin[chin[:, 1] < nose[1] + 0.07]; chin = chin[np.argmin(chin[:, 2])]
    center = np.array([0, (f[:, 1].min() + 0.02 + f[:, 1].max()) / 2, ez + 0.012])
    lips = co[gw["lips"] > 0.5]
    lm = dict(center=center, nose=nose, brow=np.array([0, brow[1], bz]), eye=eye, chin=chin, top=f[:, 2].max(),
              lips=(lips.min(0), lips.max(0)), ears=co[gw["ears"] > 0.5])
    lm["phi_brow"] = float(np.rad2deg(np.arccos((bz - center[2]) / np.hypot(brow[1] - center[1], bz - center[2]))))
    return co, W, lm, report


def dummy(H, co, W):
    """Ray-cast surfaces: MakeHuman's 'tights' helper is a smooth body cage without anatomical detail."""
    from geo import Body
    gw = H["W"]; t = gw["helper-tights"] > 0; b = gw["body"] > 0
    arm = lambda S: sum(W[k] for k in W if k.endswith(S) and any(q in k for q in ("arm", "hand", "f_", "thumb")))
    leg = lambda S: sum(W[k] for k in W if k.endswith(S) and any(q in k for q in ("thigh", "shin", "foot", "toe")))
    x = co[:, 0]
    return Body(co, H["faces"], W, {
        "tights": t, "trunk": t & (arm("L") < 0.5) & (arm("R") < 0.5),
        "arm.L": t & (arm("L") > 0.25), "leg.L": t & (x > -0.002) & (co[:, 2] < 0.97),
        "skull": b & (W["DEF-head"] > 0.5) & (gw["ears"] < 0.01), "head": b & (W["DEF-head"] + W["DEF-neck"] > 0.5),
        "hand.L": b & (arm("L") > 0.5) & (x > 0.70)})
