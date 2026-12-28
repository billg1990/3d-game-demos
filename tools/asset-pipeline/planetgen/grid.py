"""Equirectangular grid <-> unit sphere.

Conventions: row 0 = north pole, column 0 = lon -180 (increasing eastward), pixel
centers, direction = (cos lat cos lon, sin lat, -cos lat sin lon), Y up.
Every angle in the public API of planetgen is in DEGREES.
"""
from __future__ import annotations

from typing import NamedTuple

import numpy as np
from scipy import ndimage


class Grid(NamedTuple):
    lat: np.ndarray  # (H, W) float32 degrees
    lon: np.ndarray  # (H, W) float32 degrees
    xyz: np.ndarray  # (H, W, 3) float32 unit vectors


def sphere_grid(width: int, height: int) -> Grid:
    """lat, lon (degrees) and unit direction of every pixel center, all float32."""
    lon1 = (np.arange(width) + 0.5) / width * 360.0 - 180.0
    lat1 = 90.0 - (np.arange(height) + 0.5) / height * 180.0
    la, lo = np.radians(lat1)[:, None], np.radians(lon1)[None, :]
    xyz = np.empty((height, width, 3), np.float32)
    xyz[..., 0] = np.cos(la) * np.cos(lo)
    xyz[..., 1] = np.sin(la)
    xyz[..., 2] = -np.cos(la) * np.sin(lo)
    lat = np.repeat(lat1[:, None], width, axis=1).astype(np.float32)
    lon = np.repeat(lon1[None, :], height, axis=0).astype(np.float32)
    return Grid(lat, lon, xyz)


def scaled_size(width: int, height: int, scale: float) -> tuple[int, int]:
    """Output size for a scale factor (even, 2:1 friendly)."""
    h = max(8, int(round(height * scale / 2)) * 2)
    return int(round(h * width / height)), h


def direction(lat, lon) -> np.ndarray:
    """Unit vector(s) for lat/lon in degrees; broadcasts, returns float64 (..., 3)."""
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    la, lo = np.broadcast_arrays(la, lo)
    return np.stack([np.cos(la) * np.cos(lo), np.sin(la), -np.cos(la) * np.sin(lo)], -1)


