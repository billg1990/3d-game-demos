"""Texture painter: packs one rectangular chart per part into an atlas and paints it analytically with numpy.

Because every chart is a parameter grid, each texel knows its 3D position, its distance to the plate edge, its
ambient occlusion and its position along the part. No image is loaded from disk and no Cycles bake is needed.
Colours are written in sRGB; height (metres) becomes a tangent-space normal map (+Y up, glTF convention).
"""
from __future__ import annotations

import numpy as np

from gridparts import smooth

RNG = np.random.default_rng(20261229)
_H = RNG.random((64, 64, 64)).astype(np.float32)


def vnoise(p):
    """value noise in 0..1, p in lattice units, period 64"""
    i = np.floor(p).astype(np.int64)
    f = (p - i).astype(np.float32)
    f = f * f * (3 - 2 * f)
    i0, i1 = i & 63, (i + 1) & 63
    x0, y0, z0 = i0[..., 0], i0[..., 1], i0[..., 2]
    x1, y1, z1 = i1[..., 0], i1[..., 1], i1[..., 2]
    fx, fy, fz = f[..., 0], f[..., 1], f[..., 2]
    a = _H[x0, y0, z0] * (1 - fx) + _H[x1, y0, z0] * fx
    b = _H[x0, y1, z0] * (1 - fx) + _H[x1, y1, z0] * fx
    c = _H[x0, y0, z1] * (1 - fx) + _H[x1, y0, z1] * fx
    d = _H[x0, y1, z1] * (1 - fx) + _H[x1, y1, z1] * fx
    return (a * (1 - fy) + b * fy) * (1 - fz) + (c * (1 - fy) + d * fy) * fz


def fbm(p, octaves=4):
    s, a, tot = 0.0, 0.5, 0.0
    for o in range(octaves):
        s = s + a * vnoise(p * (2 ** o) + 11.3 * o)
        tot += a
        a *= 0.5
    return s / tot


def mix(a, b, t):
    t = np.asarray(t)
    if np.ndim(a) and np.ndim(a) == 1:
        a = np.asarray(a, np.float32)
    if np.ndim(b) and np.ndim(b) == 1:
        b = np.asarray(b, np.float32)
    return a * (1 - t[..., None]) + b * t[..., None]


GRIME = (0.10, 0.085, 0.07)
# A palette is a livery: every colour of the knight. All values sRGB, dark and light end of a noise ramp unless noted.
PALETTES = {
    "crimson": dict(STEEL_D=(0.47, 0.495, 0.53), STEEL_L=(0.76, 0.78, 0.80), GLOVE_STEEL=((0.46, 0.48, 0.51), (0.76, 0.78, 0.80)),
                    WEAR=(0.92, 0.925, 0.93),
                    BRASS_D=(0.56, 0.38, 0.15), BRASS_L=(0.95, 0.76, 0.42), BRASS_WEAR=(1.0, 0.88, 0.58),
                    LEATHER_D=(0.13, 0.075, 0.045), LEATHER_L=(0.36, 0.21, 0.12), LEATHER_WEAR=(0.50, 0.33, 0.20),
                    CLOTH_D=(0.30, 0.012, 0.025), CLOTH_L=(0.66, 0.05, 0.065), CLOTH_SHADE=(0.07, 0.006, 0.012),
                    LINING=(0.115, 0.018, 0.024),
                    HEM_D=(0.44, 0.27, 0.08), HEM_L=(0.90, 0.67, 0.30), HEM_PATTERN=(0.30, 0.02, 0.03),
                    PLUME_D=(0.26, 0.008, 0.02), PLUME_L=(0.78, 0.07, 0.07), PLUME_SHADE=(0.09, 0.004, 0.012)),
    # blackened steel, silver edges, azure cloth, white plume
    "azure": dict(STEEL_D=(0.235, 0.255, 0.295), STEEL_L=(0.475, 0.505, 0.56), GLOVE_STEEL=((0.25, 0.27, 0.31), (0.50, 0.53, 0.585)),
                  WEAR=(0.74, 0.76, 0.80),
                  BRASS_D=(0.62, 0.62, 0.61), BRASS_L=(0.95, 0.94, 0.90), BRASS_WEAR=(1.0, 0.99, 0.96),
                  LEATHER_D=(0.10, 0.070, 0.050), LEATHER_L=(0.30, 0.20, 0.135), LEATHER_WEAR=(0.46, 0.34, 0.23),
                  CLOTH_D=(0.015, 0.11, 0.30), CLOTH_L=(0.06, 0.36, 0.72), CLOTH_SHADE=(0.004, 0.022, 0.07),
                  LINING=(0.022, 0.050, 0.105),
                  HEM_D=(0.52, 0.52, 0.50), HEM_L=(0.93, 0.92, 0.87), HEM_PATTERN=(0.03, 0.17, 0.42),
                  PLUME_D=(0.50, 0.50, 0.50), PLUME_L=(0.97, 0.96, 0.93), PLUME_SHADE=(0.22, 0.24, 0.29)),
}


