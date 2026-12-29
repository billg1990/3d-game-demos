"""Small deterministic 2D gradient noise, evaluated at arbitrary world positions (vectorized numpy)."""
from __future__ import annotations

import numpy as np


def _hash(ix, iz, seed):
    """Integer hash of a lattice point -> uint32 (wrap-around arithmetic, same on every platform)."""
    m = np.uint32(0xFFFFFFFF)
    h = (ix.astype(np.int64) * 374761393 + iz.astype(np.int64) * 668265263 + int(seed) * 982451653) & int(m)
    h = h.astype(np.uint64)
    h = ((h ^ (h >> np.uint64(13))) * np.uint64(1274126177)) & np.uint64(0xFFFFFFFF)
    h = ((h ^ (h >> np.uint64(16))) * np.uint64(2246822519)) & np.uint64(0xFFFFFFFF)
    return (h ^ (h >> np.uint64(13))).astype(np.uint32)


def perlin(x, z, wavelength, seed):
    """Gradient noise, roughly -1..1, one feature per `wavelength` metres."""
    x = np.asarray(x, np.float64) / wavelength + 1000.37
    z = np.asarray(z, np.float64) / wavelength + 1000.71
    ix, iz = np.floor(x), np.floor(z)
    fx, fz = x - ix, z - iz
    ix, iz = ix.astype(np.int64), iz.astype(np.int64)
    u, w = fx ** 3 * (fx * (fx * 6 - 15) + 10), fz ** 3 * (fz * (fz * 6 - 15) + 10)

    def corner(dx, dz):
        a = _hash(ix + dx, iz + dz, seed).astype(np.float64) * (2 * np.pi / 4294967296.0)
        return np.cos(a) * (fx - dx) + np.sin(a) * (fz - dz)

    top = corner(0, 0) * (1 - u) + corner(1, 0) * u
    bot = corner(0, 1) * (1 - u) + corner(1, 1) * u
    return (top * (1 - w) + bot * w) * 1.5


def fbm(x, z, wavelength, seed, octaves=3, gain=0.5):
    """Sum of octaves of `perlin`, normalized to roughly -1..1."""
    out, amp, total = 0.0, 1.0, 0.0
    for k in range(octaves):
        out = out + amp * perlin(x, z, wavelength / 2 ** k, seed + 101 * k)
        total += amp
        amp *= gain
    return out / total


def smoothstep(e0, e1, v):
    t = np.clip((np.asarray(v, np.float64) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smax(a, b, k):
    """Smooth maximum with blend width k (metres)."""
    h = np.clip(0.5 + 0.5 * (a - b) / k, 0, 1)
    return b * (1 - h) + a * h + k * h * (1 - h)
