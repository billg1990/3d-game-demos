"""Five rocks: plane-cut solids with ledges, softened edges, one shared tiling material.

1. Sculpt: radius along 164k directions = soft minimum of cutting planes (a worn convex polyhedron),
   with "bites" that leave ledges (concave creases are what separates a rock from a potato).
2. Decimate to the triangle budget; edges and ledges keep the vertices.
3. Normals weighted by face area, so big planes shade flat and only the narrow worn edges bend light.
4. UVs: faces grouped into flat charts, each projected along its own normal at the true scale, then
   the charts are slid and turned until they meet along their common edges (as if unfolding paper).
5. Vertex colour: worn light edges, dark creases and ground contact, moss on what faces the sky.
"""
import heapq
import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import cKDTree

from .fields import lerp, smoothstep
from .meshkit import activate, fbm, occlusion, unit
from .rock_texture import TILE

SUBDIVISIONS = 7
MOSS = np.array([0.46, 0.68, 0.27])  # x rock grey = moss green #5f7a3a
DAMP = np.array([0.66, 0.62, 0.55])
CRACK = []  # filled by groove(), emptied by sculpt()


# ---------------------------------------------------------------------- shapes


def soft_min(radii, sharpness):
    return np.power(np.power(1.0 / radii, sharpness).sum(-1), -1.0 / sharpness)


def cut(d, normal, distance):
    """Radius at which the ray along d leaves the half space n.x < distance (large if it never does)."""
    along = d @ unit(np.asarray(normal, float))
    return distance / np.clip(along, distance / 50.0, None)


def polyhedron(d, planes, sharpness):
    return soft_min(np.stack([cut(d, n, r) for n, r in planes], -1), sharpness)


def bite(radius, d, first, second, sharpness=30):
    """Remove everything beyond plane `first` AND beyond plane `second`: a ledge with a concave crease."""
    a, b = cut(d, *first), cut(d, *second)
    keep = np.maximum(a, b)
    return soft_min(np.stack([radius, keep], -1), sharpness)


def groove(points, normal, offset, width, depth, wobble):
    """Fracture line where a plane cuts the surface: amount to push inwards. `CRACK` keeps 0..1 per point
    for the painter (the texture is stretched on the groove walls, so they are painted dark)."""
    s = np.abs(points @ unit(np.asarray(normal, float)) - offset + wobble)
    CRACK.append(1 - smoothstep(0.25 * width, 0.95 * width, s))
    return depth * (1 - smoothstep(0.0, width, s))


def random_planes(seed, count, stretch, low, high, squash=1.0):
    """Evenly spread plane normals with varied distances, for a body of semi-axes `stretch`."""
    rng = np.random.default_rng(seed)
    i = np.arange(count) + 0.5
    z = 1 - 2 * i / count
    a = i * math.pi * (3 - math.sqrt(5)) + rng.uniform(0, 6.28)
    n = np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z * squash], -1)
    n = unit(unit(n + rng.normal(0, 0.24, n.shape)) / stretch)
    r = np.linalg.norm(n * stretch, axis=1) * rng.uniform(low, high, count)
    return list(zip(n, r))


def warp(d, amount, scale, seed):
    return unit(d + amount * np.stack([fbm(d, scale, 3, seed + k) for k in range(3)], -1))


def boulder(d):
    """rock_a: big rounded boulder, broad worn planes, a split-off shoulder and one long crack."""
    w = warp(d, 0.05, 1.6, 10)
    planes = random_planes(11, 17, np.array([1.42, 1.22, 1.08]), 0.88, 1.01)
    planes = [(n, r) if n[2] > -0.15 else (unit(n * [1, 1, 0.45]), r * 1.12) for n, r in planes] + [((0, 0, -1.0), 0.95)]
    r = polyhedron(w, planes, 13)
    r = bite(r, w, ((0.92, -0.25, 0.30), 0.93), ((0.10, -0.05, 1.0), 0.20))
    r = bite(r, w, ((-0.45, -0.80, 0.42), 1.00), ((-0.62, 0.30, 0.72), 0.55), 36)
    p = d * r[:, None]
    p -= d * groove(p, (0.30, 0.92, -0.25), 0.42, 0.10, 0.075, 0.05 * fbm(p, 1.4, 3, 14))[:, None]
    p += d * (0.030 * fbm(p, 1.3, 3, 15) + 0.010 * fbm(p, 4.0, 3, 16))[:, None]
    return p


