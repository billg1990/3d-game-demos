"""UV layout: how many texels every triangle deserves, cutting into charts, packing.

    demand   for every triangle, the texel density that the closest first-person camera which can see
             it would need (rays from the eye positions of the clips), so nobody hand-tunes numbers
    charts   flat regions grown over the triangles together with their bevels
    pack     islands as pixel masks, largest first, each at the first free place, also inside the holes
             of larger islands; the free places come from one FFT convolution per orientation

Compared with Blender's smart projection and packing on the round-1 model, the atlas went from 46 %
to 83 % full. The number of islands did not fall (1,921 before, about 2,200 now, with more parts).

Everything is ordered by index, so the layout is the same in every run.
"""
import math
from functools import lru_cache

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageDraw
from scipy import fft, ndimage
from scipy.spatial import ConvexHull

import rifle_spec as S

# (eye position, viewing direction, weight) in body space, read off the clips (r1 timings: idle; aiming; reload at 0.3,
# 0.9, 1.8 and 2.1 s; inspect at 1.8, 2.0, 2.4, 2.8 and 3.0 s).  The low weights are moments of a fast swing
# (inspect at 2.1 and 2.2 s, draw), when the camera brushes past the stock.
VIEWPOINTS = (
    ((-0.110, -0.203, 0.171), (0.07, 1.00, -0.03), 1.0), ((0.000, -0.150, 0.132), (0.00, 1.00, 0.00), 1.0),
    ((-0.287, -0.160, -0.048), (0.58, 0.81, 0.10), 1.0), ((-0.284, -0.144, -0.090), (0.63, 0.76, 0.18), 1.0),
    ((-0.261, -0.181, 0.005), (0.45, 0.89, 0.06), 1.0), ((-0.208, -0.204, 0.085), (0.31, 0.95, -0.02), 1.0),
    ((-0.331, -0.125, -0.025), (0.67, 0.74, 0.08), 1.0), ((-0.297, -0.172, 0.029), (0.59, 0.81, -0.03), 1.0),
    ((0.266, -0.178, -0.054), (-0.54, 0.83, 0.12), 1.0), ((0.303, -0.161, -0.009), (-0.63, 0.78, 0.04), 1.0),
    ((0.260, -0.187, 0.053), (-0.55, 0.84, -0.03), 1.0), ((-0.130, -0.235, 0.080), (0.25, 0.96, -0.10), 0.35),
    ((0.108, -0.268, 0.111), (-0.21, 0.96, -0.19), 0.35), ((0.089, -0.255, 0.264), (0.41, 0.90, 0.15), 0.35))
FOCAL_PIXELS = 1080 / 2 / math.tan(math.radians(S.VIEW_FOV_DEG / 2))        # of a 1080p picture
HALF_ANGLE = math.radians(46)                        # half the picture's diagonal
UNSEEN = (0.35, 0.90)                                # px/mm for closed-in faces and for open ones no viewpoint sees
CEILING = 7.0                                        # px/mm; the sight block is closer than any texture could satisfy
GROW_ANGLE = math.radians(57)                        # a chart takes faces up to this angle from its first face
GRID = 1024                                          # packing resolution; one free cell stays between islands


def measure_demand(co, tris, normals, node, openness):
    """Texels per millimetre that each triangle should get (relative; pack() scales all of them alike)."""
    trees = [BVHTree.FromPolygons([Vector(v) for v in co], tris[node == i].tolist()) for i in range(node.max() + 1)]
    corners = co[tris]
    centre = corners.mean(axis=1)
    samples = np.concatenate([centre[:, None], centre[:, None] + 0.85 * (corners - centre[:, None])], axis=1) + normals[:, None] * 3e-5
    demand = np.where(openness > 0.04, UNSEEN[1], UNSEEN[0]).astype(float)
    for eye, look, weight in VIEWPOINTS:
        eye, look = np.array(eye), np.array(look) / np.linalg.norm(look)
        ray = samples - eye
        distance = np.linalg.norm(ray, axis=2)
        facing = -(ray * normals[:, None]).sum(axis=2) / distance
        candidate = (facing > 0.03) & ((ray @ look) / distance > math.cos(HALF_ANGLE)) & (distance > 0.02)
        wanted = weight * FOCAL_PIXELS / (distance * 1000) * np.sqrt(np.clip(facing, 0.2, 1.0))
        for i in np.flatnonzero((candidate & (wanted > demand[:, None])).any(axis=1)):
            for k in range(4):
                if candidate[i, k] and wanted[i, k] > demand[i]:
                    start = Vector(samples[i, k])
                    if trees[node[i]].ray_cast(start, Vector(-ray[i, k]), distance[i, k])[0] is None:
                        demand[i] = wanted[i, k]
    return np.minimum(demand, CEILING)


# ------------------------------------------------------------------------ charts


def neighbours(tris):
    """(triangle, triangle, vertex, vertex) for every edge shared by exactly two triangles."""
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    owner = np.tile(np.arange(len(tris)), 3)
    key = np.sort(edges, axis=1)
    order = np.lexsort((owner, key[:, 1], key[:, 0]))
    key, owner = key[order], owner[order]
    same = (key[1:] == key[:-1]).all(axis=1)
    return np.column_stack([owner[:-1][same], owner[1:][same], key[:-1][same]])