def use_palette(name):
    """choose the livery (call before knight_design is imported)"""
    globals().update(PALETTES[name])
    globals()["BRASS_M"] = tuple(0.40 * a + 0.60 * b for a, b in zip(PALETTES[name]["BRASS_D"], PALETTES[name]["BRASS_L"]))


use_palette("crimson")


class Ctx:
    """Per-texel fields of one chart."""


def along_noise(c, ks, kt, seed):
    """noise coordinates stretched along s, seamless around closed parts"""
    if c.part.closed:
        a = c.s / c.part.U[-1] * 2 * np.pi
        r = c.part.U[-1] / (2 * np.pi) * ks
        return np.stack([r * np.cos(a) + 40, r * np.sin(a) + 40 + seed, c.t * kt], -1)
    return np.stack([c.s * ks, c.t * kt, c.s * 0 + seed], -1)


def metal_paint(c, dark, light, rough0):
    n1 = fbm(c.P * 9.0)
    n2 = fbm(c.P * 70.0, 3)
    brushed = fbm(along_noise(c, 60, 900, 3.1), 3)
    v = np.clip(0.46 + 0.9 * (n1 - 0.5) + 0.35 * (brushed - 0.5) + 0.25 * (n2 - 0.5), 0, 1)
    c.col = mix(dark, light, v)
    c.metal = np.ones_like(v)
    c.rough = np.clip(rough0 + 0.22 * (n2 - 0.5) + 0.16 * (n1 - 0.5) + 0.10 * (brushed - 0.5), 0.2, 0.9)
    c.h = c.h + 0.0011 * (fbm(c.P * 26.0, 2) - 0.5) + 0.00010 * (brushed - 0.5)
    return n1, n2


def scratches(c, amount=1.0):
    q = fbm(np.stack([c.P[..., 0] * 230 + c.P[..., 2] * 190, c.P[..., 1] * 230 - c.P[..., 2] * 60, c.P[..., 2] * 30], -1), 2)
    k = smooth(0.80, 0.90, q) * amount * smooth(0.45, 0.65, fbm(c.P * 14 + 5))
    c.col = mix(c.col, WEAR, 0.42 * k)
    c.h = c.h - 0.00012 * k


def grime_and_wear(c, wear_col=None, wear=1.0):
    wear_col = WEAR if wear_col is None else wear_col
    n = fbm(c.P * 30.0 + 3.0)
    cav = np.clip(1 - c.ao, 0, 1)
    g = np.clip(cav ** 1.25 * 1.15 + 0.35 * smooth(0.56, 0.80, n) * smooth(0.1, 0.5, cav), 0, 0.92)
    c.col = mix(c.col, GRIME, g * 0.80)
    c.metal = c.metal * (1 - 0.35 * g)
    c.rough = np.clip(c.rough + 0.30 * g, 0, 1)
    e = np.where(c.rim > 0.05, 1.0, smooth(0.006, 0.0, c.ed)) * smooth(0.30, 0.62, n)
    e = np.clip(e + 0.8 * smooth(0.18, 0.6, c.ridge) * smooth(0.25, 0.6, n), 0, 1) * wear * smooth(0.25, 0.7, c.ao)
    c.col = mix(c.col, wear_col, 0.65 * e)
    c.rough = c.rough - 0.12 * e


def rivets(c, pts, r=0.0042, brass=True):
    """pts: list of (fu, fv) in the designed surface's 0..1 coordinates"""
    for fu, fv in pts:
        s0, t0 = np.interp(fu, c.part.fu_u, c.part.U_u), np.interp(fv, c.part.fv_u, c.part.V_u)
        d = np.hypot(c.s - s0, c.t - t0) / r
        dome = np.sqrt(np.clip(1 - d * d, 0, 1))
        c.h = c.h + dome * r * 0.6
        m = smooth(1.05, 0.9, d)
        col = mix(BRASS_D, BRASS_L, np.clip(0.35 + 0.6 * dome, 0, 1)) if brass else mix(STEEL_D, STEEL_L, 0.3 + 0.7 * dome)
        c.col = c.col * (1 - m[..., None]) + col * m[..., None]
        ringd = smooth(1.7, 1.05, d) * (1 - m)
        c.col = mix(c.col, GRIME, 0.7 * ringd)


