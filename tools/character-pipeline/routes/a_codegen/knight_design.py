"""The knight: every shape is written down here as tables, formulas and joint positions (metres, Blender space,
Z up, facing -Y, left side = +X). Left-side parts are mirrored by the builder."""
from __future__ import annotations

import numpy as np

from gridparts import (HEAD, TAIL, TORSO, Part, bezier, bump, chain, closed_u, grid, rigid, ring, rot, smooth, sweep,
                       table, unit, wrap)
from paint import BRASS_M, GLOVE_STEEL, GRIME, LEATHER_D, LEATHER_L, fbm, mix

PI = np.pi
parts: list[Part] = []
ORIGIN = np.zeros(3)       # added to every part: the helm is written in a frame of its own


def add(name, P, *a, **k):
    p = Part(name, np.asarray(P, float) + ORIGIN, *a, **k)
    parts.append(p)
    return p


def lin(a, b, n):
    return np.linspace(a, b, n)


# ================================================================ torso
#            z      cy     rx     rf     rb
_T = table([(1.098, 0.001, 0.146, 0.122, 0.106),
            (1.147, -0.002, 0.140, 0.118, 0.100),
            (1.186, -0.003, 0.143, 0.121, 0.102),
            (1.236, -0.002, 0.158, 0.134, 0.115),
            (1.296, -0.001, 0.180, 0.150, 0.134),
            (1.355, 0.001, 0.198, 0.160, 0.150),
            (1.402, 0.005, 0.202, 0.156, 0.154),
            (1.439, 0.008, 0.190, 0.140, 0.146),
            (1.470, 0.010, 0.158, 0.116, 0.124),
            (1.492, 0.008, 0.120, 0.094, 0.098),
            (1.513, 0.006, 0.098, 0.080, 0.080)])


def torso(phi, z, off=0.0, plate=1.0):
    """parametric armoured torso. plate=1 adds the breast keel, chest planes and shoulder blades."""
    c = _T(z)
    x, y = ring(phi, c[..., 1] + off, c[..., 1] + off, c[..., 2] + off, c[..., 3] + off, 2.25)
    r = np.hypot(x, y)
    a = np.abs(wrap(phi))
    keel = 0.022 * np.clip(1 - a / 0.55, 0, 1) * smooth(1.147, 1.256, z) * smooth(1.496, 1.392, z)
    pec = 0.007 * bump(a, 0.62, 0.30) * bump(z, 1.378, 0.055)
    blade = 0.012 * bump(PI - a, 0.52, 0.26) * bump(z, 1.383, 0.07)
    spine = -0.012 * bump(PI - a, 0.0, 0.17) * smooth(1.137, 1.236, z) * smooth(1.487, 1.411, z)
    k = 1 + plate * (keel + pec + blade + spine) / np.maximum(r, 1e-6)
    return np.stack([x * k, y * k + c[..., 0], np.asarray(z) + 0.0 * x], -1)


def torso_patch(us, vs, zfun, off, plate=1.0):
    U, V = grid(us, vs)
    return torso(U, zfun(U, V), off(U, V) if callable(off) else off, plate)


CHEST = chain(2, ["DEF-spine.002", "DEF-spine.003"], [(1.206, 0.090)])
RIG_C = rigid("DEF-spine.003")

# flexible layer: mail shirt, only the band that can show between fauld and cuirass
z = np.concatenate([lin(1.06, 1.12, 2), lin(1.15, 1.31, 7)])
# tucked well inside the plates: it only has to show at the waist (z 1.12-1.20) when the chest twists
P = torso_patch(closed_u(24), z, lambda U, V: V, lambda U, V: -0.009 - 0.026 * smooth(1.181, 1.251, V), 0.0)
add("mail_shirt", P, TORSO, "mail", closed=True, density=0.75)

# cuirass: one closed shell (breast + back) with a side seam painted on
z = np.array([1.169, 1.188, 1.216, 1.251, 1.291, 1.331, 1.364, 1.397, 1.425, 1.449, 1.468, 1.483])
us = np.array(sorted({round(v, 4) for v in np.concatenate([lin(-PI, PI, 33), [-0.10, 0.10, -0.3, 0.3]])}))


def cuirass_extra(c):
    phi = (c.fu * 2 - 1) * PI
    seam = np.exp(-(((np.abs(phi) - PI / 2) * 0.17) / 0.0016) ** 2)
    c.h -= 0.0012 * seam
    c.col = mix(c.col, GRIME, 0.8 * seam)
    a = PI - np.abs(phi)
    # two engraved lines fanning from the small of the back over the shoulder blades, one pair on the breast
    for base, k in ((0.10, 0.75), (0.17, 0.95)):
        ln = np.exp(-(((a - (base + k * c.fv ** 1.6)) * 0.15) / 0.0014) ** 2) * smooth(0.02, 0.1, c.fv) * smooth(0.98, 0.85, c.fv)
        c.h -= 0.0009 * ln
        c.col = mix(c.col, GRIME, 0.5 * ln)
    p = np.abs(phi)
    for base in (0.62, 0.70):
        ln = np.exp(-(((p - (base + 0.35 * np.sin(c.fv * PI))) * 0.15) / 0.0014) ** 2) * smooth(0.38, 0.46, c.fv) * smooth(0.98, 0.85, c.fv)
        c.h -= 0.0009 * ln
        c.col = mix(c.col, GRIME, 0.5 * ln)


side_rivets = [(0.5 + s * (0.25 + d), v) for s in (-1, 1) for d in (-0.012, 0.012) for v in (0.12, 0.3, 0.48, 0.66)]
add("cuirass", torso_patch(us, z, lambda U, V: V, 0.004), CHEST, "steel", closed=True, rim=0.0045, trim=0.0045,
    line=0.013, rivet=side_rivets, extra=cuirass_extra, density=1.1)

# plackart: reinforcing plate over the belly with a rising point, front, and its twin on the back
for nm, c0, wdt, zlo, zsid, zmid in (("plackart_front", 0.0, 1.18, 1.186, 1.218, 1.338), ("plackart_back", PI, 1.05, 1.186, 1.218, 1.322)):
    def zf(U, V, c0=c0, wdt=wdt, zlo=zlo, zsid=zsid, zmid=zmid):
        a = np.clip(1 - np.abs(wrap(U - c0)) / wdt, 0, 1)
        top = zsid + (zmid - zsid) * a ** 1.35
        return zlo - 0.004 + (top - zlo) * V
    n = 15
    add(nm, torso_patch(c0 + wdt * lin(-1, 1, n), lin(0, 1, 6), zf, 0.0095), CHEST, "steel", rim=0.0035, trim=0.007,
        line=0.013, tone=-0.03, rivet=[(0.12, 0.45), (0.88, 0.45), (0.28, 0.72), (0.72, 0.72)])

