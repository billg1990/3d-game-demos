"""The plant atlas: every leaf, blade and petal is a painted "ribbon" (centre line + width).

Drawn at 3x with numpy, reduced, then given two treatments that decide how it looks in a game:
  * the colour of transparent texels is filled from the nearest leaf (no fringes in mip maps);
  * the alpha edge is lopsided: hard inside, a soft ramp of a few texels outside. At full size the
    0.5 contour is the painted outline; in smaller mips the ramp makes up for what averaging eats.
    Blades of 14 texels survive without it; thin stems (cattail) need it.
"""

import io

import numpy as np
from PIL import Image
from scipy import ndimage

SIZE = 1024
SS = 3
PAD = 4                     # texels between the drawing and the edge of its region
RAMP = 2.6                  # texels, width of the soft outside ramp of the alpha channel

# name: (x, y, w, h) in texels, origin top left. Tiles named in LYING hold plants drawn with the root at the left.
TILES = {
    "bush_a0": (0, 0, 272, 272), "bush_a1": (272, 0, 272, 272),
    "bush_b0": (544, 0, 240, 272), "bush_b1": (784, 0, 240, 272),
    "grass_a0": (0, 272, 256, 192), "grass_a1": (256, 272, 256, 192), "grass_a2": (512, 272, 256, 192),
    "daisy": (768, 272, 96, 96), "daisy_b": (864, 272, 96, 96),
    "butter": (768, 368, 96, 96), "butter_b": (864, 368, 96, 96),
    "grass_b0": (0, 464, 224, 336), "grass_b1": (224, 464, 224, 336),
    "herb0": (448, 464, 160, 168), "herb1": (448, 632, 160, 168),
    "reeds": (608, 464, 416, 336),
    "fern": (0, 800, 512, 184),
    "cattail": (512, 800, 512, 48), "reed_leaf": (512, 848, 512, 48),
    "blade0": (512, 896, 256, 32), "blade1": (768, 896, 256, 32),
    "stem": (512, 928, 256, 32), "bark": (768, 928, 256, 32),
}
OPAQUE = {"reed_leaf", "blade0", "blade1", "stem", "bark"}        # solid strips for geometry blades and stems
LYING = {"fern", "cattail", "reed_leaf", "blade0", "blade1", "stem", "bark"}


def rgb(text):
    return np.array([int(text[i:i + 2], 16) for i in (1, 3, 5)]) / 255.0


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def to_linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055)


