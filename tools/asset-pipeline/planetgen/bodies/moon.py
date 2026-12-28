"""The Moon: near-side maria, cratered highlands, young rayed craters.

Order of work: (1) signed "maria field" from ellipses at the real positions, with a
warped, noisy shoreline; (2) height = highland relief + maria basins + craters;
(3) albedo = highland and basalt tones + crater brightness + rays + cavity shading;
(4) normal map from the same height field.
"""
from __future__ import annotations

import numpy as np

from ..color import mix, multiply, ramp, to_uint8
from ..craters import Craters, random_craters, ray_system, stamp_craters
from ..fields import ellipse, smooth_union, smoothstep
from ..grid import downsample, polar_lowpass, scaled_size, sphere_grid
from ..noise import fbm, warp
from ..shading import cavity, height_to_normal

NAME = "moon"
SEED = 1001

# lat, lon, semi-axis east, semi-axis north, rotation (degrees)
MARIA = [
    (34, -17, 19, 17, 0),      # Imbrium
    (27.5, 18, 11.5, 10, 0),   # Serenitatis
    (9, 30, 14, 9.5, 10),      # Tranquillitatis
    (1, 38, 7, 5, -40),        # Tranquillitatis, toward Nectaris
    (17, 59, 9, 6.8, 0),       # Crisium
    (-5, 51, 7.5, 13, 8),      # Fecunditatis
    (-15.5, 35, 5.5, 5.5, 0),  # Nectaris
    (24, -58, 14, 18, 15),     # Procellarum north
    (6, -53, 16, 14, 0),       # Procellarum center
    (-7, -45, 11, 9, 0),       # Procellarum south
    (44, -52, 14, 8, 20),      # Sinus Roris
    (7, -30, 10, 7, 0),        # Insularum
    (-24, -39, 6.8, 6.8, 0),   # Humorum
    (-20, -16, 11, 9, 0),      # Nubium
    (-10, -24, 8, 6, 0),       # Cognitum
    (13, 4, 5, 3.5, 0),        # Vaporum
    (2, -1, 6, 2.5, 0),        # Sinus Medii
    (57, -20, 20, 3.6, 0),     # Frigoris west
    (56, 18, 20, 3.4, -4),     # Frigoris east
    (38, 31, 6, 3.5, 0),       # Lacus Somniorum
    (45, -32, 5, 4, 0),        # Sinus Iridum
    (57, 81, 4, 3, 0),         # Humboldtianum
    (13, 86, 5, 5, 0),         # Marginis
    (-1, 87, 5, 5, 0),         # Smythii
    (-19.5, -93, 4.5, 4.5, 0), # Orientale
    (27, 147.5, 5, 3.5, 0),    # Moscoviense
    (-34, 163, 4, 3.5, 0),     # Ingenii
    (18, 24, 5, 4, 0),         # Serenitatis - Tranquillitatis strait
    (0, 48, 6, 5, 0),          # Tranquillitatis - Fecunditatis
    (22, -40, 9, 8, 0),        # Imbrium - Procellarum
    (52, -42, 11, 4, 15),      # Roris - Frigoris
    (-14, -31, 6, 5, 0),       # Cognitum - Humorum
    (28, 3, 3, 2.5, 0),        # Imbrium - Serenitatis gap
]
# lat, lon, radius, age, fill
NAMED = Craters.of([
    (-58.4, -14.4, 3.6, .7, 0), (-9.3, -1.9, 2.5, .8, .5), (-13.7, -3.2, 1.8, .55, .2),
    (-5.2, -68.6, 2.8, .7, .7), (51.6, -9.4, 1.7, .4, .75), (-20.4, 129.1, 3.0, .3, .6),
    (-9, 61, 2.1, .3, 0), (-25.1, 60.4, 2.9, .4, 0), (-11.4, 26.4, 1.7, .25, 0),
    (-17.6, 40, 1.6, .6, .5), (-2, -129, 7.5, .85, 0), (-44, 176, 4.0, .75, .3),
    (-36, -151, 6.5, .85, .2), (4.5, 141, 4.5, .85, 0), (29.7, 4, 1.35, .3, .7),
    (-51, 63, 3.2, .6, .3), (-66.5, -69, 5.0, .75, .2), (54.5, 56, 2.0, .6, 0),
    (57, -88, 4.0, .85, .2), (46, -178, 3.0, .7, 0), (-5, -147, 7.0, .95, 0),
    (24, -139, 3.6, .8, 0), (-46, -55, 3.6, .6, .3), (-29.9, -13.5, 1.5, .6, .6),
])
# lat, lon, radius, longest ray, ray count, strength
RAYED = [
    (-43.3, -11.4, 1.45, 85, 60, 1.0),   # Tycho
    (9.6, -20.1, 1.55, 26, 50, .75),     # Copernicus
    (8.1, -38, .62, 17, 30, .75),         # Kepler
    (23.7, -47.4, .72, 11, 18, 1.0),     # Aristarchus
    (16.1, 46.9, .55, 14, 14, .7),       # Proclus
    (73.5, -10, .9, 26, 20, .6),         # Anaxagoras
    (22.4, -163, 1.2, 34, 28, .8),       # Jackson
    (35.9, 102.8, .5, 30, 26, .85),      # Giordano Bruno
    (-33, -113.5, 1.1, 26, 24, .65),     # Ohm-like
    (-24.5, -64, .5, 13, 18, .7),        # Byrgius A
    (-32.5, 54.2, .75, 16, 18, .65),     # Stevinus / Furnerius A
    (-61, 145, .7, 20, 20, .55),
    (5, 121, .6, 15, 18, .5),
]


