"""The five trees. Each builder returns {lod: {material: vertex arrays}}."""

import numpy as np

from .foliage import Crown, bough, crown_cards
from .mesh import Buffers, at, hermite, lerp, smoothstep, tube, unit, wobble
from .textures import BARK_TILE, PINE_TILES, QUARTERS, STRIP_U, STRIP_V_PER_M


def wind_bend(height, crown_radius, axis):
    """Bend weight as a smooth function of position only.

    Because a card and the branch behind it ask the same function, they always move
    together: nothing can tear off, whatever the wind does.
    """
    def f(p):
        y = np.clip(p[:, 1] / height, 0, 1)
        ax = np.stack([np.interp(p[:, 1], axis[:, 1], axis[:, k]) for k in (0, 2)], 1)
        far = np.linalg.norm(p[:, [0, 2]] - ax, axis=1) / crown_radius
        return np.clip(0.80 * y**1.5 + 0.30 * np.clip(far - 0.06, 0, None) * smoothstep(0.05, 0.3, y), 0, 1)
    return f


def flare(amount, lobes, phase, noise=0.05):
    """Root flare: a few buttresses that widen towards the ground."""
    def f(theta, points):
        y = points[:, 1:2]
        k = np.exp(-np.clip(y + 0.05, 0, None) / 0.34)
        ridge = 0.5 + 0.5 * np.cos(lobes * theta[None] + phase + 0.5 * np.sin(theta[None] * 2 + phase))
        bumps = noise * np.sin(2 * theta[None] + y * 1.7 + phase) + noise * 0.7 * np.sin(3 * theta[None] - y * 2.9)
        return 1 + amount * k * (0.45 + 0.85 * ridge**1.5) + bumps
    return f


def trunk_heights(top, n, dense_below=0.9):
    """Ring heights: four rings through the flare, then even spacing."""
    low = [-0.25, 0.02, 0.22, 0.50, dense_below]
    t = np.linspace(0, 1, n - len(low) + 1)[1:]
    return np.r_[low, dense_below + (top - dense_below) * t ** 1.35]          # closer rings where the player looks


def girth(heights, knots, radii):
    """Smooth trunk radius profile (no kinks where the knots are)."""
    from scipy.interpolate import PchipInterpolator
    return PchipInterpolator(knots, radii)(heights)


class Tree:
    def __init__(self, species, height, crown_radius, axis):
        self.species = species
        self.axis = np.asarray(axis, float)                  # trunk centre line, bottom to top
        self.bend = wind_bend(height, crown_radius, self.axis)
        self.height, self.crown_radius = height, crown_radius
        self.branches = []                                   # (points, radii, level)

    def on_axis(self, y):
        a = self.axis
        return np.array([np.interp(y, a[:, 1], a[:, 0]), y, np.interp(y, a[:, 1], a[:, 2])])

    def add_branch(self, points, r0, r1, level, collar=1.25):
        t = np.linspace(0, 1, len(points))
        radii = lerp(r0, r1, t ** 0.8)
        radii[0] *= collar
        self.branches.append((points, radii, level))
        return points

    # ------------------------------------------------------------- bark

    def bark_color(self, crown=None, moss=0.0):
        def f(p, n, t):
            ao = lerp(0.72, 1.0, smoothstep(-0.05, 0.7, p[:, 1]))
            if crown is not None:
                inside = np.clip(1 - np.linalg.norm((p - crown.center) / crown.radii, axis=1), 0, 1)
                ao = ao * lerp(1.0, 0.78, smoothstep(0.0, 0.5, inside))
            col = np.repeat(ao[:, None], 3, 1)
            if moss:
                damp = smoothstep(1.5, 0.1, p[:, 1]) * smoothstep(-0.3, 0.8, -n[:, 2] + 0.3 * n[:, 0]) * moss
                col *= lerp(np.ones(3), np.array([0.80, 1.0, 0.58]), damp[:, None])
            return np.clip(col, 0.55, 1.0)
        return f

    def write_bark(self, buf, trunk_r, sides, shape, color, repeat=2, branch_sides=(7, 4, 3), isotropy=0.75):
        tube(buf, self.axis, trunk_r, sides, self.bend, color, BARK_TILE, repeat, shape)
        for i, (points, radii, level) in enumerate(self.branches):
            dark = lambda p, n, t, base=color: np.clip(base(p, n, t) * lerp(0.72, 1.0, smoothstep(0, 0.2, t))[:, None], 0.55, 1)
            tube(buf, points, radii, branch_sides[level], self.bend, dark, BARK_TILE, 1, None, isotropy=isotropy, v0=i * 0.37)

    def write_far_bark(self, buf, heights, radii, sides, color, branches=()):
        """LOD1 wood: a few-sided tube textured from the bark strip of the foliage atlas."""
        def put(points, r, n):
            part = Buffers()
            tube(part, points, r, n, self.bend, color, (1.0, 1.0), 1, None, isotropy=0.0)
            a = part.arrays()
            u = a["uv"][:, 0]
            a["uv"] = np.stack([lerp(STRIP_U[0], STRIP_U[1], u), 0.98 + np.clip(a["uv"][:, 1] * STRIP_V_PER_M, -0.96, 0)], 1)
            buf.add(a["pos"], a["nrm"], a["uv"], a["wind"], a["col"], a["idx"])
        put(np.array([self.on_axis(y) for y in heights]), radii, sides)
        for points, r in branches:
            put(points, r, 3)


