"""Where every tree, rock, bush, tuft, log and target goes. All rules live here; validate.py checks them independently."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from . import design as D
from .noise import fbm, perlin, smoothstep

CATALOGUE = Path(__file__).resolve().parents[1] / "catalogue.json"


def load_catalogue():
    return json.loads(CATALOGUE.read_text())["models"]


class Spacing:
    """Hash grid of already placed circles, for minimum-distance tests."""

    def __init__(self, cell=4.0):
        self.cell, self.cells = cell, {}

    def _key(self, x, z):
        return int(np.floor(x / self.cell)), int(np.floor(z / self.cell))

    def add(self, x, z, r):
        self.cells.setdefault(self._key(x, z), []).append((x, z, r))

    def free(self, x, z, r, reach=3):
        """True when no placed circle (radius q) lies closer than r + q."""
        i, j = self._key(x, z)
        for a in range(i - reach, i + reach + 1):
            for b in range(j - reach, j + reach + 1):
                for (px, pz, q) in self.cells.get((a, b), ()):
                    if (px - x) ** 2 + (pz - z) ** 2 < (r + q) ** 2:
                        return False
        return True


def segment_distance(x, z, x0, z0, x1, z1):
    dx, dz = x1 - x0, z1 - z0
    t = np.clip(((x - x0) * dx + (z - z0) * dz) / (dx * dx + dz * dz), 0, 1)
    return np.hypot(x - x0 - t * dx, z - z0 - t * dz)


class Placer:
    def __init__(self, terrain, seed):
        self.T, self.seed = terrain, seed
        self.cat = load_catalogue()
        self.items = {k: [] for k in self.cat}
        self.trunks = Spacing(4.0)                                         # trees and large boulders
        self.solid = Spacing(3.0)                                          # everything that has a body, for bushes and ferns
        self.fields()
        self.bridge()
        self.stand_points()
        self.targets()
        self.rocks()
        self.trees()
        self.canopy_fields()
        self.props()

    def rng(self, k):
        return np.random.Generator(np.random.PCG64([self.seed, k]))

    def add(self, model, x, z, yaw, scale, y=None):
        x, z = round(float(x), 3), round(float(z), 3)
        if y is None:
            y = float(self.T.ground(x, z))
        self.items[model].append((x, round(float(y), 3), z, round(float(yaw) % 6.2831, 3), round(float(scale), 3)))

    def scale(self, rng, model, lo=0.0, hi=1.0):
        a, b = self.cat[model]["scale_range"]
        return a + (b - a) * (lo + (hi - lo) * rng.random())

    def at(self, field, x, z):
        return self.T.sample(field, x, z)

    # -- fields that steer the scatter -----------------------------------------------------------------------------------
    def fields(self):
        T, X, Z, s = self.T, self.T.X, self.T.Z, self.seed
        n = fbm(X, Z, 36, s + 201, 2, 0.5)
        dens = 0.60 + 1.05 * n                                             # groups and gaps
        for (gx, gz, r) in D.GLADES:
            d = np.hypot(X - gx, Z - gz) + 2.0 * perlin(X, Z, 9, s + 202)
            dens = np.minimum(dens, smoothstep(r - 1.0, r + 3.5, d) * 1.2)
        dens = np.where(T.r_spawn < 24, np.maximum(dens, 0.75), dens)      # a clear ring of trees around the spawn clearing
        dens = np.minimum(dens, smoothstep(D.SPAWN_RADIUS - 0.5, D.SPAWN_RADIUS + 2.0, T.r_spawn + 1.4 * perlin(X, Z, 8, s + 203)))
        dens = np.where(T.r_glade < 17, np.maximum(dens, 0.6), dens)
        dens = np.minimum(dens, smoothstep(D.GLADE_RADIUS - 0.5, D.GLADE_RADIUS + 2.0, T.r_glade + 1.2 * perlin(X, Z, 7, s + 204)))
        dens = np.minimum(dens, 0.25 + 0.75 * smoothstep(1.0, 9.0, T.edge_d))
        dens = np.minimum(dens, 1.0 - 0.8 * T.outcrop_k)
        ridge = smoothstep(72, 84, np.maximum(np.abs(X), np.abs(Z)))
        dens = dens * (1 - ridge) + np.maximum(dens, 0.95) * ridge
        self.density = np.clip(dens, 0, 1)
        self.ridge = ridge
        # share of pines: north and ridge, broken up by noise
        self.pine = np.clip(smoothstep(12, -46, Z + 26 * fbm(X, Z, 48, s + 205, 2)) * 0.94 + 0.03 + 0.55 * ridge * smoothstep(60, 0, Z), 0, 0.97)
        edge = np.minimum(np.abs(T.r_spawn - 14), np.abs(T.r_glade - 11))
        for (gx, gz, r) in D.GLADES:
            edge = np.minimum(edge, np.abs(np.hypot(X - gx, Z - gz) - r - 1.5))
        near_river = 1 - smoothstep(4, 13, T.edge_d)
        self.birch = np.clip(0.10 + 0.55 * near_river + 0.45 * (1 - smoothstep(1, 5, edge)) + 0.75 * smoothstep(0.2, 0.6, fbm(X, Z, 27, s + 206, 2)), 0, 0.9)

    # -- bridge, targets ---------------------------------------------------------------------------------------------------
    def bridge(self):
        rv = self.T.river
        _, yaw = rv.bridge_frame()
        self.deck_y = round(D.WATER + D.DECK_ABOVE_WATER, 3)
        self.add("bridge_a", rv.bridge[0], rv.bridge[1], yaw, 1.0, y=self.deck_y)
        self.bridge_xz = rv.bridge

    def stand_points(self):
        """Camera positions of map views that must not end up inside a crown or a rock: (x, z)."""
        rv = self.T.river
        i = rv.i_bridge + 90
        n = np.array([-rv.t[i, 1], rv.t[i, 0]])
        t = rv.t[rv.i_ford]
        self.bank_stand = rv.xy[i] - n * (rv.hw[i] + 2.6)
        self.ford_stand = rv.ford + np.array([-t[1], t[0]]) * 12.5 - t * 3.0
        self.border_stand = np.array([-D.PLAY + 8, 58.0])
        main = next(t for t in self.T.trails if t.name == "main")
        self.trail_stand = main.xy[int(37 / main.STEP)]
        self.outcrop_stand = np.array([D.OUTCROP[0] - 1.0, D.OUTCROP[1] + 1.5])
        self.stands = [self.bank_stand, self.ford_stand, self.border_stand]
        q = rv.xy[i + 260]
        self.view_lanes = [(*self.bank_stand, *(self.bank_stand + (q - self.bank_stand) * 0.6), 1.6), (*self.trail_stand, *rv.bridge, 1.8),
                           (*self.ford_stand, *rv.ford, 1.5),
                           (*self.outcrop_stand, *(self.outcrop_stand + (np.array(rv.bridge) - self.outcrop_stand) * 0.35), 2.2)]

    def stand_clear(self, x, z, r):
        return all(np.hypot(x - p[0], z - p[1]) > r for p in self.stands)

    def terrain_clear(self, p, q, eye=1.6, aim=1.0):
        """Does the ground stay below the line eye(p) -> aim(q)?"""
        t = np.linspace(0, 1, 160)
        x, z = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
        y0, y1 = self.T.ground(*p) + eye, self.T.ground(*q) + aim
        return bool((self.T.ground(x, z)[2:-2] < (y0 + (y1 - y0) * t)[2:-2] - 0.25).all())

    def targets(self):
        """For each designed target: pick the trail point with a natural distance and a terrain-clear line, and reserve the line."""
        ring = [np.array(D.SPAWN) + r * np.array([np.sin(a), np.cos(a)]) for r in (0, 3, 6, 8) for a in np.arange(12) * np.pi / 6]
        stands = np.concatenate([np.array(ring)] + [t.xy[t.on][::8] for t in self.T.trails])
        self.target_list, self.fire_lines, self.spawn_lines, self.sun_gaps = [], [], [], []
        for (tx, tz, w) in D.TARGETS:
            if w == "spawn":
                px, pz = D.SPAWN
                if not self.terrain_clear((px, pz), (tx, tz), eye=1.7, aim=1.0):
                    raise RuntimeError(f"range target {tx, tz}: the ground hides it from the spawn point")
                self.target_list.append((tx, tz, float(np.arctan2(px - tx, pz - tz)), True))
                self.fire_lines.append((float(px), float(pz), tx, tz, 2.3))
                self.spawn_lines.append(self.fire_lines[-1])
                self.sun_gaps.append((tx, tz, tx + D.SUN_XZ[0] * D.SUN_GAP[0], tz + D.SUN_XZ[1] * D.SUN_GAP[0], D.SUN_GAP[1]))
                continue
            d = np.hypot(stands[:, 0] - tx, stands[:, 1] - tz)
            for k in np.argsort(np.abs(d - w)):
                if d[k] > 12 and self.terrain_clear(stands[k], (tx, tz)):
                    break
            else:
                raise RuntimeError(f"target {tx, tz}: no clear firing point")
            px, pz = stands[k]
            self.target_list.append((tx, tz, float(np.arctan2(px - tx, pz - tz)), False))
            self.fire_lines.append((float(px), float(pz), tx, tz, 1.5))
        self.lanes = self.fire_lines + [tuple(s) for s in D.SIGHT_LINES] + self.view_lanes + self.sun_gaps

    def fire_clear(self, x, z, r):
        return all(segment_distance(x, z, a, b, c, d) > w - 0.8 + r for (a, b, c, d, w) in self.fire_lines)

    def range_clear(self, x, z, r):
        """Away from the lines spawn point -> range target (things without colliders must respect these too)."""
        return all(segment_distance(x, z, a, b, c, d) > r for (a, b, c, d, w) in self.spawn_lines)

    def view_clear(self, x, z, r):
        return all(segment_distance(x, z, a, b, c, d) > 0.8 + r for (a, b, c, d, w) in self.view_lanes)

    def target_clear(self, x, z, r):
        return all(np.hypot(x - tx, z - tz) > r for (tx, tz, *_) in self.target_list)

    # -- rocks -------------------------------------------------------------------------------------------------------------
    def big_rock(self, rng, model, x, z, lo=0.0, hi=1.0, gap=0.4, force=False):
        T = self.T
        s = self.scale(rng, model, lo, hi)
        r = self.cat[model]["nominal"]["radius_m"] * s
        if max(abs(x), abs(z)) > 97 or self.at(T.trail_d, x, z) < r + 1.7 or self.at(T.edge_d, x, z) < r + 0.4:
            return False
        if np.hypot(x - D.SPAWN[0], z - D.SPAWN[1]) < D.SPAWN_RADIUS or T.ground(x, z) < D.WATER + 0.34:
            return False
        if np.hypot(*(np.array([x, z]) - self.bridge_xz)) < 9 or not self.target_clear(x, z, r + 1.2) or not self.fire_clear(x, z, r) or not self.view_clear(x, z, r):
            return False
        if not self.solid.free(x, z, r * gap) or not self.stand_clear(x, z, r + 3.0):
            return False
        self.add(model, x, z, rng.random() * 6.283, s)
        self.solid.add(x, z, r)
        if model != "rock_c":
            self.trunks.add(x, z, max(1.12, r - 0.5))
        return True

    def rocks(self):
        rng = self.rng(1)
        T = self.T
        cx, cz = D.OUTCROP
        n = 0
        for _ in range(4000):                                              # outcrop: crown of boulders on the steep rim and at its foot
            a = rng.random() * 6.283
            r = 6.0 + rng.random() * 11.0
            x, z = cx + np.cos(a) * r, cz + np.sin(a) * r
            k = float(self.at(T.outcrop_k, x, z))
            sl = float(self.at(T.slope, x, z))
            if not (0.02 < k < 0.97) or (sl < 14 and k > 0.5):
                continue
            m = ("rock_a", "rock_b", "rock_c", "rock_c")[int(rng.random() * 4)]
            if sl > 48 and m != "rock_c":
                continue
            n += self.big_rock(rng, m, x, z, 0.1, 1.0, 0.45)
            if n >= 30:
                break
        n = 0
        for _ in range(4000):                                              # loose groups of boulders in the woods, one large and some small
            x, z = (rng.random(2) - 0.5) * 164
            if self.at(self.density, x, z) < 0.35 or self.at(T.slope, x, z) > 24:
                continue
            if any(np.hypot(x - q[0], z - q[1]) < 17 for q in getattr(self, "groups", [])):
                continue
            m = "rock_a" if rng.random() < 0.55 else "rock_b"
            if self.big_rock(rng, m, x, z, 0.0, 0.8, 1.2):
                self.groups = getattr(self, "groups", []) + [(x, z)]
                for _ in range(1 + int(rng.random() * 3)):
                    a, r = rng.random() * 6.283, 1.6 + rng.random() * 2.0
                    n += self.big_rock(rng, "rock_c", x + np.cos(a) * r, z + np.sin(a) * r, 0, 1, 0.3)
                n += 1
            if n >= 42:
                break
        # stepping stones: a line of flat stones just upstream of the ford crossing
        rv = T.river
        t = rv.t[rv.i_ford]
        acr = np.array([-t[1], t[0]])
        k = 0
        for u in np.arange(-5.6, 5.7, 0.95):
            p = rv.ford + acr * u - t * (2.3 + 0.22 * np.sin(u * 2.1)) + (rng.random(2) - 0.5) * 0.16
            self.add("rock_e", p[0], p[1], rng.random() * 6.283, 1.05 + 0.4 * rng.random())
            self.solid.add(p[0], p[1], 0.5)
            k += 1
        self.stepping = k
        # river bed and bars: clusters
        nd = ne = 0
        for _ in range(9000):
            i = int(rng.random() * len(rv.xy))
            x0, z0 = rv.xy[i]
            if max(abs(x0), abs(z0)) > 95 or perlin(rv.s[i], 0.0, 13, self.seed + 211) < 0.02:
                continue
            u = (rng.random() * 2 - 1) * (rv.hw[i] + 1.3)
            q = np.array([x0, z0]) + np.array([-rv.t[i, 1], rv.t[i, 0]]) * u
            if self.at(T.trail_d, *q) < 1.5 or np.hypot(*(q - rv.bridge)) < 3.4 or not self.solid.free(q[0], q[1], 0.18):
                continue
            inner = u * np.sign(rv.kappa[i]) > 0
            if rng.random() > (1.0 if inner else 0.35):
                continue
            m = "rock_d" if rng.random() < 0.45 else "rock_e"
            if (m == "rock_d" and nd >= 80) or (m == "rock_e" and ne >= 90):
                continue
            s = self.scale(rng, m)
            self.add(m, q[0], q[1], rng.random() * 6.283, s)
            self.solid.add(q[0], q[1], 0.4 * s)
            nd, ne = nd + (m == "rock_d"), ne + (m == "rock_e")
            if nd >= 80 and ne >= 90:
                break
        # small half-buried stones: outcrop, trail verges, foot of boulders
        n = 0
        for _ in range(5000):
            x, z = (rng.random(2) - 0.5) * 168
            td = float(self.at(T.trail_d, x, z))
            on_out = float(self.at(T.outcrop_k, x, z)) > 0.05
            if not (on_out or 1.2 < td < 3.2) or td < 1.1 or self.at(T.edge_d, x, z) < 1 or not self.solid.free(x, z, 0.3):
                continue
            if np.hypot(x - D.SPAWN[0], z - D.SPAWN[1]) < 9 or not self.target_clear(x, z, 1.8) or not self.range_clear(x, z, 0.9):
                continue
            s = self.scale(rng, "rock_d")
            self.add("rock_d", x, z, rng.random() * 6.283, s)
            self.solid.add(x, z, 0.4 * s)
            n += 1
            if n >= 36:
                break

    # -- trees ------------------------------------------------------------------------------------------------------------
    def tree_ok(self, x, z):
        """Mask of positions where a trunk may stand (arrays in, bool array out)."""
        T = self.T
        ok = (self.at(T.slope, x, z) <= 29.4) & (T.ground(x, z) >= D.WATER + 0.36) & (self.at(T.edge_d, x, z) >= 1.3)
        ok &= (self.at(T.trail_d, x, z) >= 2.35) & (np.hypot(x - D.SPAWN[0], z - D.SPAWN[1]) >= D.SPAWN_RADIUS - 0.5)
        ok &= np.hypot(x - self.bridge_xz[0], z - self.bridge_xz[1]) >= 9.5
        for (tx, tz, *_) in self.target_list:
            ok &= np.hypot(x - tx, z - tz) >= 2.0
        for p in self.stands:
            ok &= np.hypot(x - p[0], z - p[1]) >= 3.2
        for (x0, z0, x1, z1, w) in self.lanes:
            ok &= segment_distance(x, z, x0, z0, x1, z1) > w + 0.35
        return ok

    def trees(self):
        rng = self.rng(2)
        cand = (rng.random((60000, 2)) - 0.5) * 197.0
        roll = rng.random((60000, 5))
        inside = np.abs(cand).max(1) <= D.PLAY
        dens = self.at(self.density, cand[:, 0], cand[:, 1])
        ok = self.tree_ok(cand[:, 0], cand[:, 1]) & (dens >= 0.12) & (roll[:, 0] <= 0.15 + dens)
        pines, birches = self.at(self.pine, cand[:, 0], cand[:, 1]), self.at(self.birch, cand[:, 0], cand[:, 1])
        n_in = n_out = 0
        for k in np.nonzero(ok)[0]:
            x, z = cand[k]
            if inside[k] and n_in >= 590 or not inside[k] and n_out >= 345:
                continue
            q, pine, birch = dens[k], pines[k], birches[k]
            if roll[k, 1] < pine * (1 - 0.45 * birch):
                m = "tree_pine_a" if roll[k, 2] < 0.62 else "tree_pine_b"
            elif roll[k, 2] < birch:
                m = "tree_birch_a"
            else:
                m = "tree_oak_a" if roll[k, 4] < 0.55 else "tree_oak_b"
            if "pine" in m and not self.range_clear(x, z, 3.7):               # boughs hang to 1.2 m: keep them off the range lanes
                continue
            crown = self.cat[m]["nominal"]["crown_radius_m"]
            near = 1.18 + 0.20 * crown                                     # half the wanted spacing in dense forest
            gap = near * (1.0 + 1.5 * (1 - q) ** 1.3)
            if not inside[k]:
                gap = max(1.32, gap * 0.95)
            if not self.trunks.free(x, z, gap, reach=2):
                continue
            a, b = self.cat[m]["scale_range"]
            s = a + (b - a) * roll[k, 3]
            self.add(m, x, z, roll[k, 4] * 6.283 * 7, s)
            self.trunks.add(x, z, gap)
            self.solid.add(x, z, 0.5)
            n_in, n_out = n_in + bool(inside[k]), n_out + (not inside[k])
        self.n_trees = (n_in, n_out)

    def canopy_fields(self):
        """How closed the canopy really is above each point (0 open .. 1 closed), from the placed crowns."""
        n = D.SAMPLES
        cover = np.zeros((n, n))
        for m, rows in self.items.items():
            if self.cat[m]["category"] != "tree":
                continue
            R = self.cat[m]["nominal"]["crown_radius_m"]
            for (x, _, z, _, s) in rows:
                r = R * s
                i0, i1 = np.clip([(x - r + 100) / D.CELL, (x + r + 100) / D.CELL + 2], 0, n).astype(int)
                j0, j1 = np.clip([(z - r + 100) / D.CELL, (z + r + 100) / D.CELL + 2], 0, n).astype(int)
                d = np.hypot(self.T.X[j0:j1, i0:i1] - x, self.T.Z[j0:j1, i0:i1] - z)
                cover[j0:j1, i0:i1] += np.clip((r - d) / 0.8, 0, 1) * (0.75 if "birch" in m else 1.35 if "pine" in m else 1.0)  # needles: open crowns, bare floor
        self.cover = np.clip(cover, 0, 1.5)
        soft = gaussian_filter(self.cover, 3.0 / D.CELL, mode="nearest")
        self.canopy = smoothstep(0.28, 0.85, soft)
        self.canopy_wide = gaussian_filter(self.canopy, 4.0 / D.CELL, mode="nearest")

    # -- logs and stumps ------------------------------------------------------------------------------------------------------
    def props(self):
        rng, T = self.rng(3), self.T
        # designed ones at the rim of the spawn clearing and the north glade
        for (m, x, z, yaw) in (("log_a", -9.8, 32.6, 0.9), ("stump_a", 7.6, 31.6, 0.4), ("stump_a", -10.2, 38.4, 2.2), ("log_a", -16.0, -59.4, 2.0), ("stump_a", -5.2, -57.2, 1.0)):
            s = 1.0 if m == "log_a" else 1.1
            self.add(m, x, z, yaw, s)
            self.solid.add(x, z, 1.6 if m == "log_a" else 0.6)
        nl, ns, spots = 0, 0, [(-8, 33), (8, 31), (-16, -59)]
        for _ in range(8000):
            x, z = (rng.random(2) - 0.5) * 158
            m = "log_a" if nl < 6 else "stump_a"
            if m == "stump_a" and ns >= 8:
                break
            c = self.at(self.canopy, x, z)
            if not 0.15 < c < 0.95 or any(np.hypot(x - a, z - b) < 19 for a, b in spots):
                continue
            yaw = rng.random() * 6.283
            r = 2.3 if m == "log_a" else 0.6
            ax = np.array([np.sin(yaw), np.cos(yaw)])
            pts = np.array([[x, z] + ax * t for t in np.linspace(-r, r, 5)])
            g = T.ground(pts[:, 0], pts[:, 1])
            if self.at(T.trail_d, x, z) < r + 1.6 or self.at(T.edge_d, x, z) < r + 1.5 or np.ptp(g) > (0.30 if m == "log_a" else 0.25):
                continue
            if m == "log_a" and np.abs(g - np.interp(np.arange(5), [0, 4], g[[0, 4]])).max() > 0.10:
                continue
            if not all(self.solid.free(p[0], p[1], 0.45) for p in pts) or not self.fire_clear(x, z, r) or not self.target_clear(x, z, r + 1.5):
                continue
            self.add(m, x, z, yaw, self.scale(rng, m))
            for p in pts:
                self.solid.add(p[0], p[1], 0.35)
            spots.append((x, z))
            nl, ns = nl + (m == "log_a"), ns + (m == "stump_a")

    # -- understory (needs the splat weights) ----------------------------------------------------------------------------------
    def understory(self, splat_grass):
        """`splat_grass`: function (x, z) -> weight of the grass layer; tuft density is proportional to it."""
        T, s = self.T, self.seed
        rng = self.rng(4)
        X = lambda n, span=172: (rng.random((n, 2)) - 0.5) * span

        def common(p, trail, edge):
            x, z = p[:, 0], p[:, 1]
            return (self.at(T.trail_d, x, z) > trail) & (self.at(T.edge_d, x, z) > edge)

        # bushes: forest edges = where the canopy field changes, and rims of glades
        p = X(16000)
        x, z = p[:, 0], p[:, 1]
        cw = self.at(self.canopy, x, z)
        rim = np.exp(-((cw - 0.42) / 0.20) ** 2)
        w = rim * smoothstep(-0.35, 0.35, fbm(x, z, 15, s + 221, 2)) * (self.at(T.slope, x, z) < 30)
        w = w * (np.hypot(x - D.SPAWN[0], z - D.SPAWN[1]) > 11)
        ok = common(p, 2.1, 1.2) & (rng.random(len(p)) < w)
        n = 0
        for (x, z) in p[ok]:
            m = "bush_a" if perlin(x, z, 19, s + 222) + 0.35 * (rng.random() - 0.5) > -0.05 else "bush_b"
            if self.solid.free(x, z, 0.62) and self.fire_clear(x, z, 0.9) and self.target_clear(x, z, 2.6) and self.stand_clear(x, z, 2.5) and self.view_clear(x, z, 0.9):
                self.add(m, x, z, rng.random() * 6.283, self.scale(rng, m))
                self.solid.add(x, z, 0.55)
                n += 1
                if n >= 290:
                    break
        # ferns: dense shade, in drifts
        p = X(26000)
        x, z = p[:, 0], p[:, 1]
        w = smoothstep(0.45, 0.85, self.at(self.canopy, x, z)) * smoothstep(-0.05, 0.40, fbm(x, z, 13, s + 223, 2)) * (self.at(T.slope, x, z) < 34)
        near = 0.35 + 0.65 * np.exp(-(self.at(T.trail_d, x, z) / 14.0) ** 2)
        ok = common(p, 1.3, 1.0) & (rng.random(len(p)) < w * near)
        n = 0
        for (x, z) in p[ok]:
            if self.solid.free(x, z, 0.33) and self.target_clear(x, z, 1.3) and self.range_clear(x, z, 0.9):
                self.add("fern_a", x, z, rng.random() * 6.283, self.scale(rng, "fern_a"))
                self.solid.add(x, z, 0.28)
                n += 1
                if n >= 590:
                    break
        # reeds: clumps in still, shallow water; the outer ones stand on the wet margin, otherwise a steep bank gives a single row
        rv = T.river
        n = 0
        clumps = []
        for _ in range(4000):
            i = int(rng.random() * len(rv.xy))
            side = 1 if rng.random() < 0.5 else -1
            if side * rv.bend[i] < -0.25 or max(abs(rv.xy[i, 0]), abs(rv.xy[i, 1])) > 88:
                continue
            c = rv.xy[i] + np.array([-rv.t[i, 1], rv.t[i, 0]]) * side * (rv.hw[i] - 0.45)
            if np.hypot(*(c - rv.bridge)) < 6 or self.at(T.trail_d, *c) < 4.5 or any(np.hypot(*(c - q)) < 4.5 for q in clumps):
                continue
            clumps.append(c)
            along = rv.t[i]
            size = 0.7 + 0.9 * rng.random()
            for _ in range(int(34 * size)):
                q = c + along * rng.normal() * size + np.array([-along[1], along[0]]) * side * (rng.normal() * 0.42 + 0.12)
                g = T.ground(*q)
                if not (D.WATER - 0.20 < g < D.WATER + 0.12) or not self.solid.free(q[0], q[1], 0.02) or n >= 290 or not self.range_clear(q[0], q[1], 1.8):
                    continue
                self.add("reed_a", q[0], q[1], rng.random() * 6.283, self.scale(rng, "reed_a"))
                self.solid.add(q[0], q[1], 0.16)
                n += 1
            if len(clumps) >= 26:
                break
        # grass tufts and flowers: same grass weight as the splat map, times "how close does the player get"
        p = X(120000, 170)
        x, z = p[:, 0], p[:, 1]
        g = splat_grass(x, z)
        td, ed = self.at(T.trail_d, x, z), self.at(T.edge_d, x, z)
        open_ = 1 - self.at(self.canopy, x, z)
        rs, rg = np.hypot(x - D.SPAWN[0], z - D.SPAWN[1]), np.hypot(x - D.GLADE[0], z - D.GLADE[1])
        place = 0.17 * np.ones(len(p))
        place = np.maximum(place, 0.95 * np.exp(-((td - 0.9) / 1.8) ** 2))
        place = np.maximum(place, 0.60 * np.exp(-(td / 7.0) ** 2))
        place = np.maximum(place, 0.80 * (1 - smoothstep(D.SPAWN_RADIUS, D.SPAWN_RADIUS + 5, rs)))
        place = np.maximum(place, 0.85 * (1 - smoothstep(D.GLADE_RADIUS, D.GLADE_RADIUS + 5, rg)))
        place = np.maximum(place, 0.62 * np.exp(-((ed - 2.0) / 2.6) ** 2))
        for (gx, gz, r) in D.GLADES:
            place = np.maximum(place, 0.36 * (1 - smoothstep(r, r + 3, np.hypot(x - gx, z - gz))))
        tuftiness = 0.40 + 0.60 * smoothstep(-0.30, 0.35, fbm(x, z, 4.5, s + 231, 2))
        w = smoothstep(0.25, 0.85, g) * (0.15 + 0.85 * open_) * place * tuftiness
        keep = common(p, 0.62, 0.45) & (rng.random(len(p)) < w) & (self.at(T.slope, x, z) < 36)
        p = p[keep]
        tufts = Spacing(0.5)
        tall = fbm(p[:, 0], p[:, 1], 11, s + 232, 2)
        cap, n = 8900, 0
        for (x, z), t in zip(p, tall):
            if not tufts.free(x, z, 0.17, reach=1) or not self.solid.free(x, z, 0.0, reach=1):
                continue
            m = "grass_tuft_b" if t + 0.25 * (rng.random() - 0.5) > 0.26 and np.hypot(x - D.SPAWN[0], z - D.SPAWN[1]) > 5 else "grass_tuft_a"
            if m == "grass_tuft_b" and not (self.range_clear(x, z, 1.4) and self.target_clear(x, z, 1.2)):
                m = "grass_tuft_a"                                             # no tall grass in front of a range target
            self.add(m, x, z, rng.random() * 6.283, self.scale(rng, m))
            tufts.add(x, z, 0.17)
            n += 1
            if n >= cap:
                break
        p = X(60000, 168)
        x, z = p[:, 0], p[:, 1]
        open_ = 1 - self.at(self.canopy, x, z)
        rs, rg = np.hypot(x - D.SPAWN[0], z - D.SPAWN[1]), np.hypot(x - D.GLADE[0], z - D.GLADE[1])
        td, ed = self.at(T.trail_d, x, z), self.at(T.edge_d, x, z)
        place = 0.16 + 0.85 * (rs < D.SPAWN_RADIUS + 1) + 0.85 * (rg < D.GLADE_RADIUS + 1) + 0.4 * np.exp(-(td / 4) ** 2) + 0.35 * np.exp(-((ed - 2.5) / 2) ** 2)
        for (gx, gz, r) in D.GLADES:
            place = np.maximum(place, 0.5 * (np.hypot(x - gx, z - gz) < r))
        w = splat_grass(x, z) * open_ ** 2 * place * smoothstep(0.12, 0.45, fbm(x, z, 5.5, s + 233, 2))
        keep = common(p, 0.8, 0.9) & (rng.random(len(p)) < w)
        n = 0
        for (x, z) in p[keep]:
            if self.solid.free(x, z, 0.0, reach=1):
                self.add("flower_a", x, z, rng.random() * 6.283, self.scale(rng, "flower_a"))
                n += 1
                if n >= 680:
                    break
