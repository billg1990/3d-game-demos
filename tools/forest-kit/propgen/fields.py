"""Periodic 2D fields and colour helpers for the prop textures.

All fields are (rows, columns) with row 0 at the TOP of the image, periodic in both directions over
the given physical size, so any of them can be tiled. Lengths are metres.
"""
import numpy as np
from scipy import fft, ndimage
from scipy.spatial import cKDTree


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def lin(c):
    """'#rrggbb' or sRGB 0..1 -> linear."""
    if isinstance(c, str):
        c = np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)]) / 255.0
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4)


def srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def noise(shape, size, seed, longest, shortest, beta=1.0, stretch=1.0):
    """Gaussian random field with unit variance, wavelengths between `longest` and `shortest` metres
    (measured across the grain) and amplitude falling as wavelength^beta. `stretch` > 1 makes the
    features that many times longer along x (the grain direction)."""
    rows, cols = shape
    spectrum = fft.rfft2(np.random.default_rng(seed).standard_normal(shape))
    fy = fft.fftfreq(rows, size[0] / rows)[:, None]
    fx = fft.rfftfreq(cols, size[1] / cols)[None, :] * stretch
    k = np.hypot(fx, fy)
    k[0, 0] = 1.0
    window = smoothstep(0.6, 1.0, k * longest) * (1 - smoothstep(0.8, 1.3, k * shortest))
    spectrum *= window * k ** -(beta + 1.0)
    spectrum[0, 0] = 0.0
    field = fft.irfft2(spectrum, s=shape)
    return field / field.std()


def blur(a, sigma):
    return ndimage.gaussian_filter(a, sigma, mode="wrap")


def grid(shape, size):
    """Pixel-centre coordinates (x right, y down) in metres."""
    x = (np.arange(shape[1]) + 0.5) * size[1] / shape[1]
    y = (np.arange(shape[0]) + 0.5) * size[0] / shape[0]
    return np.meshgrid(x, y)


class Cells:
    """k nearest points of every pixel on the torus, optionally in a metric squeezed along x."""

    def __init__(self, x, y, points, size, k, squeeze=1.0):
        box = np.array([size[1] / squeeze, size[0]])
        q = np.stack([x.ravel() / squeeze, y.ravel()], -1) % box
        q[q >= box] = 0.0
        p = (points / [squeeze, 1.0]) % box
        self.d, self.i = cKDTree(p, boxsize=box).query(q, k=k)
        self.d, self.i = self.d.reshape(-1, k), self.i.reshape(-1, k)  # scipy drops the axis when k = 1
        rel = q[:, None] - p[self.i]
        rel -= np.round(rel / box) * box
        self.d = self.d.reshape(*x.shape, k)
        self.i = self.i.reshape(*x.shape, k)
        self.rel = rel.reshape(*x.shape, k, 2)

    def border(self):
        """Distance to the border between the two nearest cells."""
        gap = np.linalg.norm(self.rel[..., 0, :] - self.rel[..., 1, :], axis=-1) + 1e-9
        return (self.d[..., 1] ** 2 - self.d[..., 0] ** 2) / (2 * gap)


def scatter(rng, count, size, jitter=0.85):
    """Evenly spread random points: jittered grid with alternate rows shifted by half a cell."""
    aspect = size[1] / size[0]
    rows = max(2 * round(np.sqrt(count / aspect) / 2), 2)
    cols = max(round(count / rows), 2)
    j, i = np.mgrid[0:rows, 0:cols]
    p = np.stack([i + 0.5 + 0.5 * (j % 2), j + 0.5], -1).reshape(-1, 2)
    p = p + rng.uniform(-0.5, 0.5, p.shape) * jitter
    return p * [size[1] / cols, size[0] / rows] % [size[1], size[0]]


def cavity(height, ppm, scales=((0.008, 0.004), (0.03, 0.010))):
    """0 open .. 1 deep: how far the surface lies below its blurred surroundings (no light direction)."""
    return sum(np.clip((blur(height, s * ppm) - height) / d, 0, 1) for s, d in scales) / len(scales)


def ridge(height, ppm, size=0.014, depth=0.004):
    return np.clip((height - blur(height, size * ppm)) / depth, 0, 1)


def normal_map(height, ppm, strength=1.0, max_slope=1.1):
    """OpenGL tangent normals (+x right, +y up) as 0..1 RGB; steep walls compressed towards max_slope."""
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * ppm / 2 * strength
    dy = (np.roll(height, 1, 0) - np.roll(height, -1, 0)) * ppm / 2 * strength
    s = np.hypot(dx, dy) / max_slope
    squash = 1.0 / np.sqrt(1.0 + s * s)
    n = np.stack([-dx * squash, -dy * squash, np.ones_like(dx)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * 0.5 + 0.5


def finish(colour, low=42 / 255, high=233 / 255):
    """Linear colour -> sRGB kept inside the kit's albedo range."""
    return np.clip(srgb(colour), low, high)
