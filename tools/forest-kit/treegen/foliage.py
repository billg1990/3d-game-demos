"""Leaf cards: placement on crown lobes, puffy normals, ambient occlusion, wind weights."""

import numpy as np

from .mesh import dome_card, lerp, orient, roof_card, smoothstep, tile_uv, unit


class Crown:
    """A crown is a set of spherical-ish lobes; everything else is derived from them."""

    def __init__(self, center, radii, lobes, squash=0.85):
        self.center, self.radii = np.asarray(center, float), np.asarray(radii, float)
        self.c = np.array([l[0] for l in lobes], float)
        self.r = np.array([l[1] for l in lobes], float)
        self.scale = np.array([1.0, squash, 1.0])          # lobes are flattened (or stretched) in y

    def lobe_distance(self, p):
        """Distance to every lobe centre in units of the lobe radius: (points, lobes)."""
        d = (np.atleast_2d(p)[:, None] - self.c[None]) / self.scale
        return np.linalg.norm(d, axis=-1) / self.r

    def occlusion(self, p, own, lobe_out):
        """Vertex colour: dark inside the crown and under the lobes, white outside."""
        rel = np.linalg.norm((p - self.center) / self.radii, axis=1)
        others = self.lobe_distance(p)
        others[:, own] = 9
        buried = np.clip(1.0 - others.min(1), 0, 1)
        ao = 1.0 - 0.50 * smoothstep(0.02, 0.50, buried)
        ao *= lerp(0.70, 1.0, smoothstep(0.35, 0.85, rel))
        ao *= lerp(0.74, 1.0, smoothstep(-0.9, 0.35, lobe_out[:, 1]))
        return ao


