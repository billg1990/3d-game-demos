"""Earth: albedo, clouds, city lights, normal map, water mask.

Hybrid: outlines of land, lakes, rivers and ice are real (Natural Earth, public domain, see
data/natural_earth). Everything else is procedural: a small climate model (moisture and summer
temperature from hand-placed regions plus noise) colors the land, distance to the coast shades
the sea, clouds are noise carried by a synthetic wind field, city lights are placed from a table.
"""
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from ..color import adjust, mix, multiply, parse_color, to_uint8
from ..fields import lat_profile, mask_distance, smoothstep
from ..flow import curl_advect, vortex
from ..grid import (blur, direction, downsample, local_frame, polar_lowpass, sample_equirect,
                    scaled_size, sphere_grid, to_latlon)
from ..noise import billow, fbm, random_directions, ridged, sphere_cells, warp
from ..shading import bake_relief, height_to_normal
from . import _earth_helpers as geo

NAME = "earth"
SEED = 3003

# land color by summer temperature (rows, degrees C) and moisture (columns 0, .2, .4, .6, .8, 1)
T_ROWS = [-2, 5, 10, 16, 21, 27]
BIOMES = [
    ["#8f877a", "#888172", "#7e7868", "#747060", "#6c6a58", "#676653"],
    ["#857a66", "#7a7058", "#6a674d", "#5a5b43", "#4e523a", "#474d35"],
    ["#8f8164", "#7b7454", "#5c5f3f", "#424c2f", "#323f2a", "#283522"],
    ["#a69370", "#917f58", "#6e6e42", "#4d5932", "#35452a", "#283820"],
    ["#bba179", "#a08b5f", "#777345", "#525c30", "#364624", "#22371a"],
    ["#c9aa7e", "#ab9160", "#807543", "#555e2d", "#30491f", "#1c3914"],
]
SUMMER_T = [(-90, -30), (-75, -12), (-65, -2), (-55, 6), (-45, 13), (-35, 21), (-22, 27), (0, 27.5), (30, 27.5),
            (40, 23), (50, 18), (60, 13.5), (66, 9.5), (72, 4.5), (78, 0), (84, -4), (90, -6)]
BASE_MOISTURE = [(-60, .7), (-45, .6), (-30, .5), (-20, .55), (-8, .8), (4, .9), (12, .65), (20, .52), (30, .45),
                 (42, .5), (55, .7), (68, .6), (80, .4)]


