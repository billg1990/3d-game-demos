"""Jupiter: belts and zones carried by jets, Great Red Spot, festoons, pearls, polar eddies.

(1) A stream function with the real pattern of alternating jets, eddies that are strong at
belt edges and in the wake of the Red Spot, and vortices for every storm; (2) pixels are
traced back through it, small eddies first, then the big flow; (3) band colors, streaks and
storm tints are looked up at the traced points.
"""
from __future__ import annotations

import numpy as np

from ..color import mix, multiply, to_uint8
from ..fields import ellipse, lat_profile, smoothstep
from ..grid import polar_lowpass, scaled_size, sphere_grid, to_latlon
from ..noise import fbm
from ._giants_helpers import advect, band_colors, eddies, jets, storm, supersampled, wrap180

NAME = "jupiter"
SEED = 7001

BANDS = [
    (-90, "#7a7c7f"), (-76, "#84847f"), (-66, "#8f8a80"), (-58, "#a09585"), (-53, "#8d8274"),
    (-48, "#b8ab95"), (-43, "#a08e78"), (-38.5, "#cdbfa4"), (-34.5, "#c3af90"), (-31, "#a4866a"),
    (-28.5, "#b39576"), (-26, "#e2d4b8"), (-21.8, "#e7d9bb"), (-19.8, "#a87f60"), (-17.5, "#8f6248"),
    (-14, "#b48c6c"), (-11, "#9c6c4f"), (-8.3, "#875541"), (-6.2, "#cbb08a"), (-4, "#ebe1c9"),
    (-0.5, "#e0cda8"), (3, "#efe6d0"), (6, "#e0d0b0"), (7.8, "#956c57"), (10, "#805240"),
    (14, "#936349"), (17, "#a98060"), (18.8, "#dac6a3"), (21.5, "#e9dec6"), (24, "#d2b896"),
    (26, "#a67c59"), (28.5, "#b8936f"), (31.5, "#d8c9ab"), (35.5, "#c0ad90"), (39.5, "#9d8a74"),
    (43.5, "#bdad95"), (48, "#978c7f"), (54, "#a39888"), (62, "#8d887f"), (73, "#828381"),
    (90, "#787b7f"),
]
# degrees travelled; the signs follow the real jets
WINDS = [
    (-90, 0), (-75, 0), (-64, 4), (-59, -1), (-52.5, 6), (-48, -2), (-43.5, 5), (-40, -2),
    (-36, 6), (-32, -4), (-26.5, 8), (-23, 0), (-19.7, -9), (-14, 0), (-7, 17), (0, 11), (7, 16),
    (13, 0), (17, -4), (23.7, 17), (28, -1), (31, -5), (35, 4), (39, -2), (43, 4), (48, -2),
    (52, 3), (56, -1), (66, 3), (75, 0), (90, 0),
]
# strength of the eddies by latitude: belts and their edges are stormy, zones calm
STORMY = [
    (-90, .75), (-60, .9), (-45, .75), (-36, .55), (-30, .7), (-25, .3), (-21, .6), (-15, 1.0),
    (-9, .8), (-5, .4), (0, .22), (4, .4), (8, .9), (14, .9), (18, .7), (21.5, .3), (26, .7),
    (32, .4), (40, .75), (60, .9), (90, .75),
]
GRS = (-22.3, 20.0)
# lat, lon, half width, half height
PEARLS = [(-33.3, -148, 1.9, 1.4), (-33.6, -117, 1.5, 1.2), (-33.0, -92, 2.1, 1.5), (-33.8, -63, 1.4, 1.1),
          (-33.2, -38, 1.9, 1.4), (-33.7, -9, 1.5, 1.2), (-33.1, 47, 2.6, 1.8), (-33.6, 81, 1.6, 1.2),
          (-33.3, 118, 1.8, 1.4), (-33.8, 151, 1.4, 1.1), (-40.5, -72, 1.5, 1.2), (-41, 63, 1.4, 1.1),
          (-41, 174, 1.5, 1.2), (40.6, 12, 1.7, 1.3), (41, -101, 1.5, 1.2), (34, 98, 1.5, 1.1)]
BARGES = [(15.2, -128, 4.2, 1.1), (15.6, -52, 3.2, .95), (15.0, 42, 4.6, 1.2), (15.5, 71, 2.6, .9), (15.3, 141, 3.6, 1.0)]


def festoons(xyz, seed):
    """Dark plumes that leave the northern belt and curve back (westward) into the bright zone."""
    lat, lon = to_latlon(xyz)
    rng = np.random.default_rng(seed)
    n = 12
    out = np.zeros_like(lat)
    s = np.clip((7.6 - lat) / 7.5, 0, 1)  # 0 at the belt edge, 1 at the equator
    for i in range(n):
        c = -180 + (i + rng.uniform(-.28, .28)) * 360 / n
        length, strength = rng.uniform(13, 21), rng.uniform(.55, 1)
        d = wrap180(lon - (c - length * s ** 1.7))
        width = 1.7 + 3.2 * s
        plume = np.exp(-(d / width) ** 2) * smoothstep(1.0, .35, s) * smoothstep(9.0, 7.0, lat)
        hot = np.exp(-(wrap180(lon - c) / 4.2) ** 2 - ((lat - 7.2) / 1.1) ** 2)
        out = np.maximum(out, strength * np.maximum(plume, hot))
    return out


def wake_mask(lat, lon):
    """Where the southern belt is churned up, west of the Red Spot."""
    d = wrap180(lon - GRS[1])
    return np.exp(-((lat + 15.5) / 4.2) ** 2) * smoothstep(-66, -20, d) * smoothstep(-3, -12, d)