def make_charts(co, tris, normals, area):
    """Chart number of every triangle: grown from the largest free triangle over its neighbours."""
    links = [[] for _ in tris]
    for a, b, v, w in neighbours(tris).tolist():
        length = float(np.linalg.norm(co[v] - co[w]))
        links[a].append((b, length))
        links[b].append((a, length))
    chart = np.full(len(tris), -1)
    axes = []

    def grow(seed, limit, allowed=None):
        number, stack = len(axes), [seed]
        axes.append(normals[seed])
        chart[seed] = number
        while stack:
            for other, _ in links[stack.pop()]:
                if chart[other] < 0 and normals[other] @ normals[seed] > limit and (allowed is None or allowed[other]):
                    chart[other] = number
                    stack.append(other)

    for seed in np.argsort(-area, kind="stable"):
        if chart[seed] < 0:
            grow(seed, math.cos(GROW_ANGLE))
    # leftover slivers join the neighbour they share the longest border with, if that one can still see them
    for _ in range(3):
        size = np.bincount(chart, area, len(axes))
        for i in np.flatnonzero(size[chart] < 1.5e-6):
            border = {}
            for other, length in links[i]:
                if chart[other] != chart[i] and normals[i] @ axes[chart[other]] > 0.22 and size[chart[other]] > size[chart[i]]:
                    border[chart[other]] = border.get(chart[other], 0) + length
            if border:
                chart[i] = max(sorted(border), key=border.get)
    # a flat projection may still fold over itself: cut such charts again, stricter
    for number in range(len(axes)):
        members = np.flatnonzero(chart == number)
        if len(members) and _folds(_project(co[tris[members]], axes[number])):
            allowed = chart == number
            chart[members] = -1
            for seed in members[np.argsort(-area[members], kind="stable")]:
                if chart[seed] < 0:
                    grow(seed, math.cos(math.radians(25)), allowed)
    return np.unique(chart, return_inverse=True)[1]


def _project(corners, axis):
    """Corner positions (..., 3) on the plane across `axis`, seen from outside, not mirrored."""
    helper = np.eye(3)[np.argmin(np.abs(axis))]
    u = np.cross(helper, axis)
    u /= np.linalg.norm(u)
    return np.stack([corners @ u, corners @ np.cross(axis, u)], axis=-1)


def _folds(flat):
    """Do triangles of one flattened chart cover each other? Compares the summed with the covered area."""
    low = flat.reshape(-1, 2).min(axis=0)
    scale = 400 / max(float((flat.reshape(-1, 2).max(axis=0) - low).max()), 1e-9)
    canvas = np.zeros((402, 402), np.int32)
    centres = np.moveaxis(np.mgrid[0:402, 0:402], 0, -1)[..., ::-1]
    for triangle in (flat - low) * scale:
        x0, y0 = np.floor(triangle.min(axis=0)).astype(int)
        x1, y1 = np.ceil(triangle.max(axis=0)).astype(int) + 1
        p = centres[y0:y1, x0:x1] + 0.37
        inside = np.ones(p.shape[:2], bool)
        for k in range(3):
            a, b = triangle[k], triangle[(k + 1) % 3]
            inside &= (b[0] - a[0]) * (p[..., 1] - a[1]) - (b[1] - a[1]) * (p[..., 0] - a[0]) > 0
        canvas[y0:y1, x0:x1] += inside
    return (canvas > 1).sum() > 12


# ----------------------------------------------------------------------- packing


def flatten(co, tris, normals, area, chart, demand):
    """Every chart as 2D triangles in "wanted texels", turned to its smallest bounding box."""
    islands = []
    for number in range(chart.max() + 1):
        members = np.flatnonzero(chart == number)
        first = members[np.argmax(area[members])]
        flat = _project(co[tris[members]], normals[first])
        order = members[np.argsort(demand[members], kind="stable")]
        share = np.cumsum(area[order]) / area[order].sum()
        density = demand[order[np.searchsorted(share, 0.8)]]
        points = flat.reshape(-1, 2)
        try:
            hull = points[ConvexHull(points).vertices]
        except Exception:                            # a sliver without area
            hull = points
        edge = np.roll(hull, -1, axis=0) - hull
        angles = np.unique(np.round(np.arctan2(edge[:, 1], edge[:, 0]) % (math.pi / 2), 6))
        turn = lambda a: np.array(((math.cos(a), -math.sin(a)), (math.sin(a), math.cos(a))))      # row vectors times this = turned by -a
        best = min(angles, key=lambda a: (round(float(np.prod(np.ptp(hull @ turn(a), axis=0))), 12), a))
        flat = flat @ turn(best)
        flat = (flat - flat.reshape(-1, 2).min(axis=0)) * 1000 * density
        islands.append((members, flat))
    return islands


