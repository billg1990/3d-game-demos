"""Pose solver for a humanoid skeleton with the pipeline's bone names. Pure numpy, no Blender.

All lengths come from the rig table; only two things are assumed: the pipeline's bone names and a T-pose rest.

Everything is expressed as a *rotation delta from the T-pose rest, in armature axes*: D[bone] is a 3x3 matrix such that
the bone's posed global orientation is D[bone] @ rest[bone]. A rigid T-pose has D = identity everywhere, so no code here
needs to know how a bone is rolled; the roll only matters in `local_quats`, where deltas become per-bone rotations.

Axes (Blender space, metres): the character faces -Y, its left is +X, up is +Z.
Angles are degrees. Sign rules: yaw + turns left, pitch + leans forward, roll + raises the left side.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from charlib import rigdef  # noqa: E402

SIDES = ("L", "R")


def V(f, l, u):
    """Vector from (forward, left, up)."""
    return np.array([l, -f, u], float)


def _axis(a, deg):
    a = np.asarray(a, float)
    a = a / np.linalg.norm(a)
    t = np.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def yaw(d):
    return _axis((0, 0, 1), d)


def pitch(d):
    return _axis((1, 0, 0), d)


def roll(d):
    return _axis((0, -1, 0), d)


def ypr(y, p, r):
    return yaw(y) @ pitch(p) @ roll(r)


def unit(v):
    return v / max(np.linalg.norm(v), 1e-9)


def frame(d, n):
    d = unit(d)
    n = unit(n - d * (n @ d))
    return np.column_stack([d, n, np.cross(d, n)])


def mat2quat(m):
    """(w, x, y, z) from a rotation matrix; robust for any angle."""
    k = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0],
                  [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
                  [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0],
                  [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], m[0, 0] + m[1, 1] + m[2, 2]]]) / 3.0
    w, v = np.linalg.eigh(k)
    q = v[[3, 0, 1, 2], np.argmax(w)]
    return -q if q[0] < 0 else q


def quat2mat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp(A, B, t):
    q = mat2quat(A.T @ B)
    ang = 2 * np.degrees(np.arccos(np.clip(q[0], -1, 1)))
    if ang < 1e-6:
        return A.copy()
    return A @ _axis(q[1:], ang * t)


def twist_angle(R, axis):
    """Signed rotation of R about `axis` (degrees, -180..180): the 'twist' of a swing-twist split."""
    q = mat2quat(R)
    a = np.degrees(2 * np.arctan2(q[1:] @ unit(axis), q[0]))
    return (a + 180) % 360 - 180


# The sword leaves the fist on the thumb side, tilted a little towards the fingertips (a relaxed diagonal grip).
# Same axes as the `weapon_r` bone of the shipped rig (brief 01): +Y blade, +X leading edge, in the middle of the fist.
GRIP_TILT = 13.0
# Right hand, rest pose: fingers point to -X, thumb to -Y, palm to -Z.
_g = np.radians(GRIP_TILT)
BLADE_REST = np.cos(_g) * np.array([0, -1.0, 0]) + np.sin(_g) * np.array([-1.0, 0, 0])
EDGE_REST = np.cos(_g) * np.array([-1.0, 0, 0]) - np.sin(_g) * np.array([0, -1.0, 0])
GRIP_SIDE, GRIP_DOWN = 0.003, -0.030  # grip centre relative to the DEF-hand.R head, rest axes; how far along the hand: Rig.grip

# Sole contact points as shares of the ankle-to-ball distance: a rig table holds joints, not the outline of the shoe.
HEEL_BACK, TOE_AHEAD = 0.62, 0.52
REF_LEG = 0.8298
LENGTHS = ("p_f", "p_l", "p_u", "lf_f", "lf_l", "lf_u", "rf_f", "rf_l", "rf_u")
FOREARM_SHARE = 0.8     # of the twist between elbow and fist; the wrist takes the rest


class Rig:
    def __init__(self, bones):
        """bones: ordered list of dicts(name, parent, head (3,), rot (3,3)) in armature space, parents first."""
        self.names = [b["name"] for b in bones]
        self.parent = {b["name"]: b["parent"] for b in bones}
        self.head = {b["name"]: np.array(b["head"], float) for b in bones}
        self.rest = {b["name"]: np.array(b["rot"], float) for b in bones}
        h = self.head
        self.l_thigh = np.linalg.norm(h["DEF-shin.L"] - h["DEF-thigh.L"])
        self.l_shin = np.linalg.norm(h["DEF-foot.L"] - h["DEF-shin.L"])
        self.l_uarm = np.linalg.norm(h["DEF-forearm.L"] - h["DEF-upper_arm.L"])
        self.l_farm = np.linalg.norm(h["DEF-hand.L"] - h["DEF-forearm.L"])
        self.ankle_h = h["DEF-foot.L"][2]
        ball = h["DEF-toe.L"] - h["DEF-foot.L"]
        self.heel = V(HEEL_BACK * ball[1], 0, .001 - self.ankle_h)      # relative to the ankle, rest axes
        self.toe_tip = V(-TOE_AHEAD * ball[1], 0, .001 - h["DEF-toe.L"][2])  # underside of the toe tip, relative to the ball
        # The channels are written for legs of REF_LEG metres; other legs take proportionally longer or shorter steps,
        # so the ground speed of a gait is `scale` times the one stated in motion.py.
        self.scale = (self.l_thigh + self.l_shin) / REF_LEG
        self.grip = np.array([-rigdef.grip_distance(h[rigdef.HAND], [h[k] for k in rigdef.KNUCKLES]), GRIP_SIDE, GRIP_DOWN])
        self.pivot = (h["DEF-thigh.L"] + h["DEF-thigh.R"]) / 2

    # ---- helpers -------------------------------------------------------------------------------------------------
    def _place(self, P, D, name):
        p = self.parent[name]
        P[name] = P[p] + D[p] @ (self.head[name] - self.head[p])

    def solve(self, c, state=None):
        """c: dict of channel values -> (D, P, info): global deltas, joint positions, diagnostics."""
        c = {**c, **{k: c[k] * self.scale for k in LENGTHS}}
        D, P, info = {"root": np.eye(3)}, {"root": np.zeros(3)}, {}
        state = {} if state is None else state
        # torso: pelvis, chest and head are aimed in world axes; the spine and neck joints share the difference
        dh = ypr(c["p_yaw"], c["p_pitch"], c["p_roll"])
        dc = ypr(c["c_yaw"], c["c_pitch"], c["c_roll"])
        dhd = ypr(c["h_yaw"], c["h_pitch"], c["h_roll"])
        D["DEF-hips"] = dh
        # the pelvis turns about the point between the hip joints, not about the bone head behind it
        pivot = self.pivot
        P["DEF-hips"] = pivot + V(c["p_f"], c["p_l"], c["p_u"]) + dh @ (self.head["DEF-hips"] - pivot)
        for b, w in (("DEF-spine.001", .30), ("DEF-spine.002", .66), ("DEF-spine.003", 1.0)):
            self._place(P, D, b)
            D[b] = slerp(dh, dc, w)
        for b, w in (("DEF-neck", .5), ("DEF-head", 1.0)):
            self._place(P, D, b)
            D[b] = slerp(dc, dhd, w)
        for s in SIDES:
            self._leg(c, s, D, P, info)
            self._arm(c, s, D, P, info, state)
        return D, P, info

    def channels(self, D, P):
        """The reverse of `solve` for the parts that matter as a start or end pose: pelvis, chest, head, both feet, sword arm."""
        def angles(M):
            v = M @ np.array([0, -1.0, 0])
            y, p = np.degrees(np.arctan2(v[0], -v[1])), np.degrees(np.arcsin(np.clip(-v[2], -1, 1)))
            return y, p, twist_angle((yaw(y) @ pitch(p)).T @ M, (0, -1.0, 0))

        c = {}
        dh, dc = D["DEF-hips"], D["DEF-spine.003"]
        for k, M in (("p_", dh), ("c_", dc), ("h_", D["DEF-head"])):
            c[k + "yaw"], c[k + "pitch"], c[k + "roll"] = angles(M)
        d = P["DEF-hips"] - dh @ (self.head["DEF-hips"] - self.pivot) - self.pivot
        c["p_f"], c["p_l"], c["p_u"] = -d[1], d[0], d[2]
        for s in SIDES:
            k, a = s.lower() + "f_", P[f"DEF-foot.{s}"]
            c[k + "f"], c[k + "l"], c[k + "yaw"] = -a[1], a[0], angles(D[f"DEF-foot.{s}"])[0]
        for k in LENGTHS:
            if k in c:
                c[k] /= self.scale
        up, hand = "DEF-upper_arm.R", "DEF-hand.R"
        origin = P["DEF-spine.003"] + dc @ (self.head[up] - self.head["DEF-spine.003"])
        d = dc.T @ (P[hand] - origin) / (self.l_uarm + self.l_farm)
        c["ra_reach"] = np.linalg.norm(d)
        c["ra_az"], c["ra_el"] = np.degrees(np.arctan2(d[0], -d[1])), np.degrees(np.arcsin(d[2] / c["ra_reach"]))
        a = unit(P[hand] - P[up])
        e = P["DEF-forearm.R"] - P[up]
        e = dc.T @ (e - a * (e @ a))
        c["ra_pole"] = np.degrees(np.arctan2(-e[0], e[1]))
        b, edge = D[hand] @ BLADE_REST, D[hand] @ EDGE_REST
        y, r = np.arctan2(b[0], -b[1]), np.arcsin(np.clip(b[2], -1, 1))
        Y = yaw(np.degrees(y))
        c["b_az"], c["b_el"] = np.degrees(y), np.degrees(r)
        c["b_roll"] = np.degrees(np.arctan2(edge @ Y @ V(0, 1, 0), edge @ Y @ V(np.sin(r), 0, -np.cos(r))))
        return {k: float(v) for k, v in c.items()}

    # ---- legs ----------------------------------------------------------------------------------------------------
    def _leg(self, c, s, D, P, info):
        k = s.lower() + "f_"
        th, sh, ft, to = (f"DEF-{n}.{s}" for n in ("thigh", "shin", "foot", "toe"))
        self._place(P, D, th)
        fy = yaw(c[k + "yaw"])
        p = c[k + "pitch"]
        df = fy @ pitch(p) @ roll(c[k + "roll"])
        ankle = V(c[k + "f"], c[k + "l"], self.ankle_h + c[k + "u"])
        # foot roll: heel up turns about the ball of the foot, toes up turns about the heel
        piv = (self.head[to] - self.head[ft]) if p > 0 else self.heel
        ankle = ankle + fy @ piv - df @ piv
        if c[k + "toe"] > 0:  # toe pointing down: roll over the tip of the toe instead of pushing it into the ground
            ankle = ankle + fy @ (self.toe_tip - pitch(c[k + "toe"]) @ self.toe_tip)
        H = P[th]
        d = ankle - H
        L = self.l_thigh + self.l_shin
        dist = np.linalg.norm(d)
        info["reach_" + s] = dist / L
        lim, soft = 0.9985 * L, 0.010 * L
        x = dist - (lim - soft)
        if x > 0:  # ease into full extension so the knee never snaps
            dist2 = lim - soft + soft * (1 - np.exp(-x / soft))
        else:
            dist2 = dist
        info["legmiss_" + s] = dist - dist2
        a = unit(d)
        kyaw = c[k + "yaw"] * 0.65 + c["p_yaw"] * 0.35 + c[k + "knee"]
        n = yaw(kyaw) @ np.array([1.0, 0, 0])
        n = unit(n - a * (n @ a))
        fwd = np.cross(a, n)
        cosa = (self.l_thigh ** 2 + dist2 ** 2 - self.l_shin ** 2) / (2 * self.l_thigh * dist2)
        al = np.arccos(np.clip(cosa, -1, 1))
        knee = H + self.l_thigh * (np.cos(al) * a + np.sin(al) * fwd)
        ank = H + a * dist2
        X = np.array([1.0, 0, 0])
        D[th] = frame(knee - H, n) @ frame(self.head[sh] - self.head[th], X).T
        D[sh] = frame(ank - knee, n) @ frame(self.head[ft] - self.head[sh], X).T
        P[sh], P[ft] = knee, ank
        D[ft] = df
        self._place(P, D, to)
        D[to] = fy @ pitch(c[k + "toe"])
        info["knee_" + s] = 180 - np.degrees(np.arccos(np.clip(unit(H - knee) @ unit(ank - knee), -1, 1)))

    # ---- arms ----------------------------------------------------------------------------------------------------
    def _arm(self, c, s, D, P, info, state):
        k = s.lower() + "a_"
        sg = 1.0 if s == "L" else -1.0
        cl, up, fo, ha = (f"DEF-{n}.{s}" for n in ("shoulder", "upper_arm", "forearm", "hand"))
        dc = D["DEF-spine.003"]
        self._place(P, D, cl)
        # collar bone: up = shrug, fwd = protraction
        D[cl] = dc @ roll(sg * c[k + "shrug"]) @ yaw(-sg * c[k + "prot"])
        self._place(P, D, up)
        S = P[up]
        ax = np.array([sg, 0, 0])          # rest arm direction
        hinge = np.array([0, 0, -sg])      # rest elbow axis: positive flexion brings the forearm forwards
        w = c[k + "ik"]
        # FK: arm hanging (palm to the thigh), then humeral twist, abduction, forward swing
        down = roll(-sg * 90)
        Dfk_u = dc @ pitch(-c[k + "swing"]) @ roll(sg * c[k + "abd"]) @ yaw(-sg * c[k + "twist"]) @ down
        Dfk_f = Dfk_u @ _axis(hinge, c[k + "flex"]) @ _axis(ax, sg * c[k + "pron"])
        Dfk_h = Dfk_f @ _axis((0, sg, 0), c[k + "wflex"]) @ _axis((0, 0, sg), c[k + "wdev"])
        if w < 0.5:
            D[up], D[fo], D[ha] = Dfk_u, Dfk_f, Dfk_h
        else:
            az, el = np.radians(c[k + "az"]), np.radians(c[k + "el"])
            anchor = P["DEF-spine.003"] + dc @ (self.head[up] - self.head["DEF-spine.003"])
            L = self.l_uarm + self.l_farm
            tgt = anchor + dc @ V(np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)) * L * c[k + "reach"]
            d = tgt - S
            dist = np.clip(np.linalg.norm(d), 0.15, 0.997 * L)
            a = unit(d)
            q = np.radians(c[k + "pole"])
            pole = dc @ V(-np.cos(q), -np.sin(q), -.3)
            pole = unit(pole - a * (pole @ a))
            cosa = (self.l_uarm ** 2 + dist ** 2 - self.l_farm ** 2) / (2 * self.l_uarm * dist)
            al = np.arccos(np.clip(cosa, -1, 1))
            elb = S + self.l_uarm * (np.cos(al) * a + np.sin(al) * pole)
            wr = S + a * dist
            n = unit(np.cross(elb - S, wr - elb))
            D[up] = frame(elb - S, n) @ frame(self.head[fo] - self.head[up], hinge).T
            D[fo] = frame(wr - elb, n) @ frame(self.head[ha] - self.head[fo], hinge).T
            # hand: aimed by the blade direction (azimuth, elevation, armature axes turned by the chest yaw share)
            y = c["b_az"]
            e = np.radians(c["b_el"])
            Y = yaw(y)
            b = Y @ V(np.cos(e), 0, np.sin(e))
            e_down = Y @ V(np.sin(e), 0, -np.cos(e))
            e_left = Y @ V(0, 1, 0)
            r = np.radians(c["b_roll"])
            edge = np.cos(r) * e_down + np.sin(r) * e_left
            Dh = frame(b, edge) @ frame(BLADE_REST, EDGE_REST).T
            rest_ax = unit(self.head[ha] - self.head[fo])
            tw = twist_angle(D[fo].T @ Dh, rest_ax)
            prev = state.get(s, 0.0)
            tw += 360 * np.round((prev - tw) / 360)
            state[s] = tw
            info["ftwist_" + s] = tw
            D[fo] = D[fo] @ _axis(rest_ax, FOREARM_SHARE * tw)
            D[ha] = Dh
            # diagnostics: the roll that would need no wrist flexion, for choosing b_roll keys
            fdir = unit(wr - elb)
            info["roll_nat"] = np.degrees(np.arctan2(fdir @ e_left, fdir @ e_down))
            info["roll"] = c["b_roll"]
            info["f_az"] = np.degrees(np.arctan2(fdir[0], -fdir[1])); info["f_el"] = np.degrees(np.arcsin(fdir[2]))
        self._place(P, D, fo)
        self._place(P, D, ha)
        fd = D[fo] @ ax
        info["wrist_" + s] = np.degrees(np.arccos(np.clip(fd @ (D[ha] @ ax), -1, 1)))
        h = D[ha].T @ fd   # forearm direction seen from the hand: palm side = wrist bent back, thumb side = blade tips forward
        info["wr_ext_" + s] = np.degrees(np.arcsin(np.clip(h @ np.array([0, 0, -1.0]), -1, 1)))
        info["wr_uln_" + s] = np.degrees(np.arctan2(h @ np.array([0, -1.0, 0]), h @ ax))
        info["elbow_" + s] = np.degrees(np.arccos(np.clip((D[up] @ ax) @ fd, -1, 1)))
        self._fingers(c, s, D, P)

    def _fingers(self, c, s, D, P):
        sg = 1.0 if s == "L" else -1.0
        ha = f"DEF-hand.{s}"
        curl_ax = np.array([0, sg, 0])
        g = c["grip_" + s]        # 0 = relaxed open hand, 1 = fist around the sword grip
        x = c.get("fing_" + s, 0.0)
        relaxed = {"index": (12, 18, 10), "middle": (20, 26, 14), "ring": (26, 30, 16), "pinky": (30, 32, 18)}
        fist = {"index": (62, 82, 48), "middle": (70, 84, 50), "ring": (74, 84, 52), "pinky": (76, 82, 52)}
        for f in relaxed:
            par = D[ha]
            for i in range(3):
                b = f"DEF-f_{f}.0{i + 1}.{s}"
                a = relaxed[f][i] * (1 - g) + fist[f][i] * g + x * (1 - g) * (1.0, 1.1, .6)[i]
                self._place(P, D, b)
                par = par @ _axis(curl_ax, a)
                D[b] = par
        # thumb: 01 opposes (turns under the palm), 02/03 bend towards the fingers
        par = D[ha]
        rel, fst = ((8, 6), (0, 8), (0, 10)), ((38, 10), (0, 34), (0, 38))
        for i in range(3):
            b = f"DEF-thumb.0{i + 1}.{s}"
            opp, bend = (np.array(rel[i]) * (1 - g) + np.array(fst[i]) * g)
            self._place(P, D, b)
            td = unit(self.head[f"DEF-thumb.02.{s}"] - self.head[f"DEF-thumb.01.{s}"])
            # bend axis: turns the thumb towards the fingers' side (+forearm direction / palm)
            bend_ax = unit(np.cross(td, np.array([sg * 0.55, 0.65, -0.15])))
            par = par @ _axis((sg, 0, 0), -sg * opp * sg) @ _axis(bend_ax, bend)
            D[b] = par

    # ---- output --------------------------------------------------------------------------------------------------
    def local_quats(self, D):
        """Per-bone pose rotation (Blender matrix_basis) as (w, x, y, z)."""
        out = {}
        for n in self.names:
            p = self.parent[n]
            R = self.rest[n]
            dp = D[p] if p else np.eye(3)
            out[n] = mat2quat(R.T @ dp.T @ D[n] @ R)
        return out

    def hips_location(self, P):
        return self.rest["DEF-hips"].T @ (P["DEF-hips"] - self.head["DEF-hips"])

    def grip_point(self, D, P):
        return P["DEF-hand.R"] + D["DEF-hand.R"] @ self.grip

    def blade_dir(self, D):
        return D["DEF-hand.R"] @ BLADE_REST
