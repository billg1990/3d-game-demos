"""Ribbon mesh of the river surface, written straight to GLB with numpy (no Blender, byte-identical on every run)."""
from __future__ import annotations

import json
import struct

import numpy as np

from . import design as D

ACROSS = 5                   # quads across
MARGIN = 1.5                 # the ribbon reaches this far under the banks


def ribbon(river, step=1.75):
    inside = np.abs(river.xy).max(1) <= D.SIZE / 2 + 0.4
    i0, i1 = np.nonzero(inside)[0][[0, -1]]
    n = int(round((river.s[i1] - river.s[i0]) / step))
    k = np.round(np.linspace(i0, i1, n + 1)).astype(int)
    c, t, w = river.xy[k], river.t[k], river.hw[k] + MARGIN
    right = np.stack([-t[:, 1], t[:, 0]], 1)
    u = np.linspace(-1, 1, ACROSS + 1)
    pos = c[:, None] + right[:, None] * (u[None, :, None] * w[:, None, None])
    P = np.zeros((n + 1, ACROSS + 1, 3), np.float32)
    P[..., 0], P[..., 2] = pos[..., 0], pos[..., 1]
    UV = np.zeros((n + 1, ACROSS + 1, 2), np.float32)
    UV[..., 0] = (u + 1) / 2
    UV[..., 1] = ((river.s[k] - river.s[i0]) / 4)[:, None]
    a = np.arange(n)[:, None] * (ACROSS + 1) + np.arange(ACROSS)
    b, c2, d = a + 1, a + ACROSS + 1, a + ACROSS + 2                       # a,b = left,right at row r; c2,d at r+1
    F = np.stack([a, b, d, a, d, c2], -1).reshape(-1, 3)
    P, UV = P.reshape(-1, 3), UV.reshape(-1, 2)
    nrm = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    if nrm[:, 1].sum() < 0:
        F = F[:, ::-1]
    return P, UV, F.astype(np.uint32)


def write_glb(path, P, UV, F, name="water_surface"):
    N = np.tile(np.array([0, 1, 0], np.float32), (len(P), 1))
    idx = F.reshape(-1).astype("<u2" if len(P) < 65536 else "<u4")
    blobs, views, acc = [], [], []

    def add(arr, target, ctype, kind, **extra):
        raw = arr.tobytes()
        raw += b"\0" * (-len(raw) % 4)
        views.append({"buffer": 0, "byteOffset": sum(map(len, blobs)), "byteLength": arr.nbytes, "target": target})
        blobs.append(raw)
        acc.append({"bufferView": len(views) - 1, "componentType": ctype, "count": len(arr), "type": kind, **extra})
        return len(acc) - 1

    a_pos = add(P.astype("<f4"), 34962, 5126, "VEC3", min=[float(v) for v in P.min(0)], max=[float(v) for v in P.max(0)])
    a_nrm = add(N.astype("<f4"), 34962, 5126, "VEC3")
    a_uv = add(UV.astype("<f4"), 34962, 5126, "VEC2")
    a_idx = add(idx, 34963, 5123 if idx.dtype.itemsize == 2 else 5125, "SCALAR")
    srgb = [int("3f7f7c"[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [round(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92, 6) for c in srgb]
    doc = {
        "asset": {"version": "2.0", "generator": "forest-kit water_mesh.py"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0}],
        "meshes": [{"name": name, "primitives": [{"attributes": {"POSITION": a_pos, "NORMAL": a_nrm, "TEXCOORD_0": a_uv},
                                                  "indices": a_idx, "material": 0}]}],
        "materials": [{"name": "water", "pbrMetallicRoughness": {"baseColorFactor": lin + [1.0], "metallicFactor": 0.0, "roughnessFactor": 0.1}}],
        "buffers": [{"byteLength": sum(map(len, blobs))}], "bufferViews": views, "accessors": acc,
    }
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    body = b"".join(blobs)
    out = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + 8 + len(body))
    out += struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(body), b"BIN\0") + body
    with open(path, "wb") as f:
        f.write(out)
    return len(out), len(F)