def crown_cards(buf, crown, rng, per_lobe, size, tiles, bend, mode="dome", bulge=0.22,
                exposure=0.86, tilt=0.45, inner=0.15, spread=1.0, gain=1.0, shell=(0.80, 1.0), tufts=0.0, tuft_tiles=(), core=0, ring=0):
    """Scatter bent cards over the exposed skin of every lobe."""
    golden = np.pi * (3 - np.sqrt(5))
    for own in range(len(crown.c)):
        c, r = crown.c[own], crown.r[own]
        want = max(3, int(round(per_lobe * (r / crown.r.mean()) ** 1.5)))
        tries = want * 5
        phase = rng.uniform(0, 2 * np.pi)
        spots = []
        for i in range(tries):                                 # even spiral, visited in a scattered order
            k = (i * 7 + i // max(tries // 7, 1)) % tries if tries % 7 else i
            y = 1 - 2 * (k + 0.5) / tries
            a = k * golden + phase
            out = np.array([np.cos(a) * np.sqrt(1 - y * y), y, np.sin(a) * np.sqrt(1 - y * y)])
            p = c + out * r * crown.scale
            others = crown.lobe_distance(p)[0]
            others[own] = 9
            if others.min() > exposure or rng.random() < inner * 0.2:
                spots.append((out, others.min()))
        if ring:                                               # LOD1 curtains: always one card facing the viewer
            spots = [(unit([np.cos(phase + k / ring * 2 * np.pi), 0.15, np.sin(phase + k / ring * 2 * np.pi)]), 1) for k in range(ring)]
            want = ring
        if not spots:
            continue
        pick = np.linspace(0, len(spots) - 1, min(want, len(spots))).round().astype(int)
        for k in dict.fromkeys(pick.tolist()):
            out, _ = spots[k]
            away = unit((c - crown.center) / crown.radii + out * 0.6)
            center = c + out * r * crown.scale * rng.uniform(*shell)
            tile = tiles[rng.integers(len(tiles))]
            s = size * rng.uniform(0.85, 1.18) * (r / crown.r.mean()) ** 0.5
            tuft = rng.random() < tufts and (mode == "dome" or out[1] > 0.3)
            if tuft:                                           # sprays standing out of the lobe: ragged outline
                tile = tuft_tiles[rng.integers(len(tuft_tiles))]
                n = unit(np.cross(out, rng.normal(0, 1, 3)) + 0.35 * out)
                up = out + rng.normal(0, 0.25, 3)
                center = c + out * r * crown.scale * rng.uniform(0.92, 1.08)
                s *= 0.92
            elif mode == "hang":                                 # curtains: vertical, facing outwards
                n = unit(np.array([out[0], 0.25 + 0.35 * max(out[1], 0), out[2]]) + rng.normal(0, tilt * 0.5, 3))
                up = np.array([0, 1.0, 0]) + rng.normal(0, 0.10, 3)
                center = center - np.array([0, s * 0.18, 0])
            else:
                n = unit(out + 0.25 * away + rng.normal(0, tilt, 3) * 0.6)
                up = rng.normal(0, 1, 3)
            pos, st, idx = dome_card(center, n, up, s * spread, s, s * bulge)
            _emit(buf, crown, own, pos, st, idx, n, tile, rng, bend, mode == "hang", gain)
        if ring:                                               # and a cap, or the top looks cut off
            pos, st, idx = dome_card(c + np.array([0, r * 0.75, 0]), np.array([0, 1.0, 0]) + 0.4 * unit(c - crown.center),
                                     rng.normal(0, 1, 3), size * 0.95, size * 0.95, size * 0.35)
            _emit(buf, crown, own, pos, st, idx, np.array([0, 1.0, 0]), tuft_tiles[0], rng, bend, False, gain)
        for _ in range(core):                                  # a few dark cards inside: no view through the lobe
            n = unit(rng.normal(0, 1, 3) + [0, 0.8, 0])
            pos, st, idx = dome_card(c + rng.normal(0, 0.18, 3) * r, n, rng.normal(0, 1, 3), size * 1.25, size * 1.25, size * 0.2)
            _emit(buf, crown, own, pos, st, idx, n, tiles[0], rng, bend, False, gain * 0.72)


def _emit(buf, crown, own, pos, st, idx, n, tile, rng, bend, hanging, gain):
    lobe_out = unit((pos - crown.c[own]) / crown.scale**2)
    crown_out = unit((pos - crown.center) / crown.radii**2)
    nrm = unit(0.55 * lobe_out + 0.45 * crown_out + 0.15 * n + np.array([0, 0.12, 0]))
    ao = crown.occlusion(pos, own, lobe_out) * rng.uniform(0.94, 1.04) * gain
    col = np.clip(ao, 0.55, 1.0)[:, None] * np.array([1.0, 1.0, 1.0])
    free = 1 - st[:, 1] if hanging else st[:, 1]
    wind = np.stack([bend(pos), 0.3 + 0.7 * free], 1)
    buf.add(pos, nrm, tile_uv(st, tile, rng.random() < 0.5), wind, col, orient(pos, idx, nrm))


def bough(buf, spine, side, half_width, droop, tile, axis_point, tree_height, crown_radius, rng, bend,
          tone=1.0, lift=0.55):
    """Conifer bough: a roof-shaped card along a branch, tip outwards."""
    pos, st, idx = roof_card(spine, side, half_width, droop)
    out = pos - np.array([axis_point[0], 0, axis_point[1]])
    out[:, 1] = 0
    dist = np.linalg.norm(out, axis=1)
    nrm = unit(unit(out) * (1 - lift) + np.array([0, lift, 0]))
    # slight fan across the ridge so that single boughs still have volume
    ridge = np.repeat(np.asarray(spine), 3, axis=0)
    nrm = unit(nrm + 0.35 * unit(pos - ridge + 1e-6) * (np.linalg.norm(pos - ridge, axis=1) > 1e-4)[:, None])
    ao = lerp(0.58, 1.0, smoothstep(0.10, 0.95, dist / crown_radius(pos[:, 1])))
    edge = np.abs(st[:, 0] - 0.5) * 2
    ao = ao * lerp(1.0, 0.88, edge) * rng.uniform(0.93, 1.05) * tone
    col = np.clip(ao, 0.55, 1.0)[:, None] * np.ones(3)
    wind = np.stack([bend(pos), 0.3 + 0.7 * np.maximum(st[:, 1], edge * 0.8)], 1)
    buf.add(pos, nrm, tile_uv(st, tile, rng.random() < 0.5), wind, col, orient(pos, idx, nrm))
