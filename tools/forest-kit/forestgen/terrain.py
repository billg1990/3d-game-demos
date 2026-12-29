"""Height field: rolling ground, border ridge, outcrop, river valley and channel, bridge pads, ford, carved trails."""
from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.spatial import cKDTree

from . import design as D
from .mapio import dequantize, grid_sample
from .noise import fbm, perlin, smax, smoothstep
from .river import River, polyline_dense


def grid_xz():
    c = -D.SIZE / 2 + D.CELL * np.arange(D.SAMPLES)
    return np.meshgrid(c, c)


def lerp(a, b, t):
    return a * (1 - t) + b * t


class Trail:
    """A trail as dense samples every 0.25 m: xy (n,2), s, y (longitudinal height profile), on (False on bridge / in the ford)."""
    STEP = 0.25

    def __init__(self, name, width, xy):
        self.name, self.width, self.xy = name, width, xy
        self.s = np.arange(len(xy)) * self.STEP
        self.y = None
        self.on = np.ones(len(xy), bool)


def resolve_trails(river):
    a, _ = river.bridge_frame()
    ta = river.t[river.i_ford]
    fa = np.array([-ta[1], ta[0]])
    L = D.BRIDGE_LENGTH / 2
    named = {"B+": [river.bridge + a * (L + 3.5), river.bridge + a * (L + 0.5), river.bridge],
             "B-": [river.bridge, river.bridge - a * (L + 0.5), river.bridge - a * (L + 3.5)],
             "F-": [river.ford - fa * 10.5, river.ford - fa * 7.0], "F": [river.ford],
             "F+": [river.ford + fa * 7.0, river.ford + fa * 10.5]}
    out = []
    for name, width, pts in D.TRAILS:
        p = []
        for q in pts:
            seq = named[q] if isinstance(q, str) else [q]
            for r in seq:
                if not p or np.hypot(*(np.asarray(r) - p[-1])) > 0.3:
                    p.append(np.asarray(r, np.float64))
        out.append(Trail(name, width, polyline_dense(p, Trail.STEP)))
    return out


def ridge_profile(X, Z, seed):
    """Border ridge: a concave foot from about 74 m, then an even climb of about 28 deg to the world edge.

    Two limits work together. `climb` has rounded corners and a wandering foot, so the basin does not look like a box.
    `cap` depends on the square distance only: it keeps the ground inside the playable rectangle low, because a player
    who stands high on one side could otherwise look over the ridge on the opposite side.
    """
    sq = np.maximum(np.abs(X), np.abs(Z))
    r = (np.abs(X) ** 5 + np.abs(Z) ** 5) ** 0.2
    ang = np.arctan2(Z, X)
    wob = 4.0 * perlin(np.cos(ang) * 90, np.sin(ang) * 90, 38, seed + 21) + 1.5 * perlin(X, Z, 19, seed + 22)
    e = np.clip(r + 1.5 + wob - 73.5, 0, None)
    foot, steep = 8.0, 0.54
    climb = np.where(e < foot, steep / (2 * foot) * e ** 2, steep * foot / 2 + steep * (e - foot))
    ax, az = np.abs(X), np.abs(Z)
    k = ((ax / 100) ** 40 + (az / 100) ** 40) ** (1 / 40) * 100 - 83.8 - 1.3 * perlin(X, Z, 24, seed + 25)      # rounded corners, a knee that wanders
    knee = 1.6 * np.logaddexp(0, k / 1.6)                                  # smooth version of max(0, k)
    cap = 2.55 + steep * knee + 0.05 * np.clip(k, None, 0) + 0.5 * perlin(X, Z, 13, seed + 23)
    h = -smax(-climb, -cap, 1.2)
    h = h + 2.2 * np.clip(perlin(X, Z, 15, seed + 24) + 0.15, 0, None) * smoothstep(91, 98, sq)      # bumpy crest
    h = h + (2.1 + 0.7 * smoothstep(0, 80, Z)) * smoothstep(95.5, 99.5, sq)                               # a steeper lip hides the far edge from the outcrop
    return np.maximum(h, 0), smoothstep(72, 84, r + wob)


