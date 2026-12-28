"""The Sun's photosphere as an unlit brightness map (glow and limb darkening are the engine's).

One scalar field "heat" is built first and colored by a single ramp at the end, so spots,
granules and faculae all stay on one plausible color curve:
granulation (small cells) + supergranulation (large cells) + slow mottling
+ faculae around activity - sunspots (umbra, fibrous penumbra, pores).
"""
from __future__ import annotations

import numpy as np

from ..color import ramp, to_uint8
from ..fields import ellipse, smoothstep
from ..grid import local_frame, polar_lowpass, scaled_size, sphere_grid
from ..noise import cell_random, fbm, perlin, ridged, sphere_cells, warp

NAME = "sun"
SEED = 8001

# lat, lon (group center), leader penumbra radius (deg), leader-follower distance (deg), follower size
GROUPS = [
    (17, -28, 3.3, 11.0, 0.75),
    (-14, 22, 2.6, 9.0, 0.9),
    (24, 58, 2.1, 7.0, 0.7),
    (-22, -62, 3.0, 10.0, 0.6),
    (11, 104, 2.8, 9.5, 0.8),
    (-17, 128, 2.0, 6.5, 0.7),
    (-10, 171, 2.5, 8.5, 0.65),
    (20, -168, 2.2, 7.5, 0.85),
    (13, -108, 2.4, 8.0, 0.55),
    (-26, -124, 1.7, 5.5, 0.6),
    (-11, -88, 1.5, 0.0, 0.0),   # lone old spot
    (28, 12, 1.4, 0.0, 0.0),     # lone old spot
]
# spotless bright plage: lat, lon, half-width east, half-width north
PLAGE = [(-24, 62, 9, 4), (9, -60, 7, 3.5), (27, 138, 9, 4), (-19, -20, 7, 3.5), (15, 172, 6, 3), (-30, -170, 8, 4)]

RAMP = [
    (0.00, "#240a03"), (0.14, "#551a05"), (0.30, "#a83c08"), (0.46, "#dc6510"),
    (0.60, "#f48a1e"), (0.74, "#fdae3a"), (0.87, "#ffd06a"), (1.00, "#ffecb4"),
]