def slab(d):
    """rock_b: broken plate with a level top, steep facets and two beds stepping out below."""
    w = warp(d, 0.035, 1.5, 20)
    planes = [((0.03, -0.04, 1.0), 0.50), ((0.0, 0.0, -1.0), 0.75)]
    for a, r, tilt in ((8, 1.42, 0.10), (62, 1.12, 0.22), (118, 1.18, 0.06), (171, 1.50, 0.26),
                       (228, 1.16, 0.12), (283, 1.08, 0.30), (328, 1.30, 0.08)):
        a = math.radians(a)
        planes.append(((math.cos(a), math.sin(a), tilt), r))
    r = polyhedron(w, planes, 42)
    r = bite(r, w, ((math.cos(5.15), math.sin(5.15), 0.12), 0.86), ((0.05, 0.02, 1.0), 0.20), 50)
    r = bite(r, w, ((math.cos(2.75), math.sin(2.75), 0.10), 1.20), ((-0.04, 0.05, 1.0), 0.02), 50)
    r = bite(r, w, ((math.cos(0.75), math.sin(0.75), 0.05), 1.17), ((-0.03, -0.05, 1.0), 0.30), 50)
    p = d * r[:, None]
    p -= d * groove(p, (0.88, 0.45, 0.10), -0.28, 0.070, 0.050, 0.05 * fbm(p, 1.6, 3, 24))[:, None]
    p += d * (0.016 * fbm(p, 1.7, 3, 25) + 0.008 * fbm(p, 5.0, 3, 26))[:, None]
    return p


def wedge(d):
    """rock_c: leaning block with a sharp spine, one face split away."""
    w = warp(d, 0.04, 1.8, 30)
    planes = [((0.42, 0.10, 0.90), 0.43), ((-0.86, 0.12, 0.42), 0.46), ((0.10, -0.95, 0.22), 0.44),
              ((0.98, -0.20, 0.10), 0.62), ((0.25, 0.93, 0.18), 0.50), ((-0.55, 0.80, 0.10), 0.52),
              ((-0.50, -0.80, 0.30), 0.50), ((0.72, 0.66, 0.35), 0.55), ((0.0, 0.0, -1.0), 0.55)]
    r = polyhedron(w, planes, 30)
    r = bite(r, w, ((0.35, -0.90, 0.10), 0.34), ((0.55, 0.10, 0.80), 0.17), 40)
    p = d * r[:, None]
    p += d * (0.014 * fbm(p, 3.0, 3, 35) + 0.005 * fbm(p, 9.0, 2, 36))[:, None]
    return p


def nub(d):
    """rock_d: low ridge breaking through the ground, steep on one side, most of it buried."""
    w = warp(d, 0.07, 1.8, 40)
    planes = [((0.42, 0.16, 1.0), 0.225), ((-0.95, 0.10, 0.55), 0.30), ((-0.35, 0.90, 0.55), 0.25),
              ((0.10, -0.90, 0.62), 0.24), ((0.95, 0.30, 0.35), 0.44), ((0.60, -0.75, 0.40), 0.36),
              ((-0.62, -0.70, 0.62), 0.27), ((0.30, 0.95, 0.20), 0.30), ((0.0, 0.0, -1.0), 0.35)]
    r = polyhedron(w, planes, 17)
    r = bite(r, w, ((0.98, 0.10, 0.10), 0.24), ((0.20, -0.15, 1.0), 0.09), 30)
    p = d * r[:, None]
    p += d * (0.012 * fbm(p, 4.0, 3, 45))[:, None]
    return p


def pebble(d):
    """rock_e: water-worn stone: a flattened super-ellipsoid, a little lopsided, nothing sharp."""
    e = np.abs(d) / np.array([0.46, 0.36, 0.17])
    r = np.power(np.power(e, 2.35).sum(-1), -1 / 2.35)
    p = d * r[:, None]
    p[:, 1] *= 1 + 0.22 * p[:, 0] / 0.46
    p[:, 2] *= 1 - 0.10 * p[:, 0] / 0.46
    return p + d * (0.022 * fbm(d, 1.1, 2, 55))[:, None]


