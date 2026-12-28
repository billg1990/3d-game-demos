"""Mars: real large-scale geography placed by latitude/longitude, generated detail.

Order of work: (1) masks: hemispheric dichotomy, dark albedo provinces from ellipses,
bright dust provinces; (2) height = cratered highlands, smooth lowlands, impact basins,
Tharsis and Elysium volcanoes, Valles Marineris, craters; (3) albedo = dust and basalt
ramps + canyon, volcano, crater and wind-streak accents + polar caps; (4) normal map from
the same height field. Positions are approximate, written from general knowledge.
"""
from __future__ import annotations

import numpy as np

from ..color import mix, multiply, ramp, to_uint8
from ..craters import Craters, random_craters, stamp_craters
from ..fields import ellipse, smooth_union, smoothstep
from ..grid import (angular_distance, blur, direction, downsample, local_frame, polar_lowpass,
                    rotate_lon, scaled_size, sphere_grid, to_latlon)
from ..noise import fbm, ridged, warp
from ..shading import cavity, height_to_normal

NAME = "mars"
SEED = 4001

# Dark basaltic provinces: lat, lon, semi-axis east, semi-axis north, rotation, strength
DARK = [
    # Syrtis Major: a wedge, broad in the south, pointed in the north
    (-3, 69, 9.5, 6, 0, 1), (5, 69, 8.5, 7, 0, 1), (12, 69.5, 6, 7, 0, 1), (19, 70, 3.4, 5.5, 5, 1),
    # Tyrrhenum - Cimmerium - Sirenum, the southern dark belt
    (-13, 83, 11, 5.5, -25, .9), (-22, 98, 13, 6.5, -12, .8),
    (-9, 122, 5, 7, 25, .8), (-17, 133, 13, 5.5, -24, .95), (-26, 152, 14, 5.5, -16, .9),
    (-31, 172, 9, 4.5, -5, .7), (-31, -160, 13, 5.5, 5, .9), (-28, -138, 14, 5.5, 6, .95), (-33, -120, 9, 4, -5, .7),
    # Sabaeus - Meridiani, the arm reaching west along the equator from Syrtis
    (-8, 47, 8, 3, 15, .8), (-9, 33, 11, 3.2, 0, .95), (-8, 18, 9, 3.2, -4, .95), (-3, -1, 7.5, 4, -10, 1),
    # Margaritifer, Aurorae, Erythraeum
    (-6, -22, 6, 9, 10, .85), (-14, -34, 13, 7, 0, .75), (-12, -49, 8, 5, -15, .75), (-27, -33, 21, 8, 5, .7),
    (4, -26, 4, 5, 20, .6),
    # Solis Lacus, the "eye"
    (-26, -88, 7, 3.6, 8, .8),
    # Hellespontus and the rims west of Hellas
    (-31, 42, 13, 5, 10, .7), (-45, 48, 4.5, 9, 0, .7), (-23, 58, 10, 5, 10, .55),
    # Acidalia with its southern tongue toward Kasei
    (47, -29, 17, 12, 0, 1), (56, -25, 24, 7, 0, .85), (35, -37, 9, 7, 25, .9), (27, -58, 8, 3, 25, .65),
    # Utopia, Casius, Nilosyrtis
    (47, 92, 23, 7, -4, .7), (40, 82, 6, 6, 0, .7), (40, 60, 8, 3, 15, .5), (37, 25, 12, 2.6, 8, .5),
    # Cerberus, Hyblaeus, Propontis
    (12, 158, 9, 2.4, 12, .85), (25, 123, 2.2, 9, -25, .55), (44, 178, 8, 4, 0, .6),
    # Mare Australe / Chronium: broken southern collar
    (-62, 130, 24, 5, 0, .5), (-66, -60, 26, 5, 0, .45), (-60, 10, 20, 5, 0, .45), (-63, -150, 20, 5, 0, .45),
    # Daedalia edge
    (-22, -118, 6, 4, 0, .45),
]
# Bright dust: lat, lon, semi-axes, rotation
BRIGHT = [
    (22, 20, 28, 15, 0), (8, -120, 30, 24, 0), (18, -158, 20, 14, 0), (22, 145, 18, 13, 0),
    (13, 88, 9, 8, 0), (22, -48, 8, 6, 0), (-42, 70, 14.5, 10.5, 0), (-50, -43, 7, 6.5, 0), (2, 108, 9, 9, 0),
    (8, 45, 9, 10, 0),
]
# Boundary latitude of the northern lowlands along longitude
DICHOTOMY = [(-180, -6), (-160, -4), (-140, 0), (-120, 34), (-95, 42), (-75, 32), (-62, 24), (-48, 14), (-32, 14),
             (-18, 24), (0, 36), (25, 42), (50, 42), (70, 36), (82, 14), (95, 2), (112, 1), (130, -2),
             (150, -6), (180, -6)]