def _land(g, m):
    """Elevation in km and linear land color for every pixel (also under the sea)."""
    s = SEED + 100
    rough = warp(g.xyz, .035, 6, 4, seed=s)
    rugged = ridged(warp(g.xyz, .02, 25, 3, seed=s + 1), 6, 22, gain=.55, seed=s + 2)
    rugged = np.clip((rugged - .30) / .55, 0, 1) ** 1.6  # dark valleys, sharp crests
    hills = fbm(g.xyz, 7, 5, gain=.55, seed=s + 3)
    env = geo.range_envelope(warp(g.xyz, .022, 16, 5, seed=s + 4, gain=.6), geo.RANGES)
    env *= np.clip(.88 + .95 * fbm(g.xyz, 5, 16, gain=.65, seed=s + 13), .35, 1.35)
    plateau = np.zeros_like(env)
    for lat, lon, a, b, rot, km in geo.PLATEAUS:
        plateau = np.maximum(plateau, km * geo.blob(rough, lat, lon, a, b, rot, 4))
    base = np.maximum(plateau, env * .32)
    elev = base * (.92 + .25 * hills) + env * (1.0 * rugged) * smoothstep(-.6, .3, hills) + .22 * np.clip(hills + .25, 0, None)
    inland = smoothstep(0, .9, m["dist"])
    elev = np.maximum(elev * (.25 + .75 * inland), 0) + .05

    # --- climate
    moist = geo.blend_regions(rough, lat_profile(g.lat, BASE_MOISTURE), geo.MOISTURE)
    patch = fbm(warp(g.xyz, .05, 8, 3, seed=s + 5), 7, 9, gain=.62, seed=s + 6)
    moist = np.clip(moist + patch * (.10 + .55 * moist * (1 - moist)), 0, 1)
    relief = np.clip(elev - base * .8, 0, 2)
    moist += .22 * smoothstep(.35, 1.3, relief) * smoothstep(.12, .35, moist)
    temp = lat_profile(g.lat, SUMMER_T)
    for lat, lon, a, b, rot, dt in geo.TEMPERATURE:
        temp = temp + dt * geo.blob(rough, lat, lon, a, b, rot)
    temp = temp - 4.1 * elev + 2.0 * fbm(g.xyz, 5, 10, seed=s + 7)

    # --- biome color
    table = np.stack([[parse_color(c) for c in row] for row in BIOMES]).astype(np.float32)
    at = np.stack([np.interp(temp, T_ROWS, range(6)), np.clip(moist, 0, 1) * 5])
    col = np.stack([ndimage.map_coordinates(table[..., c], at, order=1, output=np.float32) for c in range(3)], -1)

    # --- dry ground: regional tints, then sand / rock / dune structure
    dry = smoothstep(.36, .10, moist) * smoothstep(1, 8, temp)
    num, den = np.zeros_like(col), np.full(dry.shape, .3, np.float32)
    num += col * .3
    for lat, lon, a, b, rot, tint, weight in geo.GROUND_TINT:
        k = geo.blob(rough, lat, lon, a, b, rot) * weight
        num += k[..., None] * parse_color(tint)
        den += k
    ground = num / den[..., None]
    rock = fbm(warp(g.xyz, .10, 5, 4, seed=s + 8), 7, 7, gain=.62, seed=s + 9)
    ground = mix(ground, ground * np.array([.52, .47, .43], np.float32), .85 * smoothstep(.02, .55, rock + .35 * relief))
    ground = mix(ground, ground * np.array([1.18, 1.17, 1.15], np.float32), smoothstep(-.02, -.45, rock))
    dunes = fbm(warp(g.xyz, .05, 4, 2, seed=s + 10), 4, (30, 90, 45), gain=.6, seed=s + 11)
    ground = multiply(ground, 1 + .13 * dunes)
    col = mix(col, ground, dry)

    # --- river valleys, salt pans, bare rock, farmland mosaic
    col = mix(col, "#4f6230", .85 * blur(m["oasis"], .08) * smoothstep(.45, .2, moist) * smoothstep(12, 20, temp))
    delta = geo.blob(g.xyz, 30.95, 31.1, .95, .62, 0, 4)
    col = mix(col, "#47602c", .85 * delta)
    bare = smoothstep(1.3, 3.6, elev) * smoothstep(.2, .7, rugged) * smoothstep(1.0, .5, moist)
    col = mix(col, "#75695a", .55 * bare)
    col = mix(col, "#d8cfc0", .75 * m["salt"])
    mottled = fbm(warp(g.xyz, .01, 40, 2, seed=s + 14), 4, 55, gain=.75, seed=s + 12)
    col = multiply(col, 1 + (.26 + .10 * smoothstep(.75, .35, moist)) * mottled + .20 * patch)

    hilly = smoothstep(.3, 1.8, env)
    col = multiply(col, 1 + hilly * (.95 * rugged - .33))

    # --- snow: long-lasting only, so high ranges and the far north
    line = 1.0 + 4.0 * np.clip(moist, 0, 1)
    snow = smoothstep(1.5, -2.5, temp - line + 6.0 * (.38 - rugged) + 4 * mottled)
    snow *= smoothstep(.5, 1.6, elev + .10 * np.clip(np.abs(g.lat) - 62, 0, 14))
    col = mix(col, "#dfe5ea", .92 * snow)
    return elev, col, {"moist": moist, "temp": temp, "rugged": rugged}


