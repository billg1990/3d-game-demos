"""Mercury: cratered brownish-grey plains, the Caloris basin, very long bright rays.

Order of work: (1) signed "smooth plains" field (northern plains, the apron around
Caloris, basin floors); (2) height = intercrater relief + multi-ring basins + lobate
scarps + craters; (3) albedo = three close tones (cratered terrain, slightly redder and
lighter plains, dark bluish low-reflectance patches) + cavity shading + rays;
(4) normal map from the same height field.
"""
from __future__ import annotations

import numpy as np

from ..color import mix, multiply, ramp, to_uint8
from ..craters import Craters, long_rays, random_craters, stamp_craters
from ..fields import ellipse, smooth_union, smoothstep
from ..grid import (angular_distance, downsample, local_frame, polar_lowpass, scaled_size,
                    sphere_grid)
from ..noise import fbm, ridged, warp
from ..shading import cavity, height_to_normal

NAME = "mercury"
SEED = 2001

CALORIS = (30.5, 160.0, 18.0)  # lat, lon, rim radius in degrees
# lat, lon, semi-axis east, semi-axis north, rotation (degrees)
PLAINS = [
    (74, 40, 30, 15, 0),       # Borealis Planitia
    (62, 85, 18, 10, -10),
    (66, -40, 16, 8, 10),
    (30, 160, 27, 25, 0),      # apron around Caloris
    (8, 172, 14, 12, 20),      # Tir Planitia
    (52, 175, 14, 8, 0),
    (22, 125, 9, 13, 0),       # Odin side
    (-33, 88, 8, 8, 0),        # Rembrandt floor
    (-20, -124, 7, 7, 0),      # Beethoven floor
    (28, 57.5, 4, 4, 0),       # Rachmaninoff
    (-2, -60, 11, 6, 25),
    (-52, -20, 13, 7, -15),
]
# lat, lon, semi-axes, rotation: low-reflectance material
DARK = [
    (-16, -165, 14, 10, 20), (-33, 118, 13, 8, -25), (5, 20, 12, 7, 35), (-28, -75, 12, 9, 10),
    (38, -85, 13, 7, -20), (-62, 60, 14, 7, 0), (12, 95, 9, 6, 40), (-5, -10, 8, 6, 0), (50, 128, 9, 6, 30),
]
# lat, lon, radius, age, fill
NAMED = Craters.of([
    (-33, 88, 8.4, .85, .55), (-20.8, -124, 7.4, .9, .7), (-16.2, -165, 4.6, .85, .5),
    (27.6, 57.6, 3.4, .35, .55), (57.0, -35, 3.6, .8, .6), (-6, -108, 3.0, .7, .4),
    (15.5, -132, 1.9, .3, .3), (-65, -151, 4.0, .8, .3), (43, -157, 2.7, .6, .5),
    (-37, -140, 3.0, .75, .4), (-68, 6, 3.6, .8, .5), (22, -53, 3.3, .8, .6),
    (8, 38, 3.8, .85, .5), (-49, 32, 3.1, .7, .3), (-12, 61, 2.6, .6, .3),
    (-44, 142, 3.3, .75, .4), (2, 126, 2.4, .5, .2), (-79, -90, 2.2, .6, 0),
    (33, 22, 2.8, .7, .2), (-57, -62, 2.7, .7, .1), (77, -140, 2.5, .8, .6),
    (27, 153, 1.0, .45, .2), (22, 158, .75, .4, .2), (36, 156, .6, .4, 0),  # inside Caloris
    (33, 169, .8, .4, .2), (25, 167, .55, .4, 0), (40, 164, .75, .45, .2),
])
# lat, lon, radius, longest ray, ray count, strength
RAYED = [
    (57.8, 16.9, 1.15, 125, 46, 1.0),    # Hokusai
    (-33.9, 12.5, .95, 62, 44, .95),     # Debussy
    (-11.3, -31.3, .75, 46, 36, .95),    # Kuiper
    (-56, 115, .8, 75, 34, .85),         # Han Kan / Bek side
    (10, -148, .65, 58, 30, .8),
    (-28, -72, .5, 30, 24, .75),
    (26, 105, .5, 34, 24, .75),
    (-22, 160, .55, 36, 24, .8),
    (61, -115, .6, 40, 26, .75),         # Fonteyn side
    (-4, 74, .45, 22, 20, .7),
    (-72, -110, .6, 34, 22, .7),
    (16, -88, .4, 20, 18, .7),
]


