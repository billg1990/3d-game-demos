"""Tiling stylized rock: 1024 px for 2.5 m (410 px/m), periodic in both directions, no direction."""
import numpy as np

from .fields import (Cells, blur, cavity, finish, grid, lerp, lin, noise, normal_map, ridge, scatter,
                     smoothstep)

TILE = 2.5
PIXELS = 1024


def chips(x, y, size, rng, count, tilt, bulge):
    """Hammered planes: the lower envelope of randomly tilted, slightly domed facets. The envelope is
    continuous, its edges stick out, which is what broken stone does (cells with a flat random height
    each would make steps instead)."""
    points = scatter(rng, count, size)
    slope = rng.normal(0, tilt, (len(points), 2))
    base = rng.uniform(0, tilt * 0.05, len(points))
    c = Cells(x, y, points, size, 8)
    planes = base[c.i] + (c.rel * slope[c.i]).sum(-1) + bulge * c.d ** 2
    return planes.min(-1)


def build():
    size, shape, ppm = (TILE, TILE), (PIXELS, PIXELS), PIXELS / TILE
    rng = np.random.default_rng(41)
    x, y = grid(shape, size)
    n = lambda seed, longest, shortest, beta=1.0: noise(shape, size, seed, longest, shortest, beta)

    wx, wy = x + 0.030 * n(1, 0.5, 0.06), y + 0.030 * n(2, 0.5, 0.06)
    big = chips(wx, wy, size, rng, 70, 0.16, 0.55)
    small = chips(wx + 0.012 * n(3, 0.12, 0.03), wy, size, rng, 420, 0.13, 0.9)
    patch = smoothstep(-0.3, 0.9, n(4, 0.9, 0.25))  # small chips only here and there
    height = big + small * patch * 0.8 + 0.0026 * n(5, 0.25, 0.02, 1.0) + 0.0005 * n(6, 0.03, 0.008, 0.6)

    # a few hairline cracks: pieces of large warped cell borders
    seeds = scatter(rng, 9, size)
    cx, cy = x + 0.09 * n(7, 0.8, 0.05, 1.1), y + 0.09 * n(8, 0.8, 0.05, 1.1)
    border = Cells(cx, cy, seeds, size, 2).border()
    alive = smoothstep(0.0, 0.8, n(9, 0.9, 0.3))
    crack = (1 - smoothstep(0.0, 0.011, border)) * alive
    height = height - 0.012 * crack
    pits = smoothstep(1.9, 2.7, n(10, 0.05, 0.018, 0.3)) * smoothstep(0, 1, n(11, 0.8, 0.2))
    height = height - 0.004 * pits

    base, dark, lichen = lin("#92928a"), lin("#55554f"), lin("#a89f70")
    warm, cool = lin("#989383"), lin("#82867f")
    tone = n(12, 1.1, 0.12, 0.9)
    colour = lerp(base, warm, smoothstep(-0.2, 1.6, tone)[..., None])
    colour = lerp(colour, cool, smoothstep(0.1, 1.7, -tone)[..., None])
    colour = colour * (1 + 0.075 * n(13, 0.35, 0.03, 0.8) + 0.03 * n(14, 0.03, 0.009, 0.5))[..., None]
    # each facet of the big chips gets its own value: reads as brush strokes
    cav = np.clip(cavity(height, ppm, ((0.006, 0.0022), (0.022, 0.006), (0.06, 0.012))) * 1.25, 0, 1)
    edge = ridge(height, ppm, 0.018, 0.0035)
    colour = colour * (1 + 0.20 * edge - 0.05)[..., None]
    colour = lerp(colour, dark * 0.95, (0.60 * cav)[..., None])
    colour = lerp(colour, dark * 0.72, (0.75 * crack)[..., None])

    spots = np.zeros(shape)
    pts = np.concatenate([rng.uniform(0, 1, (5, 1, 2)) * size + rng.normal(0, 0.13, (5, 11, 2)),
                          ]).reshape(-1, 2) % size
    c = Cells(x + 0.010 * n(15, 0.08, 0.015), y + 0.010 * n(16, 0.08, 0.015), pts, size, 1)
    d, i = c.d.reshape(shape), c.i.reshape(shape)
    radius = (0.012 + 0.045 * rng.random(len(pts)) ** 2)[i]
    spots = (1 - smoothstep(0.75, 1.0, d / radius)) * (0.65 + 0.35 * smoothstep(0.3, 0.9, d / radius))
    spots *= smoothstep(-1.4, 0.2, n(17, 0.02, 0.008, 0.4))
    colour = lerp(colour, lichen, (0.62 * spots * (1 - cav))[..., None])
    height = height + 0.0012 * blur(spots, 1.5)
    return finish(colour), normal_map(height, ppm, 0.85, 0.6)


def calm_spot(normal, reach=0.42):
    """UV of the middle of the smoothest patch (radius `reach` metres): the water-worn stone sits there."""
    rough = 1 - normal[..., 2]
    rough = blur(rough, reach * PIXELS / TILE / 2) + 0.3 * blur(np.maximum(rough - 0.05, 0), reach * PIXELS / TILE / 2)
    row, column = np.unravel_index(np.argmin(rough), rough.shape)
    return np.array([(column + 0.5) / PIXELS, 1 - (row + 0.5) / PIXELS])