def _mask(flat, scale):
    """Cells touched by the island (True), in grid units."""
    size = np.maximum(np.ceil(flat.reshape(-1, 2).max(axis=0) * scale).astype(int), 1) + 1
    fine = 4
    image = Image.new("1", (int(size[0]) * fine, int(size[1]) * fine))
    draw = ImageDraw.Draw(image)
    for triangle in flat * scale * fine:
        draw.polygon([tuple(p) for p in triangle.tolist()], fill=1, outline=1)
    fine_mask = np.asarray(image).reshape(size[1], fine, size[0], fine)
    return fine_mask.any(axis=(1, 3))


def _free_place(mask, table, spectrum):
    """First (row, column) where the mask touches nothing occupied, or None."""
    rows, cols = mask.shape
    if rows > GRID or cols > GRID:
        return None
    if mask.mean() > 0.82 or mask.size < 60:         # nearly a rectangle: a summed-area table is enough and cheaper
        sums = table()
        free = sums[rows:, cols:] - sums[:-rows, cols:] - sums[rows:, :-cols] + sums[:-rows, :-cols] == 0
    else:
        small = np.zeros((GRID, GRID), np.float32)
        small[:rows, :cols] = mask
        overlap = fft.irfft2(spectrum() * np.conj(fft.rfft2(small, workers=2)), (GRID, GRID), workers=2)
        free = overlap[:GRID - rows + 1, :GRID - cols + 1] < 0.5
    first = int(np.argmax(free))
    return divmod(first, free.shape[1]) if free.flat[first] else None


def _try_pack(islands, scale):
    """[(row, column, turned)] per island, or None if one does not fit."""
    order = sorted(range(len(islands)), key=lambda i: (-float(np.prod(islands[i][1].reshape(-1, 2).max(axis=0))), i))
    occupied = np.zeros((GRID, GRID), bool)
    places = [None] * len(islands)
    for i in order:
        mask = _mask(islands[i][1], scale)
        table = lru_cache(lambda: np.pad(occupied.cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32), ((1, 0), (1, 0))))
        spectrum = lru_cache(lambda: fft.rfft2(occupied.astype(np.float32), workers=2))
        options = []
        for turned, shape in ((False, mask), (True, np.rot90(mask))):
            place = _free_place(shape, table, spectrum)
            if place:
                options.append((place[0] + shape.shape[0], place, turned, shape))
        if not options:
            return None
        _, (row, col), turned, shape = min(options, key=lambda option: option[:3])
        grown = ndimage.binary_dilation(np.pad(shape, 1), np.ones((3, 3), bool))          # one free cell around every island
        r0, c0 = max(row - 1, 0), max(col - 1, 0)
        r1, c1 = min(row + shape.shape[0] + 1, GRID), min(col + shape.shape[1] + 1, GRID)
        occupied[r0:r1, c0:c1] |= grown[r0 - row + 1:r1 - row + 1, c0 - col + 1:c1 - col + 1]
        places[i] = (row, col, turned)
    return places


def pack(islands, count):
    """Largest common scale at which everything fits; UV coordinates (count, 3, 2) per triangle corner."""
    wanted = sum(_mask(flat, 0.1).sum() for _, flat in islands) * 100.0
    scale, places = math.sqrt(1.16 * GRID ** 2 / wanted), None
    while places is None:
        scale *= 0.98
        places = _try_pack(islands, scale)
        print(f"packing at {scale * 2048 / GRID:.3f} of the wanted density: {'fits' if places else 'too large'}", flush=True)
    uv = np.zeros((count, 3, 2))
    for (members, flat), (row, col, turned) in zip(islands, places):
        flat = flat * scale
        if turned:                                   # same quarter turn as np.rot90 on the mask, whose rows run along v
            width = np.maximum(np.ceil(flat[..., 0].max()).astype(int), 1) + 1
            flat = np.stack([flat[..., 1], width - flat[..., 0]], axis=-1)
        uv[members] = (flat + (col, row)) / GRID
    return uv


def unwrap(co, tris, normals, node, openness, boost):
    """UV coordinates per triangle corner and the statistics worth printing."""
    corners = co[tris]
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) / 2
    demand = measure_demand(co, tris, normals, node, openness)
    chart = make_charts(co, tris, normals, area)
    print(f"{chart.max() + 1} charts, {area.sum() * 1e6:,.0f} mm2", flush=True)
    uv = pack(flatten(co, tris, normals, area, chart, demand * boost), len(tris))
    e, f = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    area_uv = np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]) / 2
    density = np.sqrt(area_uv / np.maximum(area, 1e-14)) * 2048 / 1000
    pick = lambda where, q: _percentile(density[where], area[where], q)
    near = demand > 4.0
    seen = demand > UNSEEN[1]
    return uv, {"charts": int(chart.max() + 1), "fill": round(float(area_uv.sum()), 3), "px_per_mm_median": pick(area > 0, 0.5),
                "seen_p10": pick(seen, 0.1), "seen_median": pick(seen, 0.5), "near_eye_median": pick(near, 0.5), "near_eye_p90": pick(near, 0.9)}


def _percentile(values, weights, q):
    order = np.argsort(values, kind="stable")
    share = np.cumsum(weights[order]) / weights.sum()
    return round(float(values[order][min(np.searchsorted(share, q), len(order) - 1)]), 2)
