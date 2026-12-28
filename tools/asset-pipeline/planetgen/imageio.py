"""PNG output with maximum compression, atomic replacement and size reporting."""
from __future__ import annotations

import io
import os
from pathlib import Path

import numpy as np
from PIL import Image


def _write(path, data: bytes) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)  # parallel workers never see a half-written file
    return len(data)


def _encode(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True, compress_level=9)
    return buf.getvalue()


def save_png(path, array) -> int:
    """Save a uint8 (H, W[, 3|4]) array; creates parent dirs, returns the byte size."""
    a = np.asarray(array)
    if a.dtype != np.uint8:
        raise TypeError(f"{path}: expected uint8, got {a.dtype} (use color.to_uint8)")
    return _write(path, _encode(Image.fromarray(a)))


def save_preview(path, array, max_bytes=None) -> int:
    """Save a preview; if larger than max_bytes, fall back to a 256-color palette and
    then to smaller sizes. Never use for shipped assets."""
    img = Image.fromarray(np.asarray(array, np.uint8)).convert("RGB")
    data = _encode(img)
    if max_bytes and len(data) > max_bytes:
        size = 1.0
        while len(data) > max_bytes and size > 0.4:
            small = img if size == 1.0 else img.resize(
                (int(img.width * size), int(img.height * size)), Image.LANCZOS)
            data = _encode(small.quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
            size -= 0.1
    return _write(path, data)


def load_png(path) -> np.ndarray:
    """uint8 array, RGB or RGBA (a greyscale file comes back as three equal channels)."""
    with Image.open(path) as im:
        return np.asarray(im.convert("RGBA" if "A" in im.getbands() else "RGB"))


def resize(array, width, height) -> np.ndarray:
    """High-quality resize of a uint8 image (previews, thumbnails)."""
    return np.asarray(Image.fromarray(array).resize((width, height), Image.LANCZOS))