def _ice(g, m, elev, rugged):
    """Coverage and color of glaciers and ice sheets."""
    s = SEED + 200
    cover = np.maximum(m["ice"], m["ground"] * smoothstep(-60.5, -62.5, g.lat))
    broad = fbm(warp(g.xyz, .1, 4, seed=s), 6, 6, gain=.55, seed=s + 1)
    sastrugi = fbm(warp(g.xyz, .06, 5, 3, seed=s + 2), 5, 28, gain=.6, seed=s + 3)
    col = mix("#d3dfe8", "#f1f4f6", np.clip(.62 + .75 * broad + .35 * sastrugi, 0, 1))
    col = mix(col, "#c3d6e4", .45 * m["shelf"])
    margin = smoothstep(1.6, .1, np.abs(m["dist"])) * m["ground"]
    col = mix(col, "#b5cbdb", .45 * margin * smoothstep(-.1, .5, broad + .3))
    peaks = smoothstep(.35, .8, rugged)
    trans = geo.range_envelope(g.xyz, [r for r in geo.RANGES if r[2][0][0] < -60])
    col = mix(col, "#6d665f", .75 * peaks * smoothstep(.6, 1.6, trans))
    return cover, col


def _sea(g, m):
    """(color, sea ice coverage): open water from distance to the coast, then sea ice."""
    s = SEED + 300
    # degrees from land, positive at sea; tiny islands are left out or each would get a halo
    dist = -mask_distance(blur(m["ground"], .35) > .30, 30)
    width = np.full(dist.shape, .35, np.float32)
    rough = warp(g.xyz, .05, 6, 4, seed=s)
    for lat, lon, a, b, rot, deg in geo.SHELVES:
        k = geo.blob(rough, lat, lon, a, b, rot, 3) if a < 90 else np.exp(-((g.lat - lat) / b) ** 2)
        width = np.maximum(width, deg * k)
    n = fbm(warp(g.xyz, .08, 5, 4, seed=s + 1), 6, 6, gain=.55, seed=s + 2)
    q = dist / (width * np.clip(1 + 1.5 * n, .35, 2))
    shelf = np.exp(-(np.clip(q, 0, None) / .85) ** 1.5) * smoothstep(.2, 1.5, width + .3 * n)
    rise = np.exp(-np.clip(dist, 0, None) / (1.6 + .8 * width))
    warm = smoothstep(34, 18, np.abs(g.lat))
    gyre = np.exp(-((np.abs(g.lat) - 23) / 13) ** 2)
    col = mix("#0a2040", "#081c42", gyre)
    col = mix(col, "#0d2844", .8 * smoothstep(42, 62, np.abs(g.lat)))
    col = mix(col, "#113660", .5 * rise)
    col = mix(col, mix("#1c4a68", "#1d5a7a", warm), .78 * shelf)
    shoal = np.zeros_like(dist)  # carbonate banks and reefs
    for lat, lon, a, b, rot in [(24.4, -77.9, 1.6, 2.2, 30), (22, -79.5, 2.2, .5, -15), (-18.5, 147.5, .8, 5, 38), (25.6, 52, 1.6, 1, -20),
                                (22.2, -89.5, 2, .7, 0), (17.5, -87.8, .5, 1.4, 0), (-10.4, 142.5, 1.2, .8, 0), (4.5, 118.8, 1.5, .8, 30), (18.5, 40.5, .6, 2.5, 30)]:
        shoal = np.maximum(shoal, geo.blob(rough, lat, lon, a, b, rot, 3))
    col = mix(col, "#3f8d99", .75 * shoal * smoothstep(-.35, .35, n + .15))
    swirl = fbm(warp(g.xyz, .22, 4, 5, seed=s + 3), 5, 5, seed=s + 4)
    col = multiply(col, 1 + .22 * swirl)
    col = mix(col, "#174a52", .28 * smoothstep(.0, .6, swirl) * smoothstep(38, 55, np.abs(g.lat)))

    # sea ice: an irregular pack edge that hugs Greenland and the Canadian archipelago
    edge = 79.5 + 0 * dist
    for lat, lon, a, b, d in [(75, -110, 22, 9, -4.5), (76, -15, 7, 9, -7), (77, 150, 18, 6, -3), (80, 35, 15, 6, 2.5), (68, -65, 8, 7, -3)]:
        edge = edge + d * geo.blob(g.xyz, lat, lon, a, b, 0)
    floes = fbm(warp(g.xyz, .05, 14, 4, seed=s + 5), 6, 14, gain=.65, seed=s + 6)
    north = smoothstep(-1.6, 1.8, g.lat - edge + 6 * floes)
    south_edge = 69.5 + 0 * dist
    for lat, lon, a, b, d in [(-68, -45, 11, 6, -5.5), (-73, -168, 12, 6, -3.5), (-65, 80, 25, 5, -2.5), (-70, -100, 14, 5, -2)]:
        south_edge = south_edge + d * geo.blob(g.xyz, lat, lon, a, b, 0)
    south = .72 * smoothstep(-1.2, 2.2, -g.lat - south_edge + 7 * floes)
    f1, f2, _ = sphere_cells(warp(g.xyz, .035, 12, 4, seed=s + 7), 2600, seed=s + 8)
    leads = smoothstep(.16, .02, f2 - f1) * smoothstep(-.25, .3, floes)
    thick = np.clip(.62 + .7 * floes, 0, 1)
    ice = mix("#94afc2", "#dde6ec", thick)
    ice = mix(ice, "#4b6c86", .55 * leads)
    pack = np.maximum(north, south)
    return mix(col, ice, pack), np.maximum(north, south / .72)