def trim_band(c, w, flat=0.0):
    """brass edging that covers the rolled rim and w metres of the plate"""
    m = np.where(c.rim > 0.05, 1.0, smooth(w + 0.0008, w - 0.0008, c.ed))
    n1 = fbm(c.P * 20.0 + 1.7)
    n2 = fbm(c.P * 90.0, 2)
    col = mix(BRASS_D, BRASS_L, np.clip(0.55 + 0.9 * (n1 - 0.5) + 0.3 * (n2 - 0.5), 0, 1))
    c.col = c.col * (1 - m[..., None]) + col * m[..., None]
    c.rough = c.rough * (1 - m) + (0.36 + 0.25 * (n2 - 0.5)) * m
    c.metal = np.maximum(c.metal, m)
    c.h = c.h + 0.0011 * m
    line = np.exp(-((c.ed - w - 0.0016) / 0.0011) ** 2) * (c.rim < 0.05)
    c.col = mix(c.col, GRIME, 0.75 * line)


def engraved(c, dist, w=0.0013, depth=0.0007):
    line = np.exp(-((c.ed - dist) / w) ** 2) * (c.rim < 0.05)
    c.h = c.h - depth * line
    c.col = mix(c.col, GRIME, 0.55 * line)


# ---------------------------------------------------------------- styles
def style_steel(c, trim=0.0, line=0.0, rivet=(), rivet_r=0.0042, tone=0.0, rough=0.40, extra=None, **_):
    metal_paint(c, np.array(STEEL_D) + tone, np.array(STEEL_L) + tone, rough)
    scratches(c)
    if extra:
        extra(c)
    if line:
        engraved(c, line)
    grime_and_wear(c)
    if trim:
        trim_band(c, trim)
        c.col = mix(c.col, GRIME, 0.55 * np.clip(1 - c.ao, 0, 1) ** 1.3)
    if len(rivet):
        rivets(c, rivet, rivet_r)


def style_brass(c, extra=None, **_):
    metal_paint(c, BRASS_D, BRASS_L, 0.36)
    if extra:
        extra(c)
    grime_and_wear(c, wear_col=BRASS_WEAR)


def style_leather(c, stitch=0.0, tone=1.0, rivet=(), extra=None, **_):
    n1 = fbm(c.P * 22.0)
    n2 = fbm(c.P * 260.0, 2)
    c.col = mix(np.array(LEATHER_D) * tone, np.array(LEATHER_L) * tone, np.clip(0.45 + 1.1 * (n1 - 0.5) + 0.3 * (n2 - 0.5), 0, 1))
    c.metal = np.zeros_like(n1)
    c.rough = 0.62 + 0.25 * (n2 - 0.5)
    c.h = c.h + 0.0007 * n2 + 0.0008 * fbm(c.P * 60.0, 2)
    if extra:
        extra(c)
    if stitch:
        along = c.s + c.t
        d = np.exp(-((c.ed - stitch) / 0.0011) ** 2) * (np.sin(along * 2 * np.pi / 0.011) > -0.2) * (c.rim < 0.05)
        c.col = mix(c.col, (0.62, 0.50, 0.34), 0.8 * d)
        c.h = c.h + 0.0007 * d
    e = np.where(c.rim > 0.05, 1.0, smooth(0.005, 0, c.ed)) * smooth(0.35, 0.65, fbm(c.P * 40 + 2))
    c.col = mix(c.col, np.array(LEATHER_WEAR) * tone, 0.5 * e)
    c.col = mix(c.col, (0.03, 0.022, 0.018), 0.75 * np.clip(1 - c.ao, 0, 1) ** 1.2)
    if len(rivet):
        rivets(c, rivet)


