"""Meadow turf from above: bare soil, a dark under-layer of short blades, clumps of arching blades that
radiate from their root, some clover, some dry blades."""
from __future__ import annotations

import numpy as np

from .maps import cavity, flatten, halve, lin, match_mean, normals, palette
from .noise import grid, jittered_points, sample, spectral
from .stamp import Canvas, frame

TILE, MEAN, SEED = 4.0, "#597d33", 5101
RELIEF = 0.03


def blade(cv, x, y, ang, length, width, bend, z0, rise, root, tip, tone, rng):
    """One tapered, bent blade; the colour runs from root to tip, the two halves differ a little in tone."""
    r = length * 0.55 + 0.006
    mx, my = x + np.cos(ang) * length / 2, y + np.sin(ang) * length / 2
    idx, dx, dy = cv.window(mx, my, r + abs(bend) * length * 0.5)
    a, b = frame(dx, dy, ang)
    s = a / length + 0.5
    sc = np.clip(s, 0, 1)
    b = b - bend * length * sc * sc
    w = width * 0.5 * np.minimum(1.0, 0.55 + 2.2 * sc) * np.sqrt(np.clip(1.02 - sc, 0, 1)) ** 1.35
    t = b / np.maximum(w, 1e-5)
    mask = (np.abs(t) < 1) & (s > 0) & (s < 1)
    z = z0 + rise * np.sin(np.pi * np.clip(0.12 + 0.72 * sc, 0, 1)) + (1 - t * t) * width * 0.22
    g = np.clip(sc * 1.15, 0, 1)
    g = g * g * (3 - 2 * g)
    col = root * (1 - g)[..., None] + tip * g[..., None]
    shade = 1 + tone * np.clip(t * 3, -1, 1) + 0.16 * np.exp(-(t / 0.22) ** 2) * (sc < 0.9)
    cv.put(idx, mask, z, col * shade[..., None])


def clover(cv, x, y, ang, size, z, col, rng):
    """Three heart-shaped leaflets with a pale chevron."""
    for k in range(3):
        a = ang + k * 2.0944 + rng.normal(0, 0.12)
        cx, cy = x + np.cos(a) * size * 0.56, y + np.sin(a) * size * 0.56
        idx, dx, dy = cv.window(cx, cy, size * 0.62)
        u, v = frame(dx, dy, a)
        u, v = u / (size * 0.52), v / (size * 0.46)
        rho = np.sqrt((u - 0.0) ** 2 + v * v) + 0.30 * np.exp(-(v / 0.28) ** 2) * np.clip(u, 0, 1)
        mask = rho < 0.95
        chev = np.exp(-((u + 0.55 * np.abs(v) - 0.12) / 0.10) ** 2)
        c = col * (0.92 + 0.16 * np.clip(u + 0.3, 0, 1) + 0.28 * chev - 0.10 * np.exp(-(v / 0.07) ** 2))[..., None]
        cv.put(idx, mask, z + 0.004 * (1 - rho * rho) - 0.0016 * np.exp(-(v / 0.10) ** 2), c)


def generate(size=1024, ss=2):
    n = size * ss
    rng = np.random.default_rng(SEED)
    x, y = grid(n, TILE)
    soil = spectral(n, SEED + 1, 6, 220, 0.7)
    cv = Canvas(n, TILE, 0.0016 * soil, 0)
    cv.c[:] = lin("#3a4428") * (1 + 0.16 * np.clip(soil, -2, 2))[..., None]

    # flow: a slowly turning lean direction, so neighbouring clumps agree and the turf gets a "combed" structure
    fx, fy = spectral(256, SEED + 2, 1, 5, 1.0), spectral(256, SEED + 3, 1, 5, 1.0)
    hue = spectral(256, SEED + 4, 5, 26, 0.6)  # patches of 15-80 cm: yellower or bluer green
    at = lambda f, px, py: float(sample(f, np.array([px % TILE]), np.array([py % TILE]), TILE)[0])

    shade = palette("#36502a", "#3d5a2d", "#426531", "#3a5733")
    mid = palette("#50752c", "#5a8032", "#618536", "#698939", "#72903e")
    sun = palette("#6a9042", "#749a48", "#7f9d4c", "#8aa252", "#94a65a")
    dry = palette("#a8a24e", "#9c9250", "#b3a764", "#8f8a4a")

    # 1. under-layer: short dark blades everywhere
    for px, py in jittered_points(14000, TILE, rng, 1.6):
        ang = rng.uniform(0, 2 * np.pi)
        root = shade[rng.integers(4)] * rng.uniform(0.75, 1.0)
        tip = shade[rng.integers(4)] * 0.45 + mid[rng.integers(5)] * 0.55
        blade(cv, px, py, ang, rng.uniform(0.04, 0.085), rng.uniform(0.009, 0.015), rng.normal(0, 0.22),
              rng.uniform(0.0, 0.006), rng.uniform(0.002, 0.007), root, tip * rng.uniform(0.8, 1.0), 0.05, rng)

    # 2. clumps, in random order; blades of a clump fan out around the lean direction
    cl = jittered_points(1500, TILE, rng, 1.2)
    for px, py in cl[rng.permutation(len(cl))]:
        lean = np.arctan2(at(fy, px, py), at(fx, px, py)) + rng.normal(0, 0.5)
        spread = rng.uniform(0.9, 2.0)
        big = rng.uniform(0.7, 1.15)
        h = at(hue, px, py)
        warm = 0.5 + 0.22 * h + rng.normal(0, 0.16)
        for _ in range(int(rng.integers(11, 21) * big)):
            ang = lean + rng.normal(0, spread)
            rr = rng.uniform(0, 0.045)
            qa = rng.uniform(0, 2 * np.pi)
            bx, by = px + rr * np.cos(qa), py + rr * np.sin(qa)
            i = int(np.clip(rng.normal(warm * 4, 0.9), 0, 4))
            root = shade[rng.integers(4)] * 0.75 + mid[i] * 0.25
            f = rng.beta(2.0, 1.8)
            tip = mid[i] * (1 - f) + sun[int(np.clip(rng.normal(warm * 4, 1.0), 0, 4))] * f
            if rng.random() < 0.035:
                tip = dry[rng.integers(4)] * rng.uniform(0.7, 0.95)
                root = root * 0.5 + tip * 0.35
            blade(cv, bx, by, ang, rng.uniform(0.065, 0.135) * big, rng.uniform(0.012, 0.021), rng.normal(0, 0.20),
                  rng.uniform(0.004, 0.016), rng.uniform(0.006, 0.017), root, tip, rng.normal(0, 0.07), rng)

    # 3. clover in loose groups
    greens = palette("#52792f", "#5f8538", "#4a7030", "#6b8f42")
    for px, py in jittered_points(64, TILE, rng, 1.3):
        for _ in range(rng.integers(3, 8)):
            q = rng.normal(0, 0.055, 2)
            clover(cv, px + q[0], py + q[1], rng.uniform(0, 6.283), rng.uniform(0.017, 0.027),
                   rng.uniform(0.020, 0.031), greens[rng.integers(4)] * rng.uniform(0.85, 1.05), rng)

    ao = cavity(cv.h, cv.ppm)
    col = cv.c * (1 - 0.42 * ao)[..., None]
    alb = match_mean(flatten(halve(col, ss), 0.25 * size / TILE, 0.8), MEAN)
    return alb, normals(cv.h, TILE, 0.66, 0.95, ss, 0.9), {"relief_m": RELIEF, "h": cv.h}
