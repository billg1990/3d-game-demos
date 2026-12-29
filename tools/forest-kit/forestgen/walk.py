"""Walkability on a 0.5 m grid: what can the player reach from the spawn? Works from the finished map only."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import label

from .mapio import height_at, iter_instances

GRID = 0.5
MAX_SLOPE = 35.0
PLAYER_R = 0.4


def rot(x, z, yaw):
    """World offset -> model space of an instance with this yaw (inverse of rotation.y = yaw)."""
    c, s = np.cos(yaw), np.sin(yaw)
    return x * c - z * s, x * s + z * c


def solid_colliders(m):
    """-> list of (kind, x, z, y0, y1, ...) for everything that blocks a walking player, and the walkable boxes."""
    solids, decks = [], []
    for mid, rows in iter_instances(m):
        for c in m["models"][mid]["colliders"]:
            for (x, y, z, yaw, s) in rows:
                cx, cy, cz = (v * s for v in c["center"])
                wx, wz = x + cx * np.cos(yaw) + cz * np.sin(yaw), z - cx * np.sin(yaw) + cz * np.cos(yaw)
                if c["type"] == "cylinder":
                    solids.append((mid, "circle", wx, wz, c["radius"] * s, 0.0, 0.0))
                else:
                    sx, _, sz = (v * s for v in c["size"])
                    rec = (mid, "box", wx, wz, sx / 2, sz / 2, yaw + c.get("yaw", 0.0))
                    if c.get("walkable"):
                        decks.append(rec + (y + cy + c["size"][1] * s / 2,))
                    else:
                        solids.append(rec)
    return solids, decks


class Walk:
    def __init__(self, m, H):
        self.m = m
        lo, hi = m["world"]["playable_min"], m["world"]["playable_max"]
        xs, zs = np.arange(lo[0], hi[0] + 1e-6, GRID), np.arange(lo[1], hi[1] + 1e-6, GRID)
        self.lo = lo
        X, Z = self.X, self.Z = np.meshgrid(xs, zs)
        h = self.h = height_at(H, m, X, Z)
        e = 0.25
        gx = (height_at(H, m, X + e, Z) - height_at(H, m, X - e, Z)) / (2 * e)
        gz = (height_at(H, m, X, Z + e) - height_at(H, m, X, Z - e)) / (2 * e)
        self.slope = np.degrees(np.arctan(np.hypot(gx, gz)))
        self.depth = m["water"]["level_m"] - h
        self.wet = self.depth > 0
        blocked = np.zeros(X.shape, bool)
        solids, decks = solid_colliders(m)
        self.solids = solids
        for s in solids:
            self._mark(blocked, s, PLAYER_R)
        deck = np.zeros(X.shape, bool)
        for d in decks:
            self._mark(deck, d[:7], 0.0)
        self.collider, self.deck = blocked, deck
        ground_ok = (self.slope <= MAX_SLOPE) & (self.depth <= 0.4)
        self.walkable = (ground_ok | deck) & ~blocked

    def _mark(self, grid, s, grow):
        _, kind, x, z, a, b, yaw = s
        r = (a if kind == "circle" else np.hypot(a, b)) + grow + 0.1
        i0, i1 = int(max(0, (x - r - self.lo[0]) / GRID)), int(max(0, (x + r - self.lo[0]) / GRID + 2))
        j0, j1 = int(max(0, (z - r - self.lo[1]) / GRID)), int(max(0, (z + r - self.lo[1]) / GRID + 2))
        dx, dz = self.X[j0:j1, i0:i1] - x, self.Z[j0:j1, i0:i1] - z
        if kind == "circle":
            grid[j0:j1, i0:i1] |= np.hypot(dx, dz) < a + grow
        else:
            u, v = rot(dx, dz, yaw)
            grid[j0:j1, i0:i1] |= (np.abs(u) < a + grow) & (np.abs(v) < b + grow)

    def cell(self, x, z):
        return int(round((z - self.lo[1]) / GRID)), int(round((x - self.lo[0]) / GRID))

    def fill(self, start, mask=None):
        """4-connected region of `mask` (default: walkable) that contains `start`."""
        mask = self.walkable if mask is None else mask
        lab, _ = label(mask)
        j, i = self.cell(*start)
        return (lab == lab[j, i]) & mask if lab[j, i] else np.zeros_like(mask)

    def near(self, region, x, z, r=1.0):
        return bool((region & (np.hypot(self.X - x, self.Z - z) <= r)).any())