# --------------------------------------------------------------------- broadleaf


def shell_lobes(rng, center, radii, count, r_range, low=-0.45, fill=0.70, jitter=0.10, inner=()):
    """Lobes spread evenly over an ellipsoid (golden spiral), jittered, plus given inner ones."""
    golden = np.pi * (3 - np.sqrt(5))
    lobes = []
    for i in range(count):
        y = lerp(low, 1.0, 1 - (i + 0.5) / count)
        a = i * golden
        d = np.array([np.cos(a) * np.sqrt(1 - y * y), y, np.sin(a) * np.sqrt(1 - y * y)])
        k = fill * rng.uniform(1 - jitter, 1 + jitter)
        lobes.append((center + d * radii * k + rng.normal(0, 0.12, 3), rng.uniform(*r_range)))
    return lobes + [(np.asarray(c, float), r) for c, r in inner]


def limbs_for(tree, crown, rng, count, attach, r_limb, r_sub, twigs, lift=0.55, leader_r=0.9):
    """Grow wood towards the lobes: lobes are grouped by direction, each group gets one limb.

    Working backwards from the crown guarantees that every leaf mass has a branch behind it.
    """
    axis_xz = np.array([tree.on_axis(y)[[0, 2]] for y in crown.c[:, 1]])
    flat = crown.c[:, [0, 2]] - axis_xz
    central = np.linalg.norm(flat, axis=1) < leader_r
    angle = np.arctan2(flat[:, 1], flat[:, 0])
    seeds = np.arange(count) / count * 2 * np.pi - np.pi + 0.3
    group = np.full(len(flat), -1)
    for _ in range(8):                                       # k-means on the azimuth
        gap = np.angle(np.exp(1j * (angle[:, None] - seeds[None])))
        group = np.where(central, -1, np.abs(gap).argmin(1))
        for g in range(count):
            if (group == g).any():
                seeds[g] = np.angle(np.exp(1j * angle[group == g]).sum())
    order = np.argsort([crown.c[group == g][:, 1].min() if (group == g).any() else 99 for g in range(count)], kind="stable")
    starts = np.linspace(attach[0], attach[1], count)
    for rank, g in enumerate(order):
        members = np.nonzero(group == g)[0]
        if len(members) == 0:
            continue
        start = tree.on_axis(starts[rank])
        mean = crown.c[members].mean(0)
        end = lerp(start, mean, 0.92)
        out = unit((end - start) * [1, 0, 1])
        limb = hermite(start, out + [0, lift, 0], end, out * 0.5 + [0, 0.8, 0], 6)
        limb = tree.add_branch(wobble(limb, 0.035, rng), r_limb * rng.uniform(0.9, 1.12), r_limb * 0.20, 0)
        for m in sorted(members, key=lambda m: np.linalg.norm(crown.c[m] - start)):
            _sub_branch(tree, crown, rng, limb, m, r_sub, twigs)
    top = tree.axis[tree.axis[:, 1] > attach[1] - 0.3]
    for m in np.nonzero(central)[0]:
        _sub_branch(tree, crown, rng, top, m, r_sub, twigs)


