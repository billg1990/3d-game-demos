"""Reading a finished forest map. Stable API, imported by the other tools (no bpy, no generator code).

    m = load_map("shared/forest-kit")            # or a path to a .json file
    H = load_heights(m, "shared/forest-kit")     # float32 (n, n), row 0 = north edge
    y = height_at(H, m, x, z)                    # bilinear, vectorized
    for model_id, rows in iter_instances(m): ... # rows: (count, 5) x, y, z, yaw, scale
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def _split(path):
    p = Path(path)
    return (p.parent, p) if p.suffix == ".json" else (p, p / "map.json")


def load_map(path) -> dict:
    return json.loads(_split(path)[1].read_text())


def load_heights(m: dict, path) -> np.ndarray:
    folder, _ = _split(path)
    t = m["terrain"]
    n = t["samples"]
    raw = np.fromfile(folder / t["height_file"], dtype="<u2")
    if raw.size != n * n:
        raise ValueError(f"{t['height_file']}: {raw.size} values, expected {n * n}")
    return dequantize(raw.reshape(n, n), t["height_min_m"], t["height_max_m"])


def dequantize(raw, hmin, hmax) -> np.ndarray:
    return (hmin + raw.astype(np.float64) / 65535.0 * (hmax - hmin)).astype(np.float32)


def grid_sample(heights, size_m, x, z):
    """Bilinear lookup in a vertex grid that spans the whole world (schema 4.1)."""
    n = heights.shape[0]
    cell = size_m / (n - 1)
    fx = np.clip((np.asarray(x, np.float64) + size_m / 2) / cell, 0, n - 1)
    fz = np.clip((np.asarray(z, np.float64) + size_m / 2) / cell, 0, n - 1)
    i = np.minimum(fx.astype(np.int64), n - 2)
    j = np.minimum(fz.astype(np.int64), n - 2)
    tx, tz = fx - i, fz - j
    a = heights[j, i] * (1 - tx) + heights[j, i + 1] * tx
    b = heights[j + 1, i] * (1 - tx) + heights[j + 1, i + 1] * tx
    return a * (1 - tz) + b * tz


def height_at(heights, m: dict, x, z):
    return grid_sample(heights, m["world"]["size_m"], x, z)


def iter_instances(m: dict):
    for e in m["instances"]:
        yield e["model"], np.asarray(e["data"], np.float64).reshape(-1, 5)
