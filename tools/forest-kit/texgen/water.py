"""Soft ripples: band-limited periodic noise, turned into a gentle normal map."""
from __future__ import annotations

import numpy as np

from .maps import normals, slopes
from .noise import grid, sample, spectral

TILE, SEED, P99_DEG = 3.0, 9533, 12.0


def generate(size=512):
    a = spectral(size, SEED, 4, 12, 0.4) + 0.42 * spectral(size, SEED + 1, 9, 24, 0.4) + 0.04 * spectral(size, SEED + 2, 20, 40, 0.4)
    # a little domain warp breaks the evenness of plain filtered noise
    x, y = grid(size, TILE)
    h = sample(a, x + 0.016 * spectral(size, SEED + 3, 2, 5, 1.0), y + 0.016 * spectral(size, SEED + 4, 2, 5, 1.0), TILE, 3)
    sx, sy = slopes(h, TILE)
    k = np.tan(np.radians(P99_DEG)) / np.percentile(np.hypot(sx, sy), 99)
    return normals(h * k, TILE, 1.0, 10.0), {"relief_m": round(float(np.ptp(h * k)), 4)}