# Tharsis and Elysium shields: lat, lon, radius, height (planet radii), caldera radius
SHIELDS = [
    (18.4, -134, 5.2, .0100, .75), (11.3, -104.5, 3.9, .0068, .50), (1.0, -112.8, 3.4, .0052, .75),
    (-8.6, -120.5, 4.0, .0062, 1.00), (40, -110, 10.5, .0032, .85), (25, 147, 4.2, .0060, .35),
    (31.5, 150, 1.6, .0022, .30), (19, 150.3, 1.7, .0020, .25), (13.5, -90.5, 1.0, .0016, .30),
    (2.6, -123.8, .9, .0012, .25), (25, -97, 1.1, .0018, .3), (28.6, -117, 1.1, .0014, .25),
]
# Valles Marineris: polylines of (lat, lon, half-width in degrees)
CANYONS = [
    [(-6.8, -98, .10), (-7.0, -93, .55), (-7.4, -87, .75), (-8.4, -81, .95), (-10.0, -76, 1.5), (-10.6, -71, 1.6),
     (-12.0, -66, 1.0), (-13.4, -61, .95), (-14.0, -56, .95), (-13.3, -51, 1.2), (-13.0, -46, 1.7),
     (-10.5, -41, 1.6), (-7.5, -37.5, 1.1), (-4, -36, .25)],
    [(-5.0, -91, .30), (-5.2, -85, .55), (-5.8, -79, .60), (-6.3, -75, 1.1), (-6.2, -71, 1.2), (-6.8, -66, .5)],
    [(-3.8, -74, .7), (-4.2, -70.5, .8)],
    [(-1.0, -78, .40), (-1.1, -74.5, .45)],
    [(-7.6, -51, .6), (-8.2, -46.5, .8), (-9.5, -42, .7)],
    [(-2.5, -62, .5), (-4.0, -61.5, .6)],
    [(-10, -74, 1.4), (-6.5, -73, .9)],
]
# lat, lon, radius, age, fill
NAMED = Craters.of([
    (-14, 55.4, 3.9, .75, .4), (-2.7, 16.8, 3.9, .8, .5), (23.4, 32.1, 3.4, .75, .4), (21.4, 60.8, 3.3, .8, .5),
    (-40.5, -158, 2.5, .7, .3), (-49, -169, 2.5, .75, .4), (-46.7, 141, 1.9, .7, .3), (-14.5, 130, 2.6, .75, .4),
    (-52, -81.4, 1.7, .55, .2), (-51, -31, 1.95, .6, .2), (50.6, 29.3, 1.9, .45, .1), (-5.4, 137.8, 1.3, .5, .3),
    (-14.5, 175.4, 1.4, .6, .4), (-8, -7, 1.3, .7, .4), (-21.7, -28.7, 1.3, .7, .3), (2, 8, 2.4, .85, .6),
    (12.5, 13, 2.6, .85, .5), (-58, 170, 2.3, .8, .4), (-36, 20, 2.6, .85, .5), (-25, 0, 2.8, .85, .5),
    (-20, 110, 2.6, .85, .5), (-36, -4, 2.4, .8, .4), (-60, 60, 2.0, .7, .3), (-67, -140, 2.2, .75, .3),
    (-31, 98, 2.2, .8, .4), (36, -175, 1.0, .35, 0), (22, -65, 1.0, .3, 0), (8.6, 81, 1.2, .5, .3),
])


