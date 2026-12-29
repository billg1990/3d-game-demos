"""Bark (tileable, height first) and foliage atlases (alpha cut-out), drawn in numpy.

Bark tiles cover 1 m x 2 m at 512 x 1024 px. Foliage atlases are 1024 px; leaves are
painted one by one, back to front, at 2x and then reduced. The right edge of each atlas
holds an opaque strip of bark, so that LOD1 needs one material (one draw call) only.
"""

import io

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import cKDTree

from .mesh import lerp, smoothstep

BARK_W, BARK_H = 512, 1024
BARK_TILE = (1.0, 2.0)          # metres


def rgb(text):
    return np.array([int(text[i:i + 2], 16) for i in (1, 3, 5)]) / 255.0


# --------------------------------------------------------------- tileable noise


def noise(seed, fx, fy, octaves=4, gain=0.5, shape=(BARK_H, BARK_W)):
    """Periodic noise in about -1..1: white noise band-passed in the Fourier domain.

    fx, fy = features per tile across and down (different values stretch the grain).
    """
    rng = np.random.default_rng(seed)
    ky = np.fft.fftfreq(shape[0]) * shape[0]
    kx = np.fft.rfftfreq(shape[1]) * shape[1]
    total = np.zeros(shape)
    for o in range(octaves):
        white = np.fft.rfft2(rng.normal(size=shape))
        r = np.hypot(kx[None, :] / (fx * 2**o), ky[:, None] / (fy * 2**o))
        band = np.fft.irfft2(white * np.exp(-((r - 1.0) ** 2) / 0.18) * (r > 0), s=shape)
        total += band / band.std() * gain**o
    return np.clip(total / total.std() / 2.5, -1.3, 1.3)


def warped_cells(seed, nx, ny, warp_x, warp_y):
    """Stretched periodic Voronoi: distance to 1st/2nd nearest seed and the cell id."""
    rng = np.random.default_rng(seed)
    gy, gx = np.mgrid[0:ny, 0:nx]
    pts = np.stack([(gx + 0.5 * (gy % 2) + rng.uniform(0.1, 0.9, gx.shape)) % nx,
                    (gy + rng.uniform(0.05, 0.95, gy.shape)) % ny], -1).reshape(-1, 2)
    y, x = np.mgrid[0:BARK_H, 0:BARK_W]
    q = np.stack([((x + 0.5) / BARK_W * nx + warp_x) % nx, ((y + 0.5) / BARK_H * ny + warp_y) % ny], -1)
    dist, index = cKDTree(pts, boxsize=[nx, ny]).query(q.reshape(-1, 2), k=2)
    dist, index = dist.reshape(BARK_H, BARK_W, 2), index.reshape(BARK_H, BARK_W, 2)
    return dist[..., 0], dist[..., 1], index[..., 0], len(pts)