def style_mail(c, tone=1.0, cell=(0.0160, 0.0106), **_):
    """rows of overlapping rings, offset every other row"""
    w, hgt = cell
    best = np.zeros_like(c.s) - 1
    for dr in (0, 1):
        r = np.floor(c.t / hgt) + dr
        x = c.s / w + 0.5 * (r % 2)
        dx = (x - np.floor(x) - 0.5) * w
        dy = c.t - r * hgt
        d = np.hypot(dx, dy * 1.05)
        ringh = np.exp(-((d - 0.44 * w) / (0.145 * w)) ** 2) * (0.75 + 0.35 * (dy / hgt) * (1 if dr == 0 else 1))
        best = np.maximum(best, ringh)
    k = np.clip(best, 0, 1)
    n1 = fbm(c.P * 16.0)
    n2 = fbm(c.P * 130.0, 2)
    v = np.clip(0.15 + 0.75 * k + 0.5 * (n1 - 0.5) + 0.35 * (n2 - 0.5), 0, 1)
    c.col = mix((0.075, 0.075, 0.08), np.array((0.60, 0.61, 0.63)) * tone, v)
    c.metal = smooth(0.15, 0.5, k) * 0.9
    c.rough = 0.62 - 0.18 * k
    c.h = c.h + 0.0022 * k
    c.col = mix(c.col, (0.03, 0.028, 0.028), 0.85 * np.clip(1 - c.ao, 0, 1) ** 1.1)


def weave(c, amp=0.0004):
    a = np.sin(c.s * 2 * np.pi / 0.0045) * np.sin(c.t * 2 * np.pi / 0.0045)
    c.h = c.h + amp * a
    return a


def style_cloth(c, hem=0.0, top_dark=0.0, extra=None, hem_sides=False, **_):
    n1 = fbm(c.P * np.array([26.0, 26.0, 7.0]))
    n2 = fbm(c.P * 180.0, 2)
    a = weave(c)
    v = np.clip(0.50 + 0.9 * (n1 - 0.5) + 0.25 * (n2 - 0.5) + 0.05 * a + 0.55 * c.ridge_s, 0, 1)
    c.col = mix(CLOTH_D, CLOTH_L, v)
    c.metal = np.zeros_like(n1)
    c.rough = 0.86 + 0.10 * (n2 - 0.5)
    c.h = c.h + 0.0015 * n1
    if extra:
        extra(c)
    if hem:
        m = np.where(c.rim > 0.05, 1.0, smooth(hem + 0.001, hem - 0.001, c.ed)) * smooth(0.10, 0.14, c.fv)  # none at the waist
        x = c.s + c.t
        loz = np.abs(((c.s / 0.020) % 1) - 0.5) * 2 + np.abs((np.clip(c.ed, 0, hem) / hem) - 0.5) * 2
        pat = smooth(0.92, 0.80, loz) * (c.rim < 0.05)
        thread = 0.5 + 0.5 * np.sin(x * 2 * np.pi / 0.0022)
        gold = mix(HEM_D, HEM_L, np.clip(0.35 + 0.4 * thread + 0.5 * (n2 - 0.5), 0, 1))
        gold = mix(gold, HEM_PATTERN, 0.85 * pat)
        c.col = c.col * (1 - m[..., None]) + gold * m[..., None]
        c.metal = 0.45 * m * (1 - pat)
        c.rough = c.rough * (1 - m) + 0.52 * m
        c.h = c.h + 0.0012 * m * (1 - 0.6 * pat)
    c.col = mix(c.col, np.array(CLOTH_SHADE), 0.80 * np.clip(1 - c.ao, 0, 1) ** 1.1)


def style_plume(c, tone=1.0, **_):
    strands = fbm(np.stack([c.s * 700, c.t * 14, c.s * 0 + c.opts.get("seed", 0) * 3.7], -1), 3)
    tip = c.fv
    v = np.clip(0.42 + 1.5 * (strands - 0.5) + 0.25 * tip, 0, 1)
    c.col = mix(PLUME_D, PLUME_L, v) * tone
    c.metal = np.zeros_like(v)
    c.rough = 0.62 - 0.15 * v
    c.h = c.h + 0.0030 * strands
    c.col = mix(c.col, PLUME_SHADE, 0.55 * np.clip(1 - c.ao, 0, 1))


def style_lining(c, **_):
    """inside of the skirt: dark, matt, so it never glows when a panel lifts"""
    n1 = fbm(c.P * 30.0)
    a = weave(c, 0.0003)
    c.col = np.array(LINING) * (0.75 + 0.5 * n1 + 0.06 * a)[..., None]
    c.metal = np.zeros_like(n1)
    c.rough = np.full_like(n1, 0.95)


def style_void(c, **_):
    c.col = np.zeros(c.s.shape + (3,)) + 0.012
    c.metal = np.zeros_like(c.s)
    c.rough = np.ones_like(c.s) * 0.95


STYLES = {k[6:]: v for k, v in globals().items() if k.startswith("style_")}


# ---------------------------------------------------------------- packing and painting
def _uniq(x, y):
    """strictly increasing key for np.interp (rims repeat 0 and 1)"""
    k, first = np.unique(np.round(x, 9), return_index=True)
    if len(first) > 1:
        first[0] = np.where(np.round(x, 9) == k[0])[0].max()
    return k, y[first]