# half width and height above ground from the catalogue; `bottom` = depth below ground
SPECS = {
    "rock_a": dict(foot=0.20, shape=boulder, radius=1.40, height=1.70, bottom=0.28, triangles=860, charts=13, moss=0.85, edge=0.10),
    "rock_b": dict(foot=0.05, shape=slab, radius=1.60, height=1.00, bottom=0.28, triangles=860, charts=15, moss=0.65, edge=0.06),
    "rock_c": dict(foot=0.12, shape=wedge, radius=0.65, height=0.70, bottom=0.20, triangles=460, charts=11, moss=0.75, edge=0.035),
    "rock_d": dict(foot=0.0, shape=nub, radius=0.40, height=0.35, bottom=0.18, triangles=270, charts=8, moss=0.0, edge=0.025),
    "rock_e": dict(foot=0.0, shape=pebble, radius=0.45, height=0.22, bottom=0.16, triangles=270, charts=4, moss=0.0, edge=0.03, smooth=True),
}


# ------------------------------------------------------------------ mesh stages


def sculpt(name, spec):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=SUBDIVISIONS, radius=1.0)
    obj = bpy.context.object
    obj.name = f"{name}_high"
    mesh = obj.data
    flat = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", flat)
    CRACK.clear()
    p = spec["shape"](unit(flat.reshape(-1, 3).astype(float)))
    crack = np.max(CRACK, 0) if CRACK else np.zeros(len(p))
    # exact catalogue size: widest reach above ground = radius, top = height, flat cut at -bottom
    top = p[:, 2].max()
    below = np.percentile(p[:, 2], 0.5)
    p[:, 2] = (p[:, 2] - top) * min((spec["height"] + spec["bottom"]) / (top - below) * 1.05, 1.35) + spec["height"]
    p[:, 2] = np.maximum(p[:, 2], -spec["bottom"])
    # a heavier foot: rounded shapes otherwise balance on a point
    p[:, :2] *= (1 + spec["foot"] * (1 - smoothstep(-0.05, 0.45 * spec["height"], p[:, 2])))[:, None]
    seen = p[p[:, 2] > 0, :2]
    p[:, :2] -= (seen.max(0) + seen.min(0)) / 2
    p[:, :2] *= spec["radius"] / np.linalg.norm(p[p[:, 2] > 0, :2], axis=1).max()
    mesh.vertices.foreach_set("co", p.astype(np.float32).ravel())
    mesh.update()
    mesh.shade_smooth()
    return obj, p, crack


def decimate(name, high, triangles):
    low = high.copy()
    low.data = high.data.copy()
    low.name = low.data.name = name
    bpy.context.scene.collection.objects.link(low)
    activate(low)
    modifier = low.modifiers.new("Decimate", "DECIMATE")
    modifier.ratio = triangles / len(low.data.polygons)
    modifier.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    return low


def face_data(points, tris):
    a, b, c = (points[tris[:, i]] for i in range(3))
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1)
    return n / (area[:, None] + 1e-12), area / 2


def corner_angles(points, tris):
    out = np.empty(tris.shape)
    for i in range(3):
        u = unit(points[tris[:, (i + 1) % 3]] - points[tris[:, i]])
        v = unit(points[tris[:, (i + 2) % 3]] - points[tris[:, i]])
        out[:, i] = np.arccos(np.clip((u * v).sum(-1), -1, 1))
    return out


def weighted_normals(points, tris, split=62.0, power=1.0):
    """Per-corner normals: average of the faces round the vertex that lie within `split` degrees,
    weighted by area x angle. Large planes win, so they stay flat."""
    fn, area = face_data(points, tris)
    weight = (area[:, None] ** power) * corner_angles(points, tris)
    around = [[] for _ in points]
    for f, tri in enumerate(tris):
        for k in range(3):
            around[tri[k]].append((f, weight[f, k]))
    out = np.empty((len(tris), 3, 3))
    limit = math.cos(math.radians(split))
    for f, tri in enumerate(tris):
        for k in range(3):
            total = sum((fn[g] * w for g, w in around[tri[k]] if fn[g] @ fn[f] > limit), np.zeros(3))
            out[f, k] = unit(total)
    return out


def neighbours(tris):
    edges = {}
    for f, tri in enumerate(tris):
        for k in range(3):
            edges.setdefault(tuple(sorted((int(tri[k]), int(tri[(k + 1) % 3])))), []).append(f)
    return edges