def maria_field(xyz):
    """Signed degrees, positive inside the maria."""
    p = warp(xyz, 0.10, freq=4, octaves=4, seed=SEED + 1, gain=0.5)
    f = smooth_union((ellipse(p, *m) for m in MARIA), k=5.0)
    return f + 2.6 * fbm(xyz, 7, 7, gain=0.6, seed=SEED + 2)


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    g = sphere_grid(w, h)
    p = g.xyz

    field = maria_field(p)
    mare = smoothstep(-1.4, 1.6, field)
    inside = smoothstep(0, 7, field)

    # ---- height, in Moon radii
    rough = fbm(p, 9, 3, gain=0.55, seed=SEED + 3)
    fine = fbm(p, 6, 24, gain=0.6, seed=SEED + 4)
    height = (0.0045 * rough + 0.0012 * fine) * (1 - 0.88 * mare) - 0.0035 * mare
    old = random_craters(9000, SEED + 5, r_min=0.28, r_max=6.0, power=1.75, age=(0.3, 1.0),
                         density=1 - 0.93 * mare)
    height, _ = stamp_craters(g, height, old, seed=SEED + 6, halo=0)
    young = random_craters(2600, SEED + 7, r_min=0.25, r_max=1.4, power=2.3, age=(0.05, 0.6),
                           density=1 - 0.6 * mare)
    height, bright = stamp_craters(g, height, (young + NAMED).oldest_first(), seed=SEED + 8)
    rc = Craters.of([(la, lo, r, 0.02) for la, lo, r, *_ in RAYED])
    height, b2 = stamp_craters(g, height, rc, seed=SEED + 9)
    bright = np.maximum(bright * 0.75, b2)

    # ---- albedo
    mottle = fbm(p, 7, 7, gain=0.7, seed=SEED + 10)
    patch = fbm(p, 4, 2.2, seed=SEED + 11)
    high = ramp(0.55 + 0.55 * mottle + 0.25 * patch,
                [(0, "#837f7a"), (0.5, "#aeaaa3"), (1, "#cbc8c1")])
    basalt_t = 0.45 + 1.0 * fbm(p, 6, 5, gain=0.6, seed=SEED + 12) - 0.12 * inside
    basalt = ramp(basalt_t, [(0, "#4b4c50"), (0.5, "#5f5f61"), (1, "#7a7671")])
    # South Pole-Aitken basin: the slightly darker far-side south
    spa = smoothstep(-6, 10, ellipse(p, -53, -169, 34, 28) + 14 * patch)
    high = multiply(high, 1 - 0.16 * spa * (1 - mare))
    col = mix(high, basalt, mare * (0.90 + 0.1 * inside))

    relief = 0.6 * cavity(height, 0.35) + 0.4 * cavity(height, 1.3)
    col = multiply(col, 1 + relief * (0.42 - 0.17 * mare))
    # flooded crater floors
    for la, lo, r, a, f in zip(NAMED.lat, NAMED.lon, NAMED.radius, NAMED.age, NAMED.fill):
        if f >= 0.6:
            m = smoothstep(-0.1, 0.35, ellipse(p, la, lo, r * 0.8) + 0.5 * mottle)
            col = mix(col, basalt * 0.95, 0.85 * m)

    rays = np.zeros_like(mare)
    for i, (la, lo, r, ln, n, s) in enumerate(RAYED):
        rays = 1 - (1 - rays) * (1 - s * ray_system(g, la, lo, r, SEED + 40 + i, ln, n))
    glow = np.clip(1 - (1 - 0.85 * rays) * (1 - 0.75 * bright), 0, 1)
    col = mix(col, "#e6e4df", glow)

    normal = height_to_normal(downsample(height, 2), strength=2.2)
    return {"textures/moon_albedo.png": to_uint8(polar_lowpass(col)), "textures/moon_normal.png": normal}