def _sub_branch(tree, crown, rng, parent, m, radius, twigs):
    c, r = crown.c[m], crown.r[m]
    # leave the parent where the remaining way is short but still heads outwards
    ts = np.linspace(0.35, 0.95, 13)
    pts = [at(parent, t) for t in ts]
    cost = [np.linalg.norm(c - p) - 0.45 * t * r - 0.5 * r * max(unit(c - p) @ d, 0) for (p, d), t in zip(pts, ts)]
    p, d = pts[int(np.argmin(cost))]
    tip = c + unit(c - p) * r * 0.15
    path = tree.add_branch(wobble(hermite(p, d + unit(tip - p) * 0.8, tip, unit(tip - p) + [0, 0.3, 0], 3), 0.03, rng),
                           radius * rng.uniform(0.85, 1.1), radius * 0.4, 1)
    for k in range(twigs):
        q, dq = at(path, rng.uniform(0.45, 0.95))
        a = k * 2.4 + rng.uniform(0, 1)
        out = unit(np.array([np.cos(a), rng.uniform(-0.1, 0.9), np.sin(a)]) + 0.5 * unit(c - crown.center))
        end = c + out * r * crown.scale * 0.80
        tree.add_branch(hermite(q, dq + out, end, out, 2), radius * 0.42, radius * 0.12, 2, 1.0)


