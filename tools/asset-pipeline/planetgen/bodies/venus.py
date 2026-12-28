"""Venus as seen from space: the cloud deck, with the sideways "Y" of the ultraviolet
images toned down to a soft cream-colored pattern.

The one idea that makes it work: patterns are sampled at points turned about the spin axis
by an angle that grows with |latitude| (`_shear`). Round noise blobs become streaks that
slant away from the equator, mirrored in both hemispheres: chevrons. The turning angle
levels off near the poles, so nothing winds up into a tight spiral there.
"""
from __future__ import annotations

import numpy as np

from ..color import mix, multiply, ramp, to_uint8
from ..fields import lat_profile, smoothstep
from ..flow import curl_advect, zonal_warp
from ..grid import polar_lowpass, rotate_lon, scaled_size, sphere_grid, to_latlon
from ..noise import billow, fbm, ridged

NAME = "venus"
SEED = 3001


def _shear(lat, amount):
    """Eastward turn in degrees: rounded V at the equator, flat beyond 70 degrees."""
    a = np.sqrt(np.minimum(np.abs(lat), 80) ** 2 + 6 ** 2) - 6
    return amount * a * (1 - .30 * smoothstep(35, 80, np.abs(lat)))


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    g = sphere_grid(w, h)

    # gentle large eddies first, so that no streak is a perfect line
    s = sphere_grid(512, 256)
    stream = fbm(s.xyz, 4, (2.2, 4, 2.2), seed=SEED) * np.cos(np.radians(s.lat))
    p = curl_advect(g.xyz, stream, amount=5, steps=5)
    # (north-south wobble must stay small and smooth: the shear below multiplies it into curls)
    p = zonal_warp(p, east=14, north=0, freq=(3, 5, 3), octaves=3, seed=SEED + 1)
    p = zonal_warp(p, east=0, north=3.0, freq=2.2, octaves=2, seed=SEED + 9)
    lat, _ = to_latlon(p)

    # ---- the dark sideways Y: stem along the equator, arms sweeping back to the poles
    q = rotate_lon(p, _shear(lat, 1.55))
    _, phase = to_latlon(q)
    ph = np.radians(phase + 18 * fbm(q, 4, 2.2, seed=SEED + 2))
    arms = np.exp(-(1 - np.cos(ph - .3)) / .22) + .5 * np.exp(-(1 - np.cos(ph - 2.6)) / .16)
    arms = arms * smoothstep(0, 14, np.abs(lat)) * smoothstep(74, 46, np.abs(lat))
    lon_p = np.radians(to_latlon(p)[1])
    stem = np.exp(-(lat / 8.5) ** 2) * smoothstep(-.7, .8, np.cos(lon_p - 1.15))

    # ---- streaks: the same shear, stronger, on finer noise
    q1 = rotate_lon(p, _shear(lat, 3.2))
    q2 = rotate_lon(p, _shear(lat, 5.5) + 40)
    broad = fbm(q1, 5, (2.0, 3.0, 2.0), gain=.55, seed=SEED + 3)
    streak = fbm(q2, 6, (2.6, 7, 2.6), gain=.52, seed=SEED + 4)
    wisps = ridged(q2, 4, (2.6, 8, 2.6), gain=.5, seed=SEED + 5)
    # small convective cells in the low latitudes, where the sun stands high
    cells = billow(p, 5, (11, 16, 11), gain=.55, seed=SEED + 6)
    tropics = smoothstep(32, 8, np.abs(lat))

    t = (.70 + .24 * broad + .17 * streak + .13 * (wisps - .35)
         + .22 * tropics * (cells - .25) - .40 * np.clip(arms, 0, 1) - .32 * stem)
    # brighter mid-latitude bands frame the Y
    t = t + lat_profile(lat, [(-90, 0), (-58, .03), (-44, .10), (-20, 0), (0, -.02), (20, 0),
                              (44, .10), (58, .03), (90, 0)])
    col = ramp(t, [(0, "#bda47c"), (.3, "#d2bd94"), (.55, "#e4d4b0"), (.8, "#f0e6cb"), (1.1, "#f9f4e4")],
               smooth=False)

    # ---- polar collars and hoods, their edges pushed around by sheared noise
    edge = lat + np.sign(lat) * 9 * fbm(rotate_lon(g.xyz, _shear(g.lat, 1.0)), 5, (1.6, 2.5, 1.6), seed=SEED + 7)
    al = np.abs(edge)
    collar = smoothstep(56, 66, al) * smoothstep(80, 71, al)
    hood = smoothstep(70, 82, al)
    fine = fbm(rotate_lon(p, _shear(lat, 2.5) + 4 * (90 - np.abs(lat))), 6, (6, 9, 6), gain=.62, seed=SEED + 8)
    col = mix(col, ramp(.5 + .8 * fine, [(0, "#b3ab96"), (1, "#d3ccb6")]), .62 * collar)
    col = mix(col, ramp(.5 + .8 * fine, [(0, "#ebe3cb"), (1, "#faf6e8")]), .75 * hood)
    col = multiply(col, .97)
    return {"textures/venus_albedo.png": to_uint8(polar_lowpass(col))}