class Tile:
    """One region of the atlas. Coordinates are final texels; storage is SS times finer."""

    def __init__(self, name):
        _, _, self.w, self.h = TILES[name]
        self.rgb = np.zeros((self.h * SS, self.w * SS, 3))
        self.cov = np.zeros((self.h * SS, self.w * SS), bool)

    def ribbon(self, line, width, base, tip=None, rib=0.10, fold=0.05, edge=0.14, shadow=0.28, soft=5.0,
               tip_from=0.0, grain=0.0):
        """line: (n, 2) texels; width: n half widths. Paints over what is there and shades it softly."""
        line, width = np.asarray(line, float), np.broadcast_to(np.asarray(width, float), len(line))
        tip = base if tip is None else tip
        reach = width.max() + soft + 1
        x0, y0 = np.floor((line.min(0) - reach) * SS).astype(int)
        x1, y1 = np.ceil((line.max(0) + reach) * SS).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, self.w * SS), min(y1, self.h * SS)
        if x1 <= x0 or y1 <= y0:
            return
        y, x = np.mgrid[y0:y1, x0:x1]
        p = np.stack([(x + 0.5) / SS, (y + 0.5) / SS], -1)
        best = np.full(p.shape[:2], 1e9)
        t, side, half = np.zeros_like(best), np.zeros_like(best), np.zeros_like(best)
        n = len(line) - 1
        for i in range(n):
            a, d = line[i], line[i + 1] - line[i]
            k = np.clip(((p - a) @ d) / max(d @ d, 1e-9), 0, 1)
            off = p - (a + k[..., None] * d)
            w = lerp(width[i], width[i + 1], k)
            dist = np.hypot(off[..., 0], off[..., 1])
            rank = dist - w
            hit = rank < best
            best[hit] = rank[hit]
            t[hit] = ((i + k) / n)[hit]
            half[hit] = w[hit]
            side[hit] = ((d[0] * off[..., 1] - d[1] * off[..., 0]) / max(np.hypot(*d), 1e-9))[hit]
        inside = best < 0
        view = self.rgb[y0:y1, x0:x1]
        near = np.clip(1 - np.maximum(best, 0) / soft, 0, 1) ** 1.5
        view *= (1 - shadow * near * ~inside)[..., None]                          # contact shade on leaves below
        s = np.clip(side / np.maximum(half, 1e-6), -1, 1)
        color = lerp(np.asarray(base), np.asarray(tip), smoothstep(tip_from, 1, t)[..., None])
        tone = 1 + rib * np.exp(-(s / 0.16) ** 2) - edge * np.abs(s) ** 3 + fold * np.sign(s)
        if grain:
            tone = tone + grain * np.sin(s * 9 + 2 * np.sin(t * 7))
        view[inside] = np.clip(color * tone[..., None], 0, 1)[inside]
        self.cov[y0:y1, x0:x1] |= inside

    def fill(self, image):
        self.rgb[:] = image
        self.cov[:] = True

    def finish(self, opaque):
        """-> (h, w, 4) floats at final resolution."""
        if opaque:
            col = self.rgb.reshape(self.h, SS, self.w, SS, 3).mean((1, 3))
            return np.dstack([col, np.ones((self.h, self.w))])
        cov = self.cov.copy()                                      # keep PAD texels free on every side
        cov[:PAD * SS], cov[-PAD * SS:], cov[:, :PAD * SS], cov[:, -PAD * SS:] = False, False, False, False
        outside, near = ndimage.distance_transform_edt(~cov, return_indices=True)
        inside = ndimage.distance_transform_edt(cov)
        filled = self.rgb[near[0], near[1]]
        blurred = np.dstack([ndimage.gaussian_filter(filled[..., k], 4 * SS, mode="nearest") for k in range(3)])
        far = smoothstep(2 * SS, 9 * SS, outside)[..., None]
        filled = lerp(filled, blurred, far)                        # smooth filling also compresses well
        sd = np.where(cov, inside - 0.5, 0.5 - outside) / SS
        a = np.where(sd > 0, 0.5 + sd * 0.75, 0.5 * np.clip(1 + sd / RAMP, 0, 1))
        small = np.dstack([filled, np.clip(a, 0, 1)]).reshape(self.h, SS, self.w, SS, 4).mean((1, 3))
        return small


def curve(start, angle, length, bend, n=9):
    """Texel polyline; angle in degrees, 0 = right, 90 = up; bend = total turn in degrees (more towards the tip)."""
    t = np.linspace(0, 1, n)
    a = np.radians(angle + bend * t**1.4)
    step = np.stack([np.cos(a), -np.sin(a)], 1) * length / (n - 1)
    return np.asarray(start, float) + np.vstack([[0, 0], np.cumsum((step[1:] + step[:-1]) / 2, 0)])


def fitted(tile, start, angle, length, bend, n, margin):
    """The same curve, shortened until it stays clear of the sides and the top of the tile."""
    while True:
        line = curve(start, angle, length, bend, n)
        if line[:, 0].min() > margin and line[:, 0].max() < tile.w - margin and line[:, 1].min() > margin:
            return line
        length *= 0.96


def leaf_width(n, half, belly=0.42, blunt=0.75):
    """Half width along a leaf: pointed oval with its belly at `belly`."""
    t = np.linspace(0, 1, n)
    k = np.where(t < belly, t / belly, (1 - t) / (1 - belly))
    return half * np.sin(np.clip(k, 0, 1) * np.pi / 2) ** blunt


def jitter(rng, color, amount=0.06):
    """Vary brightness, and a little the balance between yellow and blue."""
    k = 1 + rng.normal(0, amount)
    warm = rng.normal(0, amount * 0.5)
    return np.clip(color * k * np.array([1 + warm, 1.0, 1 - warm]), 0, 1)


# --------------------------------------------------------------- bushes


def leaf(tile, rng, foot, angle, length, half, base, tip, belly=0.42, **kw):
    bend = rng.uniform(-28, 28)
    tile.ribbon(curve(foot, angle, length, bend), leaf_width(9, half, belly), base, tip, **kw)