# gorget: two steel collars around the throat
for k, (zb, zt, rb0, rt0) in enumerate(((1.441, 1.516, 0.0, 0.0), (1.491, 1.561, 0.106, 0.088))):
    U, V = grid(closed_u(32), lin(0, 1, 5 if k == 0 else 4))
    if k == 0:  # mantle plate lying on the cuirass, dipping to a point front and back
        zz = zb + (zt - zb) * V - (0.034 * np.clip(np.cos(U), 0, 1) ** 2 + 0.030 * np.clip(-np.cos(U), 0, 1) ** 2) * (1 - V) ** 1.2
        P = torso(U, zz, 0.0135 + 0.004 * V, 1.0)
        add("gorget_0", P, RIG_C, "steel", closed=True, rim=0.0038, trim=0.006, line=0.013,
            rivet=[(f, 0.42) for f in lin(0.04, 0.96, 9)])
        continue
    r = rb0 + (rt0 - rb0) * V ** 0.7 + 0.006 * smooth(0.75, 1.0, V)
    zz = zb + (zt - zb) * V - 0.010 * np.clip(np.cos(U), 0, 1) * (1 - V * 0.6)
    x, y = ring(U, r, r, r * 0.92, r * 0.96, 2.1)
    P = np.stack([x, y + 0.002 - 0.006 * V, zz], -1)
    add("gorget_1", P, lambda P: {"DEF-spine.003": np.full(P.shape[:-1], 0.55), "DEF-neck": np.full(P.shape[:-1], 0.45)},
        "steel", closed=True, rim=0.0035, trim=0.004, line=0.010)

# neck mail
U, V = grid(closed_u(16), lin(1.47, 1.63, 6))
x, y = ring(U, 0.070, 0.070, 0.070, 0.072)
add("neck_mail", np.stack([x, y - 0.002 - 0.06 * (V - 1.45), V], -1), TORSO, "mail", closed=True, density=0.7)

# ================================================================ waist and hips
#            z      cy     rx     rf     rb
_H = table([(1.167, 0.002, 0.144, 0.121, 0.103),
            (1.128, 0.003, 0.148, 0.123, 0.107),
            (1.079, 0.006, 0.161, 0.129, 0.118),
            (1.019, 0.008, 0.181, 0.139, 0.134),
            (0.959, 0.008, 0.195, 0.150, 0.148),
            (0.896, 0.008, 0.204, 0.158, 0.158),
            (0.811, 0.006, 0.205, 0.164, 0.164),
            (0.705, 0.003, 0.206, 0.166, 0.168),
            (0.620, 0.001, 0.208, 0.168, 0.172)])


def hips(phi, z, off=0.0):
    c = _H(z)
    x, y = ring(phi, c[..., 1] + off, c[..., 1] + off, c[..., 2] + off, c[..., 3] + off, 2.2)
    return np.stack([x, y + c[..., 0], z + 0.0 * x], -1)


def follow_const(amount):
    def f(P):
        s = smooth(-0.075, 0.075, P[..., 0])
        th = np.full(P.shape[:-1], amount)
        return {"DEF-hips": 1 - th, "DEF-thigh.L": th * s, "DEF-thigh.R": th * (1 - s)}
    return f


# waist hoops (fauld): each lame tucks under the one above
for k, (zt, zb, off, w) in enumerate(((1.175, 1.106, 0.002, 0.0), (1.098, 1.037, 0.013, 0.0), (1.047, 0.981, 0.009, 0.05), (0.993, 0.920, 0.006, 0.12))):
    U, V = grid(closed_u(28), lin(0, 1, 4))
    zz = zt + (zb - zt) * V - 0.016 * V * np.clip(np.cos(U), 0, 1) ** 2 * (k > 0) - 0.010 * V * np.clip(-np.cos(U), 0, 1) ** 2 * (k > 0)
    P = hips(U, zz, off + 0.006 * V ** 2)
    add(f"fauld_{k}", P, follow_const(w) if k else chain(2, ["DEF-hips", "DEF-spine.002"], [(1.172, 0.05)]), "steel",
        closed=True, rim=0.0032, rim_ends=(False, True), trim=0.004 if k else 0.0, line=0.012,
        rivet=[(f, 0.45) for f in (0.10, 0.25, 0.40, 0.60, 0.75, 0.90)] if k else [], tone=-0.02 * k)

# belt
U, V = grid(closed_u(28), lin(0, 1, 3))
P = hips(U, 1.096 + 0.043 * V, 0.0095 + 0.003 * np.sin(V * PI))
add("belt", P, rigid("DEF-hips"), "leather", closed=True, rim=0.003, stitch=0.006,
    rivet=[(f, 0.5) for f in (0.06, 0.12, 0.18, 0.24, 0.30, 0.36, 0.64, 0.70, 0.76, 0.82, 0.88, 0.94)])


def disc(center, normal, up, rx, ry, dome, nu=14, nv=4, lobes=0, power=2.0, hole=0.0):
    """round domed plate as a closed polar grid"""
    n = unit(np.asarray(normal, float))
    s = unit(np.cross(np.asarray(up, float), n))
    t = np.cross(n, s)
    U, V = grid(closed_u(nu), lin(1.0, hole, nv))
    k = V * (1 + (0.06 * np.cos(lobes * U) if lobes else 0))
    h = dome * (1 - V ** power)
    return (np.asarray(center, float) + (np.sin(U) * k * rx)[..., None] * s + (np.cos(U) * k * ry)[..., None] * t + h[..., None] * n), n


def rosette(c):
    r = 1 - c.fv
    phi = c.fu * 2 * PI
    c.h += 0.0010 * np.cos(phi * 8) * bump(r, 0.62, 0.2) - 0.0014 * bump(r, 0.84, 0.035) - 0.0014 * bump(r, 0.34, 0.04)
    c.col = mix(c.col, GRIME, 0.6 * bump(r, 0.84, 0.035) + 0.6 * bump(r, 0.34, 0.04))


yf = hips(np.array(0.0), np.array(1.117), 0.0095)[1]
P, n = disc((0, yf - 0.004, 1.118), (0, -1, 0.05), (0, 0, 1), 0.036, 0.036, 0.011, 18, 5)
add("buckle", P, rigid("DEF-hips"), "brass", closed=True, rim=0.003, rim_ends=(True, False), out=n, extra=rosette)

# ---------------- everything that hangs around the hips shares ONE weight function: it follows its own thigh completely below
# the hip joint and the pelvis above it. Layers with the same weights cannot pass through each other, whatever the leg does.
def hang(P):
    a = smooth(0.978, 0.878, P[..., 2])
    s = 0.80 + 0.20 * smooth(-0.02, 0.045, P[..., 0])      # near the middle the two halves pull on each other a little
    return {"DEF-hips": 1 - a, "DEF-thigh.L": a * s, "DEF-thigh.R": a * (1 - s)}


# dark breeches: closes the view into the body when the skirt opens
U, V = grid(closed_u(12), np.array([0, 0.45, 0.8, 1.0]))
k = np.sqrt(np.clip(1 - V ** 3, 0, 1))
P = hips(U, 0.990 - 0.13 * V, -0.045)
P = P * np.stack([k, k, 1 + 0 * k], -1)
add("breeches", P, rigid("DEF-hips"), "leather", closed=True, out=P - [0, 0, 0.93], tone=0.45, density=0.4)