def _polyline(p, pts):
    """(distance to a polyline in degrees, half-width there, distance along it)."""
    best = np.full(p.shape[:-1], 1e9, np.float32)
    width, along = np.zeros_like(best), np.zeros_like(best)
    start = 0.0
    for (la0, lo0, w0), (la1, lo1, w1) in zip(pts, pts[1:]):
        a, b = direction(la0, lo0).astype(np.float32), direction(la1, lo1).astype(np.float32)
        ab = b - a
        t = np.clip(((p - a) @ ab) / float(ab @ ab), 0, 1)
        d = np.degrees(np.linalg.norm(p - a - t[..., None] * ab, axis=-1))
        m = d < best
        best[m] = d[m]
        width[m] = (w0 + (w1 - w0) * t)[m]
        ln = float(np.degrees(np.linalg.norm(ab)))
        along[m] = (start + t * ln)[m]
        start += ln
    return best, width, along


def _canyons(p):
    """Canyon depth mask in [0, 1] and a wall mask."""
    pw = warp(p, .026, 11, 5, seed=SEED + 30, gain=.55)
    sel = angular_distance(p, -7, -68) < 45
    q = pw[sel]
    f = np.full(len(q), -99, np.float32)  # signed degrees, positive inside
    swell = fbm(q, 3, 9, seed=SEED + 33)
    for line in CANYONS:
        d, wd, _ = _polyline(q, line)
        f = np.maximum(f, wd * (1.12 + .8 * swell) - d)
    # Noctis Labyrinthus: a maze of troughs at the western end
    maze = ridged(q, 3, 13, seed=SEED + 31, sharpness=3)
    zone = smoothstep(-1, 3.5, ellipse(q, -7, -101, 6.5, 4.5))
    f = np.maximum(f, -.6 + zone * (maze - .20) * 2.6)
    field = np.full(p.shape[:-1], -99, np.float32)
    field[sel] = f
    return smoothstep(-.22, .42, field), smoothstep(-.35, .05, field) * smoothstep(.75, .2, field)


def _tails(g, craters, seed):
    """Wind streaks: tapered tails downwind of small craters, signed (bright +, dark -)."""
    rng = np.random.default_rng([seed, 5])
    out = np.zeros(g.lat.shape, np.float32)
    h = out.shape[0]
    for i in range(len(craters)):
        la, lo, r = craters.lat[i], craters.lon[i], craters.radius[i]
        ln = r * rng.uniform(6, 15)
        # trade winds: toward the west-southwest north of the equator, mirrored south
        ang = 180 + (18 if la > 0 else -18) + rng.normal(0, 14) + (150 if abs(la) > 38 else 0)
        sign = rng.choice([1.0, 1.0, -.8]) * rng.uniform(.4, 1)
        y0, y1 = (int(np.clip((90 - la + s * (ln + 1)) / 180 * h, 0, h)) for s in (-1, 1))
        rows = slice(y0, y1)
        near = np.abs((g.lon[rows] - lo + 180) % 360 - 180) < (ln + 1) / np.cos(np.radians(min(abs(la) + ln, 80)))
        u, v = local_frame(g.xyz[rows][near], la, lo, ang)
        t = u / ln
        wd = r * (.9 + .5 * np.maximum(t, 0))
        s = np.exp(-(v / wd) ** 2) * smoothstep(-.02, .06, t) * np.clip(1 - t, 0, 1) ** 1.3
        blk = out[rows]
        blk[near] += sign * s
    return np.clip(out, -1, 1)