# storms: latitude, longitude, size in degrees, arm phase offset, strength
CYCLONES = [(47, -158, 13, 0, 1.0), (51, 168, 11, 20, .9), (56, -27, 12, 0, 1.0), (43, -48, 8, -20, .8), (60, 62, 8, 10, .6),
            (52, -100, 7, 0, .5), (62, 3, 6, 0, .6), (-50, -122, 13, 0, 1.0), (-57, -72, 9, 10, .8), (-47, -28, 12, 0, 1.0), (-53, 18, 11, -15, .9),
            (-46, 68, 12, 0, 1.0), (-58, 108, 10, 10, .9), (-48, 160, 11, 0, .9), (-60, -165, 9, 0, .8)]
HURRICANES = [(22, -58, 5.0, 0, 1.0), (19, 134, 5.6, 30, 1.0), (-17, 80, 4.8, 0, 1.0), (15, -118, 3.8, 0, .8)]
# more (or less) cloud than the zonal mean: lat, lon, a, b, rot, change
CLOUDINESS = [(23, 10, 24, 9, 0, -.34), (23, 47, 10, 8, 0, -.34), (-25, 132, 14, 7, 0, -.30), (-24, 21, 8, 7, 0, -.22), (33, -110, 9, 7, 0, -.22),
              (38, 62, 14, 7, 0, -.18), (36, 16, 14, 5, 0, -.18), (-24, -70, 3, 9, 0, -.2), (28, -45, 14, 5, 0, -.10), (24, 78, 8, 6, 0, -.14), (-14, -45, 9, 6, 0, -.14),
              (41, 95, 14, 5, 0, -.12), (40, -98, 9, 6, 0, -.10), (31, -88, 8, 5, 0, -.08),
              (-3, -62, 11, 6, 0, .06), (0, 20, 9, 5, 0, .08), (0, 115, 18, 7, 0, .12), (4, 150, 25, 4, 0, .10), (6, -100, 22, 3, 0, .10), (4, -30, 14, 3, 0, .08)]
STRATUS = [(-18, -82, 10, 8, 20), (27, -125, 9, 6, 25), (-15, 5, 8, 9, 20), (22, -24, 7, 6, 20), (-30, 105, 9, 6, 0), (50, -178, 14, 5, 0), (-42, -95, 14, 6, 0)]