# cloth skirt under the steel: left and right front panel, left and right back panel, two side panels inside them.
# The halves cross exactly in the middle: at rest each one tucks its overlap behind the other, in a stride they part.
for nm, c0, c1, zbot, tip in (("front", -0.30, 0.95, 0.690, 0.045), ("back", PI + 0.30, PI - 1.00, 0.675, 0.045), ("side", PI / 2 - 0.70, PI / 2 + 0.70, 0.735, 0.0)):
    U, V = grid(lin(0, 1, 11 if nm != "side" else 8), lin(0, 1, 6))
    phi = c0 + U * (c1 - c0)
    mid = np.minimum(np.abs(wrap(phi)), PI - np.abs(wrap(phi)))                        # angle from the middle line, front or back
    over = np.where(np.sin(phi) < 0, mid, 0.0)                                         # how far past the middle
    zz = 0.985 + (zbot - 0.985 - tip * np.clip(1 - mid / 0.95, 0, 1)) * V
    fold = 0.009 * smooth(0.12, 1.0, V) * np.cos(mid * 9.5 + (0.0 if nm != "side" else 1.0))
    # tucked under the steel at the waist, clear of the thigh plates lower down; side panels lie inside front and back
    P = hips(phi, zz, -0.010 + 0.014 * smooth(0.1, 0.5, V) + fold - 0.045 * over - (0.0 if nm != "side" else 0.004))
    out = np.stack([np.sin(phi), -np.cos(phi), 0 * phi], -1)
    add(f"skirt_{nm}", P, hang, "cloth", out=out, rim=0.0022, rim_ends=(False, True), lip=0.004, thick=0.0025, hem=0.017, mirror=True, ao_min=0.55)
    q, n = P[:, 1:], out[:, 1:]
    q = q + (q.mean(0, keepdims=True) - q) * 0.03                                       # just inside the rolled edge
    q[:, -1, 2] += 0.004
    add(f"skirt_{nm}_lining", q - 0.0045 * n, hang, "lining", out=-n, mirror=True, density=0.45)

# tassets: rigid pointed plates that belong to the thigh. Their long upper end slides under the lowest hoop when the leg swings.
U, V = grid(lin(-1, 1, 9), lin(0, 1, 8))
wid = 0.37 * (1 - 0.06 * V - 0.52 * smooth(0.55, 1.0, V))
zz = 0.985 - 0.225 * V + 0.018 * np.abs(U) ** 1.5 * smooth(0.6, 1, V)
P = hips(0.70 + U * wid, zz, -0.004 + 0.022 * smooth(0.10, 0.42, V) + 0.010 * (1 - U ** 2) * smooth(0.1, 0.5, V))
add("tasset", P, rigid("DEF-thigh.L"), "steel", mirror=True, rim=0.0035, rim_ends=(False, True), trim=0.007, line=0.015, out=P * [1, 1, 0],
    rivet=[(0.16, 0.44), (0.84, 0.44)])
P, n = disc(P[4, 3] + 0.001 * unit(P[4, 3] * [1, 1, 0]), P[4, 3] * [1, 1, 0], (0, 0, 1), 0.017, 0.017, 0.008, 12, 4)
add("tasset_boss", P, rigid("DEF-thigh.L"), "brass", closed=True, mirror=True, out=n, extra=rosette)

# ================================================================ legs (left)
KNEE, HIP, ANK = HEAD["DEF-shin.L"], HEAD["DEF-thigh.L"], HEAD["DEF-foot.L"]
#            z      cx     cy     r_out  r_in   rf     rb
_L = table([(0.951, 0.100, -0.005, 0.086, 0.084, 0.092, 0.096),
            (0.875, 0.101, -0.005, 0.087, 0.084, 0.092, 0.094),
            (0.790, 0.100, -0.009, 0.083, 0.078, 0.087, 0.086),
            (0.684, 0.097, -0.010, 0.073, 0.068, 0.078, 0.075),
            (0.599, 0.095, -0.008, 0.062, 0.058, 0.067, 0.062),
            (0.527, 0.094, -0.004, 0.055, 0.053, 0.059, 0.056),
            (0.454, 0.095, 0.007, 0.055, 0.053, 0.054, 0.064),
            (0.373, 0.096, 0.021, 0.057, 0.054, 0.053, 0.072),
            (0.291, 0.095, 0.028, 0.051, 0.048, 0.048, 0.063),
            (0.190, 0.094, 0.031, 0.042, 0.040, 0.042, 0.047),
            (0.108, 0.094, 0.031, 0.041, 0.040, 0.044, 0.043),
            (0.072, 0.094, 0.031, 0.043, 0.042, 0.050, 0.045)])


def leg(phi, z, off=0.0, ridge=0.0):
    c = _L(z)
    x, y = ring(phi, c[..., 2] + off, c[..., 3] + off, c[..., 4] + off, c[..., 5] + off, 2.15)
    a = np.abs(wrap(phi))
    k = 1 + ridge * np.clip(1 - a / 0.6, 0, 1) / np.maximum(np.hypot(x, y), 1e-6)
    return np.stack([c[..., 0] + x * k, c[..., 1] + y * k, z + 0.0 * x], -1)


def ball_tube(fn, a, b, n, cap=5, ra=True, rb=True, r=0.055):
    """stations and radius scales for a tube along one axis whose ends close as hemispheres (ball joints)"""
    st, sc = [], []
    sg = np.sign(b - a)
    if ra:
        for t in lin(PI / 2, 0, cap)[:-1]:
            st.append((a, a - sg * r * np.sin(t))), sc.append(np.cos(t))
    for s in lin(a, b, n):
        st.append((s, s)), sc.append(1.0)
    if rb:
        for t in lin(0, PI / 2, cap)[1:]:
            st.append((b, b + sg * r * np.sin(t))), sc.append(np.cos(t))
    return np.array(st), np.array(sc)


def leg_ball(a, b, n, segs, r, off=0.0, **k):
    st, sc = ball_tube(None, a, b, n, r=r, **k)
    U, _ = grid(closed_u(segs), st[:, 0])
    P = leg(U, np.broadcast_to(st[:, 0], U.shape), off)
    C = _L(st[:, 0])[:, :2]
    P[..., :2] = C + (P[..., :2] - C) * sc[None, :, None]
    P[..., 2] = st[:, 1]
    return P


add("thigh_mail", leg_ball(0.933, KNEE[2], 3, 14, 0.056, off=-0.009, ra=False), rigid("DEF-thigh.L"), "mail", closed=True, mirror=True, density=0.7)
add("knee_mail", leg_ball(KNEE[2], 0.425, 3, 14, 0.056, rb=False), rigid("DEF-shin.L"), "mail", closed=True, mirror=True, density=0.7)


