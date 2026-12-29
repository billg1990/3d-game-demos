"""From height + colour to the shipped maps, and the numbers that judge them."""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageFile

from .noise import blur

ImageFile.MAXBLOCK = 2 ** 23  # Pillow's buffer is one byte per pixel: a 4:4:4 normal map can need more and then fails
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def lin(c):
    """'#rrggbb' or sRGB 0..1 array -> linear float32."""
    if isinstance(c, str):
        c = np.array([int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4).astype(np.float32)


def srgb(c):
    c = np.clip(np.asarray(c, np.float32), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055).astype(np.float32)


def palette(*cols):
    return np.stack([lin(c) for c in cols])


def halve(a, f):
    """Box average by an integer factor (supersampled canvas -> output)."""
    if f == 1:
        return a
    n = a.shape[0] // f
    return a.reshape(n, f, n, f, *a.shape[2:]).mean(axis=(1, 3))


def cavity(h, ppm, sizes=(0.006, 0.018, 0.05), depth=(0.004, 0.009, 0.018)):
    """0 = open, 1 = deep in a gap: how far the surface lies below its blurred surroundings, at three
    sizes (metres). No light direction, so it may go into the albedo."""
    out = 0
    for s, d in zip(sizes, depth):
        out = out + np.clip((blur(h, s * ppm) - h) / d, 0, 1)
    return out / len(sizes)


def ridge(h, ppm, size=0.012, depth=0.006):
    """0..1: stands above its surroundings (worn, catches dust): the painter's edge highlight."""
    return np.clip((h - blur(h, size * ppm)) / depth, 0, 1)


def flatten(c, sigma_px, amount=0.9):
    """Remove brightness and hue drift larger than sigma: that drift is what shows as a grid at distance."""
    low = blur(c, sigma_px)
    return c * (c.mean(axis=(0, 1)) / np.maximum(low, 1e-4)) ** amount


def match_mean(c, target_hex, rounds=6, lo=40 / 255, hi=235 / 255):
    """Scale channels until the mean of the sRGB bytes is the target; keep the texels in the albedo range.
    Out-of-range values are compressed softly, not clipped."""
    want = np.array([int(target_hex[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255
    s = srgb(c)
    for _ in range(rounds):
        s = s * (want / s.mean(axis=(0, 1)))
        s = np.where(s < lo + 0.012, lo + 0.012 * np.exp((s - lo - 0.012) / 0.012), s)
        s = np.where(s > hi - 0.06, hi - 0.06 * np.exp(-(s - hi + 0.06) / 0.06), s)
    return s


def slopes(h, tile):
    """Central differences on the torus: (dh/dx, dh/dy) with y UP the image."""
    d = 2 * tile / h.shape[0]
    return (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / d, (np.roll(h, 1, 0) - np.roll(h, -1, 0)) / d


def normals(h, tile, strength=1.0, max_slope=1.2, factor=1, soft=0.0):
    """Unit normals (OpenGL: +X right, +Y up). Slopes are compressed softly towards max_slope, because a
    blade edge or pebble rim is a cliff that would only give aliasing. Averaged as slopes when shrinking; `soft` blurs them (output pixels), which
    removes sparkle and lets the JPEG be half the size at the same quality."""
    sx, sy = slopes(h, tile)
    sx, sy = sx * strength, sy * strength
    k = 1 / np.sqrt(1 + (sx * sx + sy * sy) / max_slope ** 2)
    sx, sy = halve(sx * k, factor), halve(sy * k, factor)
    if soft:
        sx, sy = blur(sx, soft), blur(sy, soft)
    v = np.stack([-sx, -sy, np.ones_like(sx)], -1)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def encode_normal(v):
    return np.clip(v * 127.5 + 128, 0, 255).astype(np.uint8)  # 128 = exactly flat


def decode_normal(b):
    return (np.asarray(b, np.float32) - 128) / 127.5


def to8(s):
    return (np.clip(s, 0, 1) * 255 + 0.5).astype(np.uint8)


def jpeg_bytes(a, quality, subsampling):
    b = io.BytesIO()
    Image.fromarray(a).save(b, "JPEG", quality=quality, subsampling=subsampling, optimize=True)
    return b.getvalue()


def load(path_or_bytes):
    src = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes
    return np.asarray(Image.open(src).convert("RGB"))


# ---------------------------------------------------------------- numbers

def seam(a):
    """Across-the-wrap difference over the interior one, (left-right, top-bottom). 1.0 = seamless."""
    a = np.asarray(a, np.float32)
    lr = np.abs(a[:, 0] - a[:, -1]).mean() / np.abs(np.diff(a, axis=1)).mean()
    tb = np.abs(a[0] - a[-1]).mean() / np.abs(np.diff(a, axis=0)).mean()
    return round(float(lr), 3), round(float(tb), 3)


def flatness(a8, sigma=64):
    """Std of the luminance (sRGB levels) after a wrap blur: below about 2.5 no grid shows at distance."""
    y = np.asarray(a8, np.float32) @ LUMA
    return float(blur(y, sigma * a8.shape[0] / 1024).std())


def normal_stats(b):
    v = decode_normal(b)
    ln = np.linalg.norm(v, axis=-1)
    ang = np.degrees(np.arccos(np.clip(v[..., 2] / np.maximum(ln, 1e-6), -1, 1)))
    return {"mean_angle_deg": round(float(ang.mean()), 2), "p99_angle_deg": round(float(np.percentile(ang, 99)), 2),
            "unit_length_error_mean": round(float(np.abs(ln - 1).mean()), 4),
            "unit_length_error_p99": round(float(np.percentile(np.abs(ln - 1), 99)), 4)}


def mean_hex(a8):
    return "#%02x%02x%02x" % tuple(int(round(v)) for v in np.asarray(a8, np.float64).mean(axis=(0, 1)))
