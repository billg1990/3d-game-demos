"""Saturn: soft butterscotch bands with a hexagonal jet at the north pole, plus the ring strip.

The globe uses the same flow as Jupiter with weak eddies and pastel bands. The ring is a 1D
radial profile (color and opacity) built from the measured edges of the real rings.
"""
from __future__ import annotations

import numpy as np

from ..color import mix, multiply, parse_color, to_uint8
from ..fields import lat_profile, smoothstep
from ..grid import polar_lowpass, scaled_size, sphere_grid, to_latlon
from ..noise import fbm
from ._giants_helpers import advect, band_colors, eddies, jets, storm, supersampled, wrap180

NAME = "saturn"
SEED = 7002

BANDS = [
    (-90, "#8f8d7c"), (-86, "#a09a82"), (-80, "#aaa288"), (-73, "#b3a88b"), (-68, "#a89d82"), (-62, "#bbad8b"),
    (-56, "#b1a180"), (-50, "#c4b28b"), (-45, "#b9a57d"), (-40, "#cdb98d"), (-35, "#c0a978"), (-30, "#d3bd8c"),
    (-25, "#c4a873"), (-20, "#d2b680"), (-16, "#c3a36c"), (-12, "#d6bb86"), (-8, "#e5d2a2"), (-4, "#ebdcb2"),
    (0, "#e2cb98"), (4, "#ecddb4"), (8, "#e4d09f"), (12, "#d3b67f"), (16, "#c2a16a"), (20, "#d2b780"),
    (25, "#c6aa74"), (30, "#d4be8d"), (35, "#bfa878"), (40, "#cbb88d"), (45, "#b8a67f"), (50, "#c0b08a"),
    (56, "#afa180"), (62, "#b6a98a"), (68, "#a39b82"), (73, "#aaa38a"), (76.5, "#b0a98f"), (78.6, "#8b8a78"),
    (81, "#9a957f"), (85, "#8d8a77"), (87.6, "#86836f"), (88.8, "#5f5c4e"), (90, "#4f4c42"),
]
WINDS = [
    (-90, 0), (-78, 0), (-70, 5), (-64, -1), (-58, 5), (-52, 0), (-46, 5), (-40, -1), (-32, 5), (-22, 6), (-10, 22),
    (0, 26), (10, 22), (22, 6), (32, -1), (41, 7), (47, -2), (52, 0), (60, 6), (66, -1), (72, 0), (77.5, 7),
    (82, 2), (87.5, 6), (90, 0),
]
STORMY = [(-90, .4), (-60, .6), (-35, .8), (-20, .5), (0, .25), (20, .5), (35, .9), (55, .6), (72, .35), (80, .12), (90, .1)]
SPOT = (35.5, -28.0)  # one faint white storm with a tail to the east


def hexagon_lat(lat, lon):
    """Latitude in which lines of constant value become hexagons around 78 degrees north."""
    r = 90 - lat
    a = np.radians(np.mod(lon + 12, 60) - 30)
    # regular polygon with rounded corners; mean radius unchanged
    shape = np.cos(a) ** .9 / .957
    w = smoothstep(4, 9.5, r) * smoothstep(21, 13.5, r)
    return 90 - r * (1 + w * (shape - 1))


def shade(xyz, s, big, small):
    p = advect(xyz, s, big, 1.0, 24)
    p = advect(p, s, small, 1.0, 4)
    lat = hexagon_lat(to_latlon(p)[0], to_latlon(xyz)[1])  # corners must not be sheared by the jet
    north = smoothstep(68, 75, lat)
    streak = fbm(p, 5, (1.6, 24, 1.6), gain=.5, seed=SEED + 10)
    thread = fbm(p, 3, (2.5, 80, 2.5), gain=.55, seed=SEED + 11)
    patch = fbm(p, 3, 3, seed=SEED + 12)
    col = band_colors(lat + (1.3 * streak + .8 * patch) * (1 - .85 * north), BANDS)
    # hairline bands: a fine 1D structure that follows latitude all the way round
    ring = np.stack([np.zeros_like(lat), np.radians(lat), np.zeros_like(lat)], -1)
    lines = fbm(ring, 4, (0, 30, 0), gain=.7, seed=SEED + 13)
    col = multiply(col, 1 + (.10 * streak + .07 * thread) * (1 - .6 * north) + .09 * lines + .04 * patch)
    col = mix(col, col * np.array([1.04, .99, .92], np.float32), smoothstep(-.4, .4, patch + streak))

    # white storm: a head and a long, broken tail in the same latitude band
    u = wrap180(to_latlon(p)[1] - SPOT[1])
    v = to_latlon(p)[0] - SPOT[0]
    head = np.exp(-(u / 3.0) ** 2 - (v / 1.7) ** 2)
    tail = np.exp(-(v / (1.0 + .02 * np.maximum(u, 0))) ** 2) * smoothstep(-2, 6, u) * smoothstep(62, 8, u)
    puff = np.clip(.55 + 1.5 * fbm(p, 4, (12, 30, 12), gain=.6, seed=SEED + 14), 0, 1)
    return mix(col, "#f2ead2", np.clip(.75 * head * (.6 + .4 * puff) + .5 * tail * puff, 0, 1))


