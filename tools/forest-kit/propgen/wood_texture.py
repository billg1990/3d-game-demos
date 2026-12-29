"""Trim-sheet atlas for every wooden thing: one material for log, stump and bridge.

1024 x 2048 px = 2.5 m x 5 m (410 px/m). The grain runs along U everywhere and U tiles, so a pole or a
beam can be any length. Rows, from the top (see `ROWS`):

  bark    1.95 m high, also periodic in V: wraps exactly once round the log or the stump. Its middle
          line carries moss, so the log is mossy on top without a second material.
  nailed  six deck planks, 0.27 m each, with nail heads where the three beams are
  clean   two planks without nails: beams, posts, poles, piles
  ends    ring discs (stump, log), an end-grain block and splintered heartwood
"""
import numpy as np

from .fields import (Cells, blur, cavity, finish, grid, lerp, lin, noise, normal_map, ridge, scatter,
                     smoothstep)

WIDTH_PX, HEIGHT_PX = 1024, 2048
PPM = 409.6
WIDTH_M = WIDTH_PX / PPM
BARK_PX, STRIP_PX, NAILED, CLEAN = 800, 110, 6, 2
ENDS_PX = BARK_PX + STRIP_PX * (NAILED + CLEAN)
NAIL_X = (-0.85, 0.0, 0.85)  # beam positions under the deck

# (centre x, centre y, radius) in pixels of the two ring discs; boxes as x0, y0, x1, y1
DISC_STUMP = (182, ENDS_PX + 184, 172)
DISC_LOG = (500, ENDS_PX + 184, 123)
END_GRAIN = (640, ENDS_PX + 6, 800, ENDS_PX + 362)
SPLINTER = (810, ENDS_PX + 6, 1018, ENDS_PX + 362)


def uv(px, py):
    """Atlas pixel -> UV (V up)."""
    return px / WIDTH_PX, 1.0 - py / HEIGHT_PX


def strip_rows(index):
    """Top and bottom pixel row of plank strip `index` (0..5 nailed, 6..7 clean), inset by 2 px."""
    top = BARK_PX + STRIP_PX * index
    return top + 2, top + STRIP_PX - 2


# ----------------------------------------------------------------------- bark


def bark():
    shape, size = (BARK_PX, WIDTH_PX), (BARK_PX / PPM, WIDTH_M)
    rng = np.random.default_rng(61)
    x, y = grid(shape, size)
    n = lambda s, a, b, beta=1.0, st=1.0: noise(shape, size, s, a, b, beta, st)
    wx = x + 0.04 * n(1, 0.4, 0.05)
    wy = y + 0.012 * n(2, 0.5, 0.05, 1.0, 3.0) + 0.0025 * n(16, 0.05, 0.015, 1.0, 2.0)
    # long plates, about 0.5 x 0.07 m with pointed ends, split again by finer furrows
    plates = Cells(wx, wy, scatter(rng, 150, (size[0], size[1] / 8), 1.0) * [8, 1], size, 2, 8.0)
    d = plates.border()
    fine = Cells(wx, wy + 0.004 * n(3, 0.1, 0.02), scatter(rng, 900, (size[0], size[1] / 3.5)) * [3.5, 1],
                 size, 2, 3.5).border()
    dome = smoothstep(0.0, 0.024, d)
    lift = rng.uniform(0.75, 1.15, 4096)[plates.i[..., 0]]
    height = 0.024 * dome ** 0.8 * lift
    height -= 0.0055 * (1 - smoothstep(0.0, 0.007, fine)) * smoothstep(-0.8, 0.8, n(4, 0.3, 0.1)) * dome
    height += 0.0016 * n(5, 0.06, 0.012, 0.8, 3.0) + 0.0005 * n(6, 0.02, 0.007, 0.5)

    base, dark, warm, grey = lin("#66503c"), lin("#3a2c21"), lin("#7a5a40"), lin("#756757")
    tint = rng.uniform(-1, 1, 4096)[plates.i[..., 0]]
    colour = lerp(base, warm, np.clip(0.5 * tint + 0.25 * n(7, 0.5, 0.05), 0, 1)[..., None])
    colour = lerp(colour, grey, np.clip(0.45 * smoothstep(0.012, 0.03, d) * (0.6 - tint), 0, 1)[..., None])
    colour = colour * (1 + 0.07 * n(8, 0.05, 0.01, 0.6, 3.0))[..., None]
    colour = colour * (1 + 0.16 * ridge(height, PPM, 0.02, 0.005))[..., None]
    furrow = 1 - smoothstep(0.001, 0.014, d)
    colour = lerp(colour, dark, (0.85 * furrow)[..., None])
    colour = lerp(colour, dark, (0.35 * cavity(height, PPM))[..., None])

    # moss: a ragged blanket along the middle line that thins out down both sides
    away = np.abs(y / size[0] - 0.5) * 2
    cover = 0.95 - 2.6 * away + 0.42 * n(9, 0.7, 0.06, 0.9, 1.5) + 0.10 * n(10, 0.05, 0.012, 0.5)
    cover += 0.18 * (dome - 0.6)
    moss = smoothstep(0.0, 0.26, cover)
    clump = Cells(x + 0.006 * n(11, 0.05, 0.015), y + 0.006 * n(12, 0.05, 0.015),
                  scatter(rng, 5200, size, 1.0), size, 1)
    puff = 1 - np.clip(clump.d.reshape(shape) / 0.022, 0, 1) ** 2
    mheight = 0.010 + 0.6 * blur(height, 6) + 0.0055 * puff + 0.0012 * n(13, 0.03, 0.008, 0.6)
    mcolour = lerp(lin("#414f28"), lin("#5e6e38"), np.clip(0.25 + 0.75 * puff + 0.12 * n(14, 0.3, 0.02), 0, 1)[..., None])
    mcolour = lerp(mcolour, lin("#7f8644"), (0.5 * smoothstep(0.5, 2.0, n(15, 0.35, 0.05)) * puff)[..., None])
    rim = moss * (1 - moss) * 4
    colour = lerp(colour * (1 - 0.15 * rim)[..., None], mcolour, moss[..., None])
    height = lerp(height, mheight, moss)
    return colour, height


