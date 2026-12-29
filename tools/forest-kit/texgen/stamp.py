"""Wrap-around stamping of thousands of small painted things (blades, leaves, pebbles) with a depth buffer.

A canvas holds height (metres) and linear colour. A stamp gives a mask, its own height and its colour;
it shows only where it is higher than what is already there. So overlaps, partly buried stones and
the normal map all come from the same height field.
"""
from __future__ import annotations

import numpy as np


class Canvas:
    def __init__(self, n: int, tile: float, height, color):
        self.n, self.tile, self.ppm = n, tile, n / tile
        self.h = np.broadcast_to(np.asarray(height, np.float32), (n, n)).copy()
        self.c = np.broadcast_to(np.asarray(color, np.float32), (n, n, 3)).copy()
        self.tag = np.zeros((n, n), np.uint8)

    def window(self, cx, cy, r):
        """Index pair of the square of half size r (metres) and local offsets dx, dy (metres, y down)."""
        n, p = self.n, self.ppm
        x0, x1 = int(np.floor((cx - r) * p)), int(np.ceil((cx + r) * p)) + 1
        y0, y1 = int(np.floor((cy - r) * p)), int(np.ceil((cy + r) * p)) + 1
        dx = ((np.arange(x0, x1) + 0.5) / p - cx).astype(np.float32)[None, :]
        dy = ((np.arange(y0, y1) + 0.5) / p - cy).astype(np.float32)[:, None]
        if x0 >= 0 and y0 >= 0 and x1 <= n and y1 <= n:
            return (slice(y0, y1), slice(x0, x1)), dx, dy
        return np.ix_(np.arange(y0, y1) % n, np.arange(x0, x1) % n), dx, dy

    def put(self, idx, mask, z, color, tag=0):
        h = self.h[idx]
        win = mask & (z > h)
        if not win.any():
            return
        self.h[idx] = np.where(win, z, h)
        self.c[idx] = np.where(win[..., None], color, self.c[idx])
        if tag:
            self.tag[idx] = np.where(win, np.uint8(tag), self.tag[idx])

    def height_at(self, field, cx, cy):
        return float(field[int(cy * self.ppm) % self.n, int(cx * self.ppm) % self.n])


def frame(dx, dy, ang):
    """Rotate window offsets so that the first axis runs along `ang`."""
    c, s = np.cos(ang), np.sin(ang)
    return dx * c + dy * s, dy * c - dx * s


def pack(radii, tile, rng, gap=1.0, tries=30, density=None):
    """Non-overlapping circles on the torus, given radii in the order to place (largest first).
    density(x, y) -> 0..1 acceptance. Returns (x, y, r) rows; circles that find no room are dropped."""
    cell = max(radii) * 2 * gap
    m = max(int(tile / cell), 1)
    buckets: dict = {}
    out = []
    for r in radii:
        for _ in range(tries):
            x, y, keep = rng.uniform(0, tile), rng.uniform(0, tile), rng.random()
            if density is not None and keep > density(x, y):
                continue
            i, j = int(x / tile * m) % m, int(y / tile * m) % m
            ok = True
            for a in {(i - 1) % m, i, (i + 1) % m}:
                for b in {(j - 1) % m, j, (j + 1) % m}:
                    for (px, py, pr) in buckets.get((a, b), ()):
                        ex = abs(px - x); ex = min(ex, tile - ex)
                        ey = abs(py - y); ey = min(ey, tile - ey)
                        if ex * ex + ey * ey < ((pr + r) * gap) ** 2:
                            ok = False
                            break
                    if not ok:
                        break
                if not ok:
                    break
            if ok:
                buckets.setdefault((i, j), []).append((x, y, r))
                out.append((x, y, r))
                break
    return np.array(out)