def strap_back(z0, half=0.10):
    """paint a leather strap across the back of a limb tube"""
    def f(c):
        phi = np.abs((c.fu * 2 - 1) * PI)
        for q in z0:
            m = smooth(half, half * 0.85, np.abs(c.fv - q)) * smooth(2.02, 2.05, phi)
            n1 = fbm(c.P * 40.0)
            lc = mix(LEATHER_D, LEATHER_L, np.clip(0.4 + 1.1 * (n1 - 0.5), 0, 1))
            c.col = c.col * (1 - m[..., None]) + lc * m[..., None]
            c.metal, c.rough = c.metal * (1 - m), c.rough * (1 - m) + 0.7 * m
            c.h += 0.0025 * m
        gap = np.exp(-(((phi - 2.0) * 0.07) / 0.0016) ** 2)
        c.h -= 0.0012 * gap
        c.col = mix(c.col, GRIME, 0.8 * gap)
    return f


# cuisse
U, V = grid(closed_u(18), lin(0, 1, 6))
zz = 0.811 - 0.045 * bump(U, -PI / 2, 0.9) + (0.591 - 0.811) * V + 0.045 * bump(U, -PI / 2, 0.9) * V
add("cuisse", leg(U, zz, 0.011 + 0.002 * V, 0.012), rigid("DEF-thigh.L"), "steel", closed=True, mirror=True, rim=0.0035,
    trim=0.0045, line=0.013, extra=strap_back((0.28, 0.72)))

# greave
v = np.array([0, 0.08, 0.2, 0.35, 0.5, 0.65, 0.8, 0.92, 1.0])
U, V = grid(closed_u(18), v)
front = np.clip(np.cos(U), 0, 1)
zz = (0.456 + 0.020 * front) + (0.106 - 0.456 - 0.020 * front) * V
add("greave", leg(U, zz, 0.0140 + 0.007 * smooth(0.12, 0, V) + 0.012 * smooth(0.80, 1.0, V), 0.013), rigid("DEF-shin.L"), "steel",
    closed=True, mirror=True, rim=0.0038, trim=0.0055, line=0.015, extra=strap_back((0.30, 0.66), 0.055))


def dome_patch(center, d, up, half_az, half_el, radii, naz, nel, point=0.0, crease=0.0):
    """ellipsoidal cap around direction d. radii along (side, d, up)."""
    d = unit(np.asarray(d, float))
    up = np.asarray(up, float)
    s = unit(np.cross(d, up))
    up = np.cross(s, d)
    U, V = grid(lin(-1, 1, naz), lin(-1, 1, nel))
    az = U * half_az
    el = V * half_el * (1 - 0.22 * np.abs(U) ** 2.2)
    a, b, c = np.sin(az) * np.cos(el) * radii[0], np.cos(az) * np.cos(el) * radii[1], np.sin(el) * radii[2]
    b = b + point * smooth(1.0, 0.0, np.hypot(U / 0.6, V / 0.6)) + crease * np.clip(1 - np.abs(V) / 0.35, 0, 1) * np.cos(az)
    dirs = a[..., None] * s + b[..., None] * d + c[..., None] * up
    return np.asarray(center) + dirs, dirs


# poleyn (knee cop): rides on the thigh, aimed 22 degrees below the front so it still covers a bent knee
d = rot((1, 0, 0), 20) @ np.array([0, -1, 0])
P, o = dome_patch(KNEE + [0.001, 0, 0], d, (0, 0, 1), 1.42, 1.02, (0.077, 0.085, 0.084), 11, 9, 0.010, 0.007)
add("poleyn", P, rigid("DEF-thigh.L"), "steel", out=o, mirror=True, rim=0.004, trim=0.0065, line=0.014, density=1.1,
    rivet=[(0.10, 0.5), (0.90, 0.5)])


# lower knee lame: a second cap around the same joint, riding on the shin. Straight leg: hidden under the cop. Bent leg: it
# slides out below the cop and closes the gap down to the greave, so no mail shows.
P, o = dome_patch(KNEE + [0.001, 0, 0], (0, -1, 0), (0, 0, 1), 1.25, 1.02, (0.0695, 0.074, 0.076), 8, 7, 0.004, 0.0)
P[..., 2] -= 0.004
add("poleyn_lame", P, rigid("DEF-shin.L"), "steel", out=o, mirror=True, rim=0.0030, rim_ends=(False, True), trim=0.005, line=0.012, tone=-0.04, density=0.8)


def fan(c):
    phi = c.fu * 2 * PI
    r = 1 - c.fv
    k = np.cos(phi * 9)
    c.h += 0.0016 * k * smooth(0.25, 0.7, r)
    c.col = mix(c.col, GRIME, 0.45 * smooth(-0.4, -1.0, k) * smooth(0.25, 0.7, r))


P, n = disc(KNEE + [0.078, 0.018, 0.000], (1, 0.10, 0.0), (0, 0, 1), 0.043, 0.047, 0.010, 18, 5, lobes=0)
add("poleyn_fan", P, rigid("DEF-thigh.L"), "steel", out=n, closed=True, mirror=True, rim=0.0032, rim_ends=(True, False), trim=0.005, extra=fan,
    rivet=[(0.5, 1.0)], rivet_r=0.007)

# sabaton: lamed foot, ankle collar, heel cup and a separate sole with a heel, so that it reads as a shoe and not as a sock
#            y       in     out    top    bottom
_F = table([(0.097, 0.012, 0.012, 0.052, 0.020),
            (0.090, 0.027, 0.029, 0.074, 0.014),
            (0.070, 0.043, 0.045, 0.100, 0.013),
            (0.025, 0.047, 0.050, 0.112, 0.013),
            (-0.018, 0.048, 0.053, 0.106, 0.013),
            (-0.060, 0.050, 0.058, 0.090, 0.013),
            (-0.105, 0.050, 0.062, 0.073, 0.013),
            (-0.150, 0.042, 0.050, 0.060, 0.013),
            (-0.190, 0.025, 0.029, 0.046, 0.013),
            (-0.216, 0.007, 0.008, 0.028, 0.014)])
ys, bulge = [], []
for y in (0.097, 0.090, 0.070, 0.030):
    ys.append(y), bulge.append(0.0)
edges = [-0.020, -0.052, -0.084, -0.116, -0.148]
for e in edges:                       # sawtooth profile: every lame rises to its front edge, then drops onto the next one
    ys += [e + 0.012, e, e - 0.0018]
    bulge += [0.0045, 0.0085, 0.0]
for y in (-0.178, -0.200, -0.216):
    ys.append(y), bulge.append(0.001)
ys, bulge = np.array(ys), np.array(bulge)
FX = ANK[0] + 0.001
bend = lambda y: 0.012 * (0.045 - y) / 0.25            # feet point outwards a little
U, Y = grid(closed_u(14), ys)
c = _F(Y)
B = np.broadcast_to(bulge, U.shape) * np.clip(np.cos(U) + 0.25, 0, 1) ** 0.5     # lame steps fade out towards the sole
x, zz = ring(U, (c[..., 1] + B) * 1.07, (c[..., 0] + B) * 1.05, 1.0, 1.0, 2.4)
h0 = c[..., 3]
ridge = 0.007 * np.clip(1 - np.abs(wrap(U)) / 0.5, 0, 1) * smooth(-0.216, -0.17, Y) * smooth(0.06, 0.02, Y)
# ring() gives -1 at phi=0: that is the instep; phi=pi is the flat underside
P = np.stack([FX + bend(Y) + x, Y, h0 + (c[..., 2] - h0 + B) * np.clip(-zz, 0, 1) + ridge], -1)


