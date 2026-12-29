"""Periodic 2D fields. Everything here tiles by construction.

Two sources: spectral noise (random Fourier coefficients on integer frequencies, so the period is
the tile) and point sets on a torus (scipy cKDTree with boxsize). Frequencies are in cycles per
tile and the random draw does not depend on the output size, so --scale 0.5 shows the same picture.
"""
from __future__ import annotations

import numpy as np
from scipy import fft, ndimage
from scipy.spatial import cKDTree


def spectral(n: int, seed: int, lo: float, hi: float, beta: float = 1.0) -> np.ndarray:
    """Gaussian random field, mean 0, std 1, with amplitude ~ k^-beta between lo and hi cycles/tile.
    beta 0 = one busy scale, 1 = natural fBm look, 2 = very smooth."""
    kmax = int(min(np.ceil(hi * 1.25), 512))
    rng = np.random.default_rng(seed)
    m = 2 * kmax + 1
    co = rng.standard_normal((m, m)) + 1j * rng.standard_normal((m, m))
    k = np.arange(-kmax, kmax + 1)
    r = np.hypot(*np.meshgrid(k, k))
    r[kmax, kmax] = 1.0
    amp = r ** -(beta + 0.0) / np.sqrt(r)  # 2D: divide by sqrt(k) so each octave carries k^-beta
    edge = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))
    amp *= edge((r / lo - 0.75) / 0.35) * edge((hi * 1.25 - r) / (hi * 0.35))
    amp[kmax, kmax] = 0
    keep = np.abs(k) < n // 2
    full = np.zeros((n, n), np.complex128)
    kk = k[keep] % n
    full[np.ix_(kk, kk)] = (co * amp)[np.ix_(keep, keep)]
    f = fft.ifft2(full).real
    f -= f.mean()
    return (f / f.std()).astype(np.float32)


def blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur on the torus; sigma in pixels. FFT for big kernels (exact and fast)."""
    if sigma <= 0.01:
        return a
    s = (sigma, sigma) + (0,) * (a.ndim - 2)
    if sigma < 12:
        return ndimage.gaussian_filter(a, s, mode="wrap")
    n = a.shape[0]
    f = fft.fftfreq(n)
    g = np.exp(-2 * (np.pi * sigma) ** 2 * f * f)
    g2 = g[:, None] * g[None, : n // 2 + 1]
    if a.ndim == 3:
        return np.stack([blur(a[..., i], sigma) for i in range(a.shape[2])], -1)
    return fft.irfft2(fft.rfft2(a) * g2, s=a.shape).astype(np.float32)


def grid(n: int, tile: float) -> tuple[np.ndarray, np.ndarray]:
    """Pixel-centre coordinates in metres: x to the right, y DOWN the image."""
    c = ((np.arange(n) + 0.5) * tile / n).astype(np.float32)
    return np.meshgrid(c, c)


def sample(a: np.ndarray, x: np.ndarray, y: np.ndarray, tile: float, order: int = 1) -> np.ndarray:
    """Wrap-around lookup at metres, bilinear by default (order 3 = cubic, for heights that get differentiated)."""
    k = a.shape[0] / tile
    return ndimage.map_coordinates(a, [y * k - 0.5, x * k - 0.5], order=order, mode="grid-wrap")


def jittered_points(count: int, tile: float, rng, jitter: float = 0.9) -> np.ndarray:
    """Evenly spread random points: a jittered hexagonal-ish grid (rows shifted by half a cell)."""
    m = max(int(round(np.sqrt(count) / 2)) * 2, 2)
    cell = tile / m
    j, i = np.mgrid[0:m, 0:m]
    p = np.stack([i + 0.5 + 0.5 * (j % 2), j + 0.5], -1).reshape(-1, 2).astype(float)
    return (p + rng.uniform(-0.5, 0.5, p.shape) * jitter) * cell % tile


class Cells:
    """Wrap-around cellular pattern: k nearest seed points of every pixel."""

    def __init__(self, x, y, points, tile, k=2):
        q = np.stack([x.ravel() % tile, y.ravel() % tile], -1).astype(np.float64)
        q[q >= tile] -= tile
        d, i = cKDTree(points % tile, boxsize=tile).query(q, k=k, workers=2)
        d, i = d.reshape(-1, k), i.reshape(-1, k)  # scipy drops the last axis when k = 1
        self.d = d.reshape(*x.shape, k).astype(np.float32)
        self.i = i.reshape(*x.shape, k)
        rel = q[:, None, :] - (points % tile)[i]
        rel -= np.round(rel / tile) * tile
        self.rel = rel.reshape(*x.shape, k, 2).astype(np.float32)

    def border(self, points):
        """Distance in metres to the border between the two nearest cells."""
        a, b = self.rel[..., 0, :], self.rel[..., 1, :]
        sep = np.linalg.norm(a - b, axis=-1) + 1e-6
        return (self.d[..., 1] ** 2 - self.d[..., 0] ** 2) / (2 * sep)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
