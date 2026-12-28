"""Flow-like deformations of the sample points: jets, storms, curl advection.

All functions take points and return points: evaluate noise / ramps at the returned
points and the pattern appears deformed. They chain freely.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .grid import (local_frame, rotate_lon, sample_equirect, sphere_grid,
                   tangent_frame, to_latlon)
from . import noise
from .noise import fbm
from .shading import slopes


def zonal_warp(points, east=10.0, north=1.0, freq=3.0, octaves=3, seed=0):
    """Anisotropic warp in the local east/north frame, amplitudes in degrees (noise std
    0.28). `freq` may be (fx, fy, fz). Large east, small north = streaky gas-giant bands."""
    pts = np.asarray(points, np.float32)
    lat, _ = to_latlon(pts)
    out = pts
    if np.any(north):
        dlat = fbm(pts, octaves, freq, seed=int(seed) * 2 + 15485863) * north
        dlat = dlat * np.cos(np.radians(lat))  # no motion exactly at the poles
        new = np.radians(np.clip(lat + dlat, -90, 90))
        k = np.cos(new) / np.maximum(np.hypot(pts[..., 0], pts[..., 2]), 1e-6)
        out = np.stack([pts[..., 0] * k, np.sin(new), pts[..., 2] * k], -1).astype(np.float32)
    if np.any(east):
        out = rotate_lon(out, fbm(pts, octaves, freq, seed=int(seed) * 2 + 32452843) * east)
    return out


def vortex(points, lat, lon, radius, turns=1.0, aspect=1.0, rotation=0.0, power=2.0):
    """Wind the pattern into a spiral around (lat, lon). radius: size in degrees along u,
    aspect: v size / u size (0.55 = Great Red Spot like), turns: rotations at the center
    (sign = sense). Affects points out to about 2 radii; smooth everywhere."""
    pts = np.asarray(points, np.float32)
    u, v = local_frame(pts, lat, lon, rotation)
    v = v / aspect
    q = np.sqrt(u * u + v * v) / radius
    m = q < 2.6
    a = 2 * np.pi * turns * np.exp(-q[m] ** power)
    um, vm = u[m], v[m]
    u2 = np.cos(a) * um - np.sin(a) * vm
    v2 = (np.sin(a) * um + np.cos(a) * vm) * aspect
    e, n, c = tangent_frame(lat, lon)
    r = np.radians(rotation)
    eu, ev = np.cos(r) * e + np.sin(r) * n, -np.sin(r) * e + np.cos(r) * n
    d = np.radians(np.sqrt(u2 * u2 + v2 * v2))[:, None]
    s = np.sinc(d / np.pi) * np.pi / 180.0
    out = pts.copy()
    out[m] = np.cos(d) * c + s * (u2[:, None] * eu + v2[:, None] * ev)
    return out


def curl_advect(points, stream, amount=5.0, steps=8):
    """Advect points through the divergence-free flow of a stream function: real-looking
    eddies and shear without a fluid solver. `stream`: equirect (H, W) field at any
    resolution (512x256 is enough for smooth fields), e.g. fbm(...) + jet profile of lat.
    The peak velocity (99th percentile) is normalized, so a fast point travels about
    `amount` degrees in total. More steps = tighter, more accurate swirls."""
    stream = np.asarray(stream, np.float32)
    h, w = stream.shape
    g = sphere_grid(w, h)
    de, dn = slopes(stream)
    speed = np.percentile(np.hypot(de, dn), 99) + 1e-12
    e, n, _ = tangent_frame(g.lat, g.lon)
    # velocity = up x grad(stream) = -dn * east + de * north
    vel = ((-dn[..., None] * e + de[..., None] * n) / speed).astype(np.float32)
    dt = np.float32(np.radians(amount) / steps)

    def trace(p):
        for _ in range(steps):
            mid = p - 0.5 * dt * sample_equirect(vel, p)
            mid /= np.linalg.norm(mid, axis=-1, keepdims=True)
            p = p - dt * sample_equirect(vel, mid)
            p /= np.linalg.norm(p, axis=-1, keepdims=True)
        return p

    pts = np.asarray(points, np.float32)
    parts = np.array_split(pts.reshape(-1, 3), max(1, noise.THREADS))
    with ThreadPoolExecutor(len(parts)) as ex:
        return np.concatenate(list(ex.map(trace, parts))).reshape(pts.shape)
