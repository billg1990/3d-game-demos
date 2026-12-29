"""Weathered stone: big and small fractured planes, cracks, pits, lichen, moss in the crevices.
No long directional features, because steep faces stretch this texture."""
from __future__ import annotations

import numpy as np

from .maps import cavity, flatten, halve, lin, match_mean, normals, palette, ridge
from .noise import Cells, blur, grid, jittered_points, smoothstep, spectral

TILE, MEAN, SEED = 4.0, "#84847a", 7307
RELIEF = 0.04


def facets(x, y, count, rng, slope, dome, off_k=0.35, k=5, soft=0.0012):
    """Chiselled surface: every seed point carries a tilted, slightly domed plane; the highest one wins.
    Neighbouring planes meet in ridges and valleys, as in broken stone. Returns height and winner id."""
    p = jittered_points(count, TILE, rng, 1.1)
    c = Cells(x, y, p, TILE, k)
    g = rng.normal(0, slope, (len(p), 2)).astype(np.float32)
    off = rng.normal(0, slope * TILE / np.sqrt(count) * off_k, len(p)).astype(np.float32)
    h = off[c.i] + (c.rel * g[c.i]).sum(-1) - dome * c.d ** 2
    w = np.exp((h - h.max(-1, keepdims=True)) / soft)
    return (h * w).sum(-1) / w.sum(-1), np.take_along_axis(c.i, h.argmax(-1)[..., None], -1)[..., 0], p


def cracks(x, y, count, rng, width):
    """Thin dark lines along the borders of a warped cell pattern; width varies per place, 0 where healed."""
    p = jittered_points(count, TILE, rng, 1.0)
    d = Cells(x, y, p, TILE, 2).border(p)
    return np.exp(-(d / np.maximum(width, 1e-4)) ** 2) * smoothstep(0.0005, 0.002, width)


def generate(size=1024, ss=2):
    n = size * ss
    rng = np.random.default_rng(SEED)
    x, y = grid(n, TILE)
    f = lambda k, lo, hi, b: spectral(n, SEED + k, lo, hi, b)
    wx, wy = f(1, 3, 60, 1.3), f(2, 3, 60, 1.3)
    ex, ey = f(3, 24, 300, 0.9), f(4, 24, 300, 0.9)
    x1, y1 = x + 0.045 * wx + 0.004 * ex, y + 0.045 * wy + 0.004 * ey
    rough, grain, broad = f(5, 12, 160, 0.9), f(6, 90, 420, 0.3), f(7, 5, 24, 0.8)

    big, bid, _ = facets(x1, y1, 200, rng, 0.13, 0.42, 0.13)
    mid, mid_id, _ = facets(x + 0.03 * wy + 0.005 * ex, y + 0.03 * wx + 0.005 * ey, 700, rng, 0.21, 0.9, 0.25)
    h = big + 0.5 * mid
    h = h - blur(h, 0.20 * n / TILE)  # no plane may tower over the rest: it would be a landmark
    h = 0.045 * np.tanh(h / 0.045)
    wide = 0.0055 * smoothstep(-0.9, 1.2, f(8, 4, 20, 0.6))
    ck = cracks(x1, y1, 56, rng, wide)
    thin = cracks(x + 0.05 * wy + 0.006 * ey, y - 0.05 * wx + 0.006 * ex, 300, rng, 0.0036 * smoothstep(0.1, 1.5, f(9, 5, 24, 0.6)))
    pits = smoothstep(1.5, 2.6, f(10, 60, 260, 0.2))
    h = h - 0.016 * ck - 0.007 * thin - 0.0022 * pits + 0.0016 * rough + 0.00035 * grain

    # colour: slightly different grey per plane, weathering by noise, worn ridges, dark crevices
    a, b = rng.uniform(-1, 1, 4096), rng.uniform(-1, 1, 4096)
    v = 1 + 0.055 * a[bid % 4096] + 0.075 * b[mid_id % 4096] + 0.075 * np.clip(rough, -2, 2) + 0.045 * np.clip(grain, -2, 2)
    warm = np.clip(0.5 + 0.28 * broad + 0.12 * a[mid_id % 4096], 0, 1)[..., None]
    c = (lin("#8a8a83") * (1 - warm) + lin("#959080") * warm) * v[..., None]
    deep = np.clip((blur(h, 0.05 * n / TILE) - h) / 0.020, 0, 1)
    ed = ridge(h, n / TILE, 0.010, 0.0045)
    c = c * (1 + 0.20 * ed)[..., None]
    crev = np.clip(0.9 * ck + 0.75 * thin + 0.45 * pits, 0, 1)[..., None]
    c = c * (1 - crev) + lin("#55554f") * 0.9 * crev

    # lichen: rounded crusts of a few cm with a paler rim, in loose colonies
    pts = jittered_points(2600, TILE, rng, 1.8)
    lc = Cells(x + 0.004 * ex, y + 0.004 * ey, pts, TILE, 1)
    rad = 0.008 + 0.026 * rng.beta(1.4, 2.6, len(pts))
    colony = f(11, 6, 26, 0.7)
    ci = np.clip((pts / TILE * n).astype(int), 0, n - 1)
    rad = rad * smoothstep(-0.1, 1.1, colony[ci[:, 1], ci[:, 0]] + rng.normal(0, 0.45, len(pts)))
    q = lc.d[..., 0] / np.maximum(rad[lc.i[..., 0]], 1e-5)
    crust = smoothstep(1.0, 0.82, q) * (1 - 0.6 * crev[..., 0])
    lcol = palette("#a39a6b", "#aca681", "#a9aa94", "#98945f")[rng.integers(0, 4, len(pts))][lc.i[..., 0]]
    lcol = lcol * (0.92 + 0.14 * smoothstep(0.55, 0.9, q) + 0.07 * np.clip(grain, -2, 2))[..., None]
    k = (0.72 * crust)[..., None]
    c = c * (1 - k) + lcol * k
    h = h + 0.0009 * crust * (1 + 0.5 * grain)

    # moss settles where the surface lies low
    mf = 0.70 * deep + 0.45 * ck + 0.26 * f(12, 7, 60, 0.8) + 0.10 * rough
    moss = smoothstep(0.66, 1.05, mf)
    fuzz = f(13, 110, 420, 0.2)
    mc = np.clip(0.5 + 0.3 * fuzz + 0.2 * rough, 0, 1)[..., None]
    mcol = lin("#4b5433") * (1 - mc) + lin("#6e7a4b") * mc
    c = c * (1 - moss[..., None]) + mcol * moss[..., None]
    h = h + moss * (0.005 + 0.0011 * fuzz)

    ao = cavity(h, n / TILE, (0.006, 0.02, 0.07), (0.004, 0.009, 0.022))
    c = c * (1 - 0.38 * ao)[..., None]
    alb = match_mean(flatten(halve(c, ss), 0.25 * size / TILE, 0.85), MEAN)
    return alb, normals(h, TILE, 1.1, 1.05, ss, 0.8), {"relief_m": RELIEF, "h": h}