# --------------------------------------------------------------------- planks


def grain(position, rng, period=1.0):
    """Growth-ring lines as a function of the distance across the grain (metres)."""
    out = np.zeros_like(position)
    for step, weight in ((0.021, 0.8), (0.0085, 1.0), (0.0042, 0.45)):
        knots = rng.uniform(-1, 1, 4096)
        t = position / step + 700
        i = np.floor(t).astype(int)
        f = t - i
        f = np.where(f < 0.75, f / 0.75 * 0.5, 0.5 + (f - 0.75) / 0.25 * 0.5)  # slow rise, sharp late wood
        out += weight * lerp(knots[i % 4096], knots[(i + 1) % 4096], smoothstep(0, 1, f))
    return out


def plank(seed, nails):
    """One strip, periodic along x only."""
    shape, size = (STRIP_PX, WIDTH_PX), (STRIP_PX / PPM, WIDTH_M)
    pad = 3  # noise lives on a taller canvas so top and bottom edge do not repeat each other
    tall, tall_size = (STRIP_PX * pad, WIDTH_PX), (size[0] * pad, WIDTH_M)
    n = lambda s, a, b, beta=1.0, st=1.0: noise(tall, tall_size, seed * 100 + s, a, b, beta, st)[:STRIP_PX]
    rng = np.random.default_rng(seed)
    x, y = grid(shape, size)
    across = y - size[0] / 2 + 0.013 * n(1, 0.5, 0.08, 1.2, 3.0) + 0.0016 * n(2, 0.05, 0.015, 1.0, 5.0)

    knot_mask, knot_rings = np.zeros(shape), np.zeros(shape)
    for _ in range(rng.integers(1, 4)):
        kx, ky, r = rng.uniform(0, WIDTH_M), rng.uniform(-0.09, 0.09), rng.uniform(0.010, 0.021)
        dx = (x - kx + WIDTH_M / 2) % WIDTH_M - WIDTH_M / 2
        dy = y - size[0] / 2 - ky
        q = np.hypot(dx / 1.5, dy) / r
        # lines bend round the knot: squeeze the coordinate towards the knot centre
        across = across - np.sign(dy) * r * 0.9 * np.exp(-(dx / (r * 4.5)) ** 2) * np.exp(-np.abs(dy) / (r * 2.4))
        mask = 1 - smoothstep(0.85, 1.1, q)
        knot_mask = np.maximum(knot_mask, mask)
        knot_rings = np.where(q < 1.1, q, knot_rings)

    lines = grain(across, rng)
    lines /= lines.std()
    fibre = n(3, 0.012, 0.004, 0.4, 26.0)
    hewn = n(4, 0.22, 0.07, 1.0, 1.2)
    height = 0.0009 * lines + 0.0004 * fibre + 0.0022 * hewn

    checks = np.zeros(shape)  # drying cracks follow the grain
    for _ in range(rng.integers(3, 6)):
        cx, c0 = rng.uniform(0, WIDTH_M), rng.uniform(-0.11, 0.11)
        length, width = rng.uniform(0.12, 0.42), rng.uniform(0.0013, 0.0026)
        dx = np.abs((x - cx + WIDTH_M / 2) % WIDTH_M - WIDTH_M / 2) / length
        w = width * np.sqrt(np.clip(1 - dx, 0, 1)) + 1e-6
        checks = np.maximum(checks, np.exp(-((across - c0) / w) ** 2) * (dx < 1))
    height -= 0.006 * checks

    pale, base, dark, grey = lin("#a5835a"), lin("#8b6b47"), lin("#5f462d"), lin("#8d8272")
    colour = lerp(base, pale, np.clip(0.30 + 0.22 * n(5, 0.4, 0.04, 1.0, 3.0), 0, 1)[..., None])
    colour = lerp(colour, dark, np.clip(0.26 - 0.24 * lines, 0, 0.75)[..., None])
    colour = lerp(colour, grey, np.clip(0.34 + 0.22 * n(6, 0.35, 0.03, 1.0, 4.0), 0, 0.7)[..., None])
    colour = colour * (1 + 0.05 * fibre)[..., None]
    rings = 0.5 + 0.5 * np.cos(knot_rings * 13)
    colour = lerp(colour, lerp(lin("#4a3320"), lin("#7a5836"), rings[..., None]), (0.85 * knot_mask)[..., None])
    height += 0.0015 * knot_mask * (0.5 + 0.5 * rings)
    colour = lerp(colour, dark * 0.55, (0.85 * checks)[..., None])
    if nails:
        for beam in NAIL_X:
            for side in (-1, 1):
                nx = beam + WIDTH_M / 2 + rng.normal(0, 0.012)
                ny = size[0] / 2 + side * 0.066 + rng.normal(0, 0.008)
                r = np.hypot(x - nx, y - ny)
                stain = np.exp(-((y - ny) / 0.010) ** 2 - (np.abs(x - nx) / 0.055) ** 1.3)
                colour = lerp(colour, lin("#4b3422"), (0.5 * stain)[..., None])
                head = 1 - smoothstep(0.0075, 0.0100, r)
                colour = lerp(colour, lin("#45403b"), head[..., None])
                height = lerp(height - 0.002 * np.exp(-(r / 0.016) ** 2), 0.0010 - 12 * r ** 2, head)
    return colour, height