def _caps(g):
    """(north ice, south ice, trough darkening, dune collar, frost haze), all in [0, 1]."""
    p = g.xyz
    edge = fbm(p, 6, 7, gain=.6, seed=SEED + 40)
    rough = fbm(p, 4, 30, gain=.6, seed=SEED + 41)
    # --- north: about 10 degrees of radius, cut by Chasma Boreale
    rn = 90 - g.lat
    n = 10.6 + 3.4 * edge + 1.2 * rough - rn
    u, v = local_frame(warp(p, .02, 9, 3, seed=SEED + 42), 90, 0)
    a = np.radians(-38.0)
    along, across = u * np.cos(a) + v * np.sin(a), -u * np.sin(a) + v * np.cos(a) - .05 * u * u * .4
    chasma = smoothstep(2.8, 5.5, along) * smoothstep(1.3, .5, np.abs(across) - .10 * np.maximum(along - 4, 0))
    # spiral troughs: a phase that turns with distance; amplitude vanishes at the pole itself
    th = np.arctan2(v, u)
    rr = np.hypot(u, v)
    phase = 3 * th + rr * 3.1 + 4.0 * fbm(p, 4, 9, seed=SEED + 43)
    trough = smoothstep(.45, .95, np.sin(phase)) * smoothstep(1.8, 4.5, rr) * smoothstep(-.35, .15, fbm(p, 3, 14, seed=SEED + 44))
    north = smoothstep(-.5, .7, n) * (1 - .95 * chasma)
    # detached frost patches outside the edge
    outl = smoothstep(.16, .30, fbm(p, 5, 13, gain=.6, seed=SEED + 45)) * smoothstep(17, 12.5, rn)
    north = np.maximum(north, .75 * outl)
    collar = smoothstep(22, 15, rn + 5 * edge) * smoothstep(-.3, .35, fbm(p, 5, 6, gain=.6, seed=SEED + 46) + .25)
    haze = .45 * smoothstep(20, 11, rn + 6 * edge)
    # --- south: smaller, its center displaced from the pole
    rs = angular_distance(p, -86.8, -40)
    e2 = fbm(p, 6, 9, gain=.65, seed=SEED + 47)
    south = smoothstep(-.4, .6, 6.0 + 4.0 * e2 + 1.2 * rough - rs)
    pits = smoothstep(.62, .85, ridged(p, 4, 16, seed=SEED + 48)) * smoothstep(1, 3, rs)
    haze_s = .40 * smoothstep(17, 5, rs + 8 * e2)
    return north, south, np.maximum(trough * north, .7 * pits * south), collar, np.maximum(haze, haze_s)


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    g = sphere_grid(w, h)
    p = g.xyz

    # ---- masks
    pw = warp(p, .085, freq=4, octaves=5, seed=SEED + 1, gain=.55)
    latw, lonw = to_latlon(pw)
    bl = np.interp(lonw, [x for x, _ in DICHOTOMY], [y for _, y in DICHOTOMY]).astype(np.float32)
    low = smoothstep(-3.5, 3.5, latw - bl + 3 * fbm(p, 5, 8, seed=SEED + 2))  # northern lowlands
    tharsis = smoothstep(-8, 12, ellipse(pw, 2, -112, 33, 32))
    smooth_ = np.clip(np.maximum(low, .85 * tharsis), 0, 1)

    coast = 4.2 * fbm(p, 7, 9, gain=.68, seed=SEED + 3) + 2.5 * fbm(p, 4, 4, seed=SEED + 4)
    basalt = np.zeros_like(low)
    # the margins are crisp in some places and fade out over many degrees in others
    soft = 1.8 + 3.8 * smoothstep(-.25, .35, fbm(p, 3, 3.2, seed=SEED + 20))
    grain = 3.2 * fbm(p, 5, 26, gain=.7, seed=SEED + 21)
    for la, lo, a, b, rot, s in DARK:
        m = s * smoothstep(-soft, soft * 1.05, ellipse(pw, la, lo, a, b, rot) + 1.8 + coast + grain)
        basalt = 1 - (1 - basalt) * (1 - m)
    bright_d = smoothstep(-6, 9, smooth_union((ellipse(pw, *m) for m in BRIGHT), k=6) + 1.6 * coast)
    hellas = smoothstep(-2.0, 2.5, ellipse(pw, -42.5, 70, 15.5, 11.5) + .4 * coast)
    argyre = smoothstep(-1.2, 1.5, ellipse(pw, -50, -43, 7.2, 6.8) + .3 * coast)

    # ---- height, in planet radii
    rough = fbm(p, 9, 3.5, gain=.55, seed=SEED + 5)
    level = .0030 * tharsis - .0022 * low  # regional elevation
    height = level + .0030 * rough * (1 - .72 * smooth_)
    for la, lo, a, b, dep, k in [(-42.5, 70, 19, 15, .0060, 1), (-50, -43, 9, 8.5, .0045, 1), (13, 88, 9, 8.5, .0028, .6)]:
        e = ellipse(p, la, lo, a, b) + 1.2 * coast * .5
        hills = ridged(p, 4, 20, seed=SEED + 6)
        height = height - dep * smoothstep(-1, 5.5, e) \
            + k * .0030 * np.exp(-((e + 1.5) / 2.6) ** 2) * (.25 + 1.1 * hills)
    old = random_craters(6200, SEED + 7, r_min=.27, r_max=4.5, power=1.75, age=(.45, 1.0),
                         density=np.clip(1 - .94 * smooth_, 0, 1) * (1 - .8 * hellas) * (1 - .8 * argyre))
    height, _ = stamp_craters(g, height, old, seed=SEED + 8, halo=0, depth=.13)
    young = random_craters(1500, SEED + 9, r_min=.24, r_max=1.2, power=2.3, age=(.1, .8),
                           density=1 - .55 * smooth_)
    height, fresh = stamp_craters(g, height, (young + NAMED).oldest_first(), seed=SEED + 10, depth=.14)

    # wrinkle ridges in the plains, Tharsis fractures
    wr = ridged(warp(p, .05, 6, 3, seed=SEED + 11), 3, 8, seed=SEED + 12, sharpness=5)
    height = height + .0006 * wr * smooth_

    lava = np.zeros_like(low)      # shield flanks
    caldera = np.zeros_like(low)
    summit = np.zeros_like(low)
    for i, (la, lo, r, hh, cr) in enumerate(SHIELDS):
        d = angular_distance(p, la, lo)
        m = d < r * 2.4
        u, v = local_frame(p[m], la, lo)
        az = np.arctan2(v, u)
        k = min(r / 3, 1.0)
        dd = d[m] * (1 + .10 * fbm(p[m], 4, 9, seed=SEED + 13))
        t = dd / r
        flows = fbm(np.stack([np.cos(az) * 6, np.sin(az) * 6, t * .8], -1), 4, 1.6, gain=.6, seed=SEED + 14 + i)
        cone = np.clip(1 - t, 0, 1) ** 1.15
        if i == 0:  # Olympus Mons stands on a cliff
            cone = .72 * cone + .28 * smoothstep(1.02, .93, t)
        pit = smoothstep(cr * 1.12, cr * .85, dd)
        keep = 1 - .85 * smoothstep(1.05, .8, t)  # lava buries the older relief
        height[m] = level[m] + (height[m] - level[m]) * keep + hh * cone * (1 + .05 * flows) - hh * .16 * pit
        lava[m] = np.maximum(lava[m], k * smoothstep(1.05, .85, t) * (.6 + .45 * flows))
        caldera[m] = np.maximum(caldera[m], pit)
        summit[m] = np.maximum(summit[m], k * np.exp(-((t - .28) / .22) ** 2))
    ol = angular_distance(warp(p, .03, 7, 4, seed=SEED + 28), 18.4, -134)
    scarp = np.exp(-((ol - 5.3) / .42) ** 2)
    aureole = smoothstep(5.4, 6.2, ol) * smoothstep(12.5, 8, ol + 4 * fbm(p, 4, 5, seed=SEED + 29))
    ripple = ridged(p, 4, 40, seed=SEED + 27)
    height = height + .0006 * aureole * ripple

    canyon, wall = _canyons(p)
    layers = fbm(p, 5, 30, gain=.6, seed=SEED + 32)
    height = height - .0085 * canyon + .0016 * canyon * layers

    # ---- albedo
    mottle = fbm(p, 7, 8, gain=.70, seed=SEED + 15)
    patch = fbm(pw, 4, 2.2, seed=SEED + 16)
    streak = fbm(rotate_lon(pw, .35 * np.abs(g.lat)), 6, (4, 17, 4), gain=.62, seed=SEED + 17)
    streak = streak * smoothstep(62, 30, np.abs(g.lat))  # else rings around the poles
    tone = .43 + .30 * bright_d + .24 * mottle + .14 * patch + .20 * streak - .06 * (1 - smooth_)
    dust = ramp(tone, [(0, "#86583c"), (.3, "#a06b47"), (.55, "#b98159"), (.8, "#cc9a70"), (1.1, "#dab38e")],
                smooth=False)
    rock = ramp(.5 + .75 * mottle + .45 * patch + .55 * streak,
                [(0, "#352b26"), (.5, "#4d3b30"), (1, "#73543d")], smooth=False)
    # dust veils the rock unevenly, so the dark provinces are never one flat tone
    veil = np.clip(.98 + .60 * mottle + .50 * streak, 0, 1)
    col = mix(dust, rock, np.clip(basalt * veil, 0, 1) * .93)
    # the northern plains and southern highlands are a little greyer than the dust belts
    grey = np.maximum(.45 * smoothstep(38, 62, g.lat + 10 * patch), .30 * smoothstep(-25, -55, g.lat + 12 * patch))
    col = mix(col, ramp(.5 + .5 * mottle + .3 * streak, [(0, "#6d4d3a"), (1, "#a67b5b")]), grey * (1 - .7 * hellas))
    col = mix(col, ramp(.55 + .4 * mottle + .3 * streak, [(0, "#be8a62"), (1, "#dfb890")]), .72 * hellas)
    col = mix(col, ramp(.5 + .5 * mottle, [(0, "#b98560"), (1, "#dcb68e")]), .65 * argyre)

    # volcanoes
    col = mix(col, ramp(lava, [(0, "#b47a52"), (1, "#a2694a")]), .5 * np.clip(lava, 0, 1))
    col = mix(col, "#d8ab80", .35 * np.clip(summit, 0, 1))
    col = mix(col, "#7c5038", .50 * caldera)
    col = mix(col, "#d9ad84", .30 * scarp * smoothstep(-.3, .4, fbm(p, 3, 9, seed=SEED + 22)))
    col = multiply(col, 1 - .13 * aureole * (.4 + ripple))
    # canyon: dark sandy floor with lighter layered deposits, bright upper walls
    floor = ramp(.45 + .9 * layers, [(0, "#4b3427"), (.5, "#7a5038"), (1, "#b07b56")])
    foot = canyon * smoothstep(1, .55, blur(canyon, .30))  # shade at the foot of the walls
    col = mix(col, multiply(floor, 1 - .45 * foot), .80 * canyon)
    col = mix(col, "#c8946a", .22 * wall * (1 - canyon))

    relief = .55 * cavity(height, .35) + .45 * cavity(height, 1.3)
    col = multiply(col, np.clip(1 + np.where(relief > 0, 1, .75) * relief * (.34 - .12 * smooth_), .5, 1.5))
    col = mix(col, "#d8a87e", .35 * np.clip(fresh, 0, 1))
    # dark dunes pool in large southern craters
    for la, lo, r in zip(NAMED.lat, NAMED.lon, NAMED.radius):
        col = mix(col, "#54413a", .45 * smoothstep(-.2, .7, ellipse(p, la - .15 * r, lo, .5 * r, .4 * r) + .5 * mottle))
    windy = random_craters(420, SEED + 18, r_min=.22, r_max=.6, power=2, density=np.clip(.25 + bright_d, 0, 1)
                           * smoothstep(58, 48, np.abs(g.lat)))
    tails = _tails(g, windy, SEED + 19)
    col = mix(col, "#e0b48b", .45 * np.clip(tails, 0, 1))
    col = mix(col, "#6b4a38", .50 * np.clip(-tails, 0, 1))

    # ---- polar caps
    north, south, dirt, collar, haze = _caps(g)
    col = mix(col, "#4a3a33", .72 * collar * (g.lat > 0))
    col = mix(col, "#d9c3b0", haze * .55)
    ice = ramp(.6 + .5 * mottle, [(0, "#ddd3c8"), (.6, "#f0ebe5"), (1, "#faf8f5")])
    ice = mix(ice, "#b08e74", .75 * dirt)
    col = mix(col, ice, .96 * np.maximum(north, south))
    height = height + .0020 * north * (1 - .5 * dirt) + .0012 * south

    return {
        "textures/mars_albedo.png": to_uint8(polar_lowpass(col)),
        "textures/mars_normal.png": height_to_normal(downsample(height, 2), strength=2.0),
    }