def flat_charts(points, tris, count, rounds=12):
    """Group faces into `count` connected, nearly flat regions (Lloyd-style region growing)."""
    fn, area = face_data(points, tris)
    centre = points[tris].mean(1)
    size = np.linalg.norm(points.max(0) - points.min(0))
    adj = [[] for _ in tris]
    for pair in neighbours(tris).values():
        for a in pair:
            adj[a] += [b for b in pair if b != a]
    seeds = [int(np.argmax(fn[:, 2] * area))]
    while len(seeds) < count:
        gap = np.min([1 - fn @ fn[s] + 0.4 * np.linalg.norm(centre - centre[s], axis=1) / size for s in seeds], 0)
        seeds.append(int(np.argmax(gap * area ** 0.25)))
    for _ in range(rounds):
        label = np.full(len(tris), -1)
        proxy = [fn[s] for s in seeds]
        heap = [(0.0, s, c) for c, s in enumerate(seeds)]
        heapq.heapify(heap)
        while heap:
            _, f, c = heapq.heappop(heap)
            if label[f] >= 0:
                continue
            label[f] = c
            for g in adj[f]:
                if label[g] < 0:
                    cost = area[g] * (1 - fn[g] @ proxy[c]) + 1e-4 * np.linalg.norm(centre[g] - centre[seeds[c]])
                    heapq.heappush(heap, (float(cost), g, c))
        seeds = []
        for c in range(count):
            mine = np.flatnonzero(label == c)
            mean = unit((fn[mine] * area[mine, None]).sum(0))
            middle = (centre[mine] * area[mine, None]).sum(0) / area[mine].sum()
            seeds.append(int(mine[np.argmin(1 - fn[mine] @ mean + 0.05 * np.linalg.norm(centre[mine] - middle, axis=1) / size)]))
    return label


def unfold(points, tris, label):
    """Per-corner UVs in metres. Every chart is projected along its mean normal, then turned and slid
    onto its best-connected neighbour (least squares over the shared edge vertices)."""
    fn, area = face_data(points, tris)
    count = label.max() + 1
    flat = []
    for c in range(count):
        n = unit((fn[label == c] * area[label == c, None]).sum(0))
        up = np.array([0, 0, 1.0]) if abs(n[2]) < 0.9 else np.array([0, 1.0, 0])
        t = unit(np.cross(up, n))
        flat.append(points @ np.stack([t, np.cross(n, t)], -1))
    shared = {}
    for (a, b), pair in neighbours(tris).items():
        if len(pair) == 2 and label[pair[0]] != label[pair[1]]:
            key = tuple(sorted((int(label[pair[0]]), int(label[pair[1]]))))
            entry = shared.setdefault(key, [0.0, set()])
            # visible seams first: those above ground count four times
            entry[0] += np.linalg.norm(points[a] - points[b]) * (4 if points[a][2] + points[b][2] > 0 else 1)
            entry[1].update((a, b))
    done = {int(label[np.argmax(fn[:, 2] * area)])}
    while len(done) < count:
        links = [(v[0], k) for k, v in shared.items() if (k[0] in done) != (k[1] in done)]
        if not links:
            break
        _, key = max(links)
        fixed, moving = key if key[0] in done else key[::-1]
        ids = sorted(shared[key][1])
        src, dst = flat[moving][ids], flat[fixed][ids]
        sc, dc = src.mean(0), dst.mean(0)
        cross = (src - sc).T @ (dst - dc)
        angle = math.atan2(cross[0, 1] - cross[1, 0], cross[0, 0] + cross[1, 1])
        turn = np.array([[math.cos(angle), math.sin(angle)], [-math.sin(angle), math.cos(angle)]])
        flat[moving] = (flat[moving] - sc) @ turn + dc
        done.add(moving)
    uv = np.empty((len(tris), 3, 2))
    for f, tri in enumerate(tris):
        uv[f] = flat[label[f]][tri]
    jump = [np.linalg.norm(np.array([flat[k[0]][i] - flat[k[1]][i] for i in sorted(v[1])]), axis=1).mean()
            for k, v in shared.items()]
    return uv, jump