def spray(name, seed, greens, leaf_len, leaf_half, twigs, per_twig, fill, berries=0):
    """A bough seen from outside: twigs fan out from the bottom centre, dark leaves behind, light ones in front."""
    rng = np.random.default_rng(seed)
    tile = Tile(name)
    w, h = tile.w, tile.h
    dark, mid, light = (rgb(g) for g in greens)
    wood = rgb("#5a4634")
    spots = []
    for k in range(twigs):
        f = (k + 0.5) / twigs * 2 - 1
        line = curve((w * 0.5 + f * 10, h * 0.86), 90 - f * 92 + rng.uniform(-6, 6), h * (0.74 - 0.30 * abs(f)), rng.uniform(-14, 14) - f * 4)
        tile.ribbon(line, np.linspace(4.0, 1.6, 9), wood, wood * 0.9, soft=1)
        for i in range(per_twig):
            t = 0.10 + 0.90 * (i + rng.uniform(0.2, 0.8)) / per_twig
            j = min(int(t * 8), 7)
            p = lerp(line[j], line[j + 1], t * 8 - j)
            d = line[j + 1] - line[j]
            heading = np.degrees(np.arctan2(-d[1], d[0]))
            sidewise = (1 if i % 2 else -1) * rng.uniform(28, 72) * (1.15 - 0.75 * t)
            spots.append((t, p, heading + sidewise))
        spots.append((1.0, line[-1], np.degrees(np.arctan2(line[-2][1] - line[-1][1], line[-1][0] - line[-2][0]))))
    for k in range(fill):                                         # leaves of the twigs behind: closes the middle
        a, d = k * 2.4 + rng.uniform(-0.3, 0.3), np.sqrt((k + 0.5) / fill)
        p = np.array([w * (0.5 + 0.30 * d * np.cos(a)), h * (0.56 + 0.27 * d * np.sin(a))])
        leaf(tile, rng, p, np.degrees(-a) + rng.uniform(-40, 40), leaf_len * 0.95, leaf_half, jitter(rng, dark * 0.92), jitter(rng, lerp(dark, mid, 0.35)), rib=0.12)
    layers = [(0.80, dark, lerp(dark, mid, 0.4)), (1.0, lerp(dark, mid, 0.8), mid), (1.0, mid, light)]
    order = rng.permutation(len(spots))
    for layer, (scale, base, tip) in enumerate(layers):
        for i in order[layer::3]:
            t, p, a = spots[i]
            s = scale * rng.uniform(0.85, 1.15) * lerp(1.05, 0.88, t)
            p = p + rng.normal(0, 5, 2)
            reach = p + np.array([np.cos(np.radians(a)), -np.sin(np.radians(a))]) * leaf_len * s
            margin = PAD + leaf_half + 1                           # turn leaves that would be cut by the tile edge
            if not (margin < reach[0] < w - margin and margin < reach[1] < h - margin):
                s *= 0.72
                a = lerp(a, np.degrees(np.arctan2(p[1] - h * 0.5, w * 0.5 - p[0])), 0.45)
            leaf(tile, rng, p, a, leaf_len * s, leaf_half * s, jitter(rng, base), jitter(rng, tip), rib=0.16, fold=0.055)
    red, shine = rgb("#b3301f"), rgb("#e88a6a")
    for _ in range(berries):
        c = np.array([w * rng.uniform(0.24, 0.76), h * rng.uniform(0.16, 0.66)])
        for _ in range(rng.integers(3, 6)):
            q = c + rng.normal(0, 8.5, 2)
            tile.ribbon([q, q + 0.1], 6.6, jitter(rng, red, 0.08), rib=0, fold=0, edge=0.45, shadow=0.45, soft=4)
            tile.ribbon([q + (-1.8, -2.0), q + (-1.7, -2.0)], 1.7, shine, rib=0, fold=0, edge=0, shadow=0)
    return tile


# --------------------------------------------------------------- grasses

BASE, MID, SUN, DRY = rgb("#567f31"), rgb("#608939"), rgb("#749b46"), rgb("#a8a24e")


def blade(tile, rng, foot, angle, length, half, bend, base, tip, **kw):
    t = np.linspace(0, 1, 11)
    width = half * (1 - t**2.2) ** 0.85 * lerp(0.30, 1.0, smoothstep(0, 0.16, t)) + 0.25
    tile.ribbon(fitted(tile, foot, angle, length, bend, 11, PAD + 2), width, base, tip, rib=0.10, fold=0.05, edge=0.10,
                shadow=0.20, soft=6, **kw)