def lame_edges(c_):
    for y in edges:                                     # brass edge on every lame
        b = smooth(0.0044, 0.0032, np.abs(c_.P[..., 1] - y - 0.0046)) * smooth(0.016, 0.024, c_.P[..., 2])
        c_.col = mix(c_.col, BRASS_M, 0.88 * b)


P[:, 0] = [FX + bend(0.097), P[0, 0, 1], 0.034]          # close heel and toe
P[:, -1] = [FX + bend(-0.216), P[0, -1, 1] - 0.003, 0.018]
FOOT = lambda P: (lambda t: {"DEF-foot.L": 1 - t, "DEF-toe.L": t})(smooth(-0.078, -0.122, P[..., 1]))
add("sabaton", P, FOOT, "steel", closed=True, mirror=True, after=lame_edges, out=P - np.array([FX + 0.005, 0, 0.045]) * [1, 0, 1] - P * [0, 1, 0], sharp=28.0)

# sole: dark leather slab, wider than the steel, arched between heel block and ball
ys = np.array([0.104, 0.102, 0.090, 0.066, 0.044, 0.041, 0.000, -0.045, -0.105, -0.150, -0.192, -0.220, -0.224])
U, Y = grid(np.array([-PI, -2.1, -1.95, -1.2, 0.0, 1.2, 1.95, 2.1, PI]), ys)
c = _F(np.clip(Y, -0.212, 0.093))
half = np.where(U > 0, c[..., 1], c[..., 0]) * 1.06 + 0.0055
low = np.where(Y > 0.0425, 0.0, 0.013 * smooth(-0.060, 0.000, Y)) + 0.004 * smooth(-0.185, -0.224, Y)
sx = np.sign(U) * np.interp(np.abs(U), [0, 1.2, 1.95, 2.1, PI], [0, 0.93, 1.0, 1.0, 0.0])
top = np.interp(np.abs(U), [0, 1.2, 1.95, 2.1, PI], [0, 0, 0, 1, 1])
P = np.stack([FX + bend(Y) + sx * half, Y, low + (0.0195 - low) * top], -1)
P[:, 0] = [FX + bend(0.104), 0.104, 0.010]
P[:, -1] = [FX + bend(-0.224), -0.224, 0.012]
add("sole", P, FOOT, "leather", closed=True, mirror=True, out=P - np.array([FX + 0.005, 0, 0.010]) * [1, 0, 1] - P * [0, 1, 0], sharp=35.0, tone=0.42, density=0.5)

# ankle collar: two hoops on the foot that reach up inside the flare of the greave
v = np.array([0, 0.42, 0.50, 0.54, 0.80, 1.0])
U, V = grid(closed_u(14), v)
st = np.where(V < 0.52, 0.006 * (0.5 - V) / 0.5, -0.004 + 0.004 * (1 - V))
r_f, r_b = 0.066 - 0.018 * V + st, 0.050 - 0.003 * V + 0.3 * st          # the back stays inside the heel cup
x, y = ring(U, 0.050 - 0.003 * V + 0.5 * st, 0.049 - 0.003 * V + 0.5 * st, r_f, r_b, 2.1)
P = np.stack([FX + x, ANK[1] + 0.002 + y, 0.070 + 0.056 * V + 0.010 * np.clip(np.cos(U), 0, 1) * (1 - V)], -1)
add("ankle_collar", P, rigid("DEF-foot.L"), "steel", closed=True, mirror=True, rim=0.0030, rim_ends=(True, False), trim=0.0045, line=0.0, tone=-0.02)
# heel cup with a raised back edge, and a brass boss over the ankle bone
U, V = grid(lin(-1, 1, 9), lin(0, 1, 5))
phi = PI + U * 1.25
x, y = ring(phi, 0.0535, 0.0515, 0.06, 0.065, 2.2)
P = np.stack([FX + 0.002 + x * (1 - 0.06 * V), 0.036 + y * (1 - 0.05 * V), 0.020 + (0.068 + 0.014 * (1 - U ** 2)) * V], -1)
add("heel_cup", P, rigid("DEF-foot.L"), "steel", mirror=True, out=P - [FX, 0.03, 0.05], rim=0.0030, rim_ends=(False, True), trim=0.005, line=0.011)
P, n = disc((FX + 0.0555, ANK[1] + 0.002, 0.084), (1, 0, 0.12), (0, 0, 1), 0.017, 0.017, 0.007, 12, 4)
add("ankle_boss", P, rigid("DEF-foot.L"), "brass", closed=True, mirror=True, out=n, extra=rosette)

# ================================================================ arms (left, along +X)
SH, EL, WR = HEAD["DEF-upper_arm.L"], HEAD["DEF-forearm.L"], HEAD["DEF-hand.L"]
#            x      cy      up     down   front  back
_A = table([(0.124, 0.043, 0.068, 0.070, 0.070, 0.070),
            (0.196, 0.045, 0.068, 0.070, 0.070, 0.070),
            (0.268, 0.046, 0.064, 0.064, 0.067, 0.067),
            (0.353, 0.048, 0.056, 0.057, 0.060, 0.061),
            (0.438, 0.049, 0.048, 0.049, 0.051, 0.053),
            (0.487, 0.050, 0.045, 0.046, 0.047, 0.049),
            (0.552, 0.049, 0.047, 0.047, 0.050, 0.049),
            (0.623, 0.047, 0.041, 0.042, 0.045, 0.043),
            (0.705, 0.046, 0.033, 0.034, 0.037, 0.036),
            (0.765, 0.045, 0.030, 0.031, 0.036, 0.036)])


def arm(phi, x, off=0.0, ridge=0.0):
    """phi=0 front (-Y), pi/2 = up (+Z: the outside of a hanging arm)"""
    c = _A(x)
    zz, y = ring(phi, c[..., 1] + off, c[..., 2] + off, c[..., 3] + off, c[..., 4] + off, 2.1)
    a = np.abs(wrap(phi - PI / 2))
    k = 1 + ridge * np.clip(1 - a / 0.6, 0, 1) / np.maximum(np.hypot(zz, y), 1e-6)
    return np.stack([x + 0.0 * y, c[..., 0] + y * k, SH[2] + zz * k], -1)


def arm_ball(a, b, n, segs, r, off=0.0, **k):
    st, sc = ball_tube(None, a, b, n, r=r, **k)
    U, _ = grid(closed_u(segs), st[:, 0])
    P = arm(U, np.broadcast_to(st[:, 0], U.shape), off)
    C = np.stack([_A(st[:, 0])[:, 0], np.full(len(st), SH[2])], -1)
    P[..., 1:] = C + (P[..., 1:] - C) * sc[None, :, None]
    P[..., 0] = st[:, 1]
    return P


