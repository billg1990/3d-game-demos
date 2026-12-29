"""Curves, tubes, cut-out cards and a small vertex-buffer builder (numpy only).

Everything is in glTF axes: +Y up, metres, origin on the ground at the trunk centre.
"""

import numpy as np


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


class Buffers:
    """One glTF primitive: position, normal, uv, wind (uv2), colour, triangles."""

    def __init__(self):
        self.parts = {k: [] for k in ("pos", "nrm", "uv", "wind", "col", "idx")}
        self.count = 0

    def add(self, pos, nrm, uv, wind, col, idx):
        n = len(pos)
        col = np.broadcast_to(np.asarray(col, float), (n, 3)) if np.ndim(col) == 1 else col
        for key, value in zip(("pos", "nrm", "uv", "wind", "col"), (pos, nrm, uv, wind, col)):
            assert len(value) == n, key
            self.parts[key].append(np.asarray(value, float))
        self.parts["idx"].append(np.asarray(idx, np.int64).reshape(-1, 3) + self.count)
        self.count += n

    def arrays(self):
        return {k: np.concatenate(v) for k, v in self.parts.items()}

    @property
    def triangles(self):
        return sum(len(p) for p in self.parts["idx"])


# ------------------------------------------------------------------ curves


def hermite(p0, d0, p1, d1, n, tension=1.0):
    """n+1 points from p0 (leaving along d0) to p1 (arriving along d1)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    length = np.linalg.norm(p1 - p0) * tension
    m0, m1 = unit(d0) * length, unit(d1) * length
    t = np.linspace(0, 1, n + 1)[:, None]
    return ((2 * t**3 - 3 * t**2 + 1) * p0 + (t**3 - 2 * t**2 + t) * m0
            + (-2 * t**3 + 3 * t**2) * p1 + (t**3 - t**2) * m1)


def wobble(points, amount, rng):
    """Bend a curve sideways with two slow waves: crooked like wood, without kinks."""
    span = np.linalg.norm(points[-1] - points[0])
    axis = unit(points[-1] - points[0])
    t = np.linspace(0, 1, len(points))[:, None]
    push = np.zeros_like(points)
    for waves, gain in ((1.0, 1.0), (2.1, 0.55)):
        d = rng.normal(0, 1, 3)
        d -= (d @ axis) * axis
        push += unit(d) * np.sin(np.pi * waves * t + (0 if waves == 1 else rng.uniform(0, 6))) * gain
    return points + push * smoothstep(0, 0.25, t) * smoothstep(1.0, 0.8, t) * amount * span * 1.6


def at(points, t):
    """Point and direction at parameter t (0..1) of a polyline."""
    x = np.clip(t, 0, 1) * (len(points) - 1)
    i = min(int(x), len(points) - 2)
    return lerp(points[i], points[i + 1], x - i), unit(points[i + 1] - points[i])


# ------------------------------------------------------------------- tubes


def tube(buf, points, radii, sides, wind, color, tile, u_repeat=1, shape=None, roll=0.0,
         isotropy=1.0, v0=0.0):
    """Sweep a ring of `sides` vertices along a polyline.

    tile      metres covered by one texture repeat (width, height)
    u_repeat  whole repeats around the tube, so the seam always matches
    isotropy  1 = keep texels square while the girth changes, 0 = fixed metres along v
    shape     optional f(theta, points) -> radius multiplier (rings, sides)
    wind      f(positions) -> bend;  color  f(positions, normals, along) -> rgb
    """
    points, radii = np.asarray(points, float), np.asarray(radii, float)
    n = len(points)
    tangent = unit(np.gradient(points, axis=0))
    # parallel transport frame: no twisting along the branch
    side = np.zeros_like(points)
    ref = np.array([1.0, 0, 0]) if abs(tangent[0][0]) < 0.8 else np.array([0, 0, 1.0])
    side[0] = unit(ref - tangent[0] * (ref @ tangent[0]))
    for i in range(1, n):
        side[i] = unit(side[i - 1] - tangent[i] * (side[i - 1] @ tangent[i]))
    front = np.cross(side, tangent)  # side=+X, tangent=+Y -> front=+Z

    theta = np.arange(sides) / sides * 2 * np.pi + roll
    radius = np.repeat(radii[:, None], sides, 1)
    if shape is not None:
        radius = radius * shape(theta, points)
    ring = (np.sin(theta)[None, :, None] * side[:, None] + np.cos(theta)[None, :, None] * front[:, None])
    grid = points[:, None] + ring * radius[..., None]

    along = np.gradient(grid, axis=0)
    around = np.roll(grid, -1, 1) - np.roll(grid, 1, 1)
    normal = unit(np.cross(along, around) * -1.0)
    normal = np.where((normal * ring).sum(-1, keepdims=True) < 0, -normal, normal)

    step = np.linalg.norm(np.diff(points, axis=0), axis=1)
    girth = 2 * np.pi * radii * (1.0 if shape is None else shape(theta, points).mean(1))
    across = tile[0] * u_repeat                       # metres of texture laid around the tube
    squeeze = (np.maximum(girth, 1e-3) / across) ** isotropy
    rate = 1.0 / (tile[1] * 0.5 * (squeeze[:-1] + squeeze[1:]))
    v = v0 + np.concatenate([[0], np.cumsum(step * rate)])

    wrap = np.r_[np.arange(sides), 0]                 # repeat the first column for the uv seam
    pos, nrm = grid[:, wrap].reshape(-1, 3), normal[:, wrap].reshape(-1, 3)
    u = np.linspace(0, u_repeat, sides + 1)
    uv = np.stack(np.broadcast_arrays(u[None, :], -v[:, None]), -1).reshape(-1, 2)
    t = np.repeat(np.linspace(0, 1, n), sides + 1)
    bend = wind(pos)
    a = (np.arange(n - 1)[:, None] * (sides + 1) + np.arange(sides)).ravel()
    b, c, d = a + 1, a + sides + 1, a + sides + 2
    idx = np.stack([np.stack([a, b, d], 1), np.stack([a, d, c], 1)], 1).reshape(-1, 3)
    buf.add(pos, nrm, uv, np.stack([bend, np.zeros_like(bend)], 1), color(pos, nrm, t), idx)


# ------------------------------------------------------------------- cards

# A card is a small grid of points; tile = (u0, v0, u1, v1) with v0 at the image top.


def dome_card(center, normal, up, width, height, bulge):
    """Quad with a raised centre vertex: 4 triangles, never flat from any side."""
    n = unit(normal)
    y = unit(np.asarray(up, float) - n * (np.asarray(up, float) @ n))
    x = np.cross(y, n)
    corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * 0.5
    pos = np.array([center + x * (cx * width) + y * (cy * height) - n * bulge * 0.5 for cx, cy in corners]
                   + [center + n * bulge * 0.5])
    st = np.vstack([corners + 0.5, [[0.5, 0.5]]])
    return pos, st, np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])


def roof_card(spine, side, half_width, droop):
    """Card draped over a spine polyline: ridge in the middle, edges hanging by `droop`."""
    spine = np.asarray(spine, float)
    n = len(spine)
    half_width = np.broadcast_to(half_width, (n,))
    tangent = unit(np.gradient(spine, axis=0))
    side = unit(side - tangent * (tangent @ np.asarray(side, float))[:, None])
    up = np.cross(side, tangent)
    up = np.where(up[:, 1:2] < 0, -up, up)
    out = side * np.cos(droop) - up * np.sin(droop)
    out2 = -side * np.cos(droop) - up * np.sin(droop)
    pos = np.stack([spine + out2 * half_width[:, None], spine, spine + out * half_width[:, None]], 1).reshape(-1, 3)
    st = np.array([[s, t] for t in np.linspace(0, 1, n) for s in (0.0, 0.5, 1.0)])
    idx = []
    for i in range(n - 1):
        for j in range(2):
            a = i * 3 + j
            idx += [[a, a + 1, a + 4], [a, a + 4, a + 3]]
    return pos, st, np.array(idx)


def orient(pos, idx, outward):
    """Wind the triangles so that their front faces `outward` (mean direction).

    Both engines flip the shading normal on back faces of double-sided materials,
    so a card must show its front to viewers outside the crown.
    """
    a, b, c = pos[idx[:, 0]], pos[idx[:, 1]], pos[idx[:, 2]]
    face = np.cross(b - a, c - a).sum(0)
    return idx if face @ np.mean(outward, axis=0) >= 0 else idx[:, ::-1]


def tile_uv(st, tile, mirror=False, inset=5 / 1024):
    """Atlas coordinates; the inset keeps mip-mapped samples away from the neighbouring tile."""
    tile = (tile[0] + inset, tile[1] + inset, tile[2] - inset, tile[3] - inset)
    s = 1 - st[:, 0] if mirror else st[:, 0]
    return np.stack([lerp(tile[0], tile[2], s), lerp(tile[3], tile[1], st[:, 1])], 1)
