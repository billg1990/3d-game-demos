"""Small geometry kit: everything the outfit is made of is a rectangular grid of points ("loft"), so every part has a
clean UV rectangle measured in metres, which paint.py fills with a procedural texture."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


class Part:
    """verts (n,3), faces, per-corner uv in metres (origin at tile corner), weights {bone: array}, material name."""
    def __init__(self, name, P, faces, luv, size, mat, W=None):
        self.name, self.P, self.faces, self.luv, self.size, self.mat = name, P, faces, luv, size, mat
        self.W = W or {}
        self.edge = dict(v0=0, v1=size[1], u0=0, u1=size[0], closed=True); self.scale = 1.0; self.mirror_of = None

    def tris(self):
        return sum(len(f) - 2 for f in self.faces)


class Body:
    """Ray casts and weight lookups against the (never shipped) MakeHuman surface."""
    def __init__(self, co, faces, W, masks):
        self.co, self.W, self.bones = co, W, list(W)
        self.WM = np.stack([W[b] for b in self.bones], 1)
        self.trees = {}
        for k, m in masks.items():
            fs = [f for f in faces if all(m[i] for i in f)]
            tris = [(f[0], f[i], f[i + 1]) for f in fs for i in range(1, len(f) - 1)]
            self.trees[k] = (BVHTree.FromPolygons(co.tolist(), tris), tris)

    def radius(self, key, c, d, far=0.6, default=np.nan):
        """Outermost surface distance from c along d."""
        o = Vector(c + d * far)
        h = self.trees[key][0].ray_cast(o, Vector(-d), far)
        return far - h[3] if h[0] is not None else default

    def weights_at(self, P, key):
        t, tris = self.trees[key]
        out = np.zeros((len(P), len(self.bones)))
        for i, p in enumerate(P):
            loc, n, fi, d = t.find_nearest(Vector(p))
            a, b, c = tris[fi]
            A, B, C = self.co[a], self.co[b], self.co[c]
            v0, v1, v2 = B - A, C - A, np.array(loc) - A
            d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
            den = d00 * d11 - d01 * d01
            v = (d11 * d20 - d01 * d21) / den if den else 0; w = (d00 * d21 - d01 * d20) / den if den else 0
            out[i] = np.clip([1 - v - w, v, w], 0, 1) @ self.WM[[a, b, c]]
        out /= np.maximum(out.sum(1, keepdims=True), 1e-9)
        return {b: out[:, j] for j, b in enumerate(self.bones) if out[:, j].max() > 1e-4}


def fill_nan(r):
    r = r.copy()
    for row in r:
        m = np.isnan(row)
        if m.all():
            continue
        if m.any():
            x = np.arange(len(row)); n = len(row)
            xs = np.concatenate([x[~m] - n, x[~m], x[~m] + n]); ys = np.tile(row[~m], 3)
            row[m] = np.interp(x[m], xs, ys)
    ok = ~np.isnan(r[:, 0])
    if not ok.all():
        idx = np.arange(len(r))
        for j in range(r.shape[1]):
            r[~ok, j] = np.interp(idx[~ok], idx[ok], r[ok, j])
    return r


def sections(body, key, C, X, Y, th, s_th=1.0, s_t=1.0, closed=True):
    """Sample body radii on the sections (C[i]; X[i], Y[i]) at angles th; smooth in both directions."""
    r = np.array([[body.radius(key, C[i], np.cos(a) * X[i] + np.sin(a) * Y[i]) for a in th] for i in range(len(C))])
    r = fill_nan(r)
    if s_th:
        r = gaussian_filter1d(r, s_th, axis=1, mode="wrap" if closed else "nearest")
    if s_t:
        r = gaussian_filter1d(r, s_t, axis=0, mode="nearest")
    return r


def place(C, X, Y, th, r):
    c, s = np.cos(th), np.sin(th)
    return C[:, None] + r[..., None] * (c[None, :, None] * X[:, None] + s[None, :, None] * Y[:, None])


def grid_normals(P, closed):
    if closed:
        du = np.roll(P, -1, 1) - np.roll(P, 1, 1)
    else:
        du = np.gradient(P, axis=1)
    dv = np.gradient(P, axis=0)
    return unit(np.cross(du, dv))


def loft(name, P, mat, closed=True, thick=0.0, lip=2, roll=0.0, outward=None, scale=1.0):
    """Turn an (nt, nth, 3) grid into a Part. `thick` folds the free edges inwards (a lip `lip` rows wide) so plates have
    visible thickness; `roll` swells the last rows outwards like a rolled edge."""
    nt, nh = P.shape[:2]
    N = grid_normals(P, closed)
    mid = P.mean((0, 1)) if outward is None else np.asarray(outward)
    flip = np.sum((P - mid) * N) < 0
    if flip:
        N = -N
    if roll:
        e = np.zeros((nt, nh)); e[[0, -1]] = 1
        if not closed:
            e[:, [0, -1]] = 1
        P = P + N * (roll * e)[..., None]
    ri = list(range(nt)); rd = [0.0] * nt
    ci = list(range(nh)); cd = [0.0] * nh
    if thick:
        # inner rows follow the outer surface in small steps and sink a little deeper, so the chord between them never
        # cuts through a curved plate
        q = sorted(set(range(lip, 0, -(3 if lip > 4 else 2))) | {0}, reverse=True); dq = [thick * (1 + 0.8 * i / lip) for i in q]
        nlip = len(q)
        ri = [min(i, nt - 1) for i in q] + ri + [max(nt - 1 - i, 0) for i in q[::-1]]; rd = dq + rd + dq[::-1]
        if not closed:
            ci = [min(i, nh - 1) for i in q] + ci + [max(nh - 1 - i, 0) for i in q[::-1]]; cd = dq + cd + dq[::-1]
    if closed:
        ci = ci + [0]; cd = cd + [0.0]           # duplicate seam column for the UVs; welded below
    G = P[np.ix_(ri, ci)]
    D = np.maximum(np.array(rd)[:, None], np.array(cd)[None, :])
    G = G - N[np.ix_(ri, ci)] * D[..., None]
    m, n = G.shape[:2]
    lu = np.linalg.norm(np.diff(G, axis=1), axis=2); lv = np.linalg.norm(np.diff(G, axis=0), axis=2)
    U = np.concatenate([[0], np.cumsum(np.percentile(lu, 75, axis=0))])
    V = np.concatenate([[0], np.cumsum(np.percentile(lv, 75, axis=1))])
    vid = np.arange(m * n).reshape(m, n)
    if closed:
        vid = np.arange(m * (n - 1)).reshape(m, n - 1); vid = np.concatenate([vid, vid[:, :1]], 1)
        V3 = G[:, :-1].reshape(-1, 3)
    else:
        V3 = G.reshape(-1, 3)
    faces, luv = [], []
    for i in range(m - 1):
        for j in range(n - 1):
            q = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            if flip:
                q = q[::-1]
            f = [int(vid[a]) for a in q]
            pts = V3[f]
            # drop degenerate quads (poles)
            keep = [k for k in range(4) if np.linalg.norm(pts[k] - pts[k - 1]) > 1e-6]
            if len(keep) < 3:
                continue
            faces.append([f[k] for k in keep]); luv.append([(U[q[k][1]], V[q[k][0]]) for k in keep])
    part = Part(name, V3, faces, luv, (U[-1], V[-1]), mat)
    k = nlip if thick else 0                         # where the visible outside of the plate lies inside the tile
    part.edge = dict(v0=V[k], v1=V[-1 - k], u0=U[0 if closed else k], u1=U[-1 if closed else -1 - k], closed=closed)
    part.scale = scale                            # texture density multiplier
    return part


def box(name, c, size, mat, axes=np.eye(3), bevel=0.25):
    """Bevelled box as a loft (a superellipse tube with pinched ends)."""
    hx, hy, hz = np.asarray(size) / 2
    b = min(hx, hy, hz) * bevel
    th = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    def ring(ax, ay):
        cx, sx = np.cos(th), np.sin(th); e = 0.35
        return np.stack([ax * np.sign(cx) * np.abs(cx) ** e, ay * np.sign(sx) * np.abs(sx) ** e], 1)
    rows = [(0.0, 0.0, -hz), (hx - b, hy - b, -hz), (hx, hy, -hz + b), (hx, hy, hz - b), (hx - b, hy - b, hz), (0.0, 0.0, hz)]
    P = np.stack([np.column_stack([ring(x, y), np.full(16, z)]) for x, y, z in rows])
    return loft(name, np.asarray(c) + P @ np.asarray(axes).T, mat)


def path_frames(pts, up):
    """Section frames along a polyline: T tangent, X = up made perpendicular, Y = T x X."""
    pts = np.asarray(pts, float)
    T = unit(np.gradient(pts, axis=0))
    up = np.broadcast_to(np.asarray(up, float), pts.shape)
    X = unit(up - T * np.sum(T * up, 1, keepdims=True))
    return X, np.cross(T, X)


def mirror(part):
    """Right-hand twin: x -> -x, bone sides swapped, same UV tile (the texture is shared)."""
    q = Part(part.name.replace(".L", ".R"), part.P * [-1, 1, 1], [f[::-1] for f in part.faces],
             [l[::-1] for l in part.luv], part.size, part.mat)
    sw = lambda b: b[:-1] + {"L": "R", "R": "L"}[b[-1]] if b[-2:] in (".L", ".R") else b
    q.W = {sw(b): w for b, w in part.W.items()}
    q.edge, q.scale, q.mirror_of = part.edge, part.scale, part.name
    return q


def hull_radius(r, th):
    """Replace a polar section by its convex hull (cloth and plates span hollows, they do not follow them)."""
    from scipy.spatial import ConvexHull
    out = r.copy()
    for i, row in enumerate(r):
        p = np.column_stack([row * np.cos(th), row * np.sin(th)])
        e = ConvexHull(p).equations                # n.x + d <= 0
        den = e[:, :2] @ np.stack([np.cos(th), np.sin(th)])
        t = np.where(den > 1e-9, -e[:, 2:3] / np.where(den > 1e-9, den, 1), np.inf)
        out[i] = t.min(0)
    return out
