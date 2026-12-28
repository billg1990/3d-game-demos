"""Seeded, vectorized 3D noise on float32 (..., 3) point arrays.

Lattice hashing is integer arithmetic (no permutation tables, no dependencies), work
is done in cache-sized chunks on a small thread pool (numpy releases the GIL), and the
result does not depend on the chunking or the thread count.

Statistics: perlin and fbm have std of about 0.28 whatever the octave count, i.e. mostly
within [-0.6, 0.6] with rare peaks near +-1. ridged/billow are in [0, 1].
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.spatial import cKDTree

THREADS = int(os.environ.get("PLANETGEN_THREADS", "2"))
_CHUNK = 1 << 15
_P = (np.uint32(0x9E3779B1), np.uint32(0x85EBCA77), np.uint32(0xC2B2AE3D))
_NORM = 1.5  # makes std(perlin) about 0.28


def _mix(h):
    """In-place murmur3-style finalizer on uint32."""
    h ^= h >> np.uint32(16)
    h *= np.uint32(0x85EBCA6B)
    h ^= h >> np.uint32(13)
    h *= np.uint32(0xC2B2AE35)
    h ^= h >> np.uint32(16)
    return h


def _seed32(*parts) -> np.uint32:
    return np.uint32(np.random.SeedSequence([int(p) & 0xFFFFFFFF for p in parts]).generate_state(1)[0])


def _run_chunks(points, fn, n_out=1, dtypes=(np.float32,)):
    """Apply fn(x, y, z) -> array(s) over chunks of flattened points."""
    pts = np.asarray(points, np.float32)
    shape = pts.shape[:-1]
    pts = pts.reshape(-1, 3)
    outs = [np.empty(len(pts), d) for d in dtypes[:n_out]]

    def job(i):
        p = pts[i:i + _CHUNK]
        res = fn(p[:, 0].copy(), p[:, 1].copy(), p[:, 2].copy())
        for o, r in zip(outs, res if n_out > 1 else (res,)):
            o[i:i + _CHUNK] = r

    starts = range(0, len(pts), _CHUNK)
    if THREADS > 1 and len(pts) > _CHUNK:
        with ThreadPoolExecutor(THREADS) as ex:
            list(ex.map(job, starts))
    else:
        for i in starts:
            job(i)
    outs = [o.reshape(shape) for o in outs]
    return outs if n_out > 1 else outs[0]


def _perlin_raw(x, y, z, seed):
    fx, fy, fz = np.floor(x), np.floor(y), np.floor(z)
    ix = fx.astype(np.int32).view(np.uint32) * _P[0] + seed
    iy = fy.astype(np.int32).view(np.uint32) * _P[1]
    iz = fz.astype(np.int32).view(np.uint32) * _P[2]
    x, y, z = x - fx, y - fy, z - fz
    u = x * x * x * (x * (x * 6 - 15) + 10)
    v = y * y * y * (y * (y * 6 - 15) + 10)
    w = z * z * z * (z * (z * 6 - 15) + 10)
    ten, twenty, mask = np.uint32(10), np.uint32(20), np.uint32(1023)
    k = np.float32(1 / 511.5)

    def corner(hyz, dx, dy, dz, hx):
        h = _mix(hx + hyz)
        g = (h & mask).astype(np.float32)
        g *= k
        g -= 1
        r = g * dx
        g = ((h >> ten) & mask).astype(np.float32)
        g *= k
        g -= 1
        g *= dy
        r += g
        g = ((h >> twenty) & mask).astype(np.float32)
        g *= k
        g -= 1
        g *= dz
        r += g
        return r

    ix1, x1 = ix + _P[0], x - 1
    planes = []
    for cz in (0, 1):
        hz, dz = (iz + _P[2], z - 1) if cz else (iz, z)
        rows = []
        for cy in (0, 1):
            hyz, dy = (hz + iy + _P[1], y - 1) if cy else (hz + iy, y)
            a = corner(hyz, x, dy, dz, ix)
            b = corner(hyz, x1, dy, dz, ix1)
            b -= a
            b *= u
            b += a
            rows.append(b)
        rows[1] -= rows[0]
        rows[1] *= v
        rows[1] += rows[0]
        planes.append(rows[1])
    planes[1] -= planes[0]
    planes[1] *= w
    planes[1] += planes[0]
    planes[1] *= np.float32(_NORM)
    return planes[1]


def _frames(seed, octaves):
    """Random rotation + offset per octave: hides lattice alignment and the zeros of
    Perlin noise that would otherwise stack up at the origin and on the axes."""
    rng = np.random.default_rng([int(seed) & 0xFFFFFFFF, 0x6E6F6973])
    out = []
    for i in range(octaves):
        q, r = np.linalg.qr(rng.normal(size=(3, 3)))
        out.append(((q * np.sign(np.diag(r))).astype(np.float32),
                    rng.uniform(-50, 50, 3).astype(np.float32), _seed32(seed, i)))
    return out


def _fractal(points, mode, octaves, freq, lacunarity, gain, seed, sharpness=2.0):
    frames = _frames(seed, octaves)
    f0 = np.broadcast_to(np.asarray(freq, np.float32), (3,))
    amps = [gain ** i for i in range(octaves)]
    norm = 1.0 / (np.sqrt(sum(a * a for a in amps)) if mode == "fbm" else sum(amps))

    def fn(x, y, z):
        x, y, z = x * f0[0], y * f0[1], z * f0[2]
        total = np.zeros_like(x)
        weight = None
        for i, (m, o, s) in enumerate(frames):
            f = np.float32(lacunarity ** i)
            n = _perlin_raw((x * m[0, 0] + y * m[0, 1] + z * m[0, 2]) * f + o[0],
                            (x * m[1, 0] + y * m[1, 1] + z * m[1, 2]) * f + o[1],
                            (x * m[2, 0] + y * m[2, 1] + z * m[2, 2]) * f + o[2], s)
            if mode != "fbm":
                np.abs(n, out=n)
                np.minimum(n, 1, out=n)
                if mode == "ridged":
                    n = (1 - n) ** np.float32(sharpness)
                    if weight is not None:
                        n *= weight
                    weight = np.clip(n * 1.6, 0, 1)
            total += n * np.float32(amps[i])
        return total * np.float32(norm)

    return _run_chunks(points, fn)


def perlin(points, freq=1.0, seed=0):
    """Single octave gradient noise. freq: scalar or (fx, fy, fz)."""
    return _fractal(points, "fbm", 1, freq, 2.0, 0.5, seed)


def fbm(points, octaves=6, freq=1.0, lacunarity=2.0, gain=0.5, seed=0):
    """Fractal sum of perlin; std about 0.28 for any octave count. A per-axis freq such as
    (2, 14, 2) gives features stretched along latitude circles (gas giants)."""
    return _fractal(points, "fbm", octaves, freq, lacunarity, gain, seed)


def ridged(points, octaves=6, freq=1.0, lacunarity=2.0, gain=0.5, seed=0, sharpness=2.0):
    """Ridged multifractal in [0, 1]: thin bright crests (mountains, cracks, filaments)."""
    return _fractal(points, "ridged", octaves, freq, lacunarity, gain, seed, sharpness)


def billow(points, octaves=6, freq=1.0, lacunarity=2.0, gain=0.5, seed=0):
    """Turbulence sum(|perlin|) in [0, 1]: puffy lobes with thin dark creases (clouds)."""
    return _fractal(points, "billow", octaves, freq, lacunarity, gain, seed)


def warp(points, strength, freq=2.0, octaves=3, seed=0, axis_scale=(1.0, 1.0, 1.0),
         gain=0.5, normalize=True):
    """Domain warp: move points by a vector fbm (strength in sphere radii; noise std is
    0.28, so typical displacement is about 0.5 * strength). `strength` may be a per-point
    array. axis_scale=(1, .1, 1) keeps the motion mostly along latitude circles.
    normalize=True puts the points back on the unit sphere. Costs 3 fbm calls."""
    pts = np.asarray(points, np.float32)
    out = np.empty_like(pts)
    for a in range(3):
        if axis_scale[a] == 0:
            out[..., a] = pts[..., a]
        else:
            n = fbm(pts, octaves, freq, 2.0, gain, seed=int(seed) * 3 + a + 7919)
            out[..., a] = pts[..., a] + n * np.asarray(strength, np.float32) * np.float32(axis_scale[a])
    if normalize:
        out /= np.sqrt(np.einsum("...i,...i->...", out, out))[..., None]
    return out


def worley(points, freq=8.0, seed=0, jitter=1.0):
    """3D cellular noise -> (F1, F2, cell_id). Distances in cell units; F2 - F1 is ~0 on
    cell borders; cell_id is uint32 (feed to cell_random). A sphere slices the 3D cells,
    so cell sizes vary; use sphere_cells for evenly sized cells."""
    f0 = np.broadcast_to(np.asarray(freq, np.float32), (3,))
    s = _seed32(seed, 0x776F)
    m, o, _ = _frames(int(seed) + 101, 1)[0]
    ten, twenty, mask = np.uint32(10), np.uint32(20), np.uint32(1023)
    k, j0 = np.float32(jitter / 1023.0), np.float32(0.5 - jitter / 2)

    def fn(x, y, z):
        x, y, z = x * f0[0], y * f0[1], z * f0[2]
        x, y, z = (x * m[0, 0] + y * m[0, 1] + z * m[0, 2] + o[0],
                   x * m[1, 0] + y * m[1, 1] + z * m[1, 2] + o[1],
                   x * m[2, 0] + y * m[2, 1] + z * m[2, 2] + o[2])
        fx, fy, fz = np.floor(x), np.floor(y), np.floor(z)
        base = (fx.astype(np.int32).view(np.uint32) * _P[0]
                + fy.astype(np.int32).view(np.uint32) * _P[1]
                + fz.astype(np.int32).view(np.uint32) * _P[2] + s)
        x, y, z = x - fx - j0, y - fy - j0, z - fz - j0
        d1 = np.full(x.shape, 1e9, np.float32)
        d2 = d1.copy()
        cid = np.zeros(x.shape, np.uint32)
        for cx in (-1, 0, 1):
            for cy in (-1, 0, 1):
                for cz in (-1, 0, 1):
                    off = (cx * int(_P[0]) + cy * int(_P[1]) + cz * int(_P[2])) & 0xFFFFFFFF
                    h = _mix(base + np.uint32(off))
                    dx = (h & mask).astype(np.float32) * k + (cx - x)
                    dy = ((h >> ten) & mask).astype(np.float32) * k + (cy - y)
                    dz = ((h >> twenty) & mask).astype(np.float32) * k + (cz - z)
                    d = dx * dx + dy * dy + dz * dz
                    near = d < d1
                    d2 = np.where(near, d1, np.minimum(d2, d))
                    d1 = np.minimum(d1, d)
                    cid = np.where(near, h, cid)
        return np.sqrt(d1), np.sqrt(d2), cid

    return _run_chunks(points, fn, 3, (np.float32, np.float32, np.uint32))


def cell_random(cell_id, seed=0):
    """Deterministic uniform [0, 1) value per cell id (e.g. brightness per granule)."""
    h = np.asarray(cell_id).astype(np.uint32) ^ _seed32(seed, 0xCE11)
    return (_mix(h) >> np.uint32(8)).astype(np.float32) * np.float32(1 / (1 << 24))


def random_directions(n, seed=0):
    """n unit vectors uniformly distributed on the sphere (float64)."""
    rng = np.random.default_rng([int(seed) & 0xFFFFFFFF, 0x64697273])
    y = rng.uniform(-1, 1, n)
    a = rng.uniform(0, 2 * np.pi, n)
    r = np.sqrt(1 - y * y)
    return np.stack([r * np.cos(a), y, r * np.sin(a)], -1)


def sphere_cells(points, n, seed=0, irregularity=0.7):
    """Voronoi cells of n roughly evenly spread seeds ON the sphere -> (F1, F2, cell_id).
    Distances in units of the mean cell radius. Better than worley() for granulation or
    plates: cell size is uniform over the whole sphere. Warp `points` for ragged edges."""
    i = np.arange(n) + 0.5
    y, a = 1 - 2 * i / n, np.pi * (1 + 5 ** 0.5) * i
    r = np.sqrt(1 - y * y)
    cell = np.sqrt(4.0 / n)
    c = np.stack([r * np.cos(a), y, r * np.sin(a)], -1)
    rng = np.random.default_rng([int(seed) & 0xFFFFFFFF, 0x766F726F])
    c += rng.normal(size=c.shape) * cell * 0.6 * irregularity
    c /= np.linalg.norm(c, axis=1, keepdims=True)
    pts = np.asarray(points, np.float32)
    d, idx = cKDTree(c).query(pts.reshape(-1, 3), k=2, workers=max(1, THREADS))
    s = pts.shape[:-1]
    return ((d[:, 0] / cell).astype(np.float32).reshape(s),
            (d[:, 1] / cell).astype(np.float32).reshape(s),
            idx[:, 0].astype(np.uint32).reshape(s))