# ----------------------------------------------------------------- cut surfaces


def ring_disc(radius_px, seed, fresh):
    """Square patch with a sawn cross-section: wobbly rings, radial cracks, bark rim."""
    side = 2 * (radius_px + 10)
    shape, size = (side, side), (side / PPM, side / PPM)
    n = lambda s, a, b, beta=1.0: noise(shape, size, seed * 100 + s, a, b, beta)
    rng = np.random.default_rng(seed)
    x, y = grid(shape, size)
    x, y = x - size[1] / 2, y - size[0] / 2
    radius = radius_px / PPM
    px, py = x - 0.07 * radius, y + 0.05 * radius  # the pith is never quite in the middle
    angle = np.arctan2(py, px)
    r = np.hypot(px, py) * (1 + 0.035 * np.sin(3 * angle + 1) + 0.025 * np.sin(5 * angle + 2)) \
        + 0.004 * n(1, 0.25, 0.05)
    lines = grain(r * 0.72 + 0.3, rng)
    lines /= lines.std()
    height = 0.0008 * lines + 0.0014 * n(2, 0.2, 0.03) + 0.0008 * noise(shape, size, seed + 9, 0.02, 0.006, 0.4, 9.0)

    crack = np.zeros(shape)
    for k in range(7):
        a = 2 * np.pi * (k + rng.uniform(-0.3, 0.3)) / 7
        off = np.abs(np.arctan2(np.sin(angle - a - 0.25 * n(3, 0.3, 0.06) * r), np.cos(angle - a - 0.25 * n(3, 0.3, 0.06) * r)))
        reach = rng.uniform(0.45, 0.95) * radius
        w = 0.0032 * np.clip(r / reach, 0, 1) * (r < reach) + 0.0022 * (r >= reach) * (k % 2) + 1e-6
        crack = np.maximum(crack, np.exp(-(off * r / w) ** 2) * (r > 0.006))
    height -= 0.007 * crack

    heart = 1 - smoothstep(0.35 * radius, 0.62 * radius, r)
    pale, core, dark = lin("#b79a6c"), lin("#97744a"), lin("#6a4f33")
    colour = lerp(pale, core, (0.75 * heart)[..., None])
    colour = lerp(colour, dark, np.clip(0.24 - 0.22 * lines, 0, 0.7)[..., None])
    colour = lerp(colour, lin("#8a8070"), ((1 - fresh) * np.clip(0.5 + 0.2 * n(4, 0.2, 0.03), 0, 1))[..., None])
    colour = colour * (1 + 0.05 * n(5, 0.08, 0.01, 0.7))[..., None]
    colour = lerp(colour, dark * 0.45, (0.85 * crack)[..., None])
    rim = smoothstep(0.925, 0.955, np.hypot(x, y) / radius + 0.010 * n(6, 0.1, 0.02))
    colour = lerp(colour, lin("#4a382a") * (1 + 0.15 * n(7, 0.05, 0.01))[..., None], rim[..., None])
    height += 0.003 * rim
    return colour, height