def vertex_colours(points, normals, high_points, crack, tree, spec, seed):
    """Neutral 0.90; worn edges up to 1.0; creases, ground contact and moss below that."""
    near = cKDTree(high_points)
    radius = spec["edge"] * 1.3
    bend = np.empty(len(points))
    for i, p in enumerate(points):
        around = high_points[near.query_ball_point(p, radius)]
        bend[i] = (around.mean(0) - p) @ normals[i] / radius if len(around) > 3 else 0.0
    ao = occlusion(points, normals, tree, reach=spec["radius"] * 0.9, ground=0.0)
    ao = np.clip((ao - 0.35) / 0.6, 0, 1)
    value = 0.90 + 0.55 * np.clip(-bend - 0.10, 0, 0.18) - 1.5 * np.clip(bend, 0, 0.2)
    value = np.clip(value * lerp(0.66, 1.0, ao), 0.55, 1.0)
    colour = np.repeat(value[:, None], 3, 1)
    h = spec["height"]
    damp = 1 - smoothstep(-0.02, 0.22 * h, points[:, 2] + 0.05 * h * fbm(points, 3.0 / h, 2, seed))
    colour *= lerp(np.ones(3), DAMP / DAMP.max(), (0.8 * damp)[:, None])
    if spec.get("smooth"):  # washed clean: lighter, no damp foot
        colour = lerp(np.ones(3), colour, 0.55)
    if spec["moss"]:
        drift = fbm(points, 1.6 / h, 3, seed + 1)
        up = normals[:, 2] + 0.30 * drift + 0.16 * normals[:, 1]
        moss = smoothstep(0.62, 1.02, up) * spec["moss"] * smoothstep(0.1, 0.35, points[:, 2] / h)
        creases = 0.35 * spec["moss"] * smoothstep(0.03, 0.12, bend) * smoothstep(0.0, 0.5, normals[:, 2])
        moss = np.clip(moss + creases, 0, 1)
        colour = lerp(colour, MOSS * np.clip(value * 1.1, 0.6, 1.0)[:, None], moss[:, None])
    in_crack = crack[near.query(points)[1]]
    colour = lerp(colour, np.array([0.42, 0.42, 0.38]), (0.9 * in_crack)[:, None])
    return np.clip(colour, 0.2, 1.0)


def finish_mesh(low, high_points, crack, spec, seed, material, calm):
    mesh = low.data
    points = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3).astype(float)
    mesh.calc_loop_triangles()
    tris = np.array([p.vertices[:] for p in mesh.polygons])
    assert tris.shape[1] == 3
    corner_normals = weighted_normals(points, tris)
    label = flat_charts(points, tris, spec["charts"])
    uv, jump = unfold(points, tris, label)

    vertex_normals = np.zeros_like(points)
    np.add.at(vertex_normals, tris.ravel(), corner_normals.reshape(-1, 3))
    tree = BVHTree.FromPolygons([Vector(p) for p in points], [tuple(map(int, t)) for t in tris])
    colour = vertex_colours(points, unit(vertex_normals), high_points, crack, tree, spec, seed)

    layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
    if spec.get("smooth"):
        middle = points[tris].mean(1)
        crown = np.argmin(np.linalg.norm(middle[:, :2], axis=1) + 9 * (middle[:, 2] < 0))
        offset = calm - uv[crown].mean(0) / TILE
    else:
        offset = np.random.default_rng(seed).uniform(0, 1, 2)  # every rock starts elsewhere in the tile
    layer.data.foreach_set("uv", (uv / TILE + offset).astype(np.float32).ravel())
    attribute = mesh.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    attribute.data.foreach_set("color", np.c_[colour, np.ones(len(colour))].astype(np.float32).ravel())
    mesh.color_attributes.active_color = attribute
    mesh.materials.clear()
    mesh.materials.append(material)
    mesh.shade_smooth()
    mesh.normals_split_custom_set(corner_normals.reshape(-1, 3).tolist())
    return dict(charts=spec["charts"], seam_jump_mm=round(float(np.mean(jump)) * 1000, 1))


def build(name, material, calm):
    spec = SPECS[name]
    seed = 100 + ord(name[-1])
    high, high_points, crack = sculpt(name, spec)
    low = decimate(name, high, spec["triangles"])
    info = finish_mesh(low, high_points, crack, spec, seed, material, calm)
    bpy.data.objects.remove(high, do_unlink=True)
    low.select_set(False)
    return low, info