def spot_list():
    """Expand GROUPS into spots (lat, lon, penumbra radius, elongation) and pores (lat, lon, radius)."""
    rng = np.random.default_rng(SEED)
    spots, pores = [], []
    for lat, lon, r, sep, follow in GROUPS:
        k = 1 / np.cos(np.radians(lat))
        # the leader is ahead in rotation (east on the map) and nearer to the equator (Joy's law)
        tilt = np.radians(4 + 0.35 * abs(lat)) * -np.sign(lat)
        du, dv = sep / 2 * np.cos(tilt), sep / 2 * np.sin(tilt)
        spots.append((lat + dv, lon + du * k, r, rng.uniform(1.05, 1.3)))
        if sep:
            spots.append((lat - dv, lon - du * k, r * follow, rng.uniform(1.15, 1.5)))
            if r > 2.4:  # a broken-up second follower
                spots.append((lat - dv * 1.3 + rng.uniform(1.5, 2.4) * np.sign(lat), lon - du * k * 0.45, r * 0.42, 1.2))
        for _ in range(int(3 + 2 * r) if sep else 2):
            a = rng.uniform(-0.75, 0.6) * max(sep, 5) / 2
            pores.append((lat + a * np.tan(tilt) + rng.normal() * 1.2, lon + (a + rng.normal() * 0.6) * k,
                          rng.uniform(0.28, 0.55)))
    return spots, pores


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    g = sphere_grid(w, h)
    p = g.xyz

    # ---- quiet Sun
    q = warp(p, 0.012, freq=26, octaves=2, seed=SEED + 1)
    f1, f2, cid = sphere_cells(q, 21000, seed=SEED + 2, irregularity=0.62)
    # 0 in the lanes, 1 inside a granule; lane width varies so it does not look like cracked glass
    wide = 0.62 + 0.55 * fbm(p, 2, 16, seed=SEED + 10)
    lane = np.maximum(smoothstep(-0.06, np.maximum(wide, 0.42), f2 - f1), 0.6 * smoothstep(0.45, 0.1, f1))
    dome = smoothstep(1.15, 0.0, f1)
    granule = lane * (0.55 + 0.45 * dome) * (0.70 + 0.30 * cell_random(cid, SEED + 3))
    s1, s2, _ = sphere_cells(warp(p, 0.07, freq=6, octaves=4, seed=SEED + 4), 850, seed=SEED + 5)
    network = smoothstep(0.32, 0.0, s2 - s1)
    slow = fbm(p, 4, 1.7, seed=SEED + 6)
    mid = fbm(p, 5, 7, gain=0.6, seed=SEED + 7)

    # ---- where the activity is
    spots, pores = spot_list()
    active = np.zeros_like(slow)
    for lat, lon, r, sep, _f in GROUPS:
        d = ellipse(p, lat, lon, sep * 0.62 + r * 1.9, r * 1.9 + 0.8, rotation=-np.sign(lat) * 9)
        active = np.maximum(active, smoothstep(-3.5, 3.0, d + 7 * mid))
    for lat, lon, a, b in PLAGE:
        active = np.maximum(active, 0.8 * smoothstep(-2.5, 3.0, ellipse(p, lat, lon, a, b, -np.sign(lat) * 9) + 9 * mid))
    veins = ridged(warp(p, 0.03, freq=14, seed=SEED + 8), 4, 15, gain=0.6, seed=SEED + 9)
    faculae = active * smoothstep(0.38, 0.80, veins)

    heat = (0.455 + 0.37 * granule + 0.05 * network * (0.5 + 0.5 * granule)
            + 0.17 * slow + 0.10 * mid + 0.04 * active + 0.22 * faculae)

    # ---- sunspots
    for i, (lat, lon, r, elong) in enumerate(spots):
        u, v = local_frame(p, lat, lon, rotation=-np.sign(lat) * 8)
        m = np.hypot(u, v) < 2.4 * r * elong
        u, v = u[m] / elong, v[m] * np.sqrt(elong) ** 0.5
        rad = np.hypot(u, v) / r
        cu, sv = u / np.maximum(rad * r, 1e-6), v / np.maximum(rad * r, 1e-6)
        ring = np.stack([cu, sv, np.full_like(cu, 3.7 * i)], -1)
        rough = fbm(ring, 3, 1.3, seed=SEED + 20 + i)
        blob = fbm(np.stack([u / r, v / r, np.full_like(u, 5.1 * i)], -1), 3, 1.6, seed=SEED + 60 + i)
        # fibrils: noise in (angle, slowly changing with radius)
        fib = perlin(np.concatenate([ring[..., :2] * (5.5 + 1.8 * r), (rad * 0.9 + 9.1 * i)[..., None]], -1), 1.0,
                     seed=SEED + 100 + i)
        edge = rad / (1 + 0.32 * rough) + 0.085 * fib
        pen = smoothstep(1.07, 0.90, edge)                       # inside the penumbra
        umb = smoothstep(0.52, 0.38, rad / (1 + 0.45 * rough) + 0.16 * blob + 0.10 * fib)
        level = 0.375 + 0.30 * fib + 0.12 * (rad - 0.7)
        level = level * (1 - umb) + (0.05 + 0.06 * blob) * umb
        moat = smoothstep(1.55, 1.05, edge) * (1 - pen) * 0.05
        heat[m] = (heat[m] + moat) * (1 - pen) + level * pen
    for lat, lon, r in pores:
        d = ellipse(p, lat, lon, r * 1.2, r) + 0.15 * mid
        k = smoothstep(-0.24, 0.22, d)
        heat = heat * (1 - k) + 0.17 * k

    # soft shoulder instead of clipping
    heat = np.where(heat > 0.85, 0.85 + 0.15 * np.tanh((heat - 0.85) / 0.15), heat)
    return {"textures/sun_albedo.png": to_uint8(polar_lowpass(ramp(heat, RAMP, smooth=False)))}