def globe(scale):
    w, h = scaled_size(2048, 1024, scale)
    s = sphere_grid(*scaled_size(1024, 512, max(scale, .5)))
    stormy = lat_profile(s.lat, STORMY)
    big = 1.4 * jets(s.lat, WINDS)
    big += eddies(s.xyz, (4, 13, 4), 2.2 * stormy, 2, seed=SEED + 1)
    big += eddies(s.xyz, (10, 22, 10), 1.3 * stormy, 2, seed=SEED + 2)
    big += storm(s.xyz, SPOT[0], SPOT[1], 4, 2.4, -8)
    small = eddies(s.xyz, (18, 36, 18), .8 * stormy, 2, seed=SEED + 3)
    return supersampled(lambda xyz: shade(xyz, s, big, small), w, h)


# ---------------------------------------------------------------- rings

R_SATURN = 60268.0                    # km, equatorial
U_INNER, U_OUTER = 1.22, 2.34         # planet radii at the left and right edge of the strip
# radius in km, color, opacity: broad profile between the sharp edges below
RING_PROFILE = [
    (73500, "#6f6557", .06), (74658, "#6f6557", .09), (77500, "#746a5b", .12), (80500, "#7b7060", .13),
    (84500, "#827664", .17), (88500, "#8a7d69", .20), (91950, "#938570", .24),
    (92050, "#a8967a", .70), (95000, "#b39f80", .78), (99000, "#bda888", .84), (101500, "#c8b392", .95),
    (105000, "#d2bd9b", .98), (109000, "#dac6a4", .97), (113000, "#dcc9a9", .96), (117530, "#d3c09f", .92),
    (117630, "#8b8272", .07), (119500, "#8d8475", .11), (122120, "#968c7b", .15),
    (122230, "#c0b39a", .72), (125000, "#bdb199", .66), (130000, "#b9ae98", .60), (134000, "#b7ad99", .58),
    (136700, "#b5ab98", .56), (137000, "#a59d8c", 0), (141000, "#a59d8c", 0),
]
# transparent gaps: radius, width in km, remaining opacity
GAPS = [
    (75850, 120, .03), (77870, 200, .02), (87500, 270, .02), (90200, 100, .05),   # C ring: Colombo, Maxwell and two minor gaps
    (117930, 330, 0.0),                                                          # Huygens gap
    (119000, 110, .02), (120250, 130, .02),
    (133589, 325, 0.0), (136505, 90, 0.0),                                       # Encke, Keeler
]
PLATEAUS = [(76300, 300), (77200, 220), (79250, 420), (80900, 250), (82100, 330), (83000, 260), (84850, 520),
            (86450, 380), (88350, 350), (89200, 420), (89850, 250), (90500, 330)]


def ring(scale):
    w, h = scaled_size(1024, 64, scale)
    n = 16  # sub-samples per texel, so that edges and gaps keep their true width
    u = (np.arange(w * n) + .5) / (w * n)
    r = (U_INNER + (U_OUTER - U_INNER) * u) * R_SATURN
    x = np.array([p[0] for p in RING_PROFILE], float)
    base = np.stack([parse_color(p[1]) for p in RING_PROFILE])
    color = np.stack([np.interp(r, x, base[:, c]) for c in range(3)], -1)
    alpha = np.interp(r, x, [p[2] for p in RING_PROFILE])

    line = np.stack([r / 1000, np.full_like(r, 3.7), np.full_like(r, 9.1)], -1)  # noise along the radius
    wide = fbm(line, 3, (.35, 0, 0), seed=SEED + 30)
    fine = fbm(line, 4, (1.1, 0, 0), gain=.75, seed=SEED + 31)
    inside = lambda a, b: smoothstep(a, a + 60, r) * smoothstep(b, b - 60, r)
    c_ring, b_ring = inside(74658, 92000), inside(92000, 117580)
    division, a_ring = inside(117580, 122170), inside(122170, 136775)

    for c, width in PLATEAUS:
        alpha += .11 * smoothstep(width / 2 + 60, width / 2 - 40, np.abs(r - c))
    inner_b = smoothstep(101500, 98500, r)
    alpha += c_ring * .05 * fine + division * .06 * (fine + wide)
    alpha += b_ring * (.10 * wide + (.16 * inner_b + .07) * fine) + a_ring * (.05 * wide + .05 * fine)
    tone = 1 + b_ring * (.30 * wide + .42 * fine) + a_ring * (.14 * wide + .16 * fine) + (c_ring + division) * .3 * fine
    # density waves in the outer A ring crowd together toward the edge
    alpha += a_ring * .05 * np.sin(((r - 130000) / 1000) ** 2 * 1.5) * smoothstep(129500, 132000, r)
    alpha = np.clip(alpha, 0, 1) * ((r > 74658) & (r < 136775))
    for c, width, left in GAPS:
        alpha = np.where(np.abs(r - c) < width / 2, left, alpha)
    f_ring = np.exp(-((r - 140180) / 75) ** 2)
    alpha = np.maximum(alpha, .34 * f_ring)

    color = color * np.clip(tone, .45, 1.45)[:, None]
    box = lambda a: a.reshape(w, n, *a.shape[1:]).mean(axis=1)
    color, alpha = box(color).astype(np.float32), box(alpha).astype(np.float32)
    alpha[:2] = alpha[-2:] = 0
    return to_uint8(np.repeat(color[None], h, 0), np.repeat(alpha[None], h, 0))


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    return {
        "textures/saturn_albedo.png": to_uint8(polar_lowpass(globe(scale))),
        "textures/saturn_ring.png": ring(scale),
    }
