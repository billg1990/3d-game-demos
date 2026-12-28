"""Height field -> tangent-space normal map, and direction-free baked relief."""
from __future__ import annotations

import numpy as np

from .grid import blur, pad_sphere, polar_lowpass


def slopes(height, pole_clamp_deg=88.0):
    """(d/d east, d/d north) of an equirect field, per radian of arc. The 1/cos(lat)
    factor is frozen poleward of pole_clamp_deg so slopes stay finite."""
    h, w = height.shape
    p = pad_sphere(np.asarray(height, np.float32), 1)
    lat = np.radians(90.0 - (np.arange(h) + 0.5) / h * 180.0)
    c = np.maximum(np.cos(lat), np.cos(np.radians(pole_clamp_deg)))[:, None]
    de = (p[1:-1, 2:] - p[1:-1, :-2]) / (2 * (2 * np.pi / w) * c)
    dn = (p[:-2, 1:-1] - p[2:, 1:-1]) / (2 * np.pi / h)
    return de.astype(np.float32), dn.astype(np.float32)


def height_to_normal(height, strength=1.0):
    """uint8 RGB tangent-space normal map, OpenGL convention (+R east, +G north).
    height is in planet radii, so strength=1 is the true slope; use strength > 1 to
    exaggerate. polar_lowpass is applied to the height first. Relief fades out within the last ~1.5 degrees at each pole."""
    de, dn = slopes(polar_lowpass(height))
    h = height.shape[0]
    dist = (0.5 + np.minimum(np.arange(h), np.arange(h)[::-1])) / h * 180.0
    k = (strength * np.clip(dist / 1.5, 0, 1))[:, None].astype(np.float32)
    n = np.stack([-de * k, -dn * k, np.ones_like(de)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return (n * 127.5 + 128.0).clip(0, 255).astype(np.uint8)


def cavity(height, radius_deg=0.6):
    """Signed local relief, about [-1, 1]: negative in pits, positive on crests. No light
    direction implied. Normalized by its own 98th percentile."""
    d = height - blur(height, radius_deg)
    return np.clip(d / (np.percentile(np.abs(d), 98) + 1e-12), -1.5, 1.5)


def bake_relief(albedo, height, amount=0.15, radii_deg=(0.4, 1.6)):
    """Multiply subtle cavity/AO shading into a linear-RGB albedo: pits darker, crests a
    little brighter, at several scales. amount is the maximum relative change (0.1-0.2)."""
    c = sum(cavity(height, r) for r in radii_deg) / len(radii_deg)
    c = np.where(c > 0, c * 0.6, c)
    return albedo * np.clip(1 + amount * c, 0.5, 1.5)[..., None].astype(np.float32)