def grass(name, seed, count, half, low, high, lean, heads=0):
    rng = np.random.default_rng(seed)
    tile = Tile(name)
    w, h = tile.w, tile.h
    xs = (np.arange(count) + rng.uniform(0.15, 0.85, count)) / count * 2 - 1
    order = rng.permutation(count)
    stalk, seedc = rgb("#7f9446"), rgb("#9f9b5c")
    head_at = set(order[count // 4: count // 4 + heads].tolist())
    for rank, i in enumerate(order):
        front = rank / max(count - 1, 1)
        f = xs[i]
        foot = (w * 0.5 + f * w * 0.17, h * (1 - rng.uniform(0.10, 0.25)))      # narrow and ragged: a common foot line shows as a cut
        length = h * (rng.uniform(low, high) * (1 - 0.15 * f * f) - 0.06)
        angle = 90 - f * lean + rng.uniform(-6, 6)
        bend = -np.sign(f + rng.normal(0, 0.25)) * rng.uniform(8, 46)
        if i in head_at:
            line = fitted(tile, foot, 90 - f * lean * 0.6, h * rng.uniform(0.62, 0.84), bend * 0.55, 13, PAD + 15)
            tile.ribbon(line, np.linspace(3.4, 2.4, 13), BASE, stalk, soft=3)
            for k in range(13):                                    # plume: short grains, alternate sides, thin at the end
                u = 8.6 + 3.4 * k / 12
                j = min(int(u), 11)
                p = lerp(line[j], line[j + 1], u - j)
                d = line[j + 1] - line[j]
                a = np.degrees(np.arctan2(-d[1], d[0])) + (17 if k % 2 else -17)
                leaf(tile, rng, p, a, 23 - k, 4.3 - 0.13 * k, jitter(rng, seedc * 0.86), jitter(rng, seedc * 1.08), soft=2.5, shadow=0.2)
            continue
        base = jitter(rng, lerp(BASE * 0.86, MID, front), 0.05)
        tip = jitter(rng, lerp(MID, SUN, front), 0.06)
        if rng.random() < 0.14:
            tip = jitter(rng, lerp(SUN, DRY, 0.75), 0.05)
        blade(tile, rng, foot, angle, length, half * rng.uniform(0.85, 1.2), bend, base, tip, tip_from=0.25)
    return tile


def strip(name, seed, stops, streak=0.05, rib=0.10):
    """Opaque strip, root at the left, tip at the right; lengthwise streaks."""
    rng = np.random.default_rng(seed)
    tile = Tile(name)
    H, W = tile.cov.shape
    u = (np.arange(W) + 0.5) / W
    v = np.abs((np.arange(H) + 0.5) / H * 2 - 1)
    color = np.stack([np.interp(u, [s[0] for s in stops], [rgb(s[1])[k] for s in stops]) for k in range(3)], -1)
    lines = ndimage.gaussian_filter(rng.normal(size=(H, W)), (2.0, 70), mode="wrap")
    tone = 1 + streak * lines / lines.std() + (rib * np.exp(-(v / 0.14) ** 2) - 0.08 * v**2)[:, None]
    tile.fill(np.clip(color[None] * tone[..., None], 0, 1))
    return tile


# --------------------------------------------------------------- fern, flowers, reeds


def fern(name, seed):
    rng = np.random.default_rng(seed)
    tile = Tile(name)
    w, h = tile.w, tile.h
    rib_line = np.stack([np.linspace(2, w - 26, 40), h / 2 + 3 * np.sin(np.linspace(0, 3, 40))], 1)
    dark, mid, light = rgb("#356a2c"), rgb("#4c8a3a"), rgb("#79ab49")
    pairs = 23
    for k in range(pairs):                                        # root to tip, so outer pinnae overlap inner ones
        t = 0.07 + 0.91 * (k / (pairs - 1)) ** 0.93
        j = min(int(t * 39), 38)
        p = lerp(rib_line[j], rib_line[j + 1], t * 39 - j)
        env = np.sin(np.clip((t - 0.02) / 0.98, 0, 1) ** 0.62 * np.pi) ** 0.8 * 0.97 + 0.05   # broad near the root
        for side in (1, -1):
            length = (h / 2 - PAD - 2) * env * rng.uniform(0.94, 1.03) + 6
            angle = side * lerp(76, 38, t**1.5) + rng.uniform(-3, 3)
            base, tip = jitter(rng, lerp(dark, mid, 0.45 + 0.4 * t), 0.05), jitter(rng, lerp(mid, light, 0.35 + 0.6 * t), 0.05)
            line = curve(p, angle, length, -side * 16, 9)
            half = lerp(10.8, 5.6, t)
            tile.ribbon(line, leaf_width(9, half, 0.30, 0.6), base, tip, rib=0.16, fold=0.05 * side, shadow=0.30, soft=4)
    tile.ribbon(rib_line, np.linspace(4.6, 1.8, 40), rgb("#6d7f3c"), rgb("#8fb052"), rib=0.12, soft=3, shadow=0.25)
    return tile


def head(name, seed, petals, petal, inner, disc, half, reach=41, layers=1):
    """Flower seen from above."""
    rng = np.random.default_rng(seed)
    tile = Tile(name)
    c = np.array([tile.w / 2, tile.h / 2])
    for layer in range(layers):
        for k in range(petals):
            a = (k + 0.5 * layer + rng.uniform(-0.12, 0.12)) / petals * 360
            line = curve(c, a, reach * rng.uniform(0.92, 1.0) * (1 - 0.18 * layer), rng.uniform(-8, 8))
            tile.ribbon(line, leaf_width(9, half, 0.66, 0.55), jitter(rng, inner, 0.02), jitter(rng, petal, 0.02),
                        rib=-0.05, fold=0.02, edge=0.10, shadow=0.16, soft=4)
    r = 11 if petals > 6 else 8.5
    tile.ribbon([c, c + 0.1], r, disc, rib=0, fold=0, edge=0.25, shadow=0.25, soft=4)
    for _ in range(16):
        q = c + rng.normal(0, r * 0.42, 2)
        tile.ribbon([q, q + 0.1], 1.5, np.clip(disc * rng.uniform(0.85, 1.22), 0, 1), rib=0, fold=0, edge=0, shadow=0)
    return tile


def herb(name, seed):
    """Low leaves around the flower stems: broad, fresh green, blends into the grass."""
    rng = np.random.default_rng(seed)
    tile = Tile(name)
    w, h = tile.w, tile.h
    for k in rng.permutation(9):
        f = (k + 0.5) / 9 * 2 - 1
        n = rng.uniform(0.62, 0.9) * h * (1 - 0.15 * abs(f))
        line = fitted(tile, (w / 2 + f * 20, h * (1 - rng.uniform(0.04, 0.16))), 90 - f * 48, n, -f * 38, 11, PAD + 5)
        c = jitter(rng, lerp(BASE * 0.92, MID, rng.random()), 0.05)
        tile.ribbon(line, 1.5 + leaf_width(11, 9.5, 0.55, 0.9), c, jitter(rng, lerp(MID, SUN, 0.6), 0.05), rib=0.14)
    return tile


def cattail(name):
    tile = Tile(name)
    w, h = tile.w, tile.h
    mid = h / 2
    tile.ribbon([(0, mid), (w - 14, mid)], [4.6, 2.6], rgb("#6f8a42"), rgb("#94984f"), soft=2)
    x0, x1 = w * 0.84, w * 0.945
    body = np.stack([np.linspace(x0, x1, 9), np.full(9, mid)], 1)
    tile.ribbon(body, [8.5, 10, 10.5, 10.5, 10.5, 10.5, 10.5, 10, 8.5], rgb("#573a25"), rgb("#664429"), rib=0.30, edge=0.35, fold=0, soft=3)
    return tile


def reeds(name, seed):
    """A fan of reed leaves for the crossed cards in the middle of a clump."""
    rng = np.random.default_rng(seed)
    tile = Tile(name)
    w, h = tile.w, tile.h
    count = 17
    shade, mid, sun = rgb("#5d7a38"), rgb("#7f9a4a"), rgb("#a3ac5c")
    for rank, i in enumerate(rng.permutation(count)):
        f = (i + 0.5) / count * 2 - 1
        front = rank / (count - 1)
        line = curve((w / 2 + f * w * 0.20, h + 2), 90 - f * 17 + rng.uniform(-3, 3), h * rng.uniform(0.66, 0.97) * (1 - 0.12 * f * f),
                     -np.sign(f) * rng.uniform(2, 30), 13)
        t = np.linspace(0, 1, 13)
        tile.ribbon(line, 6.4 * rng.uniform(0.85, 1.15) * (1 - t**3) ** 0.9 + 0.3, jitter(rng, lerp(shade, mid, front * 0.7), 0.05),
                    jitter(rng, lerp(mid, sun, front), 0.05), rib=0.10, tip_from=0.3, soft=5)
    return tile


# --------------------------------------------------------------- the whole sheet


def draw():
    white, gold = rgb("#e9e6da"), rgb("#e2b52c")
    a_greens, b_greens = ("#386424", "#578a33", "#7dac45"), ("#294f2b", "#3f6f38", "#6a9650")
    tiles = {
        "bush_a0": spray("bush_a0", 101, a_greens, 58, 18.5, 5, 8, 16), "bush_a1": spray("bush_a1", 102, a_greens, 55, 18, 5, 9, 16),
        "bush_b0": spray("bush_b0", 111, b_greens, 42, 12.5, 6, 10, 26), "bush_b1": spray("bush_b1", 112, b_greens, 42, 12.5, 6, 10, 24, berries=6),
        "grass_a0": grass("grass_a0", 201, 13, 7.2, 0.62, 1.12, 47), "grass_a1": grass("grass_a1", 202, 12, 7.6, 0.58, 1.12, 52),
        "grass_a2": grass("grass_a2", 203, 14, 6.8, 0.60, 1.10, 44),
        "grass_b0": grass("grass_b0", 211, 12, 6.2, 0.45, 0.80, 28, heads=2), "grass_b1": grass("grass_b1", 212, 12, 6.4, 0.45, 0.82, 31, heads=3),
        "daisy": head("daisy", 301, 11, white, rgb("#cfcfae"), gold, 7.6), "daisy_b": head("daisy_b", 302, 9, white, rgb("#cfcfae"), gold, 9.0),
        "butter": head("butter", 303, 5, rgb("#e6c33a"), rgb("#c99a22"), rgb("#a9852a"), 16),
        "butter_b": head("butter_b", 304, 6, rgb("#e6c945"), rgb("#c99a22"), rgb("#a9852a"), 14),
        "herb0": herb("herb0", 311), "herb1": herb("herb1", 312),
        "fern": fern("fern", 401), "reeds": reeds("reeds", 501), "cattail": cattail("cattail"),
        "reed_leaf": strip("reed_leaf", 502, [(0, "#5d7a38"), (0.35, "#7f9a4a"), (0.8, "#95a452"), (1, "#aba75c")]),
        "blade0": strip("blade0", 221, [(0, "#517a2f"), (0.4, "#5f8a35"), (1, "#7da542")]),
        "blade1": strip("blade1", 222, [(0, "#54792f"), (0.4, "#66893a"), (1, "#9aa64a")]),
        "stem": strip("stem", 321, [(0, "#54792f"), (1, "#7d9a48")]),
        "bark": strip("bark", 121, [(0, "#4b3a2b"), (1, "#6a523c")], streak=0.09, rib=0.04),
    }
    sheet = np.zeros((SIZE, SIZE, 4))
    sheet[..., :3] = rgb("#567f31")
    for name, tile in tiles.items():
        x, y, w, h = TILES[name]
        sheet[y:y + h, x:x + w] = tile.finish(name in OPAQUE)
    sheet[..., :3] = np.clip(sheet[..., :3], 40 / 255, 235 / 255)
    return thrift(sheet)


def thrift(sheet):
    """Coarser steps that nobody can see (colour +-1.5/255, alpha in 17 steps) halve the PNG."""
    alpha = np.rint(sheet[..., 3] * 17) * 15
    step = np.where(alpha == 0, 8, 3)[..., None]
    color = np.clip(np.rint(sheet[..., :3] * 255 / step) * step, 40, 235)
    return np.dstack([color, alpha]).astype(np.uint8)


def png_bytes(sheet):
    out = io.BytesIO()
    Image.fromarray(sheet, "RGBA").save(out, "PNG", optimize=True)
    return out.getvalue()


def tile_uv(name, s, t):
    """s across (0..1), t from root (0) to tip (1) -> glTF texture coordinates (v down), half a texel inside."""
    x, y, w, h = TILES[name]
    s, t = np.asarray(s, float), np.asarray(t, float)
    if name in LYING:
        u, v = x + 0.5 + t * (w - 1), y + 0.5 + s * (h - 1)
    else:
        u, v = x + 0.5 + s * (w - 1), y + 0.5 + (1 - t) * (h - 1)
    return np.stack([u, v], -1) / SIZE


def coverage_by_mip(sheet):
    """Share of texels with alpha >= 0.5 for each mip level, per cut-out tile."""
    rows = {}
    alpha = sheet[..., 3].astype(float) / 255
    for name, (x, y, w, h) in TILES.items():
        if name in OPAQUE:
            continue
        a = alpha[y:y + h, x:x + w]
        row = []
        for f in (1, 2, 4, 8, 16):
            hh, ww = h // f * f, w // f * f
            row.append(float((a[:hh, :ww].reshape(hh // f, f, ww // f, f).mean((1, 3)) >= 0.5).mean()))
        rows[name] = row
    return rows
