"""Shared tools of the four giant planets: a streaming flow made of jets, eddies and storms.

Idea: write a stream function (jets from a wind profile + random eddies + hand-placed
vortices), trace every pixel backwards through that divergence-free flow, and only then look
up the band colors. Edges fold and shear as gas does, without a fluid solver.

Units: velocities are degrees of arc per unit time, so with time = 1 a wind of 12 has
carried the pattern 12 degrees. Positive wind = eastward.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .. import noise
from ..color import parse_color
from ..fields import lat_profile
from ..grid import local_frame, pad_sphere, sphere_grid, tangent_frame
from ..noise import fbm
from ..shading import slopes


def band_colors(lat, stops):
    """Color by latitude from [(lat, "#hex"), ...]; monotone interpolation in linear RGB."""
    return lat_profile(lat, [(a, tuple(parse_color(c))) for a, c in stops])


def jets(lat, winds):
    """Stream function of a zonal wind profile [(lat, wind), ...]."""
    fine = np.linspace(-90, 90, 4097)
    u = lat_profile(fine, winds)
    psi = -np.cumsum(u) * np.radians(fine[1] - fine[0])
    return np.interp(lat, fine, psi).astype(np.float32)


def eddies(xyz, freq, amount, octaves=3, gain=0.5, seed=0):
    """Random eddies with an rms speed of `amount` (scalar or map); size about 57 / freq degrees."""
    n = fbm(xyz, octaves, freq, gain=gain, seed=seed)
    de, dn = slopes(n)
    keep = slice(n.shape[0] // 6, -(n.shape[0] // 6))  # slopes near the poles are noisy
    rms = np.sqrt(np.mean(de[keep] ** 2 + dn[keep] ** 2))
    return n / rms * amount


def storm(xyz, lat, lon, a, b, speed):
    """Stream function of an oval vortex with peak wind `speed` (positive = counter-clockwise)."""
    u, v = local_frame(xyz, lat, lon)
    return -speed * np.radians(np.sqrt(a * b)) / 0.858 * np.exp(-(u / a) ** 2 - (v / b) ** 2)


def advect(points, grid, psi, time=1.0, steps=16):
    """Trace points backwards through the flow of `psi` (a map on `grid`), midpoint rule.
    Same idea as flow.curl_advect, but in real units and with a faster lookup (this is
    where nearly all the time goes)."""
    de, dn = slopes(psi)
    e, n, _ = tangent_frame(grid.lat, grid.lon)
    vel = pad_sphere((-dn[..., None] * e + de[..., None] * n).astype(np.float32), 1)
    h, w = psi.shape
    row, flat = w + 2, vel.reshape(-1, 3)
    kx, ky = np.float32(w / (2 * np.pi)), np.float32(h / np.pi)
    x0, y0 = np.float32(w / 2 + .5), np.float32(h / 2 + .5)
    dt = np.float32(np.radians(time) / steps)

    def velocity(p):  # bilinear, equal to grid.sample_equirect(vel, p)
        x = np.arctan2(-p[:, 2], p[:, 0]) * kx + x0
        y = y0 - np.arctan2(p[:, 1], np.sqrt(p[:, 0] ** 2 + p[:, 2] ** 2)) * ky
        ix, iy = np.clip(x.astype(np.int32), 0, w), np.clip(y.astype(np.int32), 0, h)
        fx, fy = (x - ix)[:, None], (y - iy)[:, None]
        k = iy * row + ix
        a, b = flat.take(k, 0), flat.take(k + 1, 0)
        c, d = flat.take(k + row, 0), flat.take(k + row + 1, 0)
        a += (b - a) * fx
        c += (d - c) * fx
        a += (c - a) * fy
        return a

    def unit(p):
        p /= np.sqrt(np.einsum("ij,ij->i", p, p))[:, None]
        return p

    def trace(p):
        for _ in range(steps):
            mid = unit(p - 0.5 * dt * velocity(p))
            p = unit(p - dt * velocity(mid))
        return p

    pts = np.asarray(points, np.float32).reshape(-1, 3)
    parts = [pts[i:i + 16384] for i in range(0, len(pts), 16384)]
    with ThreadPoolExecutor(max(1, noise.THREADS)) as ex:
        return np.concatenate(list(ex.map(trace, parts))).reshape(points.shape)


def wrap180(lon):
    """Longitude difference folded into [-180, 180)."""
    return np.mod(np.asarray(lon) + 180.0, 360.0) - 180.0


def supersampled(shade, width, height, factor=2):
    """Average of `shade(xyz) -> linear RGB` over factor x factor sub-pixel grids. The flow
    makes filaments thinner than a pixel; one sample per pixel turns them into dotted lines."""
    fine = sphere_grid(width * factor, height * factor).xyz
    total = 0.0
    for i in range(factor):
        for j in range(factor):
            total = total + shade(fine[i::factor, j::factor].copy())
    return total / factor ** 2