def _basin_rings(p, r):
    """Caloris height profile: sunken smooth floor, rugged broken rim, faint outer ring."""
    r = r + 1.6 * fbm(p, 5, 5, seed=SEED + 20)
    rim = CALORIS[2]
    hills = ridged(p, 5, 22, seed=SEED + 21)
    crest = np.exp(-((r - rim) / 1.3) ** 2) * (0.35 + 1.1 * hills)
    inner = np.exp(-((r - rim * .62) / .7) ** 2) * 0.22
    outer = np.exp(-((r - rim * 1.36) / 1.5) ** 2) * (0.1 + 0.6 * hills)
    blocks = smoothstep(rim - .5, rim + 1, r) * smoothstep(rim * 1.7, rim * 1.1, r) * hills
    floor = -smoothstep(rim + .3, rim - 2.2, r)
    return 0.0055 * crest + 0.0055 * inner + 0.005 * outer + 0.0035 * blocks + 0.0035 * floor


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    g = sphere_grid(w, h)
    p = g.xyz

    pw = warp(p, 0.09, freq=3.5, octaves=4, seed=SEED + 1)
    field = smooth_union((ellipse(pw, *m) for m in PLAINS), k=5) + 5 * fbm(p, 6, 5, gain=.6, seed=SEED + 2)
    plains = smoothstep(-2.5, 3.0, field)
    rc = angular_distance(p, *CALORIS[:2])
    rcw = rc + 1.6 * fbm(p, 5, 5, seed=SEED + 20)
    caloris = smoothstep(CALORIS[2] + .2, CALORIS[2] - 1.6, rcw)
    dark = smoothstep(-3, 6, smooth_union((ellipse(pw, *m) for m in DARK), k=4)
                      + 8 * fbm(p, 6, 4, gain=.62, seed=SEED + 3)) * (1 - .75 * plains)

    # ---- height, in planet radii
    rough = fbm(p, 9, 3.5, gain=.55, seed=SEED + 4)
    height = 0.0034 * rough * (1 - .72 * plains)
    # lobate scarps: one-sided cliffs along the zero lines of a slow, warped noise field
    sc = fbm(warp(p, .12, 5, 3, seed=SEED + 5), 2, 2.6, seed=SEED + 6)
    gate = smoothstep(.05, .3, fbm(p, 3, 3, seed=SEED + 7))
    scarp = np.where(sc > 0, np.exp(-sc / .07), 0) * smoothstep(-.004, .004, sc) * gate
    height = height + 0.0011 * scarp + _basin_rings(p, rc)
    # Pantheon Fossae: troughs radiating from the middle of Caloris, and a web near its rim
    u, v = local_frame(warp(p, .02, 9, 3, seed=SEED + 22), *CALORIS[:2])
    az = np.arctan2(v, u)
    spokes = ridged(np.stack([np.cos(az) * 5, np.sin(az) * 5, rc * .05], -1), 2, 1.6, seed=SEED + 23, sharpness=6)
    web = ridged(warp(p, .05, 9, 3, seed=SEED + 24), 2, 11, seed=SEED + 25, sharpness=6)
    fossae = caloris * (spokes * smoothstep(10, 3, rc) * smoothstep(.6, 2, rc) + .5 * web * smoothstep(6, 13, rc))
    height = height - 0.0009 * fossae
    # wrinkle ridges on the plains
    wr = ridged(warp(p, .05, 6, 3, seed=SEED + 8), 3, 7, seed=SEED + 9, sharpness=5)
    height = height + 0.0008 * wr * plains

    old = random_craters(7600, SEED + 10, r_min=.27, r_max=6.5, power=1.62, age=(.35, 1.0),
                         density=np.clip(1 - .90 * plains, 0, 1))
    height, _ = stamp_craters(g, height, old, seed=SEED + 11, halo=0, rim=.05)
    young = random_craters(3400, SEED + 12, r_min=.24, r_max=1.8, power=2.1, age=(.05, .8),
                           density=1 - .5 * plains)
    height, bright = stamp_craters(g, height, (young + NAMED).oldest_first(), seed=SEED + 13, rim=.05)
    rayc = Craters.of([(la, lo, r, .02) for la, lo, r, *_ in RAYED])
    height, b2 = stamp_craters(g, height, rayc, seed=SEED + 14)
    bright = np.maximum(.6 * bright, b2)

    # ---- albedo
    mottle = fbm(p, 7, 9, gain=.7, seed=SEED + 15)
    patch = fbm(pw, 4, 2.0, seed=SEED + 16)
    col = ramp(.5 + .55 * mottle + .55 * patch, [(0, "#655f59"), (.5, "#7f776e"), (1, "#988f84")])
    plain_c = ramp(.5 + .45 * mottle + .35 * patch, [(0, "#81766a"), (.5, "#94887a"), (1, "#a79a8a")])
    col = mix(col, plain_c, .85 * plains)
    col = mix(col, ramp(.5 + .5 * mottle, [(0, "#4f4e4f"), (1, "#6c6967")]), .70 * dark)
    cal_c = ramp(.5 + .5 * mottle + .4 * patch, [(0, "#93836f"), (.5, "#a89781"), (1, "#b9a992")])
    inner = smoothstep(-.5, .5, fbm(p, 6, 7, gain=.65, seed=SEED + 26) + .035 * (15 - rc))
    col = mix(col, cal_c, caloris * (.42 + .38 * inner))
    # craters on the Caloris plains dig up the darker material underneath
    for i, (la, lo, r) in enumerate([(27, 153, 1.5), (22, 158, 1.1), (36, 156, .9), (33, 169, 1.2), (25, 167, .8), (40, 164, 1.1)]):
        spot = smoothstep(-1.2 * r, 1.4 * r, ellipse(p, la, lo, 1.6 * r) + 1.6 * r * mottle)
        col = mix(col, "#5d5955", .55 * spot)
    # darker annulus of rim material around Caloris
    ann = smoothstep(CALORIS[2] - 1, CALORIS[2] + 1, rcw) * smoothstep(CALORIS[2] + 9, CALORIS[2] + 2, rcw)
    col = multiply(col, 1 - .20 * ann)

    relief = .6 * cavity(height, .35) + .4 * cavity(height, 1.4)
    col = multiply(col, np.clip(1 + relief * (.42 - .12 * plains), .4, 1.7))

    rays = np.zeros_like(plains)
    for i, (la, lo, r, ln, n, s) in enumerate(RAYED):
        rays = 1 - (1 - rays) * (1 - s * long_rays(g, la, lo, r, SEED + 40 + i, ln, n))
    glow = np.clip(1 - (1 - .82 * rays) * (1 - .7 * bright), 0, 1)
    col = mix(col, "#d9d6d1", glow)

    return {
        "textures/mercury_albedo.png": to_uint8(polar_lowpass(col)),
        "textures/mercury_normal.png": height_to_normal(downsample(height, 2), strength=2.2),
    }
