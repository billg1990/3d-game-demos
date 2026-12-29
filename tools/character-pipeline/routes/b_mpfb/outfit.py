"""Stage 2: the outfit. Every vertex below is computed by this file; the MakeHuman body is only used as a tailor's dummy
(ray casts for radii, nearest-point lookup for skin weights).

Blender space: Z up, the character faces -Y, its left is +X. Section angle 0 = front, 90 deg = character's left."""
import numpy as np
from scipy.interpolate import PchipInterpolator, RegularGridInterpolator
from geo import *

FRONT, LEFT, UP = np.array([0, -1.0, 0]), np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
D = np.deg2rad
TAILOR = [0.96, 0.93, 0.90, 0.86, 0.94, 1.04, 1.02]      # radius factor at z = 0.6, 0.80, 0.93, 1.07, 1.18, 1.32, 1.42 m


def knots(x, pts, period=None):
    """Smooth monotone interpolation through (x, value) pairs."""
    pts = sorted(pts)
    return PchipInterpolator([p[0] for p in pts], [p[1] for p in pts])(x)


class Trunk:
    """Smoothed torso/hip radius field R(z, theta) with a convex variant for cloth."""
    def __init__(self, body, J):
        self.z = np.linspace(0.50, 1.50, 81); self.th = np.linspace(-np.pi, np.pi, 72, endpoint=False)
        self.yc = np.interp(self.z, [0.5, 0.75, 0.95, 1.10, 1.30, 1.45, 1.5], [0.02, 0.01, 0.005, -0.01, 0.0, 0.03, 0.035])
        C = np.column_stack([0 * self.z, self.yc, self.z])
        X = np.tile(FRONT, (81, 1)); Y = np.tile(LEFT, (81, 1))
        r = sections(body, "trunk", C, X, Y, self.th, 0, 0)
        cap = r[self.z.searchsorted(1.385)]
        r[self.z > 1.385] = np.minimum(r[self.z > 1.385], cap)
        # the dummy is re-tailored: narrower waist and hips, deeper chest (nothing of the body underneath is shipped)
        r = r * np.interp(self.z, [0.6, 0.80, 0.93, 1.07, 1.18, 1.32, 1.42], TAILOR)[:, None]
        self.r = gaussian_filter1d(gaussian_filter1d(r, 1.5, axis=1, mode="wrap"), 1.5, axis=0, mode="nearest")
        h = hull_radius(self.r, self.th)
        self.h = gaussian_filter1d(gaussian_filter1d(h, 2.0, axis=1, mode="wrap"), 2.5, axis=0, mode="nearest")
        self.f = {}
        th3 = np.concatenate([self.th - 2 * np.pi, self.th, self.th + 2 * np.pi])
        for k, a in (("body", self.r), ("hull", self.h)):
            self.f[k] = RegularGridInterpolator((self.z, th3), np.concatenate([a, a, a], 1), bounds_error=False, fill_value=None)

    def shell(self, Z, TH, off, kind="hull"):
        """Z, TH, off broadcastable (nt, nth) -> points."""
        Z, TH, off = np.broadcast_arrays(Z, TH, off)
        r = self.f[kind](np.stack([np.clip(Z, 0.5, 1.5), TH], -1)) + off
        y = np.interp(Z, self.z, self.yc)
        c, s = np.cos(TH), np.sin(TH)
        return np.stack([r * s, y - r * c, Z], -1)


def rows(a, b, n):
    return np.linspace(a, b, n)[:, None]


def ang(a, b, n, closed=False):
    return D(np.linspace(a, b, n, endpoint=not closed))[None, :]


def rigid(part, **w):
    n = len(part.P)
    part.W = {k: np.full(n, v) for k, v in w.items()}
    return part


def R1(part, d):
    part.W = {k: np.broadcast_to(np.asarray(v, float), (len(part.P),)).copy() for k, v in d.items()}
    return part


def dome(name, body, key, c, pole, xdir, mat, phi_end, n_phi, n_az, r_fn, **kw):
    """Cap around `pole`; r_fn(phi, az) -> radius."""
    pole = unit(pole); X = unit(xdir - pole * (pole @ xdir)); Y = np.cross(pole, X)
    az = np.linspace(-np.pi, np.pi, n_az, endpoint=False)
    t = np.linspace(0, 1, n_phi) ** 0.9
    pe = phi_end(az) if callable(phi_end) else np.full(n_az, phi_end)
    PH = t[:, None] * pe[None, :]; AZ = np.broadcast_to(az, PH.shape)
    d = np.cos(PH)[..., None] * pole + np.sin(PH)[..., None] * (np.cos(AZ)[..., None] * X + np.sin(AZ)[..., None] * Y)
    P = np.asarray(c) + r_fn(PH, AZ, d)[..., None] * d
    P[0] = P[0].mean(0)
    return loft(name, P, mat, closed=True, outward=c, **kw)


