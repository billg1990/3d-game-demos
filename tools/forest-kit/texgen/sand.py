"""River bar: soft sand with rounded pebbles that sit in it, packed largest first so they never intersect."""
from __future__ import annotations

import numpy as np

from .dirt import stone
from .maps import cavity, flatten, halve, lin, match_mean, normals, palette, ridge
from .noise import blur, smoothstep, spectral
from .stamp import Canvas, pack

TILE, MEAN, SEED = 3.0, "#a5957a", 8419
RELIEF = 0.03


def generate(size=1024, ss=2):
    n = size * ss
    rng = np.random.default_rng(SEED)
    f = lambda k, lo, hi, b: spectral(n, SEED + k, lo, hi, b)
    dune, bump, grain = f(1, 6, 22, 0.8), f(2, 14, 90, 0.8), f(3, 150, 480, 0.1)
    blot = np.clip(f(4, 20, 300, 0.8), -2, 2)
    h = 0.0045 * dune + 0.0014 * bump + 0.00022 * grain
    m = np.clip(0.55 + 0.22 * dune + 0.16 * bump, 0, 1)[..., None]
    c = lin("#a5926e") * (1 - m) + lin("#beac86") * m
    cv = Canvas(n, TILE, h, 0)
    cv.c[:] = c * (1 + 0.075 * np.clip(grain, -2.5, 2.5))[..., None]

    low = blur(h, 0.02 * cv.ppm)
    gravel = spectral(256, SEED + 5, 8, 26, 0.5)
    dens = lambda px, py: float(np.clip(0.55 + 0.30 * gravel[int(py / TILE * 256) % 256, int(px / TILE * 256) % 256], 0.04, 1))
    cols = palette("#928b7a", "#756e60", "#a9967a", "#9c907a", "#837865", "#b6a88c", "#917862", "#86837a") * np.array([1.05, 1.0, 0.90], np.float32)
    # radii: a few flat stones, then a power law down to 5 mm grit
    radii = np.concatenate([rng.uniform(0.032, 0.046, 26), 0.0075 * (1 - rng.random(6500)) ** (-1 / 2.1)])
    radii = np.sort(radii[radii < 0.047])[::-1]
    for px, py, r in pack(radii, TILE, rng, 1.05, 14, dens):
        flat = r > 0.030
        tall = r * (rng.uniform(0.30, 0.42) if flat else rng.uniform(0.50, 0.85))
        col = cols[rng.integers(8)] * rng.uniform(0.86, 1.05)
        stone(cv, px, py, r, cv.height_at(low, px, py) - tall * rng.uniform(0.05, 0.38), tall, col, rng, blot, 3.4 if flat else 2.5)
    grit = palette("#8d8068", "#b9a988", "#7b705c", "#a3957a")
    for px, py in rng.uniform(0, TILE, (7000, 2)):
        r = rng.uniform(0.0022, 0.0048)
        stone(cv, px, py, r, cv.height_at(low, px, py) - r * 0.2, r * 0.8, grit[rng.integers(4)] * rng.uniform(0.85, 1.12), rng, blot, 2.2, 0)

    # damp, darker sand gathers around the stones
    st = (cv.tag == 2).astype(np.float32)
    damp = np.clip(blur(st, 0.010 * cv.ppm) * 1.6, 0, 1) * (1 - st)
    cv.c = cv.c * (1 - 0.24 * damp)[..., None]
    ao = cavity(cv.h, cv.ppm, (0.005, 0.014, 0.04), (0.004, 0.009, 0.018))
    col = cv.c * (1 - 0.42 * ao + 0.05 * ridge(cv.h, cv.ppm))[..., None]
    alb = match_mean(flatten(halve(col, ss), 0.25 * size / 4.0, 0.85), MEAN)
    return alb, normals(cv.h, TILE, 0.95, 1.0, ss, 0.8), {"relief_m": RELIEF, "h": cv.h}