def to_latlon(xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Inverse of direction(): (lat, lon) in degrees for (..., 3) unit vectors."""
    lat = np.degrees(np.arctan2(xyz[..., 1], np.hypot(xyz[..., 0], xyz[..., 2])))
    lon = np.degrees(np.arctan2(-xyz[..., 2], xyz[..., 0]))
    return lat, lon


def tangent_frame(lat, lon) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(east, north, up) unit vectors at lat/lon; east x north = up."""
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    la, lo = np.broadcast_arrays(la, lo)
    east = np.stack([-np.sin(lo), np.zeros_like(lo), -np.cos(lo)], -1)
    north = np.stack([-np.sin(la) * np.cos(lo), np.cos(la), np.sin(la) * np.sin(lo)], -1)
    return east, north, direction(np.degrees(la), np.degrees(lo))


def angular_distance(xyz: np.ndarray, lat: float, lon: float) -> np.ndarray:
    """Great-circle distance in degrees from every point to (lat, lon)."""
    d = xyz - direction(lat, lon).astype(np.float32)
    chord = np.sqrt(np.einsum("...i,...i->...", d, d))
    return np.degrees(2.0 * np.arcsin(np.clip(chord * 0.5, 0, 1)))


def local_frame(xyz: np.ndarray, lat: float, lon: float, rotation: float = 0.0):
    """Local map (u, v) in degrees around a point: u east, v north, hypot(u, v) =
    great-circle distance (azimuthal equidistant). `rotation` turns the u axis
    counter-clockwise. Use for storms, ellipses, crater decorations."""
    e, n, _ = tangent_frame(lat, lon)
    a = np.radians(rotation)
    eu = (np.cos(a) * e + np.sin(a) * n).astype(np.float32)
    ev = (-np.sin(a) * e + np.cos(a) * n).astype(np.float32)
    u, v = xyz @ eu, xyz @ ev
    s = np.sqrt(u * u + v * v)
    k = angular_distance(xyz, lat, lon) / np.maximum(s, 1e-7)
    return u * k, v * k


def rotation_matrix(axis, degrees: float) -> np.ndarray:
    """3x3 rotation about `axis` (right-handed). Apply as xyz @ R.T (see rotate)."""
    x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
    a = np.radians(degrees)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * (k @ k)


def rotate(xyz: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """Rotate (..., 3) points by a 3x3 matrix, keeping float32."""
    return xyz @ matrix.T.astype(np.float32)


def rotate_lon(xyz: np.ndarray, degrees) -> np.ndarray:
    """Shift points eastward by an angle (scalar or per-point array), i.e. rotate
    about the spin axis. An array gives differential rotation / shear."""
    a = np.radians(np.asarray(degrees, np.float32))
    c, s = np.cos(a), np.sin(a)
    x, y, z = xyz[..., 0], xyz[..., 1], xyz[..., 2]
    out = np.empty(np.broadcast_shapes(xyz.shape[:-1], a.shape) + (3,), np.float32)
    out[..., 0] = c * x + s * z
    out[..., 1] = y
    out[..., 2] = -s * x + c * z
    return out


def tilted_latlon(xyz: np.ndarray, pole_lat: float, pole_lon: float):
    """(lat, lon) in a frame whose north pole is at (pole_lat, pole_lon). The set
    lat' = 0 is a tilted great circle: use |lat'| for the Milky Way band."""
    up = direction(pole_lat, pole_lon)
    ref = np.array([0.0, 1.0, 0.0]) if abs(up[1]) < 0.99 else np.array([1.0, 0.0, 0.0])
    x = np.cross(ref, up)
    x /= np.linalg.norm(x)
    z = np.cross(x, up)
    return to_latlon(xyz @ np.stack([x, up, z], -1).astype(np.float32))


def pad_sphere(a: np.ndarray, n: int) -> np.ndarray:
    """Pad an equirect map by n pixels on every side as the sphere continues: wrap in
    longitude, and over a pole = the mirrored rows shifted by 180 degrees."""
    half = a.shape[1] // 2
    top = np.roll(a[:n][::-1], half, axis=1)
    bottom = np.roll(a[-n:][::-1], half, axis=1)
    a = np.concatenate([top, a, bottom], axis=0)
    return np.concatenate([a[:, -n:], a, a[:, :n]], axis=1)


def sample_equirect(img: np.ndarray, xyz=None, lat=None, lon=None) -> np.ndarray:
    """Bilinear lookup of an equirect map (H, W[, C]) at directions `xyz` or at
    lat/lon in degrees. Wraps in longitude and across the poles. float32 result."""
    if xyz is not None:
        lat, lon = to_latlon(xyz)
    h, w = img.shape[:2]
    x = np.mod((np.asarray(lon, np.float32) + 180.0) / 360.0 * w, w) + 0.5
    y = (90.0 - np.asarray(lat, np.float32)) / 180.0 * h + 0.5
    p = pad_sphere(img, 1).astype(np.float32)
    coords = np.stack(np.broadcast_arrays(y, x))
    if p.ndim == 2:
        return ndimage.map_coordinates(p, coords, order=1, mode="nearest", output=np.float32)
    return np.stack([ndimage.map_coordinates(p[..., c], coords, order=1, mode="nearest",
                                             output=np.float32) for c in range(p.shape[2])], -1)


def blur(field: np.ndarray, sigma_deg: float) -> np.ndarray:
    """Gaussian blur with a constant angular size on the sphere (the east-west
    kernel widens by 1/cos(lat); wrap and poles handled). (H, W[, C]) float32."""
    if field.ndim == 3:
        return np.stack([blur(field[..., c], sigma_deg) for c in range(field.shape[2])], -1)
    h, w = field.shape
    colat = np.radians((np.arange(h) + 0.5) / h * 180.0)
    # cap: once the kernel wraps the whole parallel, wider changes nothing
    sig = np.minimum(np.radians(sigma_deg) / np.sin(colat), np.pi * 2)
    k = np.arange(w // 2 + 1)
    transfer = np.exp(-0.5 * (k[None, :] * sig[:, None]) ** 2).astype(np.float32)
    f = np.fft.irfft(np.fft.rfft(field.astype(np.float32), axis=1) * transfer, n=w, axis=1)
    spx = sigma_deg / 180.0 * h
    n = min(h, int(np.ceil(4 * spx)) + 1)
    half = w // 2
    f = np.concatenate([np.roll(f[:n][::-1], half, 1), f, np.roll(f[-n:][::-1], half, 1)])
    return ndimage.gaussian_filter1d(f, spx, axis=0, mode="nearest")[n:-n].astype(np.float32)


def polar_lowpass(a: np.ndarray, sigma: float = 0.7) -> np.ndarray:
    """Remove radial streaks around the poles. Near a pole the map is much finer east-west
    than north-south, so pixel-sized detail turns into radial needles on the sphere. This
    blurs east-west only, to the angular resolution of one row (sigma in rows): nothing at
    the equator, sigma / cos(lat) columns toward the poles. Apply to linear color, height
    or masks right before encoding. (H, W[, C]) float32."""
    if a.ndim == 3:
        return np.stack([polar_lowpass(a[..., c], sigma) for c in range(a.shape[2])], -1)
    h, w = a.shape
    s = np.sin((np.arange(h) + 0.5) / h * np.pi)
    sig = sigma * np.sqrt(1 / s ** 2 - 1) * 2 * np.pi / w
    k = np.arange(w // 2 + 1)
    transfer = np.exp(-0.5 * (k[None, :] * sig[:, None]) ** 2).astype(np.float32)
    return np.fft.irfft(np.fft.rfft(a.astype(np.float32), axis=1) * transfer, n=w,
                        axis=1).astype(np.float32)


def downsample(a: np.ndarray, factor: int) -> np.ndarray:
    """Box-average by an integer factor (H and W must be divisible)."""
    h, w = a.shape[0] // factor, a.shape[1] // factor
    return a.reshape(h, factor, w, factor, *a.shape[2:]).mean(axis=(1, 3), dtype=np.float32)