add("arm_mail", arm_ball(SH[0], EL[0], 4, 14, 0.047), rigid("DEF-upper_arm.L"), "mail", closed=True, mirror=True, density=0.8)
add("elbow_mail", arm_ball(EL[0], 0.578, 3, 14, 0.047, rb=False), rigid("DEF-forearm.L"), "mail", closed=True, mirror=True, density=0.8)

U, V = grid(closed_u(16), lin(0, 1, 5))
add("rerebrace", arm(U, 0.302 + 0.130 * V, 0.0085 - 0.001 * V, 0.006), rigid("DEF-upper_arm.L"), "steel", closed=True, mirror=True,
    rim=0.0033, trim=0.0045, line=0.012)

v = np.array([0, 0.1, 0.25, 0.45, 0.65, 0.80, 0.90, 1.0])
U, V = grid(closed_u(16), v)
add("vambrace", arm(U, 0.542 + 0.210 * V, 0.009 + 0.005 * smooth(0.12, 0, V) + 0.026 * smooth(0.74, 1.0, V), 0.007), rigid("DEF-forearm.L"),
    "steel", closed=True, mirror=True, rim=0.0038, trim=0.0055, line=0.014, rivet=[(f, 0.62) for f in (0.06, 0.19, 0.31, 0.44, 0.56, 0.69, 0.81, 0.94)])

# couter (elbow cop): rides on the upper arm, aimed 24 degrees towards the forearm
d = np.array([np.sin(np.radians(22)), np.cos(np.radians(22)), 0.10])
P, o = dome_patch(EL, d, (0, 0, 1), 1.10, 1.25, (0.066, 0.066, 0.062), 9, 9, 0.012, 0.005)
add("couter", P, rigid("DEF-upper_arm.L"), "steel", out=o, mirror=True, rim=0.0036, trim=0.006, line=0.013, density=1.1)
P, n = disc(EL + [0.006, 0.006, 0.056], (0, 0.05, 1), (1, 0, 0), 0.040, 0.043, 0.009, 16, 5)
add("couter_fan", P, rigid("DEF-upper_arm.L"), "steel", out=n, closed=True, mirror=True, rim=0.003, rim_ends=(True, False), trim=0.005, extra=fan,
    rivet=[(0.5, 1.0)], rivet_r=0.006)

# ================================================================ pauldrons, designed with the arm hanging 58 degrees down
A_dir = rot((0, 1, 0), 58) @ np.array([1.0, 0, 0])          # along the hanging arm
O_dir = rot((0, 1, 0), 58) @ np.array([0, 0, 1.0])          # away from the body
F_dir = np.array([0, -1.0, 0])


def arm_shell(psi, a, r_o, r_f):
    """point around the hanging arm: psi=0 outside, +-90 front/back; a = metres along the arm from the joint"""
    return (SH + (A_dir * 1.0) * a[..., None] + O_dir * (np.cos(psi) * r_o)[..., None] + F_dir * (np.sin(psi) * r_f)[..., None])


def share(w):
    return lambda P: {"DEF-shoulder.L": np.full(P.shape[:-1], 1 - w), "DEF-upper_arm.L": np.full(P.shape[:-1], w)}


# main cap: ellipsoid whose pole points back along the arm (to the neck)
U, V = grid(lin(-1, 1, 17), lin(0, 1, 9))
psi = U * 2.02
th = np.radians(28 + 74 * V)
R = 0.112 + 0.006 * V ** 2 + 0.008 * np.clip(1 - np.abs(U) / 0.22, 0, 1) * smooth(0, 0.5, V)
P = arm_shell(psi, -np.cos(th) * 0.100 + 0.004, np.sin(th) * R, np.sin(th) * R * 0.98)
P += (np.array([0, 0, 1.0]) * 0.009 - A_dir * 0.004) * smooth(0.18, 0, V)[..., None]     # raised neck guard
add("pauldron_cap", P, share(0.45), "steel", out=P - SH, mirror=True, posed=True, rim=0.0045, trim=0.008, line=0.018, density=1.1,
    rivet=[(f, 0.80) for f in (0.10, 0.26, 0.42, 0.58, 0.74, 0.90)])
for k, (a0, a1, r0, r1, w) in enumerate(((0.010, 0.066, 0.108, 0.112, 0.70), (0.050, 0.108, 0.100, 0.104, 0.90), (0.092, 0.152, 0.092, 0.095, 1.0))):
    U, V = grid(lin(-1, 1, 15), lin(0, 1, 4))
    psi = U * (1.90 - 0.12 * k)
    a = a0 + (a1 - a0) * V + (0.020 if k == 2 else 0.010) * V * np.clip(1 - np.abs(U) / 0.8, 0, 1)
    R = r0 + (r1 - r0) * V + 0.008 * np.clip(1 - np.abs(U) / 0.22, 0, 1)
    P = arm_shell(psi, a, R, R * 0.96)
    add(f"pauldron_lame_{k}", P, share(w), "steel", out=P - (SH + A_dir * a[..., None]), mirror=True, posed=True, rim=0.0036, rim_ends=(False, True),
        trim=0.0055, line=0.013, rivet=[(f, 0.42) for f in (0.08, 0.92)], tone=-0.015 * k)

# ================================================================ hands (left)
HB = "DEF-hand.L"
GLOVE = dict(tone=0.85)
xs = np.array([0.725, 0.748, 0.770, 0.795, 0.821, 0.846, 0.865, 0.875, 0.879])
hy = np.array([0.033, 0.034, 0.040, 0.047, 0.051, 0.052, 0.049, 0.036, 0.0])
hz = np.array([0.027, 0.027, 0.025, 0.024, 0.022, 0.020, 0.017, 0.011, 0.0])
cy = np.array([0.0455, 0.0450, 0.0450, 0.046, 0.047, 0.048, 0.048, 0.048, 0.048])
U, I = grid(closed_u(14), np.arange(len(xs)))
I = I.astype(int)
a, b = ring(U, hy[I], hy[I], hz[I], hz[I] * 1.05, 2.5)
P = np.stack([xs[I], cy[I] + a, 1.4365 - b], -1)
add("palm", P, chain(0, ["DEF-forearm.L", HB], [(0.761, 0.014)]), "leather", closed=True, mirror=True, out=P - np.stack([xs[I], cy[I], 0 * I + 1.4365], -1), **GLOVE)