def flow(scale):
    """Stream functions of the big flow and of the small eddies, with their grids."""
    s = sphere_grid(*scaled_size(1024, 512, max(scale, .5)))
    stormy = lat_profile(s.lat, STORMY)
    wake = wake_mask(s.lat, s.lon)
    near = np.exp(-((s.lat - GRS[0]) / 7.5) ** 2 - (wrap180(s.lon - GRS[1]) / 12) ** 2)  # keep the spot itself clean
    calm = np.ones_like(stormy)
    for la, lo, a, b in PEARLS:
        calm *= 1 - .95 * np.exp(-(ellipse(s.xyz, la, lo, a, b).clip(None, 0) / 1.2) ** 2)
    big = 1.7 * jets(s.lat, WINDS)
    big += eddies(s.xyz, (4, 12, 4), 5.0 * stormy * (1 - .9 * near) * calm, 2, seed=SEED + 1)
    big += eddies(s.xyz, (10, 20, 10), (3.2 * stormy + 9 * wake) * (1 - .9 * near) * calm, 2, seed=SEED + 2)
    big += storm(s.xyz, *GRS, 8.7, 5.5, 36)
    for i, (la, lo, a, b) in enumerate(PEARLS):
        big += storm(s.xyz, la, lo, a * 1.25, b * 1.25, 8 if la < 0 else -8)
    for la, lo, a, b in BARGES:
        big += storm(s.xyz, la, lo, a, b, 3)
    small = eddies(s.xyz, (18, 34, 18), 1.6 * stormy * (1 - .9 * near) * calm, 2, seed=SEED + 3)
    return s, big, small


def shade(xyz, s, big, small):
    """Linear RGB at the given directions."""
    # traced backwards: the last fine ripples, the big flow, then older small eddies that the
    # big flow has since stretched into filaments
    p1 = advect(xyz, s, small, .22, 2)
    p = advect(p1, s, big, 1.0, 40)
    p = advect(p, s, small, 1.0, 5)
    lat = to_latlon(p)[0]
    polar = smoothstep(50, 68, np.abs(to_latlon(xyz)[0]))

    streak = fbm(p, 5, (2, 26, 2), gain=.55, seed=SEED + 10)
    thread = fbm(p, 3, (4, 110, 4), gain=.6, seed=SEED + 11)
    patch = fbm(p, 4, 3.5, gain=.55, seed=SEED + 12)
    mottle = fbm(p, 6, 13, gain=.62, seed=SEED + 13)

    col = band_colors(lat + (1.6 * streak + 1.2 * patch) * (1 - .5 * polar) + 9 * polar * mottle, BANDS)
    # belts carry more texture than zones
    belt = lat_profile(lat, STORMY)
    col = multiply(col, np.clip(1 + (.38 * streak + .26 * thread) * (.35 + .65 * belt) * (1 - polar)
                                + .5 * mottle * polar + .10 * patch, .5, 1.5))
    warm = smoothstep(-.35, .35, patch + .7 * streak)
    col = mix(col, col * np.array([1.05, .97, .88], np.float32), .55 * warm * (1 - polar))

    # cream filaments folded into the wake of the Red Spot, and fainter ones in both belts
    fold = smoothstep(.02, .42, fbm(p, 4, (6, 15, 6), gain=.55, seed=SEED + 15))
    wake = wake_mask(*to_latlon(p1))
    belts = np.exp(-((lat + 14) / 4) ** 2) + np.exp(-((lat - 14.5) / 3) ** 2)
    col = mix(col, "#e0c8a6", fold * np.clip(.62 * wake + .16 * belts, 0, 1))

    f = festoons(advect(p1, s, big, .16, 6), SEED + 20)
    f *= np.clip(.85 + 1.3 * streak, .3, 1.2)
    col = mix(col, "#6a6c6f", np.clip(1.05 * f, 0, 1))

    for la, lo, a, b in BARGES:
        col = mix(col, "#4f2717", .8 * smoothstep(-.5, .5, ellipse(p1, la, lo, a, b)))
    for la, lo, a, b in PEARLS:
        e = ellipse(p1, la, lo, a, b)
        col = mix(col, "#8d765f", .38 * np.exp(-((e + .45) / .5) ** 2))
        core = mix("#e3d3b9", "#f3ecdd", smoothstep(0, .8 * b, e + .8 * streak))
        col = mix(col, core, (.6 + .3 * (a > 1.7)) * smoothstep(-.5, .6, e + .5 * streak))

    # the Red Spot: pale hollow, brick oval with a wound-up interior, darker rim, lighter core
    la, lo = GRS
    e = ellipse(p1, la, lo, 7.5, 4.8)
    south = smoothstep(-22, -26, to_latlon(p1)[0])  # the hollow is wider on that side
    col = mix(col, "#eadcc0", .8 * smoothstep(-2.6 - 2.6 * south, -.6 - 2.6 * south, e + 2.2 * streak))
    swirl = fbm(p, 5, 16, gain=.6, seed=SEED + 14)
    red = mix("#a4503a", "#c98468", np.clip(.5 + 1.1 * swirl, 0, 1))
    red = mix(red, "#d79a7c", .45 * np.exp(-((e - 2.2) / .7) ** 2))
    red = mix(red, "#93442f", .7 * smoothstep(3.0, 4.4, e))
    red = mix(red, "#87493a", .5 * smoothstep(.9, .1, e))
    col = mix(col, red, smoothstep(-.35, .45, e + .5 * swirl))

    return col


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    fields = flow(scale)
    col = supersampled(lambda xyz: shade(xyz, *fields), w, h)
    return {"textures/jupiter_albedo.png": to_uint8(polar_lowpass(col))}