class Terrain:
    def __init__(self, seed):
        self.seed = seed
        X, Z = self.X, self.Z = grid_xz()
        rv = self.river = River(seed)
        sd, idx = rv.locate(X, Z)
        self.sd, self.idx = sd, idx
        ad = np.abs(sd)
        hw = rv.hw[idx]
        blur = lambda f: gaussian_filter(np.asarray(f, np.float64), 2.0 / D.CELL, mode="nearest")
        # The nearest river point jumps where two reaches are equally far away. Parameters taken from it are blurred, otherwise
        # every such line shows up as a crease in the ground.
        self.edge_d = np.where(ad < hw + 1.5, ad - hw, lerp(ad - hw, ad - blur(hw), smoothstep(1.5, 5.0, ad - hw)))
        L0 = D.WATER

        # --- dry land
        relief = 4.8 * fbm(X, Z, 58, seed + 1, 2, 0.4)
        land = 1.75 + relief + 0.022 * np.clip(-Z - 20, 0, 60) + 0.8 * smoothstep(-20, 60, Z)
        rh = np.hypot(X - D.SPAWN[0], Z - D.SPAWN[1])
        self.r_spawn = rh
        rg = np.hypot(X - D.GLADE[0], Z - D.GLADE[1])
        self.r_glade = rg
        w = 1 - smoothstep(D.SPAWN_RADIUS + 1, D.SPAWN_RADIUS + 13, rh)
        land = lerp(land, 1.35 + 0.012 * (X - D.SPAWN[0]) + 0.010 * (Z - D.SPAWN[1]), w)
        w = 1 - smoothstep(D.GLADE_RADIUS, D.GLADE_RADIUS + 10, rg)
        land = lerp(land, 2.4 + 0.02 * (X - D.GLADE[0]), w)
        land = smax(land, L0 + 0.95, 0.8)
        ridge, self.ridge_w = ridge_profile(X, Z, seed)
        land = lerp(land, 1.9 + 0.35 * relief, smoothstep(66, 84, np.maximum(np.abs(X), np.abs(Z)))) + ridge
        # the gorges: a low hill on the outer side of each entrance, and a crag between the playable area and the last
        # stretch of river, so that nobody can look along the water to the edge of the world
        for (sx, sz, rad, h) in ((84, -37, 11, 3.0), (-83, -29, 11, 3.0)):
            land = land + h * np.exp(-(((X - sx) ** 2 + (Z - sz) ** 2) / rad ** 2) ** 1.5)
        for (x0, z0, x1, z1, top) in D.CRAGS:
            t = np.clip(((X - x0) * (x1 - x0) + (Z - z0) * (z1 - z0)) / ((x1 - x0) ** 2 + (z1 - z0) ** 2), 0, 1)
            d = np.hypot(X - x0 - t * (x1 - x0), Z - z0 - t * (z1 - z0)) + 1.6 * perlin(X, Z, 8, seed + 26) + 0.6 * perlin(X, Z, 3, seed + 27)
            crag = top - 1.15 * np.clip(d - 2.0, 0, None) + 0.8 * perlin(X, Z, 6, seed + 28)
            land = smax(land, crag, 1.0)
        land = land + self.outcrop(X, Z)

        # --- river valley and channel
        o = blur(-rv.bend[idx] * np.sign(sd))                              # +1 outer (cut) bank ... -1 inner (point bar)
        bank_n = 0.12 * perlin(X, Z, 7, seed + 31)
        # Request of both game teams: a player who falls in can walk out anywhere, so no bank or bed is steeper than about 34 deg.
        Hb = np.interp(o, [-1, 0, 1], [0.42, 0.6, 0.86]) + bank_n
        Lb = np.interp(o, [-1, 0, 1], [4.2, 2.4, 2.3])
        nf = blur(rv.near_ford_wide[idx])
        Hb, Lb = lerp(Hb, 0.45, nf), lerp(Lb, 4.2, nf)
        e = self.edge_d
        tb = np.clip(e / Lb, 0, 1)
        bank = L0 + Hb * (1 - (1 - tb) ** 1.6)
        gorge = blur(smoothstep(76, 87, np.abs(rv.xy[idx]).max(-1)))
        self.gorge = gorge
        Wv = lerp(np.interp(o, [-1, 0, 1], [22.0, 18.0, 15.0]), 5.0, gorge)
        tv = smoothstep(0, 1, (e - 0.55 * Lb) / Wv)
        tv = lerp(tv, np.clip((e - 0.55 * Lb) / Wv, 0, 1) ** 0.6, gorge)
        h = lerp(bank, land, tv)

        u = np.clip(sd / hw, -1, 1)
        c = -0.24 * rv.bend[idx]                                           # deepest line shifts towards the outer bank
        uu = np.where(u > c, (u - c) / (1 - c), (u - c) / (1 + c))
        depth = rv.depth[idx]
        prof = 1 - np.abs(uu) ** 1.55
        bed = L0 - depth * prof + 0.03 * perlin(X, Z, 2.6, seed + 32) * prof
        ford_bed = L0 - 0.205 * (1 - np.abs(u) ** 3) + 0.02 * perlin(X, Z, 1.9, seed + 33) * (1 - np.abs(u) ** 3)
        bed = lerp(bed, ford_bed, rv.near_ford[idx])
        h = np.where(ad < hw, bed, h)

        # --- small undulation on dry land
        dry = smoothstep(1.0, 5.0, e)
        calm = 1 - 0.75 * (1 - smoothstep(D.SPAWN_RADIUS - 2, D.SPAWN_RADIUS + 4, rh))
        und = 0.14 * perlin(X, Z, 6.5, seed + 41) + 0.07 * perlin(X, Z, 3.1, seed + 42)
        h = h + und * dry * calm

        self.H = h
        self.trails = resolve_trails(rv)
        self.trail_d = np.full(X.shape, 1e9)
        self.main_d = np.full(X.shape, 1e9)
        self.carve_trails()
        self.bridge_pads()
        low = L0 + 0.34
        out = self.edge_d > 4.0
        self.H = np.where(out, np.maximum(self.H, low), self.H)
        self.quantize()

    # -- features -----------------------------------------------------------------------------------------------------
    def outcrop(self, X, Z):
        """A lopsided rocky hillock: steep faces on three sides, a long slope to the west where the trail climbs."""
        cx, cz = D.OUTCROP
        dx, dz = X - cx, Z - cz
        ang = np.arctan2(dz, dx)
        west = (0.5 + 0.5 * np.cos(ang - np.radians(170))) ** 2            # 1 towards the west, the climbable side
        rad = 11.0 + 9.0 * west + 1.8 * perlin(X, Z, 9, self.seed + 51)
        top = 4.2
        d = np.hypot(dx, dz * 1.08)
        t = np.clip((d - top) / (rad - top), 0, 1)
        steep = 1 - smoothstep(0.35, 0.95, t)
        soft = 1 - smoothstep(0, 1, t)
        k = lerp(steep, soft, west)
        lumps = 0.55 * perlin(X, Z, 5.5, self.seed + 52) * k
        self.outcrop_k = k
        return D.OUTCROP_HEIGHT * k + lumps

    def carve_trails(self):
        X, Z, rv = self.X, self.Z, self.river
        a, _ = rv.bridge_frame()
        for tr in self.trails:
            xy = tr.xy
            sd, idx = rv.locate(xy[:, 0], xy[:, 1])
            rel = xy - rv.bridge
            on_bridge = (np.abs(rel @ a) < D.BRIDGE_LENGTH / 2 + 0.2) & (np.hypot(*rel.T) < 9)
            tr.on = ~(on_bridge | (np.abs(sd) < rv.hw[idx] + 0.6))
            tr.bridge = on_bridge
            y = grid_sample(self.H, D.SIZE, xy[:, 0], xy[:, 1])
            y0 = y.copy()
            pad = D.WATER + D.DECK_ABOVE_WATER - D.PAD_BELOW_DECK
            near_pad = (np.abs(rel @ a) < D.BRIDGE_LENGTH / 2 + 2.6) & (np.hypot(*rel.T) < 11)
            y = np.where(near_pad, pad, y)
            f = np.where(np.abs(sd) < rv.hw[idx] + 0.6, D.WATER + 0.1, y)
            ys = gaussian_filter1d(f, 2.6 / tr.STEP, mode="nearest")
            limit = np.tan(np.radians(12.5)) * tr.STEP                     # steepest step along the trail
            pin = near_pad | ~tr.on
            if tr.name in ("outcrop", "west", "north_bank", "south_loop"):  # starts on an earlier trail: meet its height
                pin[:3], f[:3] = True, y0[:3]
            for sigma in (0.8, 0.0):
                for _ in range(6000):                                      # relax: slope limit, pinned at the crossings
                    ys = np.where(pin, f, ys)
                    d = np.diff(ys)
                    ex = d - np.clip(d, -limit, limit)
                    if np.abs(ex).max() < 1e-4:
                        break
                    ys[:-1] += ex * 0.5
                    ys[1:] -= ex * 0.5
                if sigma:
                    ys = gaussian_filter1d(ys, sigma / tr.STEP, mode="nearest")
            tr.y = np.where(pin, f, ys)
            # blend the ground to the profile
            tree = cKDTree(xy)
            d, i = tree.query(np.stack([X.ravel(), Z.ravel()], 1), distance_upper_bound=7.0)
            d, i = d.reshape(X.shape), np.minimum(i, len(xy) - 1).reshape(X.shape)
            half = tr.width / 2
            rag = 0.35 * perlin(X, Z, 3.2, self.seed + 61)
            core = half + 0.25
            wide = core + 1.6 + 2.2 * smoothstep(0.1, 1.5, np.abs(tr.y[i] - self.H)) + rag
            w = (1 - smoothstep(core, wide, d)) * tr.on[i] * (d < 1e6)
            sunk = 0.045 * np.clip(1 - (d / (half + 0.2)) ** 2, 0, 1)
            self.H = lerp(self.H, tr.y[i] - sunk, w)
            on_d = np.where(np.isfinite(d), d, 1e9)
            self.trail_d = np.minimum(self.trail_d, on_d)
            if tr.name != "outcrop" and tr.name != "west":
                self.main_d = np.minimum(self.main_d, on_d)

    def bridge_pads(self):
        """Ground under both bridge ends: level with the deck, flush for 2 m and more outside each end."""
        rv = self.river
        a, _ = rv.bridge_frame()
        dx, dz = self.X - rv.bridge[0], self.Z - rv.bridge[1]
        al = np.abs(dx * a[0] + dz * a[1])
        la = np.abs(dx * a[1] - dz * a[0])
        L = D.BRIDGE_LENGTH / 2
        pad = D.WATER + D.DECK_ABOVE_WATER - D.PAD_BELOW_DECK
        side = 1 - smoothstep(1.9, 4.6, la)
        w = np.minimum(np.clip((al - (L - 3.9)) / 3.4, 0, 1), 1 - smoothstep(L + 2.6, L + 6.0, al)) * side
        self.H = lerp(self.H, pad, w)

    # -- output -------------------------------------------------------------------------------------------------------
    def quantize(self):
        lo = np.floor(self.H.min() * 10) / 10 - 0.1
        hi = np.ceil(self.H.max() * 10) / 10 + 0.1
        self.hmin, self.hmax = round(float(lo), 1), round(float(hi), 1)
        self.raw = np.round((self.H - self.hmin) / (self.hmax - self.hmin) * 65535).astype("<u2")
        self.Hq = dequantize(self.raw, self.hmin, self.hmax)
        gz, gx = np.gradient(self.Hq.astype(np.float64), D.CELL)
        self.slope = np.degrees(np.arctan(np.hypot(gx, gz)))
        self.normal = np.stack([-gx, np.ones_like(gx), -gz], -1)
        self.normal /= np.linalg.norm(self.normal, axis=-1, keepdims=True)

    def ground(self, x, z):
        return grid_sample(self.Hq, D.SIZE, x, z)

    def sample(self, field, x, z):
        return grid_sample(field, D.SIZE, x, z)


def hillshade(H, cell, sun=(0.42, 0.67, 0.61)):
    gz, gx = np.gradient(H, cell)
    n = np.stack([-gx, np.ones_like(gx), -gz], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return np.clip(n @ (np.asarray(sun) / np.linalg.norm(sun)), 0, 1)