def finger_paint(joints):
    def f(c):
        """steel lames on the back of each finger, leather below"""
        phi = (c.fu * 2 - 1) * PI  # 0 = back of the finger (up)
        m = smooth(1.62, 1.50, np.abs(phi)) * smooth(0.02, 0.05, c.fv)
        n1 = fbm(c.P * 60.0)
        st = mix(*GLOVE_STEEL, np.clip(0.55 + 1.2 * (n1 - 0.5), 0, 1))
        c.col = c.col * (1 - m[..., None]) + st * m[..., None]
        c.metal, c.rough = m, c.rough * (1 - m) + 0.40 * m
        c.h += 0.0012 * m
        for q in joints:
            for o in (-0.035, 0.035):
                ln = np.exp(-(((c.fv - q - o)) / 0.009) ** 2) * m
                c.h -= 0.0008 * ln
                c.col = mix(c.col, GRIME, 0.45 * ln)
    return f


def finger(name, bones, r0, r1, start, tip, segs=8, zoff=0.0):
    J = [HEAD[f"DEF-{b}.L"] for b in bones] + [TAIL[f"DEF-{bones[-1]}.L"]]
    d0 = unit(J[1] - J[0])
    pts = [J[0] - d0 * start]
    seg = [0.0]
    for k in range(3):
        L = np.linalg.norm(J[k + 1] - J[k])
        for f in ((0.0, 0.22, 0.55, 0.85) if k < 2 else (0.0, 0.25, 0.6, 0.85)):
            pts.append(J[k] + (J[k + 1] - J[k]) * f)
    end = J[3] + unit(J[3] - J[2]) * tip
    pts += [end - unit(J[3] - J[2]) * 0.003, end]
    C = np.array(pts)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    r = r0 + (r1 - r0) * s / s[-1]
    r[0] *= 0.8
    r[-2] *= 0.72
    r[-1] = 0.0
    js = [s[1], s[5], s[9]]
    for q in js[1:]:
        r += 0.0011 * bump(s, q, 0.006) * (r > 0)
    dirs = unit(np.gradient(C, axis=0))
    up0 = np.array([0, 0, 1.0]) if name != "thumb" else unit(np.array([0.10, -0.75, 0.66]))
    side = unit(np.cross(dirs, up0))
    up = np.cross(side, dirs)
    U, S = grid(closed_u(segs), s)
    P = C[None] + (np.sin(U) * r)[..., None] * side[None] + (np.cos(U) * r * 1.02)[..., None] * up[None]
    P[..., 2] += zoff
    B = [HB] + [f"DEF-{b}.L" for b in bones]
    f = chain(0, B, [(js[0], 0.010), (js[1], 0.0075), (js[2], 0.0070)])
    W = f(np.stack([S, S, S], -1))
    add(name, P, W, "leather", closed=True, mirror=True, out=P - C[None], extra=finger_paint([js[1] / s[-1], js[2] / s[-1]]), density=1.15, **GLOVE)


finger("index", ["f_index.01", "f_index.02", "f_index.03"], 0.0140, 0.0112, 0.014, 0.004)
finger("middle", ["f_middle.01", "f_middle.02", "f_middle.03"], 0.0144, 0.0114, 0.014, 0.004)
finger("ring", ["f_ring.01", "f_ring.02", "f_ring.03"], 0.0140, 0.0110, 0.014, 0.003)
finger("pinky", ["f_pinky.01", "f_pinky.02", "f_pinky.03"], 0.0130, 0.0104, 0.014, 0.002)
finger("thumb", ["thumb.01", "thumb.02", "thumb.03"], 0.0168, 0.0122, 0.016, -0.004)

# metacarpal plate: the back-of-hand shield, and a knuckle bar
U, V = grid(lin(-1, 1, 9), lin(0, 1, 6))
yy = 0.0465 + U * (0.043 + 0.011 * V)
xx = 0.768 + 0.103 * V + 0.010 * V * (1 - U ** 2)
P = np.stack([xx, yy, 1.4365 + 0.030 - 0.018 * np.abs(U) ** 2.4 + 0.004 * np.clip(1 - np.abs(U) / 0.35, 0, 1) - 0.003 * V], -1)
add("hand_plate", P, rigid(HB), "steel", mirror=True, out=np.broadcast_to([0, 0, 1.0], P.shape), rim=0.0028, trim=0.0045, line=0.010,
    rivet=[(0.2, 0.80), (0.4, 0.86), (0.6, 0.86), (0.8, 0.80)], rivet_r=0.0035)

# ================================================================ helm
HD = rigid("DEF-head")
ORIGIN = np.array([0, -0.010, HEAD["DEF-head"][2] - 1.569])     # the tables below have the head joint at z = 1.569
#            z      cy      rx     rf     rb
_K = table([(1.545, 0.004, 0.092, 0.100, 0.106),
            (1.580, 0.003, 0.094, 0.108, 0.108),
            (1.630, 0.002, 0.101, 0.116, 0.118),
            (1.690, 0.001, 0.107, 0.121, 0.127),
            (1.740, 0.001, 0.106, 0.119, 0.127),
            (1.785, 0.002, 0.097, 0.108, 0.117),
            (1.820, 0.004, 0.081, 0.089, 0.098),
            (1.848, 0.006, 0.057, 0.063, 0.070),
            (1.864, 0.007, 0.030, 0.034, 0.038),
            (1.870, 0.007, 0.0, 0.0, 0.0)])


def helm(phi, z, off=0.0, comb=0.010):
    c = _K(z)
    g = np.where(c[..., 1] > 0, 1.0, 0.0)
    x, y = ring(phi, c[..., 1] + off * g, c[..., 1] + off * g, c[..., 2] + off * g, c[..., 3] + off * g, 2.12)
    a = np.minimum(np.abs(wrap(phi)), PI - np.abs(wrap(phi)))
    r = np.maximum(np.hypot(x, y), 1e-6)
    k = 1 + comb * np.clip(1 - a * r / 0.020, 0, 1) * smooth(1.70, 1.78, z) / np.maximum(r, 0.02)
    zz = z + comb * 0.8 * np.clip(1 - np.abs(x) / 0.018, 0, 1) * smooth(1.80, 1.86, z)
    return np.stack([x * k, c[..., 0] + y * k, zz], -1)


BROW = lambda a: 1.7185 + 0.012 * np.clip(a / 1.2, 0, 1.3) ** 1.5       # lower edge of the brow, |phi| -> z
VTOP = lambda a: 1.6920 + 0.022 * np.clip(a / 1.2, 0, 1.3) ** 1.5       # upper edge of the visor

# dark inside of the helm, seen through the eye slit
U, V = grid(closed_u(16), lin(1.60, 1.76, 5))
add("helm_void", helm(U, V, -0.004, 0), HD, "void", closed=True, density=0.12)
# skull: closed bowl from the brow up
a16 = np.array(sorted(set(np.round(np.concatenate([lin(-PI, PI, 29), [-0.09, 0.09, PI - 0.09, -PI + 0.09]]), 5))))
v = np.array([0, 0.16, 0.34, 0.52, 0.68, 0.81, 0.90, 0.96, 1.0])
U, V = grid(a16, v)
zlow = np.where(np.abs(U) < 1.45, BROW(np.abs(U)), BROW(1.45))