def build(body, J, head):
    """J: canonical joint positions; head: dict of face landmarks. Returns the list of Parts."""
    T = Trunk(body, J); parts = []; add = parts.append

    def near(p, key="tights"):
        p.W = body.weights_at(p.P, key); return p

    def skirtW(p, amount=1.0, z_top=1.00, z_bot=0.82, mid=0.065):
        """Hanging parts follow the thighs from the hip joint down, left/right blended across the middle."""
        x, z = p.P[:, 0], p.P[:, 2]
        h = amount * smooth(z_top, z_bot, z); l = smooth(-mid, mid, x)
        p.W = {"DEF-hips": 1 - h, "DEF-thigh.L": h * l, "DEF-thigh.R": h * (1 - l)}; return p

    def plateW(p, armhole=False):
        """Steel should not crease: the spine joints are blended over 28 cm instead of 12, arms and shoulders do not pull."""
        z = p.P[:, 2]; c = ["DEF-hips", "DEF-spine.001", "DEF-spine.002", "DEF-spine.003"]
        S = [np.ones_like(z)] + [smooth(J[b][2] - 0.14, J[b][2] + 0.14, z) for b in c[1:]] + [np.zeros_like(z)]
        S[2], S[3] = np.minimum(S[1], S[2]), np.minimum(np.minimum(S[1], S[2]), S[3])
        W = {b: S[i] - S[i + 1] for i, b in enumerate(c)}
        if armhole:                                  # only the edge near the arm gives way to the shoulder
            k = smooth(1.31, 1.42, z) * smooth(0.09, 0.17, np.abs(p.P[:, 0])); N = body.weights_at(p.P, "tights")
            W = {b: (1 - k) * W.get(b, 0) + k * N.get(b, 0) for b in sorted(set(W) | set(N))}
        p.W = W; return p

    # ------------------------------------------------------------------ torso
    full = ang(-90, 270, 48, True)
    add(plateW(loft("torso_mail", T.shell(rows(1.24, 1.460, 10), ang(-90, 270, 40, True), 0.002 - 0.022 * smooth(1.34, 1.24, rows(1.24, 1.460, 10)), "body"), "mail"), True))
    add(near(loft("pelvis", np.concatenate([T.shell(rows(1.0, 0.86, 5), ang(-90, 270, 24, True), 0.006, "body"),
             np.stack([T.shell(np.array([[0.835]]), ang(-90, 270, 24, True), 0.0, "body")[0] * [k, 1, 1] * [1, k, 1]
                       + [0, 0, -0.02 * (1 - k)] for k in (0.7, 0.35, 0.02)])]), "wool")))

    top = lambda th: knots(np.rad2deg(np.abs((th + np.pi) % (2 * np.pi) - np.pi)),
                           [(0, 1.452), (28, 1.446), (50, 1.420), (70, 1.345), (90, 1.318), (110, 1.345), (130, 1.425), (152, 1.462), (180, 1.455)])
    th = ang(-90, 270, 56, True); a = (np.rad2deg(th) + 180) % 360 - 180
    t = np.linspace(0, 1, 16)[:, None]
    Z = 1.045 + t * (top(th) - 1.045)
    bell = np.exp(-((Z - 1.29) / 0.09) ** 2)
    off = 0.021 + 0.014 * np.exp(-(a / 34) ** 2) * bell + 0.005 * np.exp(-(a / 4.5) ** 2) \
        + 0.010 * smooth(1.09, 1.045, Z)
    back = np.abs(np.abs(a) - 180)
    off = off - 0.004 * np.exp(-(back / 6) ** 2) + 0.005 * np.exp(-((back - 28) / 14) ** 2) * np.exp(-((Z - 1.36) / 0.06) ** 2)
    add(plateW(loft("cuirass", T.shell(Z, th, off), "steel", thick=0.006, roll=0.002), True))

    pt = lambda a: 1.165 + 0.075 * np.exp(-(np.abs(a) / 24) ** 1.3) + 0.05 * np.exp(-(np.abs(np.abs(a) - 180) / 24) ** 1.3)
    t = np.linspace(0, 1, 8)[:, None]; Z = 1.040 + t * (pt(a) - 1.040)
    bell = np.exp(-((Z - 1.29) / 0.09) ** 2)
    off = 0.028 + 0.014 * np.exp(-(a / 34) ** 2) * bell + 0.005 * np.exp(-(a / 4.5) ** 2) + 0.012 * smooth(1.09, 1.040, Z)
    add(plateW(loft("plackart", T.shell(Z, th, off), "steel_trim", thick=0.005, roll=0.0015)))

    # ------------------------------------------------------------------ belt, faulds, skirt, tabard
    add(plateW(loft("belt", T.shell(rows(1.018, 1.066, 5), full, 0.047 + 0.002 * np.sin(np.linspace(0, np.pi, 5))[:, None]), "belt", thick=0.005, lip=1)))
    z0 = 1.04
    for i, (za, zb, o) in enumerate([(1.035, 0.965, 0.034), (0.985, 0.905, 0.042)]):
        t = np.linspace(0, 1, 5)[:, None]
        p = loft(f"fauld{i}", T.shell(za + (zb - za) * t, full, o + 0.012 * t), "steel_rivet", thick=0.005, lip=1)
        add(skirtW(p))
    wav = lambda th, t: 0.006 * t * np.sin(9 * th) + 0.004 * t * np.sin(5 * th + 1.0)
    t = np.linspace(0, 1, 13)[:, None]
    add(skirtW(loft("skirt", T.shell(0.99 + t * (0.715 - 0.99), ang(-90, 270, 56, True), 0.023 + 0.046 * t + wav(ang(-90, 270, 56, True), t)), "mail", thick=0.006, lip=9)))

    def panel(name, c, half, z1, n, extra, follow):
        t = np.linspace(0, 1, 14)[:, None]; s = np.linspace(-1, 1, n)[None, :]
        w = half * (0.88 + 0.22 * t)
        th = D(c) + D(1) * s * w
        zb = z1 - 0.045 * (1 - np.abs(s)) ** 1.0            # pointed hem
        Z = 1.035 + t * (zb - 1.035)
        fold = 0.007 * smooth(0.1, 0.9, t) * np.cos(s * np.pi * 2.6 + 0.4)
        o = np.interp(Z, [0.6, 0.86, 0.93, 1.035], [0.088, 0.086, 0.069, 0.044]) + extra + fold
        return skirtW(loft(name, T.shell(Z, th, o), "tabard", closed=False, thick=0.005, lip=3), follow, 1.0, 0.81, 0.085)
    add(panel("tabard_front", 0, 27, 0.645, 13, 0.0, 1.0))
    add(panel("tabard_back", 180, 36, 0.700, 17, 0.040, 0.85))      # hangs behind both legs, so it follows them less

    # tassets (side plates)
    t = np.linspace(0, 1, 9)[:, None]; s = np.linspace(-1, 1, 11)[None, :]
    th = D(78) + D(30) * s * (1 + 0.10 * t); Z = 0.925 + t * (0.745 + 0.030 * np.abs(s) ** 2.5 - 0.925)
    p = loft("tasset.L", T.shell(Z, th, 0.058 + 0.012 * t + 0.006 * np.exp(-(s / 0.15) ** 2)), "steel_trim", closed=False, thick=0.006, roll=0.0015)
    x = smooth(0.985, 0.86, p.P[:, 2])
    p.W = {"DEF-hips": 1 - x, "DEF-thigh.L": x}; add(p)

    # buckle and pouch
    yb = T.shell(np.array([[1.042]]), np.array([[0.0]]), 0.054)[0, 0]
    add(plateW(box("buckle", yb, (0.062, 0.012, 0.056), "brass")))
    q = T.shell(np.array([[0.985]]), np.array([[D(-128)]]), 0.070)[0, 0]
    ax = np.stack([[np.cos(D(-128)), np.sin(D(-128)), 0], [-np.sin(D(-128)), np.cos(D(-128)), 0], [0, 0, 1]], 1)
    add(R1(box("pouch", q, (0.095, 0.050, 0.10), "leather", ax, 0.6), {"DEF-hips": 1.0}))

    # ------------------------------------------------------------------ cowl and scarf tails
    neck = np.array([0, J["DEF-neck"][1] + 0.012, 0])
    prof = np.array([(0.066, 1.505), (0.072, 1.532), (0.088, 1.545), (0.106, 1.538), (0.120, 1.518), (0.128, 1.494), (0.126, 1.468), (0.116, 1.440), (0.105, 1.415)])
    th = np.linspace(-np.pi / 2, 1.5 * np.pi, 48, endpoint=False)
    P = np.zeros((len(prof), 48, 3))
    for i, (r, z) in enumerate(prof):
        k = i / (len(prof) - 1)
        w = 1 + 0.18 * k * np.sin(th) ** 2
        rr = r * w + 0.009 * np.sin(3 * th + 7 * k) * np.sin(np.pi * k) + 0.007 * np.sin(5 * th - 11 * k) * np.sin(np.pi * k)
        fr = 0.5 + 0.5 * np.cos(th)
        P[i] = np.stack([rr * np.sin(th), neck[1] - rr * np.cos(th) * (1 - 0.06 * k), z - 0.024 * fr * (0.4 + k) + 0.010 * (1 - fr) + 0.004 * np.sin(4 * th + 3 * k)], 1)
    p = near(loft("cowl", P, "scarf", thick=0.006, lip=2), "tights")
    hw = 0.35 * smooth(1.50, 1.55, p.P[:, 2])
    p.W = {k: v * (1 - hw) for k, v in p.W.items()}; p.W["DEF-neck"] = p.W.get("DEF-neck", 0) + hw; add(p)

    # padded collar: closes the gap between beard, aventail and scarf (and replaces the neck skin)
    zc = np.linspace(1.478, 1.600, 6); th = np.linspace(-np.pi / 2, 1.5 * np.pi, 24, endpoint=False)
    yn = np.interp(zc, [1.478, 1.600], [neck[1], neck[1] - 0.016]); C = np.column_stack([0 * zc, yn, zc])
    r = np.clip(sections(body, "head", C, np.tile(FRONT, (6, 1)), np.tile(LEFT, (6, 1)), th, 1.5, 1.0), 0.04, 0.075) + 0.007
    p = loft("collar", place(C, np.tile(FRONT, (6, 1)), np.tile(LEFT, (6, 1)), th, r), "gambeson")
    k = smooth(1.49, 1.60, p.P[:, 2]); p.W = {"DEF-spine.003": (1 - k) * 0.5, "DEF-neck": 0.5 + 0 * k, "DEF-head": 0.5 * k}; add(p)

    # ------------------------------------------------------------------ arms (left side; mirrored at the end)
    S0, E0, H0 = J["DEF-upper_arm.L"], J["DEF-forearm.L"], J["DEF-hand.L"]
    def arm(name, x0, x1, n, off, mat, nth=20, s_th=1.0, ex=None, xs=None, **kw):
        xs = np.linspace(x0, x1, n) if xs is None else np.asarray(xs)
        C = np.column_stack([xs, np.interp(xs, [S0[0], E0[0], H0[0]], [S0[1], E0[1], H0[1]]), np.interp(xs, [S0[0], E0[0], H0[0]], [S0[2], E0[2], H0[2]])])
        th = np.linspace(-np.pi, np.pi, nth, endpoint=False)
        r = sections(body, "arm.L", C, np.tile(UP, (n, 1)), np.tile(-FRONT, (n, 1)), th, s_th, 0.8)
        o = off if ex is None else off + ex(np.linspace(0, 1, n)[:, None], th[None, :])
        return loft(name, place(C, np.tile(UP, (n, 1)), np.tile(-FRONT, (n, 1)), th, r + o), mat, **kw)
    ua, fa = E0[0] - S0[0], H0[0] - E0[0]
    xs = np.concatenate([np.linspace(S0[0] - 0.05, S0[0] + 0.55 * ua, 9)])
    add(near(arm("sleeve_mail.L", 0, 0, len(xs), 0.016, "mail", 24, xs=xs, ex=lambda t, th: 0.006 * smooth(0.6, 1, t), thick=0.005, lip=1)))
    # padded sleeve: the clips twist the forearm by more than 90 degrees, which would wring a smoothly skinned elbow like a
    # candy wrapper. So the elbow is a ball joint: two rigid tubes that both end in a half sphere centred on the joint.
    re = 0.058
    def tube(name, x0, r0, side, bone, r):
        k = np.linspace(0, np.pi / 2 * 0.96, 6)[1:]
        xs = np.concatenate([np.linspace(x0, E0[0], 4), E0[0] + side * r * np.sin(k)]); rr = np.concatenate([np.linspace(r0, r, 4), r * np.cos(k)])
        th = np.linspace(-np.pi, np.pi, 18, endpoint=False); n = len(xs)
        C = np.column_stack([xs, np.interp(xs, [S0[0], E0[0], H0[0]], [S0[1], E0[1], H0[1]]), np.full(n, E0[2])])
        P = place(C, np.tile(UP, (n, 1)), np.tile(-FRONT, (n, 1)), th, np.broadcast_to(rr[:, None], (n, 18)))
        add(R1(loft(name, P, "gambeson"), {bone: 1.0}))
    tube("sleeve_up.L", S0[0] + 0.42 * ua, 0.064, 1, "DEF-upper_arm.L", re)
    tube("sleeve_fore.L", E0[0] + 0.30 * fa, 0.055, -1, "DEF-forearm.L", re - 0.002)
    p = arm("vambrace.L", E0[0] + 0.24 * fa, H0[0] - 0.004, 10, 0.013, "steel_trim", 24,
            ex=lambda t, th: 0.012 * smooth(0.25, 0, t) + 0.006 * smooth(0.8, 1, t) + 0.004 * np.exp(-(th / 0.22) ** 2), thick=0.005, roll=0.0015)
    add(R1(p, {"DEF-forearm.L": 1.0}))
    for i, f in enumerate((0.42, 0.74)):
        p = arm(f"vstrap{i}.L", E0[0] + (f - 0.035) * fa, E0[0] + (f + 0.035) * fa, 3, 0.0185, "leather", 20, thick=0.004, lip=1)
        add(R1(p, {"DEF-forearm.L": 1.0}))

    # elbow cop: the elbow points backwards (+Y) in this T-pose
    def cap_r(base, key, c, off, s=1.0):
        def f(ph, az, d):
            r = np.array([[body.radius(key, np.asarray(c), v, 0.4, base) for v in row] for row in d])
            r = np.clip(r, 0, base * 1.3)
            r = gaussian_filter1d(gaussian_filter1d(r, 1.5, axis=1, mode="wrap"), 1.2, axis=0, mode="nearest")
            return np.clip(r, base * 0.8, base * 1.15) + off
        return f
    p = dome("elbow.L", body, "arm.L", E0, np.array([0.30, 1, 0]), UP, "steel_trim", D(74), 7, 20, lambda ph, az, d: re + 0.007 + 0.006 * np.cos(ph) ** 2 + 0.004 * np.exp(-(np.sin(ph) * np.cos(az) / 0.12) ** 2), thick=0.005, roll=0.0015)
    add(R1(p, {"DEF-upper_arm.L": 1.0}))

    # pauldron: a dome centred on the shoulder joint, so it can turn with the arm without leaving the shoulder
    c = S0 + np.array([0.004, -0.002, 0.004])
    def pr(ph, az, d):
        x, y = np.sin(ph) * np.cos(az), np.sin(ph) * np.sin(az)       # x: outwards along the arm
        return 0.104 + 0.018 * np.clip(x, 0, 1) + 0.010 * np.cos(ph) + 0.004 * np.exp(-(y / 0.10) ** 2)
    pe = lambda az: knots(np.rad2deg(np.abs(az)), [(0, D(63)), (50, D(72)), (90, D(88)), (130, D(74)), (180, D(56))])
    p = dome("pauldron.L", body, None, c, UP, LEFT, "steel_trim", pe, 9, 32, pr, thick=0.006, roll=0.002)
    n = smooth(S0[0] + 0.02, S0[0] - 0.09, p.P[:, 0]) * 0.45
    add(R1(p, {"DEF-upper_arm.L": 1 - n, "DEF-shoulder.L": n}))
    for i, (xa, xb, r0, r1, half) in enumerate([(0.058, 0.128, 0.098, 0.090, 100), (0.100, 0.168, 0.090, 0.080, 95)]):
        t = np.linspace(0, 1, 5)[:, None]; th = D(np.linspace(-half, half, 17))[None, :]
        x = S0[0] + xa + (xb - xa) * (t - 0.18 * t * (np.abs(th) / D(half)) ** 2)
        r = r0 + (r1 - r0) * t + 0.004 * np.exp(-(th / 0.10) ** 2) - 0.012 * (np.abs(th) / D(half)) ** 2
        P = np.stack(np.broadcast_arrays(x, c[1] + r * np.sin(th), c[2] - 0.006 + r * np.cos(th)), -1)
        p = loft(f"lame{i}.L", P, "steel_rivet", closed=False, thick=0.005, lip=1, outward=[S0[0] + xa, c[1], c[2] - 0.05])
        add(R1(p, {"DEF-upper_arm.L": 1.0}))

    # back-of-hand plate over the glove
    kn = J["DEF-f_middle.01.L"]; t = np.linspace(0, 1, 6)[:, None]; s = np.linspace(-1, 1, 9)[None, :]
    X = H0[0] - 0.012 + (kn[0] - H0[0] + 0.022) * t + 0.010 * t * (1 - s ** 2); Y = kn[1] * t + H0[1] * (1 - t) + s * (0.036 + 0.010 * t)
    Zt = np.array([[0.25 - body.radius("hand.L", np.array([X[i, j], np.clip(Y[i, j], H0[1] - .036, H0[1] + .036), 1.36]), UP, 0.25, np.nan) for j in range(9)] for i in range(6)])
    Zt = 1.36 + 0.25 - np.where(np.isnan(Zt), np.nanmax(Zt), Zt); Zt = gaussian_filter1d(gaussian_filter1d(Zt, 1.2, axis=1, mode="nearest"), 1.0, axis=0, mode="nearest")
    P = np.stack(np.broadcast_arrays(X, Y, Zt + 0.0075 - 0.010 * np.abs(s) ** 3), -1)
    add(R1(loft("handplate.L", P, "steel_rivet", closed=False, thick=0.003, lip=1, outward=P.mean((0, 1)) - [0, 0, 0.05]), {"DEF-hand.L": 1.0}))

    # ------------------------------------------------------------------ legs
    K0, A0, H1, T0 = J["DEF-shin.L"], J["DEF-foot.L"], J["DEF-thigh.L"], J["DEF-toe.L"]
    def leg(name, zs, off, mat, nth=22, ex=None, s_th=1.0, clamp=False, **kw):
        zs = np.asarray(zs, float); n = len(zs); o = np.argsort([A0[2], K0[2], H1[2]])
        zz = np.array([A0[2], K0[2], H1[2]])[o]
        C = np.column_stack([np.interp(zs, zz, np.array([A0[0], K0[0], H1[0]])[o]), np.interp(zs, zz, np.array([A0[1], K0[1], H1[1]])[o]), zs])
        th = np.linspace(-np.pi / 2, 1.5 * np.pi, nth, endpoint=False)
        r = sections(body, "leg.L", C, np.tile(FRONT, (n, 1)), np.tile(LEFT, (n, 1)), th, s_th, 0.8)
        if clamp:
            P0 = place(C, np.tile(FRONT, (n, 1)), np.tile(LEFT, (n, 1)), th, r + off)
            for i, z in enumerate(zs):
                yc = np.interp(z, T.z, T.yc); q = P0[i, :, :2] - [0, yc]
                rad = np.hypot(q[:, 0], q[:, 1]); az = np.arctan2(q[:, 0], -q[:, 1])
                lim = T.f["hull"](np.stack([np.full(nth, np.clip(z, 0.5, 1.5)), az], -1)) + 0.004
                k = np.minimum(1, lim / rad); wz = float(smooth(0.64, 0.72, z))
                P0[i, :, :2] = [0, yc] + q * (1 - wz + wz * k)[:, None]
            r = np.linalg.norm(P0 - C[:, None], axis=2) - off
        oo = off if ex is None else off + ex(np.linspace(0, 1, n)[:, None], ((th + np.pi) % (2 * np.pi) - np.pi)[None, :], zs[:, None])
        return loft(name, place(C, np.tile(FRONT, (n, 1)), np.tile(LEFT, (n, 1)), th, r + oo), mat, **kw)
    zs = np.concatenate([np.linspace(0.885, 0.62, 8), np.linspace(0.59, 0.47, 7), np.linspace(0.44, 0.36, 3)])
    p = near(leg("trouser.L", zs, 0.010, "wool", 24, clamp=True, ex=lambda t, th, z: 0.004 * np.sin(z * 85 + 2 * np.sin(th)) * smooth(0.9, 0.7, z)))
    # above mid thigh use exactly the skirt's blend, so skirt and leg keep their distance when the hip flexes
    x, z = p.P[:, 0], p.P[:, 2]; k = smooth(0.66, 0.74, z); h = 0.98 * smooth(1.00, 0.82, z); l = smooth(-0.065, 0.065, x)
    p.W = {b: w * (1 - k) for b, w in p.W.items()}
    for b, w in (("DEF-hips", 1 - h), ("DEF-thigh.L", h * l), ("DEF-thigh.R", h * (1 - l))): p.W[b] = p.W.get(b, 0) + k * w
    add(p)
    p = leg("greave.L", np.linspace(0.478, 0.135, 13), 0.014, "steel_trim", 26, thick=0.005, roll=0.0015,
            ex=lambda t, th, z: 0.010 * smooth(0.18, 0, t) + 0.008 * smooth(0.85, 1, t) + 0.006 * np.exp(-(th / 0.16) ** 2) + 0.012 * smooth(0.12, 0, t) * np.exp(-(th / 0.6) ** 2))
    add(R1(p, {"DEF-shin.L": 1.0}))
    for i, z in enumerate((0.36, 0.215)):
        add(R1(leg(f"gstrap{i}.L", [z + 0.013, z, z - 0.013], 0.0195, "leather", 22, thick=0.004, lip=1), {"DEF-shin.L": 1.0}))
    kc = K0 + np.array([0.0, 0.004, 0.004])
    f1 = cap_r(0.055, "leg.L", kc, 0.026)
    def kr(ph, az, d):
        return f1(ph, az, d) + 0.007 * np.exp(-(np.sin(ph) * np.sin(az) / 0.12) ** 2) * np.cos(ph)
    kp = lambda az: knots(np.rad2deg(np.abs(az)), [(0, D(72)), (60, D(76)), (90, D(90)), (120, D(76)), (180, D(66))])
    p = dome("knee.L", body, "leg.L", kc, FRONT, UP, "steel_trim", kp, 8, 24, kr, thick=0.005, roll=0.002)
    add(R1(p, {"DEF-thigh.L": 0.5, "DEF-shin.L": 0.5}))
    # boots: shaft + foot + sole
    add(near(leg("boot_shaft.L", np.linspace(0.185, 0.085, 7), 0.008, "leather", 22)))
    foot = body.co[(body.W["DEF-foot.L"] + body.W["DEF-toe.L"] > 0.5) & (body.co[:, 2] < 0.13)]
    y0, y1 = foot[:, 1].max() + 0.006, foot[:, 1].min() - 0.010
    s = np.array([0, 0.012, 0.045, 0.11, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.79, 0.87, 0.935, 0.98, 1.0])
    yy = y0 + (y1 - y0) * s
    inn = np.clip(yy, foot[:, 1].min() + 0.012, foot[:, 1].max() - 0.012)
    cx = np.array([foot[np.abs(foot[:, 1] - v) < 0.014][:, 0] for v in inn], dtype=object)
    cx = gaussian_filter1d(np.array([(c.min() + c.max()) / 2 for c in cx]), 1.5)
    th = np.linspace(-np.pi / 2, 1.5 * np.pi, 20, endpoint=False)
    C = np.column_stack([cx, inn, np.full(15, 0.042)])
    r = sections(body, "leg.L", C, np.tile(UP, (15, 1)), np.tile(LEFT, (15, 1)), th, 1.0, 1.0)
    topz = np.interp(yy, [y1, y1 + 0.05, -0.06, 0.0, 0.05, y0], [0.050, 0.058, 0.083, 0.115, 0.115, 0.10])
    cap = np.where(np.cos(th)[None, :] > 0.05, (topz[:, None] - 0.042) / np.maximum(np.cos(th)[None, :], 0.05), 9)
    r = np.minimum(r + 0.009, cap)
    r = gaussian_filter1d(r, 0.7, axis=1, mode="wrap")
    e = np.minimum(np.abs(yy - y0) / 0.045, 1); e2 = np.minimum(np.abs(yy - y1) / 0.055, 1)
    r = r * (np.sqrt(1 - (1 - e) ** 2) * np.sqrt(1 - (1 - e2) ** 2.4))[:, None]
    C2 = C.copy(); C2[:, 1] = yy
    P = place(C2, np.tile(UP, (15, 1)), np.tile(LEFT, (15, 1)), th, r)
    P[..., 2] = np.maximum(P[..., 2], 0.006)
    add(near(loft("boot_foot.L", P, "leather")))
    # sole
    fo = P[2:-1].reshape(-1, 3); fo = fo[fo[:, 2] < 0.035]
    cc = np.array([fo[:, 0].mean(), (y0 + y1) / 2]); th = np.linspace(-np.pi, np.pi, 28, endpoint=False)
    dd = np.stack([np.sin(th), -np.cos(th)], 1)
    from scipy.spatial import ConvexHull
    eq = ConvexHull(fo[:, :2] - cc).equations; den = eq[:, :2] @ dd.T
    rs = np.where(den > 1e-9, -eq[:, 2:3] / np.where(den > 1e-9, den, 1), np.inf).min(0) + 0.004
    prof = [(0.02, 0.0), (0.97, 0.0), (1.0, 0.004), (1.0, 0.020), (0.95, 0.023), (0.6, 0.023)]
    P = np.stack([np.column_stack([cc + dd * (rs * k)[:, None], np.full(28, z)]) for k, z in prof])
    add(near(loft("sole.L", P, "sole")))
    strap = leg("ankle_strap.L", [0.128, 0.113, 0.098], 0.0165, "belt", 20, thick=0.004, lip=1)
    add(near(strap))

    # ------------------------------------------------------------------ helm
    hc = head["center"]; HR = lambda ph, az, d: np.array([[body.radius("skull", hc, v, 0.4, np.nan) for v in row] for row in d])
    azs = D(np.array([-180, -160, -140, -120, -105, -90, -78, -68, -60, -54, -49, -45, -40, -32, -22, -11, 0, 11, 22, 32, 40, 45, 49, 54, 60, 68, 78, 90, 105, 120, 140, 160.0]))
    end = lambda a: D(knots(np.abs(np.rad2deg(a)), [(0, head["phi_brow"]), (30, head["phi_brow"] + 1), (41, head["phi_brow"] + 7), (49, 118), (56, 134), (66, 139), (80, 134), (100, 124), (140, 122), (180, 124)]))
    # radius field on a regular (phi, az) grid, smoothed, then sampled
    ga = np.linspace(-np.pi, np.pi, 48, endpoint=False); gp = np.linspace(0, D(150), 31)
    PH, AZ = np.meshgrid(gp, ga, indexing="ij")
    dirs = lambda PH, AZ: np.cos(PH)[..., None] * UP + np.sin(PH)[..., None] * (np.cos(AZ)[..., None] * FRONT + np.sin(AZ)[..., None] * LEFT)
    r = fill_nan(HR(PH, AZ, dirs(PH, AZ)))
    r[0] = r[0].mean()
    r = np.maximum(gaussian_filter1d(gaussian_filter1d(r, 2.2, axis=1, mode="wrap"), 2.0, axis=0, mode="nearest"), 0)
    r[gp > D(95)] = np.maximum(r[gp > D(95)], 0)
    g3 = np.concatenate([ga - 2 * np.pi, ga, ga + 2 * np.pi])
    hf = RegularGridInterpolator((gp, g3), np.concatenate([r, r, r], 1), bounds_error=False, fill_value=None)
    helmr = lambda PH, AZ, off: hf(np.stack([PH, AZ], -1)) + off + 0.016 * np.exp(-(PH / D(30)) ** 2)
    t = np.linspace(0, 1, 17)[:, None]; PH = t * end(azs)[None, :]; AZ = np.broadcast_to(azs, PH.shape)
    P = hc + helmr(PH, AZ, 0.017 + 0.004 * np.exp(-(AZ / D(6)) ** 2) * smooth(D(20), D(60), PH))[..., None] * dirs(PH, AZ); P[0] = P[0].mean(0)
    add(R1(loft("helm", P, "helm", thick=0.006, roll=0.0015, outward=hc), {"DEF-head": 1.0}))
    # nasal
    zt, zb = head["brow"][2] + 0.030, head["nose"][2] - 0.004
    n = 8; z = np.linspace(zt, zb, n); w = np.interp(z, [zb, zb + 0.02, zt - 0.02, zt], [0.0135, 0.0105, 0.0105, 0.019])
    ph_t = np.arccos(np.clip((zt - hc[2]) / 0.12, -1, 1))
    ytop = P[np.argmin(np.abs(P[:, 16, 2] - zt)), 16, 1]
    y = np.interp(z, [zb, head["brow"][2], zt], [head["nose"][1] - 0.012, min(head["brow"][1] - 0.014, head["nose"][1] + 0.004), ytop - 0.003])
    s = np.linspace(-1, 1, 7)
    Q = np.stack([np.column_stack([s * w[i], y[i] + 0.006 * np.abs(s) ** 1.7, np.full(7, z[i])]) for i in range(n)])
    add(R1(loft("nasal", Q, "brass", closed=False, thick=0.005, lip=2, outward=hc), {"DEF-head": 1.0}))
    # crest: a brush from forehead to nape
    n = 40; u = np.linspace(0, 1, n); an = D(-58 + 178 * u)
    PHc = np.abs(an); AZc = np.where(an < 0, 0.0, np.pi)
    base = hc + helmr(PHc, AZc, 0.018)[:, None] * dirs(PHc, AZc)
    base = gaussian_filter1d(base, 1.0, axis=0, mode="nearest")
    X, _ = path_frames(base, UP); T_ = unit(np.gradient(base, axis=0)); nrm = unit(np.cross(LEFT, T_)); nrm *= np.sign(np.sum(nrm * (base - hc), 1))[:, None]
    hgt = 0.076 * np.sin(np.pi * np.clip(0.10 + 0.86 * u, 0, 1)) ** 0.55 * (0.80 + 0.35 * u)
    jag = 1 + 0.010 * np.where(np.arange(n) % 2 == 0, 1, -1) + 0.018 * np.sin(np.arange(n) * 2.3) + 0.02 * np.sin(np.arange(n) * 0.9)
    lean = T_ * 0.030
    prof = [(-0.010, 0.009), (0.12, 0.0125), (0.45, 0.0190), (0.80, 0.0180), (1.0, 0.006), (1.0, -0.006), (0.80, -0.0180), (0.45, -0.0190), (0.12, -0.0125), (-0.010, -0.009)]
    P = np.zeros((n, 10, 3))
    for j, (h, w) in enumerate(prof):
        k = np.maximum(h, 0)
        P[:, j] = base + nrm * (h * hgt * (jag if h > 0.7 else 1))[:, None] + LEFT * w + lean * k ** 2
    P[0] = P[0].mean(0); P[-1] = P[-1].mean(0)
    add(R1(loft("crest", P, "plume", closed=True), {"DEF-head": 1.0}))
    hold = np.stack([np.stack([base + nrm * h + LEFT * w for h, w in [(-0.006, 0.013), (0.010, 0.012), (0.014, 0.009)]], 1),
                     np.stack([base + nrm * h - LEFT * w for h, w in [(0.014, 0.009), (0.010, 0.012), (-0.006, 0.013)]], 1)], 1).reshape(n, 6, 3)
    hold[0], hold[-1] = hold[0].mean(0) + [0, 0, 0.004], hold[-1].mean(0)      # close the ends of the channel
    add(R1(loft("crest_holder", hold, "brass", closed=False), {"DEF-head": 1.0}))
    # aventail
    th = D(np.linspace(54, 306, 39))[None, :]; t = np.linspace(0, 1, 7)[:, None]
    AZ = np.broadcast_to((th + np.pi) % (2 * np.pi) - np.pi, (7, 39)); start = end(AZ[0]) - D(9)
    top_ = hc + helmr(start, AZ[0], 0.010)[:, None] * dirs(start, AZ[0])
    rb = 0.112 * (1 + 0.16 * np.sin(th[0]) ** 2)
    bot = np.stack([rb * np.sin(th[0]), neck[1] - rb * np.cos(th[0]) * 0.95, np.full(39, 1.488)], 1)
    P = top_[None] * (1 - t[..., None]) + bot[None] * t[..., None]
    d = P - np.array([0, neck[1], 0]); d[..., 2] = 0
    P = P + unit(d) * (0.008 * np.sin(np.pi * t))[..., None]
    p = loft("aventail", P, "mail", closed=False, thick=0.004, lip=1)
    z = p.P[:, 2]; k = smooth(1.49, 1.62, z)
    p.W = {"DEF-head": 0.15 + 0.85 * k, "DEF-neck": 0.45 * (1 - k), "DEF-spine.003": 0.40 * (1 - k)}; add(p)

    parts += [mirror(p) for p in parts if p.name.endswith(".L")]
    return parts, dict(helmr=helmr, helm_end=end)
