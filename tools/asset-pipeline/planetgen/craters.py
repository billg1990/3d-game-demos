"""Crater fields on the sphere: random populations, height stamping, ray systems.

Heights are in planet radii (an arc of 1 radian = 1), so normal maps built with
strength=1 have true slopes. Angles in degrees.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import map_coordinates

from .fields import smoothstep
from .grid import direction, local_frame, sample_equirect, tangent_frame, to_latlon
from .noise import fbm, random_directions


@dataclass
class Craters:
    """Struct of arrays, one entry per crater. age: 0 fresh .. 1 worn down.
    fill: 0 full bowl .. 1 flooded to the rim (flat lava floor)."""
    lat: np.ndarray
    lon: np.ndarray
    radius: np.ndarray
    age: np.ndarray
    fill: np.ndarray

    def __len__(self):
        return len(self.lat)

    @staticmethod
    def of(rows) -> "Craters":
        """From rows of (lat, lon, radius[, age[, fill]])."""
        rows = [tuple(r) + (0.3, 0.0)[len(r) - 3:] for r in rows]
        return Craters(*(np.array(c, float) for c in zip(*rows)))

    def __add__(self, other):
        return Craters(*(np.concatenate([getattr(self, f), getattr(other, f)])
                         for f in ("lat", "lon", "radius", "age", "fill")))

    def oldest_first(self) -> "Craters":
        o = np.argsort(-self.age, kind="stable")
        return Craters(self.lat[o], self.lon[o], self.radius[o], self.age[o], self.fill[o])


def random_craters(n, seed, r_min=0.25, r_max=5.0, power=2.0, age=(0.15, 1.0), density=None):
    """n craters uniformly on the sphere, radii (degrees) from a truncated power law
    N(>r) ~ r**-power (2 = lunar highlands). Large ones skew older. density: optional
    equirect map in [0, 1] giving the acceptance probability at each place."""
    rng = np.random.default_rng([int(seed) & 0xFFFFFFFF, 0x63726174])
    pos = random_directions(n if density is None else n * 12, seed)
    if density is not None:
        keep = rng.random(len(pos)) < sample_equirect(density, pos.astype(np.float32))
        pos = pos[keep][:n]
    m = len(pos)
    u = rng.random(m)
    r = (r_min ** -power + u * (r_max ** -power - r_min ** -power)) ** (-1 / power)
    big = np.log(r / r_min) / np.log(r_max / r_min)
    a = age[0] + (age[1] - age[0]) * rng.random(m) ** (1 - 0.6 * big)
    lat, lon = to_latlon(pos)
    return Craters(lat, lon, r, a, np.zeros(m)).oldest_first()


def _window(lat0, lon0, ext, w, h):
    """Row slice and column index (slice, or wrapped array) covering a cap."""
    y0 = max(0, int(np.floor((90 - lat0 - ext) / 180 * h - 0.5)))
    y1 = min(h, int(np.ceil((90 - lat0 + ext) / 180 * h - 0.5)) + 1)
    if abs(lat0) + ext >= 89.5:
        return slice(y0, y1), slice(0, w)
    half = np.degrees(np.arcsin(min(1.0, np.sin(np.radians(ext)) / np.cos(np.radians(lat0)))))
    x0 = int(np.floor((lon0 - half + 180) / 360 * w - 0.5))
    x1 = int(np.ceil((lon0 + half + 180) / 360 * w - 0.5)) + 1
    if x1 - x0 >= w:
        return slice(y0, y1), slice(0, w)
    if x0 >= 0 and x1 <= w:
        return slice(y0, y1), slice(x0, x1)
    return slice(y0, y1), np.arange(x0, x1) % w


def stamp_craters(grid, height, craters, seed=0, depth=0.16, rim=0.045, depth_falloff=0.45,
                  peak_radius=1.0, irregularity=0.04, reset=0.8, reach=3.0, halo=1.0):
    """Stamp craters (in the given order; use oldest_first) onto a copy of `height`.

    depth, rim   depth and rim height of a small crater, as a fraction of its DIAMETER
    depth_falloff  bigger craters are shallower: depth ~ (r / 0.5 deg)**-depth_falloff
    peak_radius  craters above this radius (degrees) get flat floors and central peaks
    irregularity azimuthal wobble of the outline
    reset        how much a fresh crater erases the older terrain inside it
    reach        ejecta blanket extent in radii
    halo         strength of the bright ejecta of fresh craters in the second output
    Returns (height, bright): bright in [0, ~1] is an albedo mask (fresh rims/ejecta).
    Cost: about 20k small craters per 10 s at 2048x1024."""
    out = np.array(height, np.float32)
    bright = np.zeros_like(out)
    h, w = out.shape
    px = 180.0 / h
    rng = np.random.default_rng([int(seed) & 0xFFFFFFFF, 0x7374616D])
    phases = rng.uniform(0, 2 * np.pi, (len(craters), 5)).astype(np.float32)
    amps = rng.normal(0, 1, (len(craters), 5)).astype(np.float32)
    centers = direction(craters.lat, craters.lon).astype(np.float32)
    ks = np.array([2, 3, 4, 5, 7], np.float32)
    for i in range(len(craters)):
        r, age, fill = float(craters.radius[i]), float(craters.age[i]), float(craters.fill[i])
        vis = float(smoothstep(0.6, 1.4, r / px))  # fade out sub-pixel craters
        if vis <= 0:
            continue
        ys, xs = _window(craters.lat[i], craters.lon[i], r * reach * 1.1, w, h)
        p = grid.xyz[ys, xs]
        d = p - centers[i]
        chord2 = np.einsum("...i,...i->...", d, d)
        t = np.degrees(2 * np.arcsin(np.minimum(np.sqrt(chord2) * 0.5, 1))) / r
        big = r > 2.5 * px
        streak = 1.0
        if big and (irregularity > 0 or (halo > 0 and age < 0.5)):
            e, n, _ = tangent_frame(craters.lat[i], craters.lon[i])
            az = np.arctan2(p @ n.astype(np.float32), p @ e.astype(np.float32))
            wob = np.zeros_like(t)
            for k, a, f in zip(ks, amps[i], phases[i]):
                wob += 1.6 * a / k * np.cos(k * az + f)
            t = t / (1 + irregularity * np.clip(wob, -2.5, 2.5) * smoothstep(0.1, 0.8, t))
            streak = 0.75 + 0.5 * np.cos(az * 7 + phases[i][0] + 2 * np.cos(3 * az + phases[i][1])) \
                * smoothstep(1.0, 1.6, t)

        size = 2 * np.radians(r)
        shallow = max(r / 0.5, 0.6) ** -depth_falloff
        dep = depth * size * shallow * (1 - 0.8 * age) * vis
        rm = rim * size * shallow ** 0.5 * (1 - 0.75 * age) * vis
        flat = float(smoothstep(0.6, 2.5, r / peak_radius))
        inner = -dep + (dep + rm) * np.minimum(t, 1.6) ** (2.2 + 3.0 * flat)
        if fill > 0:
            inner = np.maximum(inner, -dep * (1 - fill))
        outer = rm * np.maximum(t, 0.4) ** -3.2
        k = (rm + 0.12 * dep) * (0.15 + 0.9 * age) + 1e-9  # rounding of the rim crest
        q = np.maximum(k - np.abs(inner - outer), 0) / k
        prof = np.minimum(inner, outer) - q * q * k * 0.25
        prof *= smoothstep(reach, reach * 0.55, t)
        if r > peak_radius and fill < 0.5 and age < 0.85:
            prof += 0.35 * dep * np.exp(-(t / 0.16) ** 2)
        cur = out[ys, xs]
        if reset > 0 and big:
            m = smoothstep(1.05, 0.8, t) * reset * (1 - 0.5 * age)
            sm = float(m.sum())
            if sm > 0:
                cur = cur + (float((cur * m).sum()) / sm - cur) * m
        out[ys, xs] = cur + prof
        fresh = max(0.0, 1 - age / 0.45) * halo * vis
        if fresh > 0:
            b = np.where(t < 1, 0.55 + 0.45 * np.minimum(t, 1) ** 2,
                         np.maximum(t, 1) ** -2.2) * smoothstep(reach, 1.3, t) * streak
            bright[ys, xs] = np.maximum(bright[ys, xs], fresh * b)
    return out, bright


def ray_system(grid, lat, lon, radius, seed=0, length=20.0, count=24, width=0.35, gap=1.4):
    """Bright rays of a young impact, mask in [0, 1]: individual streaks along great
    circles, broken up by noise. length: longest ray in degrees; count: number of rays;
    width: streak half-width in crater radii; gap: dark collar radius in crater radii."""
    rng = np.random.default_rng([int(seed) & 0xFFFFFFFF, 0x72617973])
    na, nd = 1024, 256
    az = (np.arange(na) + 0.5) / na * 360
    # distance axis is sqrt-spaced: fine near the crater, coarse far out
    dist = ((np.arange(nd) + 0.5) / nd) ** 2 * length
    tex = np.zeros((nd, na), np.float32)
    arc = np.degrees(np.sin(np.radians(dist)))[:, None]  # parallel-circle radius
    for i in range(count):
        a0 = rng.uniform(0, 360)
        ln = length * (0.15 + 0.85 * rng.random() ** 1.8) if i else length
        amp = rng.uniform(0.3, 0.9)
        wd = width * radius * rng.uniform(0.4, 1.3) * (1 + 0.08 * dist / radius)[:, None] ** 0.8
        bend = rng.normal(0, 5) * (dist / length)[:, None]
        off = (az[None, :] - a0 - bend + 180) % 360 - 180
        side = np.radians(off) * arc
        fade = (np.clip(1 - dist / ln, 0, 1) ** 0.8)[:, None]
        s = amp * fade * np.exp(-(side / wd) ** 2) * (np.abs(off) < 80)
        tex = 1 - (1 - tex) * (1 - np.clip(s, 0, 1))
    halo = np.exp(-((dist / radius) / 3.2) ** 1.5)[:, None] * 0.8
    tex = 1 - (1 - tex) * (1 - halo)
    tex *= 1 - 0.55 * smoothstep(gap + 0.5, gap, dist / radius)[:, None] \
        * smoothstep(0.9, 1.05, dist / radius)[:, None]
    e, n, c = tangent_frame(lat, lon)
    p = grid.xyz
    d = np.degrees(2 * np.arcsin(np.minimum(np.linalg.norm(p - c.astype(np.float32), axis=-1) / 2, 1)))
    m = d < length
    pm = p[m]
    a = np.degrees(np.arctan2(pm @ n.astype(np.float32), pm @ e.astype(np.float32))) % 360
    v = map_coordinates(np.concatenate([tex[:, -1:], tex, tex[:, :1]], 1),
                        [np.sqrt(d[m] / length) * nd - 0.5, a / 360 * na + 0.5],
                        order=1, mode="nearest", output=np.float32)
    # patchiness grows with distance; near the crater the blanket is continuous
    br = smoothstep(-0.25, 0.35, fbm(pm, 5, 60.0 / max(length, 5) ** 0.5, gain=0.65, seed=seed + 5))
    far = smoothstep(2.0, 9.0, d[m] / radius)
    out = np.zeros(d.shape, np.float32)
    out[m] = v * (1 - far * 0.85 * (1 - br))
    return out


def long_rays(grid, lat, lon, radius, seed=0, length=60.0, count=30):
    """Ray mask in [0, 1] for hemisphere-crossing rays: bundles of thin strands along bent
    great circles. Use it when `length` (longest ray, degrees) is above about 30:
    ray_system widens its rays with distance, which turns rays of 60 degrees and more into
    broad blurred bars. count: number of rays; radius: crater radius in degrees."""
    p = grid.xyz
    rng = np.random.default_rng([seed, 77])
    na, nd = 2880, 512
    dist = ((np.arange(nd) + .5) / nd) ** 2 * length
    arc = np.degrees(np.sin(np.radians(dist)))[:, None]
    tex = np.zeros((nd, na), np.float32)
    knots = np.linspace(0, 1, 40)
    for i in range(count):
        a0 = rng.uniform(0, 360)
        ln = length * (.10 + .90 * rng.random() ** 2.6) if i else length
        amp = rng.uniform(.35, .95)
        bend = rng.normal(0, 7) * (dist / length)
        reach = int((28 + np.abs(bend).max()) / 360 * na)  # columns this ray can touch
        cols = np.arange(-reach, reach + 1) + int(round(a0 / 360 * na))
        off = (cols[None, :] / na * 360 - a0 - bend[:, None]).astype(np.float32)
        cols %= na
        for _ in range(rng.integers(2, 5)):  # strands of one ray
            wd = radius * rng.uniform(.10, .30) * (1 + dist / radius * .035) + .05
            wobble = np.interp(dist / length, knots, rng.normal(0, 1, 40)) * .35 * radius
            shift = rng.normal(0, .35) * radius * (1 + dist / radius * .03) + wobble * smoothstep(1, 9, dist / radius)
            lumps = np.interp(dist / length, knots, rng.uniform(.25, 1.1, 40))
            fade = np.clip(1 - dist / (ln * rng.uniform(.6, 1)), 0, 1) ** .7
            side = np.radians(off) * arc - shift[:, None]
            s = (amp * fade * lumps)[:, None] * np.exp(-(side / wd[:, None]) ** 2)
            tex[:, cols] = 1 - (1 - tex[:, cols]) * (1 - np.clip(s, 0, 1) * .8)
    t = dist / radius
    tex = 1 - (1 - tex) * (1 - np.exp(-(t / 2.6) ** 1.4)[:, None] * .60)
    tex *= (1 - .6 * smoothstep(1.9, 1.4, t) * smoothstep(.9, 1.05, t))[:, None]
    u, v = local_frame(p, lat, lon)
    d = np.hypot(u, v)
    m = d < length
    a = np.degrees(np.arctan2(v[m], u[m])) % 360
    val = map_coordinates(np.concatenate([tex, tex[:, :1]], 1), [np.sqrt(d[m] / length) * nd - .5, a / 360 * na],
                          order=1, mode="nearest", output=np.float32)
    grain = smoothstep(-.35, .3, fbm(p[m], 5, 14, gain=.7, seed=seed + 5))
    out = np.zeros(d.shape, np.float32)
    out[m] = val * (1 - .6 * smoothstep(3, 14, d[m] / radius) * (1 - grain))
    return out
