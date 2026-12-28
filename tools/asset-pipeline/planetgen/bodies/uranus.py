"""Uranus: a nearly featureless pale cyan globe with a whiter hood over the north pole.

Everything here is faint on purpose. A little broad variation, advected by the jets, breaks
up the 8-bit steps of the very smooth gradient without per-pixel noise.
"""
from __future__ import annotations

import numpy as np

from ..color import mix, multiply, to_uint8
from ..fields import smoothstep
from ..grid import polar_lowpass, scaled_size, sphere_grid, to_latlon
from ..noise import fbm
from ._giants_helpers import advect, band_colors, eddies, jets, wrap180

NAME = "uranus"
SEED = 7003

BANDS = [
    (-90, "#9dcfd4"), (-70, "#9fd1d6"), (-55, "#a3d5d9"), (-42, "#a0d2d7"), (-28, "#a8d9dc"), (-14, "#a5d7da"),
    (0, "#abdbdd"), (12, "#a7d8db"), (24, "#a9dadc"), (36, "#a3d5d9"), (42, "#a2d3d8"), (52, "#b0dddf"),
    (63, "#bce4e4"), (76, "#c4e8e7"), (90, "#c8eae8"),
]
WINDS = [(-90, 0), (-55, 12), (-25, 2), (0, -8), (25, 2), (55, 12), (90, 0)]
# faint bright clouds: lat, lon, length, height, strength
CLOUDS = [(29.5, -35, 6.0, 1.0, .5), (33, 22, 3.5, .8, .38), (-34, 128, 5.0, .9, .34), (31, 165, 4.0, .8, .3)]


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    g = sphere_grid(w, h)
    s = sphere_grid(512, 256)
    psi = jets(s.lat, WINDS) + eddies(s.xyz, (4, 9, 4), 1.6, 2, seed=SEED + 1)
    p = advect(g.xyz, s, psi, 1.0, 12)
    lat, lon = to_latlon(p)

    broad = fbm(p, 3, (1.5, 5, 1.5), seed=SEED + 10)
    streak = fbm(p, 4, (2, 26, 2), gain=.5, seed=SEED + 11)
    col = band_colors(lat + 2.2 * broad + .8 * streak, BANDS)
    col = multiply(col, 1 + .035 * broad + .035 * streak)

    wisp = np.clip(.6 + 1.3 * fbm(p, 4, (14, 40, 14), gain=.6, seed=SEED + 12), 0, 1)
    for la, lo, a, b, k in CLOUDS:
        d = np.exp(-(wrap180(lon - lo) / a) ** 2 - ((lat - la) / b) ** 2)
        col = mix(col, "#eefaf8", k * smoothstep(.12, .9, d) * wisp)
    return {"textures/uranus_albedo.png": to_uint8(polar_lowpass(col))}