def pack(parts, size, pad):
    """largest uniform density for which shelf packing fits"""
    def attempt(D):
        rects = []
        for i, p in enumerate(parts):
            d = D * p.density
            rects.append((int(np.ceil(p.V[-1] * d)) + 2 * pad, int(np.ceil(p.U[-1] * d)) + 2 * pad, i))
        x = y = shelf = 0
        pos = {}
        for h, w, i in sorted(rects, key=lambda r: (-r[0], -r[1], r[2])):
            if w > size:
                return None
            if x + w > size:
                x, y, shelf = 0, y + shelf, 0
            if y + h > size:
                return None
            pos[i] = (x, y, w, h)
            x += w
            shelf = max(shelf, h)
        return pos
    lo, hi = 50.0, 8000.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if attempt(mid):
            lo = mid
        else:
            hi = mid
    return lo, attempt(lo)


def paint_atlas(parts, size=2048, pad=4):
    """parts need: P, U, V, ed, rimflag, ao, ridge. Adds p.uv (nu, nv, 2). Returns dict of float images, origin at the bottom."""
    D, pos = pack(parts, size, pad)
    col = np.zeros((size, size, 3), np.float32) + np.array((0.2, 0.2, 0.2), np.float32)
    orm = np.zeros((size, size, 3), np.float32) + np.array((1, 0.8, 0), np.float32)
    nrm = np.zeros((size, size, 3), np.float32) + np.array((0, 0, 1), np.float32)
    used = 0
    for i, p in enumerate(parts):
        x0, y0, w, h = pos[i]
        d = D * p.density
        used += w * h
        p.uv = np.stack(np.broadcast_arrays((x0 + pad + p.U[:, None] * d) / size, (y0 + pad + p.V[None] * d) / size), -1)
        s1 = (np.arange(w) + 0.5 - pad) / d
        t1 = (np.arange(h) + 0.5 - pad) / d
        fi = np.interp(s1, p.U, np.arange(len(p.U)))
        fj = np.interp(t1, p.V, np.arange(len(p.V)))
        i0 = np.minimum(fi.astype(int), len(p.U) - 2)
        j0 = np.minimum(fj.astype(int), len(p.V) - 2)
        a = (fi - i0)[:, None]
        b = (fj - j0)[None]

        def samp(A):
            if A.ndim == 3:
                a_, b_ = a[..., None], b[..., None]
            else:
                a_, b_ = a, b
            I, J = i0[:, None], j0[None]
            return (A[I, J] * (1 - a_) + A[I + 1, J] * a_) * (1 - b_) + (A[I, J + 1] * (1 - a_) + A[I + 1, J + 1] * a_) * b_

        c = Ctx()
        c.part, c.opts = p, p.opts
        c.s, c.t = np.meshgrid(np.clip(s1, 0, p.U[-1]), np.clip(t1, 0, p.V[-1]), indexing="ij")
        c.P, c.ed, c.rim, c.ao, c.ridge = samp(p.drawn), samp(p.ed), samp(p.rimflag), samp(p.ao), samp(np.clip(p.ridge, 0, 1))
        c.ridge_s = samp(p.ridge)
        c.fu = np.broadcast_to(np.interp(s1, p.U, p.fu)[:, None], c.s.shape)
        c.fv = np.broadcast_to(np.interp(t1, p.V, p.fv)[None], c.s.shape)
        p.fu_u, p.U_u = _uniq(p.fu, p.U)
        p.fv_u, p.V_u = _uniq(p.fv, p.V)
        c.h = np.zeros_like(c.s)
        STYLES[p.style](c, **p.opts)
        if p.opts.get("after"):
            p.opts["after"](c)
        gx = np.gradient(c.h, 1.0 / d, axis=0)
        gy = np.gradient(c.h, 1.0 / d, axis=1)
        n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
        n[..., :2] = np.clip(n[..., :2], -1.6, 1.6)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        sl = (slice(y0, y0 + h), slice(x0, x0 + w))
        col[sl] = np.swapaxes(np.clip(c.col, 0, 1), 0, 1)
        orm[sl] = np.swapaxes(np.clip(np.stack([c.ao, c.rough, c.metal], -1), 0, 1), 0, 1)
        nrm[sl] = np.swapaxes(n, 0, 1)
    return {"color": col, "orm": orm, "normal": nrm * 0.5 + 0.5, "density": D, "fill": used / size ** 2}
