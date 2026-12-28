"""Masks and scalar fields: smoothstep, ellipses, unions, latitude profiles, polygons."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

from . import noise
from .grid import local_frame, sphere_grid


def smoothstep(edge0, edge1, x):
    """0 below edge0, 1 above edge1, smooth between; edge0 > edge1 inverts."""
    t = np.clip((x - edge0) / (edge1 - edge0), 0, 1)
    return t * t * (3 - 2 * t)


def remap(x, in0, in1, out0=0.0, out1=1.0):
    """Linear remap with clamping."""
    return out0 + (out1 - out0) * np.clip((x - in0) / (in1 - in0), 0, 1)


def ellipse(xyz, lat, lon, a, b=None, rotation=0.0):
    """Approximate signed distance in degrees to an ellipse on the sphere: positive inside.
    a: semi-axis (degrees) along local east, b: along north, rotation counter-clockwise."""
    b = a if b is None else b
    u, v = local_frame(xyz, lat, lon, rotation)
    q = np.sqrt((u / a) ** 2 + (v / b) ** 2)
    g = np.sqrt((u / a ** 2) ** 2 + (v / b ** 2) ** 2)
    return np.where(q < 1e-3, min(a, b), (1 - q) * q / np.maximum(g, 1e-9)).astype(np.float32)


def smooth_union(fields, k=2.0):
    """Smooth maximum of signed fields (positive inside); k = blend width in their units."""
    fields = iter(fields)
    out = next(fields)
    for f in fields:
        h = np.maximum(k - np.abs(out - f), 0) / k
        out = np.maximum(out, f) + h * h * k * 0.25
    return out


def lat_profile(lat, stops):
    """Smooth monotone interpolation of [(latitude, value), ...] at `lat` (degrees).
    Values may be scalars or tuples. The base of any banding or climate zoning."""
    stops = sorted(stops, key=lambda s: s[0])
    x = np.array([s[0] for s in stops], float)
    y = np.array([s[1] for s in stops], float)
    table_x = np.linspace(-90, 90, 4097)
    table = PchipInterpolator(x, y)(np.clip(table_x, x[0], x[-1])).astype(np.float32)
    f = np.clip((np.asarray(lat, np.float32) + 90) / 180 * 4096, 0, 4096)
    i = np.minimum(f.astype(np.int32), 4095)
    t = f - i
    if table.ndim > 1:
        t = t[..., None]
    return table[i] * (1 - t) + table[i + 1] * t


def rasterize_polygons(polygons, width, height, supersample=2):
    """Coverage mask in [0, 1] of polygons given as lists of rings [(lon, lat), ...]
    (GeoJSON order: first ring = exterior, others = holes)."""
    w, h = width * supersample, height * supersample
    img = Image.new("L", (w, h), 0)
    for rings in polygons:
        layer = Image.new("L", (w, h), 0) if len(rings) > 1 else img
        d = ImageDraw.Draw(layer)
        for i, ring in enumerate(rings):
            pts = [((lo + 180) / 360 * w - 0.5, (90 - la) / 180 * h - 0.5) for lo, la, *_ in ring]
            if len(pts) >= 3:
                d.polygon(pts, fill=0 if i else 255)
        if layer is not img:
            img.paste(255, mask=layer)
    return np.asarray(img.resize((width, height), Image.BOX), np.float32) / 255


def geojson_polygons(geojson: dict) -> list:
    """Every polygon of a parsed GeoJSON FeatureCollection, for rasterize_polygons."""
    out = []
    for f in geojson["features"]:
        g = f.get("geometry") or {}
        if g.get("type") == "Polygon":
            out.append(g["coordinates"])
        elif g.get("type") == "MultiPolygon":
            out.extend(g["coordinates"])
    return out


def mask_distance(mask, max_deg=30.0):
    """Signed great-circle distance (degrees) to the 0.5 contour of an equirect mask,
    positive inside, clipped to max_deg: coast shading, shelves, inland gradients."""
    m = np.asarray(mask) > 0.5
    h, w = m.shape
    edge = m != np.roll(m, 1, 1)
    edge[1:] |= m[1:] != m[:-1]
    xyz = sphere_grid(w, h).xyz
    if not edge.any():
        return np.where(m, max_deg, -max_deg).astype(np.float32)
    lim = 2 * np.sin(np.radians(max_deg) / 2)
    d, _ = cKDTree(xyz[edge]).query(xyz.reshape(-1, 3), distance_upper_bound=lim,
                                 workers=max(1, noise.THREADS))
    d = np.degrees(2 * np.arcsin(np.minimum(d, lim) / 2)).reshape(h, w)
    return np.where(m, d, -d).astype(np.float32)
