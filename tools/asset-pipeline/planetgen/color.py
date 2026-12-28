"""Color: sRGB <-> linear, ramps interpolated in linear light, blending, grading.

Working convention: colors are float32 LINEAR RGB in [0, 1] of shape (..., 3) until
to_uint8() encodes them to 8-bit sRGB at the very end.
"""
from __future__ import annotations

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def srgb_to_linear(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4).astype(np.float32)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, np.float32), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055).astype(np.float32)


def parse_color(c) -> np.ndarray:
    """'#rrggbb' or an sRGB (r, g, b) tuple (0-255 if any value > 1) -> linear RGB."""
    if isinstance(c, str):
        c = [int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    a = np.asarray(c, np.float32)
    if a.max() > 1:
        a = a / 255
    return srgb_to_linear(a)


def ramp(t, stops, smooth=True):
    """Color ramp. stops = [(position, color), ...] with sRGB colors (hex or tuple);
    interpolated in linear light (smooth=True eases at stops). Returns linear RGB."""
    stops = sorted(stops, key=lambda s: s[0])
    x = np.array([s[0] for s in stops], np.float64)
    cols = np.stack([parse_color(s[1]) for s in stops])
    n = 4096
    q = np.linspace(x[0], x[-1], n)
    i = np.clip(np.searchsorted(x, q, "right") - 1, 0, len(x) - 2)
    f = np.clip((q - x[i]) / np.maximum(x[i + 1] - x[i], 1e-9), 0, 1)
    if smooth:
        f = f * f * (3 - 2 * f)
    lut = (cols[i] * (1 - f[:, None]) + cols[i + 1] * f[:, None]).astype(np.float32)
    idx = np.clip((np.asarray(t, np.float32) - x[0]) / (x[-1] - x[0]) * (n - 1) + 0.5, 0, n - 1)
    return lut[idx.astype(np.int32)]


def _w(m):
    m = np.asarray(m, np.float32)
    return m[..., None] if m.ndim >= 2 else m


def mix(a, b, mask):
    """a where mask = 0, b where mask = 1. a/b: images or a single color; mask: (H, W)."""
    a, b = (parse_color(c) if isinstance(c, (str, tuple)) else c for c in (a, b))
    m = _w(mask)
    return a * (1 - m) + b * m


def multiply(a, factor):
    """Scale brightness by a scalar or (H, W) factor."""
    return a * _w(factor)


def overlay(a, layer, amount=1.0):
    """Overlay blend with a grey (H, W) or RGB layer around 0.5 (0.5 = no change)."""
    layer = np.asarray(layer, np.float32)
    layer = layer[..., None] if layer.ndim == 2 else layer
    o = np.where(a < 0.5, 2 * a * layer, 1 - 2 * (1 - a) * (1 - layer))
    return a + (o - a) * _w(amount)


def screen(a, b):
    """1 - (1-a)(1-b): additive light that does not clip."""
    return 1 - (1 - a) * (1 - b)


def adjust(rgb, saturation=1.0, contrast=1.0, brightness=1.0, pivot=0.18):
    """Saturation (around luma), contrast (power around the linear pivot), brightness."""
    l = (rgb @ LUMA)[..., None]
    out = l + (rgb - l) * _w(saturation)
    if np.any(np.asarray(contrast) != 1):
        out = pivot * (np.maximum(out, 0) / pivot) ** _w(contrast)
    return out * _w(brightness)


def to_uint8(rgb, alpha=None):
    """Encode linear RGB to 8-bit sRGB; optional (H, W) alpha in [0, 1] -> RGBA."""
    out = (linear_to_srgb(rgb) * 255 + 0.5).astype(np.uint8)
    if alpha is None:
        return out
    a = (np.clip(alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
    return np.dstack([out, a])