def normal_map(height_m, strength=1.0):
    """Tangent-space normal map, OpenGL convention, from a height field in metres."""
    px = BARK_TILE[0] / BARK_W
    dx = (np.roll(height_m, -1, 1) - np.roll(height_m, 1, 1)) / (2 * px) * strength
    dy = (np.roll(height_m, -1, 0) - np.roll(height_m, 1, 0)) / (2 * px) * strength
    n = np.stack([-dx, dy, np.ones_like(dx)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * 0.5 + 0.5


def blur(img, sigma):
    return ndimage.gaussian_filter(img, sigma, mode="wrap")


def ramp(t, stops):
    t = np.clip(t, 0, 1)
    xs = [s[0] for s in stops]
    cols = np.array([rgb(s[1]) for s in stops])
    return np.stack([np.interp(t, xs, cols[:, k]) for k in range(3)], -1)


def bark_oak():
    wx = noise(11, 3, 3, 2, 0.4) * 0.55 + noise(20, 10, 12, 2, 0.6) * 0.13
    wy = noise(12, 4, 3, 2) * 0.30 + noise(21, 12, 10, 2, 0.6) * 0.05
    f1, f2, cell, count = warped_cells(13, 13, 6, wx, wy)
    edge = f2 - f1
    ridge = smoothstep(0.0, 0.40, edge)                            # long ridges, deep furrows between them
    f1b, f2b, chip, chips = warped_cells(14, 24, 30, wx * 1.8 + noise(19, 9, 9, 2) * 0.25, wy * 5)
    crack = smoothstep(0.02, 0.24, f2b - f1b)                      # ridges break up into blocky chips
    rng = np.random.default_rng(17)
    level = blur(rng.uniform(-1, 1, chips)[chip], 1.2)
    grain = noise(15, 46, 12, 3, 0.7)
    lump = noise(16, 5, 4, 4, 0.6)
    top = ridge * (0.62 + 0.26 * crack + 0.13 * level)
    height = blur(top + grain * 0.05 + lump * 0.08, 0.7)
    tone = blur(rng.uniform(-1, 1, count)[cell], 4)
    t = 0.08 + 0.66 * top + 0.09 * grain * (0.4 + 0.6 * ridge) + 0.10 * lump + 0.06 * tone
    color = ramp(t, [(0, "#3a2c21"), (0.22, "#4e3c2d"), (0.50, "#715a45"), (0.70, "#8c765f"), (1, "#a8967c")])
    moss = smoothstep(0.35, 0.95, noise(18, 3, 2, 4, 0.6)) * (0.35 + 0.65 * ridge)
    color = lerp(color, color.mean(-1, keepdims=True) * rgb("#7f8f4c") * 2.3, moss[..., None] * 0.35)
    return color, normal_map(height * 0.022)


def bark_pine():
    wx = noise(31, 4, 5, 4, 0.55) * 0.45
    wy = noise(32, 4, 5, 4, 0.55) * 0.50
    f1, f2, cell, count = warped_cells(33, 8, 8, wx, wy)
    edge = f2 - f1
    plate = smoothstep(0.03, 0.26, edge)
    rng = np.random.default_rng(34)
    lift = rng.uniform(0.75, 1.0, count)[cell]
    layers = noise(35, 7, 13, 4, 0.55)
    # bark flakes: quantise a smooth field so that the plates look like stacked scales
    steps = layers * 2.6 + rng.uniform(0, 1, count)[cell]
    flake = np.floor(steps) + smoothstep(0.0, 0.35, steps - np.floor(steps))
    flake = (flake - flake.mean()) / 5.0
    grain = noise(36, 40, 14, 3, 0.6)
    height = blur(plate * lift * 0.75 + plate * flake * 0.28 + grain * 0.03, 0.8)
    t = 0.05 + plate * (0.32 + 0.30 * lift) + plate * flake * 0.26 + 0.05 * grain
    color = ramp(t, [(0, "#3b2a20"), (0.25, "#573c2c"), (0.55, "#7a533b"), (0.8, "#966b4d"), (1, "#b08a68")])
    grey = smoothstep(0.1, 1.0, noise(37, 3, 4, 3)) * plate
    color = lerp(color, rgb("#8f8072") * (0.55 + 0.75 * t[..., None]), grey[..., None] * 0.45)
    return color, normal_map(height * 0.020)


def bark_birch():
    rng = np.random.default_rng(51)
    y, x = np.mgrid[0:BARK_H, 0:BARK_W].astype(float)
    soft = noise(52, 3, 5, 4, 0.55)
    bands = noise(53, 1.5, 26, 3, 0.6)
    color = ramp(0.55 + 0.30 * soft + 0.12 * bands, [(0, "#bcae98"), (0.35, "#cfc6b4"), (0.65, "#dcd9cc"), (1, "#e8e6dc")])
    warm = smoothstep(0.25, 1.0, noise(54, 2, 4, 4, 0.6))
    color = lerp(color, rgb("#cbaa84"), warm[..., None] * 0.55)
    height = 0.25 * soft + 0.10 * bands
    ragged = noise(55, 30, 40, 3, 0.7)
    dark = np.zeros((BARK_H, BARK_W))

    def dash(cx, cy, half_len, half_thick, strength):
        dx = np.abs((x - cx + BARK_W / 2) % BARK_W - BARK_W / 2)
        dy = (y - cy + BARK_H / 2) % BARK_H - BARK_H / 2
        dy = dy + 0.06 * dx * np.sin(cx)                          # slight tilt
        d = np.hypot(dx / half_len, dy / half_thick) + ragged * 0.28
        np.maximum(dark, smoothstep(1.05, 0.65, d) * strength, out=dark)

    for _ in range(120):                                          # lenticels: thin horizontal dashes
        dash(rng.uniform(0, BARK_W), rng.uniform(0, BARK_H), rng.uniform(7, 34), rng.uniform(1.8, 3.6), rng.uniform(0.45, 0.9))
    for _ in range(26):
        dash(rng.uniform(0, BARK_W), rng.uniform(0, BARK_H), rng.uniform(35, 90), rng.uniform(3.5, 7), rng.uniform(0.7, 1.0))
    scar = np.zeros_like(dark)
    for _ in range(7):                                            # dark chevrons where branches fell off
        cx, cy, w = rng.uniform(0, BARK_W), rng.uniform(0, BARK_H), rng.uniform(38, 66)
        dx = np.abs((x - cx + BARK_W / 2) % BARK_W - BARK_W / 2) / w
        dy = ((y - cy + BARK_H / 2) % BARK_H - BARK_H / 2) / w
        d = np.abs(dy - 0.55 * dx) * 3.2 + dx**2 * 0.9 + ragged * 0.30 + np.where(dy > 0.55 * dx, 0, 0.25)
        np.maximum(scar, smoothstep(0.95, 0.45, d), out=scar)
    dark = np.maximum(dark, scar)
    color = lerp(color, ramp(0.5 + 0.5 * ragged, [(0, "#2b2723"), (1, "#4a4038")]), dark[..., None])
    height = blur(height * 0.6 - dark * 0.45 + scar * 0.5 * ragged, 0.9)
    return color, normal_map(height * 0.008)


# ----------------------------------------------------------------- foliage canvas


class Canvas:
    """RGBA painting surface at 2x size (row 0 = top)."""

    def __init__(self, width, height, ss=2):
        self.ss, self.w, self.h = ss, width * ss, height * ss
        self.rgb = np.zeros((self.h, self.w, 3))
        self.a = np.zeros((self.h, self.w))

    def leaf(self, base, angle, length, half_width, outline, color, fold=0.10, vein=0.16, shadow=0.35):
        """One leaf from its stalk point `base` (px, y up from the bottom) along `angle`."""
        s = self.ss
        bx, by, L = base[0] * s, self.h - base[1] * s, length * s
        reach = L * 1.05 + 4
        x0, x1 = int(max(0, bx - reach)), int(min(self.w, bx + reach))
        y0, y1 = int(max(0, by - reach)), int(min(self.h, by + reach))
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
        dx, dy = (xx - bx) / L, -(yy - by) / L
        ca, sa = np.cos(angle), np.sin(angle)
        t, side = dx * ca + dy * sa, -dx * sa + dy * ca
        side = side - 0.10 * np.sin(np.pi * np.clip(t, 0, 1)) * np.sign(np.sin(base[0] * 12.9))  # slight curl
        w = outline(np.clip(t, 0, 1)) * half_width
        over = np.maximum(np.maximum(-t, t - 1), 0)
        gap = np.abs(side) - w
        dist = np.where((over == 0) & (gap < 0), -gap, -np.hypot(np.maximum(gap, 0), over)) * L
        mask = np.clip(dist + 0.5, 0, 1)
        # soft contact shadow on what is already painted
        soft = np.clip(1 + dist / (0.10 * L), 0, 1) * shadow
        region = (slice(y0, y1), slice(x0, x1))
        self.rgb[region] *= (1 - soft * (1 - mask))[..., None]
        shade = 1 + fold * np.sign(side) + 0.16 * (t - 0.45)
        mid = np.exp(-(side / 0.020) ** 2) * (t < 0.94)
        ribs = np.exp(-(((np.abs(side) * 0.75 - t) * 5.5 % 1.0) - 0.5) ** 2 / 0.012) * (np.abs(side) < w * 0.85)
        rim = np.clip(1 - dist / (0.05 * L), 0, 1)
        shade = shade + vein * mid + vein * 0.32 * ribs + 0.07 * rim
        paint = np.clip(color * shade[..., None], 0, 1)
        self.rgb[region] = lerp(self.rgb[region], paint, mask[..., None])
        self.a[region] = np.maximum(self.a[region], mask)

    def stroke(self, points, widths, color):
        """Tapered polyline (twigs, needles): points in px, y up."""
        s = self.ss
        p = np.asarray(points, float) * s
        p[:, 1] = self.h - p[:, 1]
        w = np.asarray(widths, float) * s * 0.5
        d = np.gradient(p, axis=0)
        nrm = np.stack([-d[:, 1], d[:, 0]], 1) / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
        poly = np.vstack([p + nrm * w[:, None], (p - nrm * w[:, None])[::-1]])
        lo = np.floor(poly.min(0) - 2).astype(int).clip(0)
        hi = np.ceil(poly.max(0) + 2).astype(int)
        hi = np.minimum(hi, [self.w, self.h])
        if (hi <= lo).any():
            return
        img = Image.new("L", tuple(int(v) for v in (hi - lo) * 2), 0)
        ImageDraw.Draw(img).polygon([tuple(q) for q in ((poly - lo) * 2).tolist()], fill=255)
        mask = np.asarray(img, float).reshape(hi[1] - lo[1], 2, hi[0] - lo[0], 2).mean((1, 3)) / 255
        region = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
        self.rgb[region] = lerp(self.rgb[region], np.asarray(color, float), mask[..., None])
        self.a[region] = np.maximum(self.a[region], mask)

    def finish(self):
        s = self.ss
        shape = (self.h // s, s, self.w // s, s)
        a = self.a.reshape(shape).mean((1, 3))
        weight = self.a[..., None]
        color = (self.rgb * weight).reshape(*shape, 3).sum((1, 3)) / np.maximum(weight.reshape(*shape, 1).sum((1, 3)), 1e-6)
        return color, a


def pad_color(color, alpha, reach=20):
    """Spread leaf colour into the transparent area so that mip-maps do not fringe."""
    solid = alpha > 0.6
    dist, (iy, ix) = ndimage.distance_transform_edt(~solid, return_indices=True)
    spread = color[iy, ix]
    mean = color[solid].mean(0)
    k = smoothstep(reach * 0.5, reach, dist)[..., None]
    return np.where(solid[..., None], color, lerp(spread, mean, k))


# ----------------------------------------------------------------- broadleaf sprays


def oak_outline(t):
    body = np.sin(np.pi * np.clip(t, 0, 1) ** 1.25) ** 0.62
    return body * (1 + 0.20 * np.cos(2 * np.pi * (3.4 * t + 0.42))) * (0.72 + 0.42 * t)


def birch_outline(t):
    return np.clip(np.sin(np.pi * t ** 0.62), 0, 1) ** 0.95 * (1 + 0.05 * np.cos(2 * np.pi * 7 * t))


def leaf_color(rng, depth, palette):
    """depth 0 = deepest layer, 1 = top layer. palette = shade, base, sunlit, accent, accent odds."""
    shade, base, sun, accent, odds = palette
    t = np.clip(depth + rng.normal(0, 0.16), 0, 1)
    c = lerp(shade, base, t * 2) if t < 0.5 else lerp(base, sun, (t - 0.5) * 2)
    if rng.random() < odds:
        c = lerp(c, accent, rng.uniform(0.35, 0.8))
    return c * rng.uniform(0.94, 1.06)


def clump(size, rng, count, leaf, outline, half_width, palette, fill=0.40, ragged=0.10, stalk=None):
    """Leaves radiating from the middle of a tile: a rosette seen from outside the crown.

    Outer leaves are painted first and point outwards, so the rim is made of leaf tips.
    """
    canvas = Canvas(size, size)
    golden = np.pi * (3 - np.sqrt(5))
    lobes = rng.uniform(0, 2 * np.pi, 3)
    items = []
    for i in range(count):
        q = np.sqrt((i + 0.6) / count)
        a = i * golden + rng.normal(0, 0.25)
        edge = 1 + ragged * (np.sin(3 * a + lobes[0]) + 0.7 * np.sin(5 * a + lobes[1]) + 0.5 * np.sin(2 * a + lobes[2]))
        items.append((q, a, edge))
    items.sort(key=lambda it: -it[0])
    if stalk is not None:
        for k in range(7):
            a = k / 7 * 2 * np.pi + rng.normal(0, 0.2)
            tip = size / 2 + np.array([np.cos(a), np.sin(a)]) * size * fill * 0.85
            canvas.stroke(np.linspace([size / 2] * 2, tip, 5) + rng.normal(0, 3, (5, 2)), np.linspace(7, 2.5, 5), stalk)
    for q, a, edge in items:
        L = leaf * rng.uniform(0.82, 1.15)
        reach = max(q * fill * size * edge - L * 0.55, 0)
        base = size / 2 + np.array([np.cos(a), np.sin(a)]) * reach + rng.normal(0, 2, 2)
        angle = a + rng.normal(0, 0.45 + 0.9 * (1 - q) ** 2)
        limit = size / 2 - 7 - np.abs(base - size / 2)               # keep every tip inside the tile
        L = min(L, *(limit / np.maximum(np.abs([np.cos(angle), np.sin(angle)]), 0.2)))
        canvas.leaf(base, angle, L, half_width, outline, leaf_color(rng, 1.0 - 0.62 * q, palette))
    return canvas.finish()


def spray(size, rng, palette, outline, half_width, leaf, strands, spread, hang, bark, per_strand=9):
    """Twigs fanning out from the bottom (hang=False) or falling from the top edge."""
    canvas = Canvas(size, size)
    order = np.argsort(-np.abs(np.linspace(-1, 1, strands)), kind="stable")
    for rank, k in enumerate(order):
        f = np.linspace(-1, 1, strands)[k] if strands > 1 else 0.0
        start = np.array([size * (0.5 + f * (0.30 if hang else 0.05)), size * 0.03])
        angle = np.pi / 2 - f * spread + rng.normal(0, 0.05)
        length = size * rng.uniform(0.58, 0.90) * (1 - 0.18 * f * f)
        t = np.linspace(0, 1, 8)[:, None]
        path = start + np.array([np.cos(angle), np.sin(angle)]) * t * length
        path[:, 0] += np.sin(t[:, 0] * 2.5 + rng.uniform(0, 6)) * size * 0.03
        path[:, 0] = np.clip(path[:, 0], 14, size - 14)
        canvas.stroke(path, np.linspace(5, 2, 8), bark)
        for i in range(per_strand):
            q = (i + 0.8) / per_strand
            x = q * 7
            j = min(int(x), 6)
            p = lerp(path[j], path[j + 1], x - j)
            for sgn in (1, -1):
                L = leaf * rng.uniform(0.8, 1.15) * (1.05 - 0.25 * q)
                a = angle + sgn * rng.uniform(0.45, 1.35) * (1 - 0.35 * q)
                limit = size / 2 - 7 - np.abs(p - size / 2)
                L = min(L, *(np.maximum(limit, 0) / np.maximum(np.abs([np.cos(a), np.sin(a)]), 0.2)))
                if L > leaf * 0.35:
                    canvas.leaf(p, a, L, half_width, outline, leaf_color(rng, 0.25 + 0.6 * rank / strands, palette))
    color, a = canvas.finish()
    return (color[::-1], a[::-1]) if hang else (color, a)


# ----------------------------------------------------------------- atlas layout

# Rectangles as (u0, v0, u1, v1), v = 0 at the top of the image (glTF).
SIZE, CELL = 1024, 488
_q = CELL / SIZE
QUARTERS = {"a": (0, 0, _q, _q), "b": (_q, 0, 2 * _q, _q), "c": (0, _q, _q, 2 * _q), "bough": (_q, _q, 2 * _q, 2 * _q)}
PINE_TILES = {"bough": (0, 0, _q, 2 * _q), "a": (_q, 0, 2 * _q, _q), "b": (_q, _q, 2 * _q, 2 * _q)}
STRIP_X = 984                                   # opaque bark from here to the right edge
STRIP_U = ((STRIP_X + 10) / SIZE, (SIZE - 10) / SIZE)
STRIP_V_PER_M = 40 / SIZE                       # 40 px per metre along the trunk


def assemble(tiles, bark):
    """Place the tiles, pad their colour, add the bark strip (one 40 x 80 px tile, repeated)."""
    color, alpha = np.zeros((SIZE, SIZE, 3)), np.zeros((SIZE, SIZE))
    drawn = np.zeros((SIZE, SIZE, 3))
    for (u0, v0, u1, v1), (c, a) in tiles:
        region = (slice(round(v0 * SIZE), round(v1 * SIZE)), slice(round(u0 * SIZE), round(u1 * SIZE)))
        drawn[region], alpha[region] = c, a
    color = pad_color(drawn, alpha)
    small = Image.fromarray((np.clip(bark, 0, 1) * 255 + 0.5).astype(np.uint8)).resize((40, 80), Image.LANCZOS)
    strip = np.tile(np.asarray(small, float) / 255, (SIZE // 80 + 1, 1, 1))[:SIZE]
    color[:, STRIP_X:], alpha[:, STRIP_X:] = strip, 1.0
    return color, alpha


def atlas_oak(bark):
    pal = (rgb("#39692a"), rgb("#548f30"), rgb("#83b440"), rgb("#a9b348"), 0.07)
    wood = rgb("#5d4a36")
    r = [np.random.default_rng(70 + i) for i in range(4)]
    return assemble([
        (QUARTERS["a"], clump(CELL, r[0], 100, 72, oak_outline, 0.27, pal, stalk=wood)),
        (QUARTERS["b"], clump(CELL, r[1], 78, 76, oak_outline, 0.27, pal, ragged=0.16, stalk=wood)),
        (QUARTERS["c"], spray(CELL, r[2], pal, oak_outline, 0.27, 76, 6, 0.80, False, wood, 7)),
        (QUARTERS["bough"], clump(CELL, r[3], 260, 46, oak_outline, 0.28, pal, fill=0.45, ragged=0.10, stalk=wood)),
    ], bark)


def atlas_birch(bark):
    pal = (rgb("#56802c"), rgb("#7aa63a"), rgb("#a2c452"), rgb("#cfc44c"), 0.12)
    wood = rgb("#6d5a48")
    r = [np.random.default_rng(90 + i) for i in range(4)]
    return assemble([
        (QUARTERS["a"], spray(CELL, r[0], pal, birch_outline, 0.36, 50, 7, 0.20, True, wood, 9)),
        (QUARTERS["b"], spray(CELL, r[1], pal, birch_outline, 0.36, 52, 5, 0.26, True, wood, 8)),
        (QUARTERS["c"], clump(CELL, r[2], 125, 50, birch_outline, 0.36, pal, ragged=0.16, stalk=wood)),
        (QUARTERS["bough"], spray(CELL, r[3], pal, birch_outline, 0.36, 40, 11, 0.20, True, wood, 13)),
    ], bark)


# ----------------------------------------------------------------- needle boughs


def needle_bough(width, height, rng, pairs, needle, stem_color, reach=0.56, thick=5.0):
    """A flat conifer bough: stem up the middle, side twigs swept forward, chunky needles."""
    canvas = Canvas(width, height)
    inner, base, tip = rgb("#2b5036"), rgb("#396a42"), rgb("#5f944e")
    stem = np.stack([np.full(9, width / 2) + np.sin(np.linspace(0, 5, 9) + rng.uniform(0, 6)) * width * 0.012,
                     np.linspace(4, height * 0.90, 9)], 1)

    def brush(path, taper, tone):
        """Needles on both sides of a twig, back to front along it."""
        d = np.diff(path, axis=0)
        cum = np.r_[0, np.cumsum(np.linalg.norm(d, axis=1))]
        count = int(cum[-1] / (thick * 0.62))
        for i in range(count + 3):
            q = min(i / count, 1.0)
            p = np.array([np.interp(q * cum[-1], cum, path[:, k]) for k in (0, 1)])
            j = min(np.searchsorted(cum, q * cum[-1], side="right") - 1, len(d) - 1)
            direction = np.arctan2(d[j][1], d[j][0])
            for sgn in (1, -1):
                L = needle * rng.uniform(0.75, 1.15) * (1 - taper * q)
                a = direction + sgn * (rng.uniform(0.45, 0.85) * (1 - 0.45 * q))
                end = p + np.array([np.cos(a), np.sin(a)]) * L
                end = np.clip(end, 6, [width - 6, height - 6])
                t = np.clip(tone + 0.55 * q + rng.normal(0, 0.15), 0, 1)
                c = lerp(inner, base, t * 2) if t < 0.5 else lerp(base, tip, t * 2 - 1)
                canvas.stroke(np.array([p, lerp(p, end, 0.6), end]), [thick, thick * 0.9, 1.5], c)

    side = []
    for i in range(pairs):
        q = 0.03 + (0.90 if height > width else 0.74) * (i + 0.5) / pairs
        profile = np.sin(np.pi * np.clip(0.18 + 0.80 * q, 0, 1) ** 1.0) ** 0.8
        room = (height * 0.98 - needle - q * height * 0.90) / 0.84   # twigs near the end must not leave the tile
        for sgn in (1, -1):
            side.append((q + rng.normal(0, 0.012), sgn, min(max(profile * width * reach * rng.uniform(0.82, 1.05), width * 0.07), room)))
    for q, sgn, length in side:
        p = np.array([np.interp(q * height * 0.90, stem[:, 1], stem[:, 0]), q * height * 0.90])
        a = np.pi / 2 - sgn * rng.uniform(0.80, 0.98)
        t = np.linspace(0, 1, 6)
        path = p + np.stack([np.cos(a + sgn * 0.35 * t) * t * length, np.sin(a + sgn * 0.35 * t) * t * length], 1)
        canvas.stroke(path, np.linspace(4, 2, 6), stem_color)
        brush(path, 0.30, 0.10)
    canvas.stroke(stem, np.linspace(9, 3, 9), stem_color)
    brush(stem[2:], 0.25, 0.20)
    return canvas.finish()


def atlas_pine(bark):
    wood = rgb("#5a4030")
    r = [np.random.default_rng(110 + i) for i in range(3)]
    return assemble([
        (PINE_TILES["bough"], needle_bough(CELL, 2 * CELL, r[0], 13, 50, wood)),
        (PINE_TILES["a"], needle_bough(CELL, CELL, r[1], 7, 52, wood)),
        (PINE_TILES["b"], needle_bough(CELL, CELL, r[2], 6, 56, wood, reach=0.52)),
    ], bark)


# ----------------------------------------------------------------- encoding


def jpeg(img, quality, subsampling=0):
    data = (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
    out = io.BytesIO()
    Image.fromarray(data).save(out, "JPEG", quality=quality, subsampling=subsampling, optimize=True)
    return "image/jpeg", out.getvalue()


def png_rgba(color, alpha):
    data = (np.clip(np.dstack([color, alpha]), 0, 1) * 255 + 0.5).astype(np.uint8)
    data[..., :3] = data[..., :3] // 6 * 6 + 3        # 43 levels per channel: invisible here, a third smaller
    out = io.BytesIO()
    Image.fromarray(data).save(out, "PNG", optimize=True)
    return "image/png", out.getvalue()


BARK = {"oak": bark_oak, "birch": bark_birch, "pine": bark_pine}
ATLAS = {"oak": atlas_oak, "birch": atlas_birch, "pine": atlas_pine}


def build(species):
    """-> image dict for the GLB: bark albedo + normal (JPEG), foliage atlas (PNG with alpha)."""
    color, normal = BARK[species]()
    lo, hi = 40 / 255, 235 / 255
    color = np.clip(color, lo, hi)
    foliage, alpha = ATLAS[species](color)
    return {f"bark_{species}_albedo": jpeg(color, 90, 0),
            f"bark_{species}_normal": jpeg(normal, 88),
            f"foliage_{species}": png_rgba(np.clip(foliage, lo, hi), alpha)}
