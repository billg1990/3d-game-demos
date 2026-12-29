"""Ground material weights (dirt, rock, sand; grass is the rest) and the low-frequency tint map."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter

from . import design as D
from .mapio import grid_sample
from .noise import fbm, perlin, smoothstep

SPLAT_PX, TINT_PX = 1024, 512


def pixel_xz(n):
    c = -D.SIZE / 2 + D.SIZE * (np.arange(n) + 0.5) / n
    return np.meshgrid(c, c)


def make_splat(T, P, seed):
    """-> uint8 (1024, 1024, 3)"""
    X, Z = pixel_xz(SPLAT_PX)
    g = lambda f: grid_sample(f, D.SIZE, X, Z)
    sd, idx = T.river.locate(X, Z)
    edge = np.abs(sd) - T.river.hw[idx]
    outer = -T.river.bend[idx] * np.sign(sd)
    h = grid_sample(T.Hq, D.SIZE, X, Z) - D.WATER
    slope = g(gaussian_filter(T.slope, 0.8))
    n_fine = fbm(X, Z, 1.7, seed + 301, 3, 0.6)                            # ragged edges
    n_mid = fbm(X, Z, 5.0, seed + 302, 3, 0.55)
    n_patch = fbm(X, Z, 12.0, seed + 303, 3, 0.5)                          # patches at 5-15 m

    # sand: river bed and a strip above the water, wider on bars and at the ford
    nf = T.river.near_ford_wide[idx]
    top = 0.17 + 0.14 * np.clip(-outer, 0, 1) + 0.16 * nf + 0.10 * n_mid + 0.07 * n_fine
    sand = (1 - smoothstep(-0.07, 0.09, h - top)) * (1 - smoothstep(4.0, 7.0, edge))
    sand *= 1 - 0.8 * smoothstep(26, 40, slope) * (edge > -0.6) * np.clip(outer + 0.35, 0, 1)

    # rock: steep ground, outcrop, gorge walls; patchy on the ridge
    ridge = g(T.ridge_w)
    ok = g(T.outcrop_k)
    out_zone = smoothstep(0.03, 0.15, ok)
    rock = smoothstep(33, 42, slope + 7 * n_mid + 4 * n_fine)
    rock = np.maximum(rock, out_zone * smoothstep(17, 33, slope + 12 * n_mid + 6 * n_fine))
    rock = np.maximum(rock, 0.85 * out_zone * smoothstep(0.12, 0.45, n_mid + 0.3 * n_fine))
    rock = np.maximum(rock, 0.8 * ridge * smoothstep(0.22, 0.5, n_patch + 0.25 * n_fine) * smoothstep(12, 26, slope))
    river_near = smoothstep(4.0, 1.5, edge)
    rock *= 1 - river_near * (1 - g(T.gorge)) * (1 - out_zone)

    lip = smoothstep(95, 97.5, np.maximum(np.abs(X), np.abs(Z)))
    rock *= 1 - lip * (1 - smoothstep(-0.05, 0.3, n_patch))

    # dirt: trails, shade under the canopy, cut banks, worn patches
    d = g(T.trail_d)
    trail = 1 - smoothstep(0.50, 1.22, d + 0.30 * n_fine + 0.18 * n_mid)
    trail = np.maximum(trail, 0.35 * (1 - smoothstep(0.8, 2.2, d + 0.7 * n_mid)))
    worn = 0.55 * (1 - smoothstep(1.0, 4.2, np.hypot(X - D.SPAWN[0], Z - D.SPAWN[1]) + 1.6 * n_mid))
    can = g(P.canopy)
    litter = 0.93 * smoothstep(0.36, 0.72, can + 0.26 * n_mid + 0.12 * n_fine + 0.14 * n_patch)
    litter *= 1 - 0.75 * np.exp(-((d - 1.7) / 0.8) ** 2)                    # grass verges keep a trail readable inside the forest
    cut = smoothstep(0.3, 0.8, outer) * smoothstep(20, 34, slope + 6 * n_fine) * smoothstep(3.0, 1.6, edge) * (edge > -1.0)
    bare = 0.5 * smoothstep(0.34, 0.62, n_patch) * smoothstep(0.0, 0.35, can)
    dirt = np.maximum.reduce([trail, worn, litter, 0.9 * cut, bare])

    # layer priority: rock over sand over dirt (trails win over litter by being stronger)
    rock = np.clip(rock, 0, 1) * (1 - 0.85 * trail)
    sand = np.clip(sand, 0, 1) * (1 - rock)
    dirt = np.clip(dirt, 0, 1) * (1 - rock) * (1 - sand)
    w = np.stack([dirt, rock, sand], -1)
    px = np.floor(w * 255 + 0.35).astype(np.int64)
    over = np.maximum(px.sum(-1) - 255, 0)
    px[..., 0] = np.maximum(px[..., 0] - over, 0)
    px[px < 3] = 0                                                          # tiny weights only cost file size
    px = (px // 3) * 3                                                      # 85 levels are plenty and compress far better
    assert px.sum(-1).max() <= 255
    return px.astype(np.uint8)


def grass_weight(splat):
    """Function (x, z) -> weight of the grass layer, sampled from the finished splat map."""
    w = 1 - splat.sum(-1) / 255.0
    n = w.shape[0]

    def at(x, z):
        i = np.clip(((np.asarray(x) + D.SIZE / 2) / D.SIZE * n).astype(int), 0, n - 1)
        j = np.clip(((np.asarray(z) + D.SIZE / 2) / D.SIZE * n).astype(int), 0, n - 1)
        return w[j, i]
    return at


def make_tint(T, P, seed):
    """-> uint8 (512, 512, 3), multiply albedo by 2 * tint."""
    X, Z = pixel_xz(TINT_PX)
    g = lambda f: grid_sample(f, D.SIZE, X, Z)
    broad = gaussian_filter(T.Hq.astype(np.float64), 9 / D.CELL, mode="nearest")
    rise = np.clip(g(T.Hq - broad) / 0.8, -1, 1)                            # + on local rises, - in hollows
    can = g(P.canopy_wide)
    edge = g(T.edge_d)
    wet = (1 - smoothstep(0.2, 3.2, edge)) * smoothstep(-2.5, 0.0, edge) * 0.7
    n1 = fbm(X, Z, 46, seed + 311, 2)
    n2 = fbm(X, Z, 14, seed + 312, 2)
    v = 131 + 9 * n1 + 6 * n2 + 7 * rise + 8 * (1 - can) - 13 * can - 15 * wet
    path = 1 - smoothstep(0.4, 1.1, g(T.trail_d))                           # trodden earth is paler than leaf litter
    v = v + 20 * path
    warm = 7 * (1 - can) + 7 * n1 + 4 * fbm(X, Z, 22, seed + 313, 2) + 3 * rise - 6 * can - 3 * wet
    rgb = np.stack([v + 0.8 * warm, v + 0.2 * warm, v - 1.1 * warm], -1)
    return (np.round(np.clip(rgb, 98, 158) / 2) * 2).astype(np.uint8)