def _spiral(xyz, lat, lon, size, phase, tight, width):
    """(comma arm, dry slot, core, q): a log spiral wound the way storms turn, counter-clockwise
    in the north and clockwise in the south, trailing toward the equator and the west."""
    sense = 1.0 if lat > 0 else -1.0
    u, v = local_frame(xyz, lat, lon)
    q = np.hypot(u, v) / size
    theta = np.arctan2(v, u) * sense
    a = theta + tight * np.log(np.maximum(q, .02)) - np.radians(-130 + phase)
    d = np.arctan2(np.sin(a), np.cos(a))
    fade = smoothstep(2.1, .8, q)
    arm = np.exp(-(d / width) ** 2) * fade
    slot = np.exp(-((d - 1.5) / .8) ** 2) * fade * smoothstep(.1, .4, q)
    return arm, slot, np.exp(-(q / .33) ** 2), q


def _clouds(w, h):
    """Linear RGB and alpha."""
    s = SEED + 400
    c = sphere_grid(512, 256)
    # wind: stream function = jets + eddies + one vortex per storm (always this size, so the
    # pattern does not depend on the output scale)
    wind = lat_profile(c.lat, [(-90, 0), (-65, .1), (-48, 1), (-30, .15), (-14, -.5), (0, -.3), (14, -.5), (30, .15), (45, .9), (65, .1), (90, 0)])
    row = wind[:, 0]
    jets = np.cumsum(row)[:, None] * np.radians(180 / 256)  # d(psi)/d(north) = -u, rows run south
    stream = jets - jets.mean() + .085 * fbm(c.xyz, 3, 3.5, seed=s) * smoothstep(8, 40, np.abs(c.lat)) + .03 * fbm(c.xyz, 3, 6, seed=s + 1)
    for lat, lon, size, _, k in CYCLONES:
        stream = stream - np.sign(lat) * .20 * k * (size / 11) * geo.blob(c.xyz, lat, lon, size * .75, size * .75, 0)
    g = sphere_grid(w, h)
    half = sphere_grid(max(256, w // 2), max(128, h // 2))
    start = warp(half.xyz, .03, 8, 3, seed=s + 2)
    full = curl_advect(start, stream, 26, 18)
    light = curl_advect(start, stream, 7, 6)
    up = lambda p: (lambda x: x / np.linalg.norm(x, axis=-1, keepdims=True))(sample_equirect(p, g.xyz))
    adv, near = up(full), up(light)
    for lat, lon, size, _, k in HURRICANES:
        near = vortex(near, lat, lon, size * .8, turns=-.8 * np.sign(lat))
        adv = vortex(adv, lat, lon, size * .8, turns=-.8 * np.sign(lat))

    # --- how cloudy each place is, 0..1
    wavy = to_latlon(warp(g.xyz, .22, 2.2, 3, seed=s + 3))[0]
    amount = lat_profile(wavy, [(-90, .42), (-72, .52), (-58, .78), (-44, .64), (-30, .40), (-18, .33), (-6, .40), (1, .46), (6, .64), (11, .46),
                                (20, .30), (30, .37), (42, .55), (55, .66), (68, .58), (80, .55), (90, .5)])
    for lat, lon, a, b, rot, d in CLOUDINESS:
        amount = amount + d * geo.blob(g.xyz, lat, lon, a, b, rot)

    # --- three textures: advected sheets, small puffs, convective clusters
    sheets = fbm(adv, 6, 4.5, gain=.54, seed=s + 4)
    wisps = fbm(warp(near, .02, 20, 3, seed=s + 16), 6, 13, gain=.62, seed=s + 5)
    puffs = billow(warp(near, .015, 30, 3, seed=s + 6), 5, 30, gain=.62, seed=s + 7) * 2.4 - .62
    conv = fbm(warp(g.xyz, .09, 5, 4, seed=s + 8), 6, 7, gain=.62, seed=s + 9)
    tropic = smoothstep(24, 9, np.abs(wavy - 3))
    field = (1 - .75 * tropic) * sheets + .36 * wisps + .75 * tropic * conv + .16 * puffs
    field = field + 1.55 * (amount - .5) + .10

    bent = warp(g.xyz, .05, 7, 4, seed=s + 10)
    for lat, lon, size, phase, k in CYCLONES:
        arm, slot, core, q = _spiral(bent, lat, lon, size, phase, 1.35, .62)
        field *= 1 - .55 * k * np.exp(-(q / 1.15) ** 4)  # the storm replaces the weather around it
        field += k * (.95 * arm - .85 * slot + .45 * core - .30 * np.exp(-((q - 1.5) / .45) ** 2) * (1 - arm))
    eye = np.ones_like(field)
    bent = warp(g.xyz, .012, 16, 3, seed=s + 11)
    for lat, lon, size, phase, k in HURRICANES:
        arm, slot, core, q = _spiral(bent, lat, lon, size, phase, 3.2, .9)
        arm2 = _spiral(bent, lat, lon, size, phase + 180, 3.2, .7)[0]
        field += k * (.75 * np.maximum(arm, .8 * arm2) + 1.0 * np.exp(-(q / .42) ** 4) - .45 * np.exp(-((q - 1.6) / .5) ** 2))
        eye *= 1 - .95 * np.exp(-(q / .065) ** 2)

    veil = .11 * smoothstep(-.38, .10, field)
    tau = veil + 3.0 * np.clip(field + .03, 0, None) ** 1.3
    # stratocumulus decks: thin sheets broken into cells
    deck = np.zeros_like(field)
    ragged = warp(g.xyz, .32, 3.5, 5, seed=s + 12)
    for lat, lon, a, b, rot in STRATUS:
        deck = np.maximum(deck, geo.blob(ragged, lat, lon, a * 1.25, b * 1.25, rot, 2))
    f1, f2, _ = sphere_cells(warp(g.xyz, .02, 45, 4, seed=s + 13), 36000, seed=s + 14)
    cells = smoothstep(.02, .45, f2 - f1)
    deck = smoothstep(.25, .75, deck + .5 * wisps + .35 * sheets)
    tau += .75 * deck * (.74 + .26 * cells) * (1 + .8 * wisps)
    # high ice clouds: long faint streaks along the jets
    fine = fbm(adv, 5, 16, gain=.6, seed=s + 15)
    tau += .42 * smoothstep(.10, .75, fine + .5 * sheets) * (.3 + amount) * (1 - .7 * tropic)
    # fair weather cumulus over the warm sea and land
    fields = fbm(warp(g.xyz, .06, 9, 3, seed=s + 17), 4, 11, seed=s + 18)
    cumulus = fbm(g.xyz, 3, 85, gain=.7, seed=s + 19)
    tau += .27 * smoothstep(.22, .80, cumulus + .9 * fields) * smoothstep(44, 28, np.abs(g.lat)) * smoothstep(.12, .32, amount)
    alpha = (1 - np.exp(-tau)) * eye
    alpha = np.clip(alpha - .02, 0, 1) * .97 / .98

    # thick cloud is bright, thin cloud greyish; lumpy tops
    lumps = np.clip(tau - blur(tau, .8), -1, 1)
    bright = np.clip(.80 + .16 * smoothstep(.2, 1.6, tau) + .10 * lumps, .62, 1)
    rgb = bright[..., None] * np.array([.97, .985, 1.0], np.float32)
    return rgb, alpha


def _night(g, m):
    """City lights, linear RGB. Points only ever land on `land` and are masked by it."""
    s = SEED + 500
    h, w = g.lat.shape
    rng = np.random.default_rng(s)
    land = m["land"]
    towns = geo.cities()
    # snap each city to the nearest solid land pixel: the table is rounded to 0.05-0.1 degrees
    solid = m["fullres_solid"]
    tree = cKDTree(solid)
    snap = lambda p: solid[tree.query(p, workers=2)[1]]
    pos = snap(direction(towns[:, 0], towns[:, 1]))
    weight = towns[:, 2]

    small = sphere_grid(1024, 512)
    density = np.zeros(small.lat.shape, np.float32)
    for lat, lon, a, b, rot, d in geo.LIGHT_DENSITY:
        density += d * geo.blob(small.xyz, lat, lon, a, b, rot, 3)
    off = np.zeros_like(density)
    for lat, lon, a, b, rot, d in geo.LIGHTS_OFF:
        off = np.maximum(off, d * geo.blob(small.xyz, lat, lon, a, b, rot, 4))
    river = sample_equirect(blur(m["rivers"], .35), small.xyz)
    river = river / (np.percentile(river, 99) + 1e-9)
    coast = np.exp(-np.abs(sample_equirect(m["dist"], small.xyz)) / .7)
    settled = smoothstep(62, 45, small.lat) * smoothstep(-50, -38, small.lat)
    moist = sample_equirect(m["moist"], small.xyz)
    base = .035 * settled * smoothstep(.1, .5, moist)
    density = (density * (1 - .4 * off) + base * (1 - off)) * (1 + .9 * coast + 1.0 * np.minimum(river, 1.5))
    # the Nile valley: lights only where the river is
    nile = (small.lat > 23.8) & (small.lat < 30.2) & (small.lon > 30) & (small.lon < 33.2)
    density = np.where(nile, 1.2 * smoothstep(.45, 1.0, river), density)
    density *= np.clip(1 + 1.3 * fbm(small.xyz, 4, 22, gain=.7, seed=s + 1), .25, 2)

    pts, lum = [pos], [.55 * (weight / 10) ** 1.6 + .10]
    core = [np.ones(len(pos), bool)]

    def add(p, b, big=False):
        p = p / np.linalg.norm(p, axis=1, keepdims=True)
        pts.append(p), lum.append(b), core.append(np.full(len(p), big))

    # suburbs: clusters around each city, radius and number grow with its weight
    count = (1.9 * weight ** 1.75).astype(int)
    idx = np.repeat(np.arange(len(pos)), count)
    radius = np.radians(.030 * weight[idx] ** 1.35) * rng.gamma(1.6, .55, len(idx))
    offset = rng.normal(size=(len(idx), 3))
    offset -= np.einsum("ij,ij->i", offset, pos[idx])[:, None] * pos[idx]
    offset /= np.linalg.norm(offset, axis=1, keepdims=True)
    add(pos[idx] + offset * radius[:, None], .05 + .22 * rng.random(len(idx)) ** 2 * (weight[idx] / 6))

    # towns: random points accepted by density, brightness follows a power law
    cand = random_directions(700_000, seed=s + 2)
    d = sample_equirect(density, cand.astype(np.float32))
    keep = cand[rng.random(len(cand)) < np.clip(.30 * d, 0, .6)]
    add(keep, np.minimum(.030 * (1 - rng.random(len(keep))) ** -.62, .5))

    # roads: string small lights along bent lines between neighboring cities
    link, near = cKDTree(pos).query(pos, k=5)
    for i in range(len(pos)):
        for dist, j in zip(link[i, 1:], near[i, 1:]):
            if j < i and i in near[j] or dist > np.radians(5.5):
                continue
            mid = pos[i] + pos[j]
            local = float(sample_equirect(density, (mid / np.linalg.norm(mid)).astype(np.float32)[None])[0])
            if local < .12:
                continue
            n = int(np.degrees(dist) / .16)
            t = (np.arange(n) + rng.random(n)) / max(n, 1)
            side = np.cross(pos[i], pos[j])
            side /= np.linalg.norm(side) + 1e-9
            bend = np.sin(np.pi * t) * rng.normal(0, .06) + np.sin(2 * np.pi * t) * rng.normal(0, .05)
            p = pos[i] * (1 - t)[:, None] + pos[j] * t[:, None] + side * (bend * dist)[:, None]
            on = rng.random(n) < min(.6, .22 + .35 * local)
            add(p[on], .022 + .07 * rng.random(int(on.sum())) ** 2 * min(1.5, .5 + local))

    pts, lum, core = np.concatenate(pts), np.concatenate(lum), np.concatenate(core)
    lat, lon = to_latlon(pts)
    x, y = (lon + 180) / 360 * w - .5, (90 - lat) / 180 * h - .5

    def splat(sel, amp, sigma):
        """Unit-peak Gaussian dots of constant angular size."""
        img = np.zeros((h, w), np.float32)
        x0, y0 = np.floor(x[sel]).astype(int), np.floor(y[sel]).astype(int)
        fx, fy = x[sel] - x0, y[sel] - y0
        a = amp / np.maximum(np.cos(np.radians(lat[sel])), .2)
        for dx, dy, k in [(0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)]:
            np.add.at(img, (np.clip(y0 + dy, 0, h - 1), (x0 + dx) % w), a * k)
        px = sigma / 180 * h
        return np.maximum(blur(img * land, sigma), 0) * (2 * np.pi * px * px + .4)

    # one pixel of the full-size map is 0.176 degrees
    pixel = 180 / h
    light = splat(np.ones(len(lum), bool), lum, max(.115, .6 * pixel))
    light += splat(core, .20 * lum[core] * (weight / 10) ** .5, max(.26, .8 * pixel))
    light = (light + .02 * blur(light, .8)) * smoothstep(.35, .75, land)
    light = np.where(light < .012, 0, light - .012)
    v = 1 - np.exp(-1.35 * light)
    warm = np.array([1.0, .50, .15], np.float32)
    white = np.array([1.0, .79, .48], np.float32)
    return v[..., None] * (warm + (white - warm) * smoothstep(.25, .85, v)[..., None])


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(2048, 1024, scale)
    g = sphere_grid(w, h)
    m = geo.surface_masks(w, h)
    m["dist"] = mask_distance(m["ground"], 30)
    m["fullres_solid"] = g.xyz[m["land"] > .9].astype(np.float64)

    elev, land_col, climate = _land(g, m)
    m["moist"] = climate["moist"]
    cover, ice_col = _ice(g, m, elev, climate["rugged"])
    land_col = bake_relief(land_col, elev, .40, (.25, .7))
    land_col = mix(land_col, ice_col, cover)
    sea, pack = _sea(g, m)
    solid = np.maximum(m["land"], m["shelf"])
    color = mix(sea, land_col, solid)
    color = np.clip(adjust(color, saturation=.96), 0, .93)

    # ice sheets are smooth domes: mute the rock relief below them
    smooth = blur(elev, .9)
    height = (elev + (smooth - elev) * .8 * cover) * m["land"] / 6371.0
    normal = height_to_normal(downsample(height, 2), 12.0)

    cloud_rgb, alpha = _clouds(w, h)
    night = _night(g, m)
    # data, not color, so no sRGB curve: 1 open water, about 80 / 255 sea ice, 0 land and ice sheets
    water = polar_lowpass((1 - solid) * (1 + (80 / 255 - 1) * pack))
    clouds = to_uint8(polar_lowpass(cloud_rgb), polar_lowpass(alpha))
    # steps of 4 (color) and 2 (alpha) levels are invisible and make the file a quarter smaller
    clouds[..., :3] = clouds[..., :3] // 4 * 4 + 3
    clouds[..., 3] = clouds[..., 3] // 2 * 2
    return {
        "textures/earth_albedo.png": to_uint8(polar_lowpass(color)),
        "textures/earth_clouds.png": clouds,
        "textures/earth_night.png": to_uint8(night),
        "textures/earth_normal.png": normal,
        "textures/earth_spec.png": (np.clip(water, 0, 1) * 255 + .5).astype(np.uint8),
    }