def skull_extra(c):
    phi = np.abs((c.fu * 2 - 1) * PI)
    for q in (0.55, 2.55):
        ln = np.exp(-(((phi - q) * 0.10) / 0.0015) ** 2) * smooth(0.14, 0.22, c.fv) * smooth(0.95, 0.8, c.fv)
        c.h -= 0.0010 * ln
        c.col = mix(c.col, GRIME, 0.55 * ln)


add("skull", helm(U, zlow + (1.870 - zlow) * V), HD, "steel", closed=True, out=helm(U, zlow + (1.870 - zlow) * V) - [0, 0, 1.70], extra=skull_extra, density=1.2)
# back half below the brow, down to the flared nape
U, V = grid(lin(1.05, 2 * PI - 1.05, 21), np.array([0, 0.10, 0.22, 0.45, 0.70, 1.0]))
zz = 1.548 + (1.7325 - 1.548) * V
fl = 0.020 * smooth(0.26, 0, V) * bump(U, PI, 1.1)
add("nape", helm(U, zz, fl), HD, "steel", out=helm(U, zz) - [0, 0, 1.64], rim=0.0040, trim=0.0065, line=0.014, density=1.2,
    rivet=[(f, 0.30) for f in lin(0.18, 0.82, 9)])
# brow band
U, V = grid(np.array(sorted(set(np.round(np.concatenate([lin(-1.62, 1.62, 23), [0.05, -0.05]]), 5)))), lin(0, 1, 4))
zz = BROW(np.abs(U)) - 0.001 + (0.026 + 0.034 * np.clip(1 - np.abs(U) / 0.5, 0, 1)) * V
add("brow", helm(U, zz, 0.0055 - 0.003 * smooth(1.3, 1.62, np.abs(U)), 0.012), HD, "brass", out=helm(U, zz) - [0, 0, 1.70], rim=0.0034, density=1.2)

# visor: pointed face plate with a knife keel, eye slit left open above it
uu = np.array(sorted(set(np.round(np.concatenate([lin(-1.52, 1.52, 21), [0.07, -0.07]]), 5))))
vv = np.array([0, 0.10, 0.24, 0.40, 0.56, 0.72, 0.87, 1.0])
U, V = grid(uu, vv)
a = np.abs(U)
zb = 1.540 + 0.040 * smooth(0.6, 1.52, a)
zt = VTOP(a)
zz = zb + (zt - zb) * V
beak = np.clip(1 - a / 1.05, 0, 1) ** 1.25 * (0.052 * bump(V, 0.60, 0.42) + 0.004)
P = helm(U, zz, 0.007, 0)
P[..., 1] -= beak
P[..., 1] += 0.012 * smooth(0.25, 0, V) * smooth(1.0, 0.2, a)      # chin tucks back


def breaths(c):
    """breathing slots: dark, recessed, in two fans beside the keel"""
    phi = (c.fu * 2 - 1) * 1.52
    a = np.abs(phi)
    x = a * 0.115
    m = np.zeros_like(x)
    for r, zc in enumerate((0.26, 0.40, 0.54, 0.68)):
        for q in range(4 if r < 3 else 3):
            xc = 0.030 + 0.0135 * q + 0.003 * r
            d = np.hypot((x - xc) / 0.0040, (c.fv - zc - 0.018 * q) * 0.15 / 0.0062)
            m = np.maximum(m, smooth(1.15, 0.80, d))
    rimr = np.zeros_like(m)
    c.h -= 0.0030 * m
    c.breath = m


def visor_extra(c):
    breaths(c)


def visor_after(c):
    m = c.breath
    c.col = c.col * (1 - m[..., None]) + 0.010 * m[..., None]
    c.metal, c.rough = c.metal * (1 - m), c.rough * (1 - m) + 0.95 * m


add("visor", P, HD, "steel", out=P - [0, 0.02, 1.62], rim=0.0038, trim=0.0055, line=0.0, density=1.35, extra=visor_extra, after=visor_after)
# dark liner behind the upper half of the visor, so the eye slit does not show bright steel from the inside
add("visor_liner", P[:, 4:] + np.array([0, 0.004, -0.004]) - 0.003 * unit((P[:, 4:] - [0, 0.0, 1.64]) * [1, 1, 0]), HD, "void", density=0.10,
    out=P[:, 4:] - [0, 0.02, 1.62])
pivot = helm(np.array(1.42), np.array(1.695), 0.013, 0)
P, n = disc(pivot, pivot - np.array([0, 0.0, 1.695]), (0, 0, 1), 0.021, 0.021, 0.009, 14, 4)
add("visor_pivot", P, HD, "brass", out=n, closed=True, mirror=True, rim=0.0022, rim_ends=(True, False), extra=rosette)

# ================================================================ plume: overlapping horsehair locks on the comb
P, n = disc((0, 0.012, 1.872), (0, 0.10, 1), (0, 1, 0), 0.015, 0.024, 0.016, 10, 4, power=3.0)
add("plume_socket", P, HD, "brass", out=n, closed=True)
rng = np.random.default_rng(7)
LAYERS, ACROSS = 3, 8
for k in range(LAYERS * ACROSS):     # three overlapping layers, evenly fanned so no gap opens in the back view
    f = (k // ACROSS) / (LAYERS - 1)
    side = ((k % ACROSS) / (ACROSS - 1) * 2 - 1) * 1.05 + 0.10 * rng.normal()
    root = np.array([0.005 * side, 0.004 + 0.018 * f, 1.876])
    lift = 0.100 - 0.050 * f - 0.018 * side ** 2 + 0.005 * rng.normal()
    reach = 0.125 + 0.040 * (1 - f) - 0.012 * side ** 2 + 0.005 * rng.normal()
    drop = 0.265 - 0.085 * f - 0.05 * side ** 2 + 0.022 * rng.normal()
    spread = side * (0.046 + 0.006 * f)
    pts = [root,
           root + [spread * 0.2, -0.030 + 0.050 * f, lift * 0.85],
           root + [spread * 0.7, 0.075, lift * 1.25],
           root + [spread * 1.1, reach + 0.015, lift * 0.45 - 0.03],
           root + [spread * 1.2 + 0.004 * rng.normal(), reach + 0.030 + 0.008 * rng.normal(), -drop * 0.55],
           root + [spread * 0.9 + 0.007 * rng.normal(), reach + 0.022 + 0.012 * rng.normal(), -drop]]
    C = bezier(pts, 9)
    wide, thin = 0.021 + 0.005 * rng.random(), 0.010

    def prof(u, t, wide=wide, thin=thin):
        e = (smooth(-0.02, 0.22, t) * 0.75 + 0.25) * np.clip(1 - t, 0, 1) ** 0.55
        return np.sin(u) * wide * e, np.cos(u) * thin * e
    P = sweep(C, (1, 0, 0), prof, closed_u(6))
    w = smooth(1.66, 1.52, P[..., 2]) * 0.6
    add(f"plume_{k:02d}", P, {"DEF-head": 1 - w, "DEF-spine.003": w}, "plume", closed=True, out=P - C[None], seed=k, density=0.55,
        tone=0.86 + 0.22 * rng.random(), sharp=70.0)