def broadleaf(species, tree, crown, rng, trunk_r, sides, shape, cards, far_cards, far_trunk, moss=0.0, isotropy=0.75):
    near_wood, near_leaves, far = Buffers(), Buffers(), Buffers()
    color = tree.bark_color(crown, moss)
    tree.write_bark(near_wood, trunk_r, sides, shape, color, isotropy=isotropy)
    crown_cards(near_leaves, crown, rng, bend=tree.bend, **cards)
    limbs = [(p[[0, len(p) // 2, -1]], r[[1, len(p) // 2, -1]]) for p, r, level in tree.branches if level == 0]
    tree.write_far_bark(far, *far_trunk, 5, color, limbs)
    crown_cards(far, crown, np.random.default_rng(5), bend=tree.bend, **far_cards)
    return {0: {f"bark_{species}": near_wood, f"leaves_{species}": near_leaves}, 1: {f"leaves_{species}": far}}


def curve_axis(points, heights):
    """Trunk centre line: smooth interpolation of (x, y, z) control points at given heights."""
    from scipy.interpolate import PchipInterpolator
    p = np.asarray(points, float)
    f = PchipInterpolator(p[:, 1], p[:, [0, 2]])
    xz = f(heights)
    return np.stack([xz[:, 0], heights, xz[:, 1]], 1)


def oak_a():
    rng = np.random.default_rng(1001)
    heights = trunk_heights(8.6, 14)
    axis = curve_axis([(0, -0.3, 0), (0, 0.6, 0), (0.10, 2.2, -0.05), (-0.05, 4.2, 0.10), (0.12, 6.2, -0.05), (0.0, 9, 0)], heights)
    tree = Tree("oak", 11.0, 4.5, axis)
    crown = Crown((0, 6.9, 0), (4.5, 4.1, 4.5),
                  shell_lobes(rng, np.array([0, 6.75, 0]), np.array([4.4, 4.1, 4.4]), 25, (0.95, 1.40), low=-0.60, fill=0.74,
                              inner=[((0.3, 7.2, -0.2), 1.7), ((-1.2, 6.2, 1.0), 1.4), ((1.2, 6.0, -1.1), 1.4)]))
    limbs_for(tree, crown, rng, 5, (2.7, 4.6), 0.155, 0.062, 2)
    r = girth(heights, [-0.3, 0.8, 2.5, 4.6, 6.5, 8.6], [0.325, 0.31, 0.285, 0.21, 0.12, 0.04])
    q = QUARTERS
    return broadleaf("oak", tree, crown, rng, r, 14, flare(0.85, 5, 0.7), moss=1.0,
                     cards=dict(per_lobe=21, size=1.12, tiles=[q["a"], q["b"]], tufts=0.34, tuft_tiles=[q["c"]], core=1, tilt=0.7),
                     far_cards=dict(per_lobe=3.6, size=2.25, tiles=[q["bough"]], bulge=0.30, tilt=0.25, inner=0, shell=(0.45, 0.72)),
                     far_trunk=([-0.25, 0.35, 3.0, 5.0, 8.0], [0.47, 0.35, 0.28, 0.19, 0.05]))


def oak_b():
    rng = np.random.default_rng(1002)
    heights = trunk_heights(6.6, 13)
    axis = curve_axis([(0, -0.3, 0), (0.03, 0.5, 0), (0.34, 1.9, 0.10), (0.42, 3.0, 0.22), (0.95, 4.6, 0.10), (1.05, 7, 0.15)], heights)
    tree = Tree("oak", 8.5, 3.8, axis)
    main = shell_lobes(rng, np.array([0.75, 5.5, 0.1]), np.array([2.8, 2.9, 2.9]), 14, (0.85, 1.25), low=-0.4, jitter=0.16, fill=0.74)
    side = [((-1.9, 4.5, 0.7), 1.30), ((-2.35, 5.2, -0.4), 1.15), ((-1.3, 5.6, 0.5), 1.25), ((-1.5, 3.9, -0.5), 0.95),
            ((0.7, 5.6, 0.1), 1.45), ((2.3, 3.5, 1.1), 0.95)]
    crown = Crown((0.3, 5.3, 0.1), (3.7, 3.2, 3.5), main + [(np.array(c), r) for c, r in side])
    limbs_for(tree, crown, rng, 4, (2.1, 3.9), 0.135, 0.055, 3, lift=0.75, leader_r=0.7)
    r = girth(heights, [-0.3, 0.8, 2.0, 3.6, 5.0, 6.6], [0.265, 0.25, 0.225, 0.155, 0.10, 0.035])
    q = QUARTERS
    return broadleaf("oak", tree, crown, rng, r, 12, flare(0.80, 4, 2.1, 0.07), moss=0.8,
                     cards=dict(per_lobe=21, size=1.02, tiles=[q["a"], q["b"]], tufts=0.36, tuft_tiles=[q["c"]], core=1, tilt=0.7),
                     far_cards=dict(per_lobe=4.6, size=2.02, tiles=[q["bough"]], bulge=0.30, tilt=0.25, inner=0, shell=(0.45, 0.72)),
                     far_trunk=([-0.25, 0.35, 2.0, 4.0, 6.4], [0.38, 0.29, 0.22, 0.14, 0.04]))


def birch_a():
    rng = np.random.default_rng(1003)
    heights = trunk_heights(9.6, 15)
    axis = curve_axis([(0, -0.3, 0), (0, 0.5, 0), (0.10, 2.5, 0.04), (0.02, 5.0, -0.06), (0.14, 7.5, 0.02), (0.10, 10, 0.05)], heights)
    tree = Tree("birch", 10.0, 2.2, axis)
    golden = np.pi * (3 - np.sqrt(5))
    lobes, starts = [], []
    count = 25
    for i in range(count):
        t = i / (count - 1)
        y0 = lerp(3.0, 9.0, t ** 0.95)                        # where the branch leaves the trunk
        reach = 1.44 * np.sin(np.pi * np.clip(0.20 + 0.76 * t, 0, 1)) ** 0.8 * rng.uniform(0.75, 1.12)
        a = i * golden + rng.normal(0, 0.2)
        rise = lerp(1.0, 0.55, t) * rng.uniform(0.8, 1.2)
        base = tree.on_axis(y0)
        lobes.append((base + [np.cos(a) * reach, rise, np.sin(a) * reach], rng.uniform(0.52, 0.72)))
        starts.append(y0)
    crown = Crown((0.08, 6.7, 0), (2.2, 3.7, 2.2), lobes, squash=1.35)
    for m, y0 in enumerate(starts):
        c, r = crown.c[m], crown.r[m]
        p = tree.on_axis(y0)
        out = unit((c - p) * [1, 0, 1])
        path = hermite(p, out * 0.7 + [0, 1.0, 0], c + out * r * 0.55 + [0, r * 0.35, 0], out + [0, -0.45, 0], 4)
        size = lerp(0.036, 0.018, m / count)
        tree.add_branch(wobble(path, 0.02, rng), size, size * 0.35, 1)
        for k in range(2):
            q, d = at(path, 0.45 + 0.25 * k)
            a = rng.uniform(0, 2 * np.pi)
            end = c + np.array([np.cos(a), 0.3, np.sin(a)]) * r * 0.9
            tree.add_branch(hermite(q, d, end, unit(end - q) + [0, -0.6, 0], 2), size * 0.5, size * 0.2, 2, 1.0)
    r = girth(heights, [-0.3, 0.8, 3, 6, 9.6], [0.145, 0.135, 0.115, 0.07, 0.015])
    q = QUARTERS
    return broadleaf("birch", tree, crown, rng, r, 11, flare(0.55, 4, 1.0, 0.03), isotropy=0.6,
                     cards=dict(per_lobe=20, size=0.92, tiles=[q["a"], q["b"], q["b"], q["c"]], mode="hang", bulge=0.25,
                                exposure=0.75, tilt=0.6, tufts=0.45, tuft_tiles=[q["c"]]),
                     far_cards=dict(per_lobe=3, ring=3, size=1.68, gain=1.08, tiles=[q["bough"]], tuft_tiles=[q["c"]], mode="hang", bulge=0.30, tilt=0.2,
                                    shell=(0.40, 0.55)),
                     far_trunk=([-0.25, 0.35, 3.0, 6.0, 9.5], [0.20, 0.15, 0.115, 0.07, 0.015]))


# ----------------------------------------------------------------------- conifers


def conifer(seed, height, radius, first, trunk, bow, whorl_gap, per_whorl, far_whorls, droop=0.34):
    rng = np.random.default_rng(seed)
    heights = trunk_heights(height - 0.25, 13)
    axis = curve_axis([(0, -0.3, 0), (0, 0.6, 0), (bow, height * 0.35, -bow * 0.5), (-bow * 0.4, height * 0.7, bow), (0, height, 0)], heights)
    tree = Tree("pine", height, radius, axis)
    top = height - 0.2

    def profile(y):
        """Branch length by height: short at the bare bottom, longest just above, then a cone."""
        t = np.clip((np.asarray(y, float) - first) / (top - first), 0, 1)
        return radius * lerp(0.72, 1.0, smoothstep(0, 0.16, t)) * (1 - t) ** 0.86 + 0.12

    near_wood, near_leaves, far = Buffers(), Buffers(), Buffers()
    crown_radius = lambda y: np.maximum(profile(np.maximum(y + 0.35, first)), 0.35)
    tiles = PINE_TILES

    def branch(y, a, length, t, rng, n):
        """A branch rises near the top, lies flat in the middle and droops lower down."""
        p = tree.on_axis(y)
        out = np.array([np.cos(a), 0, np.sin(a)])
        start = out + [0, lerp(-0.12, 0.75, t ** 1.5), 0]
        drop = lerp(droop, -0.25, t ** 1.2) * length * rng.uniform(0.8, 1.2)
        end = p + out * length * 0.97 - [0, drop, 0]
        return hermite(p, start, end, out + [0, lerp(-0.05, 0.6, t), 0], n), out

    y, k = first, 0
    while y < top - 0.35:
        t = (y - first) / (top - first)
        count = max(3, int(round(per_whorl * lerp(1.0, 0.62, t))))
        for i in range(count):
            a = k * 1.9 + i / count * 2 * np.pi + rng.normal(0, 0.13)
            yy = y + rng.uniform(-0.12, 0.12) * lerp(1, 0.5, t)
            L = float(profile(yy)) * rng.uniform(0.84, 1.08)
            path, out = branch(yy, a, L, t, rng, 4)
            side = np.cross([0, 1.0, 0], out)
            tree.add_branch(path[[0, 2, 3]], lerp(0.045, 0.015, t), 0.008, 2)
            half = np.array([0.34, 0.54, 0.40]) * L ** 0.75 * rng.uniform(0.9, 1.1)
            roll = rng.normal(0, 0.18)
            tilt = unit(side + np.array([0, roll, 0]))
            spine = path[[0, 2, 4]] + [0, 0.02, 0]
            spine[-1] += (path[-1] - path[-2]) * 0.18
            bough(near_leaves, spine, tilt, half, rng.uniform(0.35, 0.6), tiles["bough"], p_xz(tree, yy), height, crown_radius, rng, tree.bend)
            hang = path[[0, 4]] - [0, 0.04, 0]                 # steep tent below: gives the layer thickness
            bough(near_leaves, hang, tilt, np.array([0.30, 0.50]) * L ** 0.75, rng.uniform(1.0, 1.25), tiles["bough"], p_xz(tree, yy),
                  height, crown_radius, rng, tree.bend, tone=0.80, lift=0.35)
            if L > 0.75:                                     # two side boughs make the layer wider than one card
                for s in (1, -1):
                    q, d = at(path, rng.uniform(0.32, 0.52))
                    sweep = unit(out + side * s * rng.uniform(0.75, 1.05) + [0, -0.10, 0])
                    l2 = L * rng.uniform(0.46, 0.60)
                    mid = q + sweep * l2 * 0.5 + [0, 0.05 * l2, 0]
                    end = q + sweep * l2 - [0, 0.16 * l2, 0]
                    bough(near_leaves, np.array([q, mid, end])[[0, 2]], np.cross([0, 1.0, 0], sweep), l2 * 0.42, 0.55,
                          tiles["a" if s > 0 else "b"], p_xz(tree, yy), height, crown_radius, rng, tree.bend, tone=0.92)
        y += whorl_gap * lerp(1.10, 0.55, t)
        k += 1
    for i in range(4):                                       # pointed leader
        a = i / 4 * np.pi * 2
        out = np.array([np.cos(a), 0, np.sin(a)])
        p = tree.on_axis(top - 0.95)
        spine = np.array([p, p + [0, 1.18, 0] + out * 0.03])
        bough(near_leaves, spine + out * 0.02, np.cross([0, 1.0, 0], out), np.array([0.34, 0.16]), 0.25, tiles["bough"], p_xz(tree, top), height, crown_radius, rng, tree.bend)

    color_base = tree.bark_color()

    def color(p, n, t):
        inside = smoothstep(first - 0.8, first + 1.2, p[:, 1])
        return np.clip(color_base(p, n, t) * lerp(1.0, 0.72, inside)[:, None], 0.55, 1)

    r = girth(heights, [-0.3, 0.8, height * 0.5, height], [trunk * 1.08, trunk * 1.02, trunk * 0.62, 0.015])
    tree.write_bark(near_wood, r, 12, flare(0.50, 5, 0.3, 0.03), color)

    fr = np.random.default_rng(seed + 50)
    fh = [-0.25, 0.35, first + 0.5, height - 0.4]
    tree.write_far_bark(far, fh, [trunk * 1.5, trunk * 1.12, trunk * 0.8, 0.02], 5, color)
    levels = first + (top - 0.5 - first) * np.linspace(0, 1, far_whorls) ** 0.80
    for w, y in enumerate(levels):
        t = (y - first) / (top - first)
        count = 6 if t < 0.5 else 5
        for i in range(count):
            a = w * 1.9 + i / count * 2 * np.pi + fr.normal(0, 0.1)
            L = float(profile(y)) * fr.uniform(0.92, 1.08)
            path, out = branch(y, a, L, t, fr, 2)
            spine = path[[0, 2]]
            bough(far, spine, unit(np.cross([0, 1.0, 0], out) + [0, fr.normal(0, 0.2), 0]), np.array([0.42, 0.74]) * L ** 0.75 * lerp(1.0, 1.35, t), fr.uniform(0.70, 1.0),
                  tiles["bough"], p_xz(tree, y), height, crown_radius, fr, tree.bend, tone=0.80)
    for i in range(3):
        a = i / 3 * np.pi * 2
        out = np.array([np.cos(a), 0, np.sin(a)])
        p = tree.on_axis(top - 0.75)
        bough(far, np.array([p, p + [0, 0.98, 0]]) + out * 0.02, np.cross([0, 1.0, 0], out), np.array([0.40, 0.20]), 0.25, tiles["bough"], p_xz(tree, top), height, crown_radius, fr, tree.bend)
    return {0: {"bark_pine": near_wood, "needles_pine": near_leaves}, 1: {"needles_pine": far}}


def p_xz(tree, y):
    return tree.on_axis(y)[[0, 2]]


def pine_a():
    return conifer(2001, 15.0, 2.6, 4.1, 0.26, 0.10, 0.60, 6, 21)


def pine_b():
    # lowest boughs end about eye height (1.7 m): seen from inside the crown, cards look like cards
    return conifer(2002, 11.0, 2.3, 2.6, 0.20, 0.14, 0.54, 6, 18, droop=0.16)


FILES = {
    "oak": [("tree_oak_a", oak_a), ("tree_oak_b", oak_b)],
    "birch": [("tree_birch_a", birch_a)],
    "pine": [("tree_pine_a", pine_a), ("tree_pine_b", pine_b)],
}


def materials(species):
    leaf = "needles_pine" if species == "pine" else f"leaves_{species}"
    return {f"bark_{species}": {"albedo": f"bark_{species}_albedo", "normal": f"bark_{species}_normal", "roughness": 0.9},
            leaf: {"albedo": f"foliage_{species}", "roughness": 0.9, "mask": True}}
