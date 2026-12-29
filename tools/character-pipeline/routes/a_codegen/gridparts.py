"""Geometry core for the code-only knight: every part is a grid of points with known bone weights.

A Part is a (nu, nv) grid. Because the topology is a plain grid we get, for free and exactly:
UVs from arc length, analytic skin weights, distance to the plate edge (used by the painter for trims and wear),
rolled rims with thickness, and a mirrored right side.
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
from scipy.interpolate import PchipInterpolator

RIG = json.loads(pathlib.Path(__file__).with_name("rig_canonical.json").read_text())
HEAD = {b["name"]: np.array(b["head"]) for b in RIG["bones"]}
TAIL = {b["name"]: np.array(b["tail"]) for b in RIG["bones"]}


# ---------------------------------------------------------------- small maths
def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v, axis=-1):
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.where(n < 1e-12, 1, n)


def table(rows):
    """rows of [key, c1, c2, ...] -> callable key -> array(..., ncols), monotone cubic."""
    a = np.array(sorted(rows), float)
    f = PchipInterpolator(a[:, 0], a[:, 1:], axis=0, extrapolate=True)
    lo, hi = a[0, 0], a[-1, 0]
    return lambda x: f(np.clip(x, lo, hi))


def wrap(phi):
    """angle to (-pi, pi]"""
    return (np.asarray(phi) + np.pi) % (2 * np.pi) - np.pi


def bump(x, c, w):
    return np.exp(-((np.asarray(x) - c) / w) ** 2)


# ---------------------------------------------------------------- design pose (arms lowered)
def rot(axis, deg):
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    a = np.radians(deg)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


ARM_DOWN = 58.0  # degrees; the shoulder armour is modelled with the arm hanging like this, then un-posed
_J = HEAD["DEF-upper_arm.L"]
_R = rot((0, 1, 0), ARM_DOWN)
_ARM_BONES = [b["name"] for b in RIG["bones"] if b["name"].endswith(".L") and any(
    k in b["name"] for k in ("upper_arm", "forearm", "hand", "f_", "thumb"))]
POSE_A = {n: (_R, _J - _R @ _J) for n in _ARM_BONES}


def blend_matrices(W, shape, pose):
    A = np.zeros(shape + (3, 3))
    b = np.zeros(shape + (3,))
    for bone, w in W.items():
        R, t = pose.get(bone, (np.eye(3), np.zeros(3)))
        A += w[..., None, None] * R
        b += w[..., None] * t
    return A, b


def unpose(P, W, pose=POSE_A):
    """Inverse linear blend skinning: positions designed in `pose` -> rest (T-pose) positions."""
    A, b = blend_matrices(W, P.shape[:-1], pose)
    return np.linalg.solve(A, (P - b)[..., None])[..., 0]


def repose(P, W, pose=POSE_A):
    A, b = blend_matrices(W, P.shape[:-1], pose)
    return np.einsum("...ij,...j->...i", A, P) + b


# ---------------------------------------------------------------- weights
def rigid(bone):
    return lambda P: {bone: np.ones(P.shape[:-1])}


def chain(axis, bones, joints):
    """Smooth weights along one coordinate. joints = [(position, half_width), ...] between consecutive bones."""
    sgn = 1.0

    def f(P):
        c = P[..., axis] * sgn
        s = [np.ones(c.shape)]
        for pos, hw in joints:
            s.append(smooth(pos - hw, pos + hw, c) if hw > 0 else 1 - smooth(pos + hw, pos - hw, c))
        s.append(np.zeros(c.shape))
        W = {b: np.clip(s[k] - s[k + 1], 0, 1) for k, b in enumerate(bones)}
        return W
    return f


TORSO = chain(2, ["DEF-hips", "DEF-spine.002", "DEF-spine.003", "DEF-neck", "DEF-head"],
              [(1.150, 0.055), (1.290, 0.090), (1.495, 0.022), (1.570, 0.030)])


def normalise(W, limit=4):
    bones = sorted(W)
    M = np.stack([W[b] for b in bones], -1)
    M[M < 0.012] = 0
    if len(bones) > limit:
        cut = np.sort(M, axis=-1)[..., -limit][..., None]
        M = np.where(M < cut, 0, M)
    M /= M.sum(-1, keepdims=True)
    return {b: M[..., k] for k, b in enumerate(bones) if M[..., k].max() > 0}


# ---------------------------------------------------------------- parts
class Part:
    """style: name of a paint function; opts: extra data for it (rivets, trim width, tone...)."""

    def __init__(self, name, P, W, style, out=None, closed=False, mirror=False, rim=None, lip=0.012, thick=0.003,
                 rim_ends=(True, True), posed=False, density=1.0, sharp=33.0, **opts):
        P = np.asarray(P, float)
        self.name, self.style, self.opts, self.mirror, self.closed = name, style, opts, mirror, closed
        self.density, self.sharp = density, sharp
        self.inner = P.shape[:2]
        N = grid_normals(P, closed)
        if out is None:
            out = P - P.mean(axis=0, keepdims=True) if closed else P - P.mean(axis=(0, 1))
        flip = np.sum(N * out) < 0
        if flip:
            N = -N
        self.flip = flip
        W = normalise(W(P) if callable(W) else W)
        if posed:  # P was designed with the arm down
            P = unpose(P, W)
            N = grid_normals(P, closed) * (-1 if flip else 1)
        rim_rows = 0
        ed, rimflag = self._edge_distance(P, closed, rim_ends if rim is not None else (False, False), rim is not None)
        if rim is not None:
            P, N, W, ed, rimflag = add_rims(P, N, W, ed, closed, rim, lip, thick, rim_ends)
            rim_rows = 1
        self.P, self.W, self.ed, self.rimflag = P, W, ed, rimflag
        self.has_rim = bool(rim_rows)
        nu, nv = P.shape[:2]
        du = np.linalg.norm(np.diff(P, axis=0), axis=-1)
        dv = np.linalg.norm(np.diff(P, axis=1), axis=-1)
        self.U = np.concatenate([[0], np.cumsum(np.maximum(np.percentile(du, 75, axis=1), 4e-4))])
        self.V = np.concatenate([[0], np.cumsum(np.maximum(np.percentile(dv, 75, axis=0), 4e-4))])
        if rim is not None:  # the hidden inner lip does not deserve texture area
            for X, on in ((self.V, rim_ends), (self.U, (not closed, not closed))):
                d = np.diff(X)
                if on[0]:
                    d[0] *= 0.45
                if on[1]:
                    d[-1] *= 0.45
                X[1:] = np.cumsum(d)
        self.fu = self._frac(nu, closed, rim, rim_ends, 0)
        self.fv = self._frac(nv, closed, rim, rim_ends, 1)

    def _frac(self, n, closed, rim, rim_ends, axis):
        """index -> 0..1 position on the designed surface (rims clamp)."""
        k = len(RIM) if rim is not None else 0
        a = k if (axis == 1 and rim_ends[0]) or (axis == 0 and not closed) else 0
        m = self.inner[axis]
        return np.clip((np.arange(n) - a) / (m - 1), 0, 1)

    @staticmethod
    def _edge_distance(P, closed, rim_ends, on):
        nu, nv = P.shape[:2]
        big = 9.0
        ed = np.full((nu, nv), big)
        if on:
            dv = np.linalg.norm(np.diff(P, axis=1), axis=-1)
            cv = np.concatenate([np.zeros((nu, 1)), np.cumsum(dv, 1)], 1)
            if rim_ends[0]:
                ed = np.minimum(ed, cv)
            if rim_ends[1]:
                ed = np.minimum(ed, cv[:, -1:] - cv)
            if not closed:
                du = np.linalg.norm(np.diff(P, axis=0), axis=-1)
                cu = np.concatenate([np.zeros((1, nv)), np.cumsum(du, 0)], 0)
                ed = np.minimum(ed, np.minimum(cu, cu[-1:] - cu))
        return ed, np.zeros((nu, nv))


def grid_normals(P, closed):
    if closed:
        Q = np.concatenate([P[-2:-1], P, P[1:2]], 0)
        du = Q[2:] - Q[:-2]
    else:
        du = np.gradient(P, axis=0)
    dv = np.gradient(P, axis=1)
    N = np.cross(du, dv)
    L = np.linalg.norm(N, axis=-1)
    bad = L < 1e-10
    N = unit(N)
    if bad.any():  # poles: take the mean of the neighbouring ring
        for j in np.unique(np.where(bad)[1]):
            jj = j + 1 if j == 0 else j - 1
            N[:, j] = unit(N[:, jj].mean(0))
    return N


# rolled rim profile: (outwards from the plate edge, along the normal), in units of the bead radius;
# None = the lip that returns inside the plate
RIM = [(0.25, 0.95), (1.25, 0.55), None]


def add_rims(P, N, W, ed, closed, bead, lip, thick, ends):
    nu, nv = P.shape[:2]
    K = len(RIM)

    def offs(k):
        return (-lip, -thick) if RIM[k] is None else (RIM[k][0] * bead, RIM[k][1] * bead)

    # outward tangents on each border
    def outward(border, inner, n, along):
        t = border - inner
        t = t - np.sum(t * n, -1, keepdims=True) * n
        e = unit(along)
        t = t - np.sum(t * e, -1, keepdims=True) * e
        return unit(t)

    iu = [None] * 2 if closed else [K, K]
    pu = 0 if closed else K
    pv0, pv1 = (K if ends[0] else 0), (K if ends[1] else 0)
    du = np.gradient(P, axis=0) if not closed else None
    if closed:
        Q = np.concatenate([P[-2:-1], P, P[1:2]], 0)
        du = Q[2:] - Q[:-2]
    dv = np.gradient(P, axis=1)
    tv0 = outward(P[:, 0], P[:, 1], N[:, 0], du[:, 0])
    tv1 = outward(P[:, -1], P[:, -2], N[:, -1], du[:, -1])
    if not closed:
        tu0 = outward(P[0], P[1], N[0], dv[0])
        tu1 = outward(P[-1], P[-2], N[-1], dv[-1])
    mu, mv = nu + 2 * pu, nv + pv0 + pv1
    out = np.zeros((mu, mv, 3))
    nout = np.zeros((mu, mv, 3))
    e2 = np.zeros((mu, mv))
    rf = np.zeros((mu, mv))
    ci = np.zeros((mu, mv), int)
    cj = np.zeros((mu, mv), int)
    for a in range(mu):
        i = min(max(a - pu, 0), nu - 1)
        ku = (pu - a) if a < pu else (a - (pu + nu - 1) if a > pu + nu - 1 else 0)
        for b in range(mv):
            j = min(max(b - pv0, 0), nv - 1)
            kv = (pv0 - b) if b < pv0 else (b - (pv0 + nv - 1) if b > pv0 + nv - 1 else 0)
            p = P[i, j].copy()
            cn = 0.0
            if ku:
                t, c = offs(ku - 1)
                p = p + (tu0[j] if a < pu else tu1[j]) * t
                cn = c
            if kv:
                t, c = offs(kv - 1)
                p = p + (tv0[i] if b < pv0 else tv1[i]) * t
                cn = c if not ku else (min(cn, c) if min(cn, c) < 0 else max(cn, c))
            out[a, b] = p + N[i, j] * cn
            nout[a, b] = N[i, j]
            k = max(ku, kv)
            e2[a, b] = ed[i, j] if k == 0 else 0.0
            rf[a, b] = k
            ci[a, b], cj[a, b] = i, j
    W2 = {bn: w[ci, cj] for bn, w in W.items()}
    return out, nout, W2, e2, rf


# ---------------------------------------------------------------- surface helpers
def grid(us, vs):
    return np.meshgrid(np.asarray(us, float), np.asarray(vs, float), indexing="ij")


def spow(x, p):
    return np.sign(x) * np.abs(x) ** p


def ring(phi, rx_out, rx_in, rf, rb, n=2.0):
    """Superellipse cross-section. phi=0 is the front (-Y), pi/2 is +X. Returns local (x, y)."""
    s, c = np.sin(phi), np.cos(phi)
    e = 2.0 / n
    x = spow(s, e) * np.where(s >= 0, rx_out, rx_in)
    y = -spow(c, e) * np.where(c >= 0, rf, rb)
    return x, y


def closed_u(n):
    return np.linspace(-np.pi, np.pi, n + 1)


def sweep(curve, side, prof, us):
    """Sweep a cross-section along a 3D polyline. prof(u, t) -> (side, up) offsets in metres; t in 0..1.
    `side` must never become parallel to the curve, or the section flips (a first version of the plume did that)."""
    C = np.asarray(curve, float)
    T = unit(np.gradient(C, axis=0))
    side = np.asarray(side, float)
    S = unit(side - (T @ side)[:, None] * T)
    Up = np.cross(S, T)
    t = np.linspace(0, 1, len(C))
    U, TT = grid(us, t)
    a, b = prof(U, TT)
    return C[None] + a[..., None] * S[None] + b[..., None] * Up[None]


def bezier(pts, n):
    pts = np.asarray(pts, float)
    t = np.linspace(0, 1, n)[:, None]
    from math import comb
    k = len(pts) - 1
    return sum(comb(k, i) * (1 - t) ** (k - i) * t ** i * pts[i] for i in range(k + 1))
