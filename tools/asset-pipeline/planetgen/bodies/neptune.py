"""Neptune: azure bands, the Great Dark Spot with white companion clouds, methane cirrus.

Same recipe as Jupiter: a stream function of jets, eddies and storms, pixels traced back
through it, then colors by latitude. The clouds are stretched wisps laid on top.
"""
from __future__ import annotations

import numpy as np

from ..color import mix, multiply, to_uint8
from ..fields import ellipse, lat_profile, smoothstep
from ..grid import local_frame, polar_lowpass, scaled_size, sphere_grid, to_latlon
from ..noise import fbm, ridged
from ._giants_helpers import advect, band_colors, eddies, jets, storm, supersampled, wrap180

NAME = "neptune"
SEED = 7004

BANDS = [
    (-90, "#4a74bd"), (-78, "#3f69b8"), (-68, "#2f56a8"), (-60, "#2b51a4"), (-52, "#3a66ba"), (-44, "#4471c4"),
    (-36, "#3c69c0"), (-28, "#4775ca"), (-18, "#3f6cc4"), (-8, "#4a7ad0"), (0, "#4574cb"), (9, "#5081d5"),
    (18, "#4473c9"), (27, "#4b7ccf"), (36, "#3a66bb"), (46, "#355fb3"), (56, "#3e69bb"), (68, "#345cad"),
    (80, "#3d67b4"), (90, "#456eb6"),
]
WINDS = [(-90, 0), (-70, 14), (-55, 5), (-42, -1), (-30, -7), (-15, -13), (0, -16), (15, -13), (32, -6),
         (45, 0), (60, 7), (70, 12), (90, 0)]
GDS = (-20.0, 10.0)
DS2 = (-53.0, 62.0)
SCOOTER = (-41.5, 34.0)
# cirrus streaks: lat, lon, length, height, strength
CIRRUS = [(-27.5, -62, 26, .8, .75), (-31, -30, 15, .7, .55), (27, 35, 30, .8, .75), (30, 62, 20, .7, .6),
          (24, -18, 14, .6, .45), (-34, 118, 28, .8, .7), (-30.5, 150, 18, .7, .5), (28.5, -128, 26, .8, .7),
          (33, -160, 18, .7, .5), (-26, -140, 16, .7, .5), (-46, -92, 16, .7, .45), (41, 105, 15, .6, .4),
          (-68, -20, 22, .8, .4), (7, -100, 13, .5, .3)]


def shade(xyz, s, big, small):
    p1 = advect(xyz, s, small, .5, 3)
    p = advect(p1, s, big, 1.0, 24)
    p = advect(p, s, small, 1.0, 4)
    lat = to_latlon(p)[0]
    streak = fbm(p, 5, (1.8, 20, 1.8), gain=.52, seed=SEED + 10)
    thread = fbm(p, 3, (4, 80, 4), gain=.5, seed=SEED + 11)
    patch = fbm(p, 4, 3, seed=SEED + 12)
    col = band_colors(lat + 3.5 * streak + 2.5 * patch, BANDS)
    col = multiply(col, 1 + .22 * streak + .07 * thread + .16 * patch)

    # dark spots, with a thin brighter collar
    for (la, lo), a, b, k in ((GDS, 7.0, 3.6, .85), (DS2, 3.0, 1.7, .75)):
        e = ellipse(p1, la, lo, a, b)
        col = mix(col, "#5b8bdb", .35 * np.exp(-((e + 1.1) / 1.0) ** 2))
        col = mix(col, mix("#19357a", "#2b4f9c", np.clip(.4 + 1.1 * streak + .5 * thread, 0, 1)),
                  k * smoothstep(-1.1, 1.5, e + 1.4 * streak))

    # white cirrus: bundles of thin parallel fibers with feathered ends, gently bent by the flow
    q = advect(xyz, s, big, .22, 5)
    fiber = ridged(q, 3, (3.2, 62, 3.2), gain=.5, seed=SEED + 13, sharpness=3)
    puff = np.clip(.7 + 1.1 * fbm(p1, 4, (10, 24, 10), gain=.55, seed=SEED + 14), 0, 1)
    la1, lo1 = to_latlon(q)
    cloud = np.zeros_like(lat)
    for la, lo, a, b, k in CIRRUS:
        d = wrap180(lo1 - lo)
        v = la1 - la - .8 * np.sin(np.radians(d * 5 + lo * 3))
        m = np.exp(-(d / (.6 * a)) ** 2 - (v / (2.1 * b)) ** 2)
        cloud = np.maximum(cloud, k * smoothstep(.62 - .42 * m, 1.12 - .42 * m, fiber) * smoothstep(.05, .75, m)
                           + .22 * k * smoothstep(.2, 1, m))
    # companions hugging the southern rim of the Great Dark Spot, with fibers along the rim
    u, v = local_frame(p1, *GDS)
    arc = v + .45 * np.sqrt(np.clip(110 - u * u, 0, None))
    wisp = smoothstep(-.32, .22, fbm(np.stack([u / 4.5, arc / .55, np.zeros_like(u)], -1), 4, 1, gain=.6, seed=SEED + 15))
    for r, half, thick, k, c in ((4.8, 6.4, .75, 1.0, .6), (6.1, 4.6, .6, .8, -1.8), (4.0, 2.8, .5, .75, 4.0)):
        rim = v + r * np.sqrt(np.clip(1 - (u / 10.5) ** 2, 0, 1))
        m = np.exp(-((u - c) / half) ** 2 - (rim / thick) ** 2)
        cloud = np.maximum(cloud, k * smoothstep(.04, .95, m) * puff * (.3 + .7 * wisp))
    u, v = local_frame(p1, *SCOOTER)
    m = np.exp(-(u / 2.3) ** 2 - ((v + .12 * u) / 1.0) ** 2)
    cloud = np.maximum(cloud, .95 * smoothstep(.15, .75, m) * puff)
    u, v = local_frame(p1, *DS2)
    cloud = np.maximum(cloud, .7 * smoothstep(.2, .8, np.exp(-(u / 1.1) ** 2 - (v / .55) ** 2)) * puff)
    return mix(col, "#eef4fc", np.clip(cloud, 0, 1))


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    s = sphere_grid(*scaled_size(1024, 512, max(scale, .5)))
    calm = 1 - .85 * np.exp(-((s.lat - GDS[0]) / 7) ** 2 - (wrap180(s.lon - GDS[1]) / 11) ** 2)
    calm = calm * lat_profile(s.lat, [(-90, .5), (-60, .9), (0, .7), (60, .9), (90, .5)])
    big = 1.3 * jets(s.lat, WINDS)
    big += eddies(s.xyz, (3, 8, 3), 3.4 * calm, 2, seed=SEED + 1)
    big += eddies(s.xyz, (8, 18, 8), 2.0 * calm, 2, seed=SEED + 2)
    big += storm(s.xyz, *GDS, 8.5, 4.8, 20)
    big += storm(s.xyz, *DS2, 3.8, 2.4, 8)
    small = eddies(s.xyz, (16, 32, 16), 1.0 * calm, 2, seed=SEED + 3)
    col = supersampled(lambda xyz: shade(xyz, s, big, small), w, h)
    return {"textures/neptune_albedo.png": to_uint8(polar_lowpass(col))}
