"""Measures the kit's model files, so that map.json states what the GLBs really contain (triangles, bounds).

Plain glTF reading with numpy; no Blender. Used by level.models_section().
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

_DTYPE = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
_cache: dict = {}


def read_glb(path):
    raw = Path(path).read_bytes()
    if raw[:4] != b"glTF":
        raise ValueError(f"{path}: not a GLB file")
    n = int.from_bytes(raw[12:16], "little")
    return json.loads(raw[20:20 + n]), raw[20 + n + 8:]


def accessor(doc, blob, i):
    a = doc["accessors"][i]
    v = doc["bufferViews"][a["bufferView"]]
    dt, k = np.dtype(_DTYPE[a["componentType"]]), _WIDTH[a["type"]]
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = v.get("byteStride", 0)
    if stride and stride != dt.itemsize * k:
        rows = np.frombuffer(blob, np.uint8, stride * (a["count"] - 1) + dt.itemsize * k, start)
        idx = (np.arange(a["count"])[:, None] * stride + np.arange(dt.itemsize * k)[None, :]).ravel()
        return np.frombuffer(rows[idx].tobytes(), dt).reshape(-1, k)
    return np.frombuffer(blob, dt, a["count"] * k, start).reshape(-1, k)


def measure_file(path):
    """{node name: {"triangles", "radius_m", "height_m", "min_y_m", "materials"}} for every mesh node of a GLB."""
    path = Path(path)
    key = (str(path), path.stat().st_mtime_ns, path.stat().st_size)
    if key in _cache:
        return _cache[key]
    doc, blob = read_glb(path)
    out = {}
    for nd in doc.get("nodes", []):
        if "mesh" not in nd:
            continue
        tris, pts, mats = 0, [], []
        for pr in doc["meshes"][nd["mesh"]]["primitives"]:
            p = accessor(doc, blob, pr["attributes"]["POSITION"]).astype(np.float64)
            pts.append(p)
            tris += (doc["accessors"][pr["indices"]]["count"] if "indices" in pr else len(p)) // 3
            mats.append(doc["materials"][pr["material"]]["name"] if "material" in pr else "")
        p = np.concatenate(pts)
        out[nd["name"]] = {"triangles": int(tris), "radius_m": round(float(np.hypot(p[:, 0], p[:, 2]).max()), 2),
                           "height_m": round(float(p[:, 1].max()), 2), "min_y_m": round(float(p[:, 1].min()), 2), "materials": mats}
    _cache[key] = out
    return out