def end_grain(shape, seed):
    """Arcs of growth rings, as on the sawn end of a plank or beam."""
    size = (shape[0] / PPM, shape[1] / PPM)
    n = lambda s, a, b, beta=1.0: noise(shape, size, seed * 100 + s, a, b, beta)
    rng = np.random.default_rng(seed)
    x, y = grid(shape, size)
    r = np.hypot(x - size[1] * 0.5, y + 0.12) + 0.003 * n(1, 0.2, 0.04)
    lines = grain(r, rng)
    lines /= lines.std()
    colour = lerp(lin("#a88a60"), lin("#6a4f33"), np.clip(0.32 - 0.26 * lines, 0, 0.9)[..., None])
    colour = lerp(colour, lin("#857a6a"), 0.35) * (1 + 0.06 * n(2, 0.05, 0.01, 0.6))[..., None]
    return colour, 0.0008 * lines + 0.001 * n(3, 0.1, 0.02)


def splinter(shape, seed):
    """Freshly torn heartwood: long pale fibres, grain along the image's VERTICAL."""
    size = (shape[1] / PPM, shape[0] / PPM)
    n = lambda s, a, b, beta=1.0, st=1.0: noise(shape[::-1], size, seed * 100 + s, a, b, beta, st)
    strand = n(1, 0.05, 0.006, 0.7, 9.0)
    colour = lerp(lin("#b08c5c"), lin("#6f4f31"), np.clip(0.42 - 0.30 * strand, 0, 1)[..., None])
    colour = colour * (1 + 0.06 * n(2, 0.2, 0.02))[..., None]
    return colour.transpose(1, 0, 2), (0.0035 * strand).T


def build():
    colour, height = np.zeros((HEIGHT_PX, WIDTH_PX, 3)), np.zeros((HEIGHT_PX, WIDTH_PX))
    normal = np.zeros((HEIGHT_PX, WIDTH_PX, 3))

    def put(x0, y0, patch, strength=1.0, slope=1.1):
        c, h = patch
        area = np.s_[y0:y0 + h.shape[0], x0:x0 + h.shape[1]]
        colour[area] = c
        # Rows outside the patch must not leak into its slopes; edge rows copy their neighbour.
        nm = normal_map(h, PPM, strength, slope)
        if h.shape[0] != BARK_PX:
            nm[0], nm[-1] = nm[1], nm[-2]
        if h.shape[1] != WIDTH_PX:
            nm[:, 0], nm[:, -1] = nm[:, 1], nm[:, -2]
        normal[area] = nm

    normal[:] = (0.5, 0.5, 1.0)
    colour[:] = lin("#7a5f42")
    put(0, 0, bark(), 0.85, 1.0)
    for i in range(NAILED + CLEAN):
        put(0, BARK_PX + STRIP_PX * i, plank(70 + i, i < NAILED), 1.2)
    for (cx, cy, r), seed, fresh in ((DISC_STUMP, 91, 0.75), (DISC_LOG, 92, 0.45)):
        put(cx - r - 10, cy - r - 10 if cy - r - 10 >= ENDS_PX else ENDS_PX, ring_disc(r, seed, fresh))
    for (x0, y0, x1, y1), make in ((END_GRAIN, end_grain), (SPLINTER, splinter)):
        put(x0 - 5, y0 - 6, make((y1 - y0 + 12, x1 - x0 + 10), 95))
    return finish(colour), normal
