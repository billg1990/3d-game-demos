"""The seven models. glTF axes: +Y up, metres, origin on the ground. All use the atlas in atlas.py."""

import numpy as np

from .atlas import lerp, smoothstep, tile_uv

UP = np.array([0.0, 1.0, 0.0])
GOLDEN = np.pi * (3 - np.sqrt(5))
HEIGHT = {"bush_a": 1.4, "bush_b": 0.8, "fern_a": 0.5, "grass_tuft_a": 0.35, "grass_tuft_b": 0.65, "flower_a": 0.35, "reed_a": 1.3}


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def flat(angle):
    """Horizontal direction."""
    return np.array([np.cos(angle), 0.0, np.sin(angle)])


class Plant:
    def __init__(self, name):
        self.name, self.height = name, HEIGHT[name]
        self.parts, self.count = [], 0

    def add(self, pos, nrm, uv, flutter, tone, idx, face=None):
        """face: wanted outward direction (one vector or one per vertex); triangles are turned to agree with it."""
        pos, idx = np.asarray(pos, float), np.asarray(idx, int).reshape(-1, 3)
        want = np.broadcast_to(nrm if face is None else face, pos.shape)
        geo = np.cross(pos[idx[:, 1]] - pos[idx[:, 0]], pos[idx[:, 2]] - pos[idx[:, 0]])
        flip = (geo * want[idx].mean(1)).sum(1) < 0
        idx = np.where(flip[:, None], idx[:, ::-1], idx)
        bend = np.clip(pos[:, 1] / self.height, 0, 1) ** 1.5
        wind = np.stack([bend, np.broadcast_to(flutter, len(pos))], 1)
        col = np.clip(np.broadcast_to(tone, len(pos)), 0.55, 1.0)[:, None] * np.ones(3)
        self.parts.append((pos, unit(np.broadcast_to(nrm, pos.shape)), uv, wind, col, idx + self.count))
        self.count += len(pos)

    def arrays(self):
        keys = ("pos", "nrm", "uv", "wind", "col", "idx")
        return {k: np.concatenate([p[i] for p in self.parts]) for i, k in enumerate(keys)}


def lattice(rows, cols):
    idx = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            a, b, d, e = r * cols + c, r * cols + c + 1, (r + 1) * cols + c, (r + 1) * cols + c + 1
            idx += [[a, b, e], [a, e, d]] if (r + c) % 2 else [[a, b, d], [b, e, d]]
    return np.array(idx)


def arc(root, out, start, end, length, n, power=1.3):
    """Points leaving `root`, tilting from `start` to `end` degrees off vertical towards `out`."""
    t = np.linspace(0, 1, n)
    a = np.radians(lerp(start, end, t**power))
    step = (np.sin(a)[:, None] * out + np.cos(a)[:, None] * UP) * length / (n - 1)
    return np.asarray(root, float) + np.vstack([np.zeros(3), np.cumsum((step[1:] + step[:-1]) / 2, 0)])


# --------------------------------------------------------------- grass-like plants


def grass_tone(plant, pos, base):
    """Dark at the foot and in the middle of the tuft, plain at the tips."""
    up = smoothstep(-0.02, plant.height * 0.55, pos[:, 1])
    return lerp(base, 1.0, up)


def card(plant, tile, root, across, out, width, length, tilt, droop, up_share, base=0.88, gain=1.0, n=3, mirror=False, sink=0.05):
    """Upright card, leaning towards `out` and bent once or more on its way up."""
    line = arc(root - UP * sink, out, tilt, tilt + droop, length + sink, n)
    s = np.array([0.0, 1.0])
    pos = (line[:, None] + (s[None, :, None] - 0.5) * width * across).reshape(-1, 3)
    t = np.repeat(np.linspace(0, 1, n), 2)
    side = np.tile(s, n)
    nrm = unit(up_share * UP + (1 - up_share) * out + 0.12 * (side - 0.5)[:, None] * across)
    plant.add(pos, nrm, tile_uv(tile, 1 - side if mirror else side, t), 0.2 + 0.8 * t, grass_tone(plant, pos, base) * gain, lattice(n, 2), face=out)


def blade(plant, tile, root, out, width, length, tilt, droop, up_share, base=0.88, gain=1.0, n=3, sink=0.05, twist=0.0):
    """One solid tapered blade: n - 2 quads and a tip triangle."""
    line = arc(root - UP * sink, out, tilt, tilt + droop, length + sink, n)
    across = np.cross(out, UP)
    across = unit(across + twist * out)
    t = np.linspace(0, 1, n)
    half = width / 2 * (1 - 0.55 * t[:-1] ** 1.5)
    pos = np.vstack([np.stack([line[:-1] - half[:, None] * across, line[:-1] + half[:, None] * across], 1).reshape(-1, 3), line[-1:]])
    tt = np.r_[np.repeat(t[:-1], 2), 1.0]
    s = np.r_[np.tile([0.06, 0.94], n - 1), 0.5]
    idx = lattice(n - 1, 2).tolist() if n > 2 else []
    k = 2 * (n - 2)
    idx.append([k, k + 1, k + 2])
    nrm = unit(up_share * UP + (1 - up_share) * out)
    plant.add(pos, nrm, tile_uv(tile, s, tt), 0.2 + 0.8 * tt, grass_tone(plant, pos, base) * gain, idx, face=out)


def grass_tuft_a(style="quads"):
    """quads: 5 flat cards, 10 triangles (shipped: about 7,500 are on the map). The others lost the comparison:
    cards = the same 5 bent once (20), blades = 14 solid blades (42), hybrid = bent cards + 6 blades (38)."""
    p = Plant("grass_tuft_a")
    rng = np.random.default_rng(1001)
    cards = 0 if style == "blades" else 5
    blades = {"hybrid": 6, "blades": 14}.get(style, 0)
    for k in range(cards):
        a = k * 2 * np.pi / 5 + rng.uniform(-0.32, 0.32)
        out = flat(a)
        across = unit(np.cross(out, UP) + 0.35 * rng.uniform(-1, 1) * out)
        root = out * rng.uniform(0.02, 0.07) + across * rng.uniform(-0.06, 0.06)
        lean = (rng.uniform(6, 13), rng.uniform(16, 32))
        if style == "quads":
            lean = (lean[0] + 0.42 * lean[1], 0)                   # same reach, straight
        card(p, f"grass_a{k % 3}", root, across, out, rng.uniform(0.41, 0.48), rng.uniform(0.34, 0.38), *lean, 0.92, n=2 if style == "quads" else 3, mirror=k % 2 == 1)
    for k in range(blades):
        a = k * (2 * np.pi / 6 if style == "hybrid" else GOLDEN) + rng.uniform(-0.35, 0.35) + 0.5
        out = flat(a)
        near = rng.uniform(0.08, 0.17) if style == "hybrid" else 0.17 * np.sqrt((k + 0.3) / blades)
        blade(p, f"blade{k % 2}", out * near, out, rng.uniform(0.024, 0.032), rng.uniform(0.28, 0.40), rng.uniform(8, 20), rng.uniform(25, 55), 0.92, twist=rng.uniform(-0.8, 0.8))
    return p


def grass_tuft_b():
    p = Plant("grass_tuft_b")
    rng = np.random.default_rng(1002)
    for k in range(5):
        a = k * 2 * np.pi / 5 + rng.uniform(-0.32, 0.32)
        out = flat(a)
        across = unit(np.cross(out, UP) + 0.4 * rng.uniform(-1, 1) * out)
        card(p, f"grass_b{k % 2}", out * rng.uniform(0.02, 0.07), across, out, rng.uniform(0.36, 0.42), rng.uniform(0.58, 0.68), rng.uniform(6, 14), 0, 0.90, n=2, mirror=k > 1)
    return p


def flower_a():
    p = Plant("flower_a")
    rng = np.random.default_rng(1003)
    for k in range(3):
        out = flat(k * 2 * np.pi / 3 + rng.uniform(-0.3, 0.3))
        across = unit(np.cross(out, UP) + 0.4 * rng.uniform(-1, 1) * out)
        card(p, f"herb{k % 2}", out * 0.03, across, out, 0.22, 0.20, 14, 26, 0.92, mirror=k == 2)
    kinds = ["daisy", "butter", "daisy_b", "daisy", "butter_b", "daisy_b"]
    for k, kind in enumerate(kinds):
        a = k * GOLDEN + rng.uniform(-0.3, 0.3)
        out = flat(a)
        reach = 0.03 + 0.10 * np.sqrt((k + 0.4) / len(kinds))
        length = [0.33, 0.25, 0.29, 0.23, 0.30, 0.20][k]
        line = arc(out * reach * 0.5 - UP * 0.05, out, 6, 26, length + 0.05, 3)
        across, t = np.cross(out, UP), np.array([0, 0.5, 1.0])
        half = 0.0060
        pos = np.vstack([line[0] - half * across, line[0] + half * across, line[1] - half * across, line[1] + half * across, line[2]])
        tt = np.array([0, 0, 0.5, 0.5, 1.0])
        p.add(pos, unit(0.9 * UP + 0.1 * out), tile_uv("stem", [0.1, 0.9, 0.1, 0.9, 0.5], tt), 0.2 + 0.6 * tt,
              grass_tone(p, pos, 0.80), [[0, 1, 2], [1, 3, 2], [2, 3, 4]], face=out)
        # the head: a shallow cup of 4 triangles, turned outwards so that it also shows from the side
        axis = unit(UP + out * rng.uniform(0.45, 0.85) + flat(rng.uniform(0, 6.3)) * 0.2)
        e1 = unit(np.cross(axis, out + 0.01))
        e2 = np.cross(axis, e1)
        r = (0.050 if kind.startswith("daisy") else 0.043) * rng.uniform(0.95, 1.08)
        spin = rng.uniform(0, 6.3)
        corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1], [0, 0]], float)
        turn = np.array([[np.cos(spin), -np.sin(spin)], [np.sin(spin), np.cos(spin)]])
        q = corners @ turn * r
        pos = line[2] + q[:, :1] * e1 + q[:, 1:] * e2 + axis * np.array([0.42, 0.42, 0.42, 0.42, 0.0])[:, None] * r
        p.add(pos, unit(0.85 * UP + 0.15 * axis), tile_uv(kind, corners[:, 0] / 2 + 0.5, corners[:, 1] / 2 + 0.5), 0.7, 1.0,
              [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]], face=axis)
    return p


def reed_a():
    p = Plant("reed_a")
    rng = np.random.default_rng(1004)
    sink = 0.30
    for k in range(3):
        out = flat(k * 2 * np.pi / 3 + 0.4 + rng.uniform(-0.2, 0.2))
        across = unit(np.cross(out, UP) + 0.3 * rng.uniform(-1, 1) * out)
        card(p, "reeds", out * 0.05, across, out, rng.uniform(0.60, 0.67), rng.uniform(1.00, 1.12), 2, rng.uniform(5, 9), 0.70, base=0.72, sink=sink, mirror=k == 1)
    for k in range(15):
        out = flat(k * GOLDEN + rng.uniform(-0.3, 0.3))
        blade(p, "reed_leaf", out * rng.uniform(0.04, 0.12), out, rng.uniform(0.040, 0.052), rng.uniform(0.80, 1.28), rng.uniform(0, 3), rng.uniform(8, 23), 0.70,
              base=0.72, n=4, sink=sink, twist=rng.uniform(-0.9, 0.9))
    for k in range(5):
        out = flat(k * 2 * np.pi / 5 + rng.uniform(-0.4, 0.4))
        length = [1.32, 1.12, 1.24, 0.98, 1.18][k]
        root = out * rng.uniform(0.03, 0.12)
        turn = rng.uniform(0, np.pi)
        tilt = rng.uniform(1.5, 6)
        for q in range(2):
            card(p, "cattail", root, flat(turn + q * np.pi / 2), out, 0.118, length, tilt, 3, 0.70, base=0.72, n=2, sink=sink)
    return p


def fern_a():
    p = Plant("fern_a")
    rng = np.random.default_rng(1005)
    count, rows = 10, 5
    for k in range(count):
        inner = k >= 7                                             # the last three are younger: steeper and shorter
        out = flat((k - 7 + 0.3) * 2 * np.pi / 3 if inner else k * 2 * np.pi / 7 + rng.uniform(-0.2, 0.2))
        length = rng.uniform(0.52, 0.58) if inner else rng.uniform(0.56, 0.63)
        line = arc(out * 0.015 - UP * 0.08, out, rng.uniform(4, 9) if inner else rng.uniform(12, 20), rng.uniform(56, 72) if inner else rng.uniform(98, 116), length + 0.08, rows, 1.0)
        across = unit(np.cross(out, UP) + rng.uniform(-0.15, 0.15) * UP)
        along = unit(np.gradient(line, axis=0))
        top = unit(np.cross(along, across))
        top = np.where((top @ UP)[:, None] < 0, -top, top)
        width = rng.uniform(0.21, 0.25)
        fold = 0.20 * width                                        # sides hang a little: a roof, not a strip
        pos = np.stack([line - across * width / 2 - top * fold, line, line + across * width / 2 - top * fold], 1).reshape(-1, 3)
        t = np.repeat(np.linspace(0, 1, rows), 3)
        side = np.tile([0, 0.5, 1.0], rows)
        lean = np.tile([-0.5, 0, 0.5], rows)[:, None] * across
        nrm = unit(0.60 * UP + 0.40 * np.repeat(top, 3, 0) + 0.5 * lean)
        reach = np.linalg.norm(pos[:, [0, 2]], axis=1)
        tone = lerp(0.62, 1.0, smoothstep(0.04, 0.34, reach)) * rng.uniform(0.92, 1.0)
        p.add(pos, nrm, tile_uv("fern", side, t), 0.2 + 0.6 * t + 0.2 * np.abs(side - 0.5) * 2, tone, lattice(rows, 3), face=np.repeat(top, 3, 0))
    return p


# --------------------------------------------------------------- bushes


def leaf_card(plant, tile, center, normal, up, size, bulge, tone, puff, mirror, dome=True):
    """Square card. dome: 4 triangles around a raised middle, so that the rim falls back towards the bush."""
    normal = unit(normal)
    up = unit(up - (up @ normal) * normal)
    across = np.cross(up, normal)
    u, v = np.array([[0, 0], [1, 0], [1, 1], [0, 1], [0.5, 0.5]][:5 if dome else 4], float).T
    raised = np.array([-0.5, -0.5, -0.5, -0.5, 0.5])[:len(u)] if dome else np.zeros(4)
    pos = center + size * ((u - 0.5)[:, None] * across + (v - 0.5)[:, None] * up) + (size * bulge * raised)[:, None] * normal
    idx = [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]] if dome else [[0, 1, 2], [0, 2, 3]]
    plant.add(pos, puff(pos, normal), tile_uv(tile, 1 - u if mirror else u, v), 0.3 + 0.7 * v, tone(pos), idx, face=normal)


def twig(plant, rng, foot, tip, radius, tone=0.75):
    """Three-sided stem with one knee."""
    knee = lerp(foot, tip, 0.5) + rng.normal(0, 0.03, 3)
    pos, uv, nrm = [], [], []
    for j, (c, r) in enumerate(((foot, radius), (knee, radius * 0.8), (tip, radius * 0.45))):
        for k in range(4):
            d = flat(k * 2 * np.pi / 3)
            pos.append(c + d * r)
            nrm.append(d)
            uv.append((k / 3, j / 2))
    uv = np.array(uv)
    plant.add(np.array(pos), np.array(nrm), tile_uv("bark", uv[:, 0] * 0.9 + 0.05, uv[:, 1]), 0.0, tone, lattice(3, 4))


def bush(name, seed, tiles, radius, top, middle, lobes, shell, sprigs, core, size, stems, bulge, squash, low):
    """Cards on the skin of a lumpy dome. `middle` = height of the widest part, `top` = nominal height."""
    p = Plant(name)
    rng = np.random.default_rng(seed)
    center = np.array([0, middle, 0.0])
    radii = np.array([radius, top - middle, radius])
    bumps = [(unit(flat(k * 2 * np.pi / lobes + rng.uniform(-0.3, 0.3)) + UP * rng.uniform(-0.3, 0.75)), rng.uniform(0.16, 0.34)) for k in range(lobes)]
    bumps.append((unit(UP + flat(rng.uniform(0, 6.3)) * 0.25), 0.26))

    def skin(d):
        """Distance factor of the surface in direction d: a dome with rounded bumps, flat below."""
        return 0.72 + sum(h * np.exp(-((1 - d @ b) / 0.16)) for b, h in bumps)

    def puff(pos, normal):
        away = unit((pos - center) / radii**2 + UP * 0.25)
        return unit(0.85 * away + 0.15 * normal + 0.10 * UP)

    def tone_for(gain):
        def tone(pos):
            rel = np.linalg.norm((pos - center) / radii, axis=1)
            low = smoothstep(-0.05, 0.62, pos[:, 1] / top)
            valley = lerp(0.74, 1.0, smoothstep(0.75, 0.98, skin(unit((pos - center) / radii))))      # the bumps read as lumps
            return gain * valley * lerp(0.60, 1.0, smoothstep(0.35, 0.92, rel)) * lerp(0.66, 1.0, low)
        return tone

    for k in range(stems):
        a = k * 2 * np.pi / stems + rng.uniform(-0.4, 0.4)
        foot = flat(a) * radius * rng.uniform(0.08, 0.16) - UP * 0.18
        tip = flat(a + rng.uniform(-0.3, 0.3)) * radius * rng.uniform(0.40, 0.60) + UP * top * rng.uniform(0.50, 0.66)
        twig(p, rng, foot, tip, 0.024 * (top / 1.4) ** 0.5)
    for k in range(core):                                          # dark filling: no daylight through the middle
        n = unit(flat(k * np.pi / core + rng.uniform(-0.1, 0.1)) + UP * rng.uniform(-0.1, 0.25))
        leaf_card(p, tiles[k % len(tiles)], center * [1, 0.92, 1] + rng.normal(0, 0.04, 3), n, UP + rng.normal(0, 0.2, 3), size * 1.75, 0.05,
                  tone_for(0.72), puff, k % 2 == 1, dome=False)
    for k in range(shell):
        y = lerp(0.97, low, (k + 0.5) / shell)
        a = k * GOLDEN + rng.uniform(-0.15, 0.15)
        d = np.array([np.cos(a) * np.sqrt(1 - y * y), y, np.sin(a) * np.sqrt(1 - y * y)])
        if y < 0:                                                  # keep its width down to the ground, no ball on a stalk
            d = d * [(1 - y * y) ** -0.32, 1, (1 - y * y) ** -0.32]
        c = center + d * radii * [1, 1 if y > 0 else squash, 1] * skin(unit(d)) * rng.uniform(0.80, 0.98)
        n = unit(d / radii + UP * 0.1) + rng.normal(0, 0.36, 3)
        up = UP * 0.9 + d * 0.3 + rng.normal(0, 0.45, 3)
        pick = tiles[int(rng.integers(len(tiles)))] if len(tiles) > 1 else tiles[0]
        leaf_card(p, pick, c, n, up, size * rng.uniform(0.88, 1.12), bulge, tone_for(rng.uniform(0.84, 1.0)), puff, rng.random() < 0.5)
    for k in range(sprigs):                                        # shoots across the outline: ragged, not a ball
        a = k * GOLDEN + 1.0
        d = unit(flat(a) + UP * (0.05 + 2.2 * ((k * 0.618) % 1) ** 1.6))
        c = center + d * radii * skin(d) * rng.uniform(0.96, 1.10)
        n = np.cross(d, UP + rng.normal(0, 0.4, 3))
        leaf_card(p, tiles[k % len(tiles)], c, n, d + UP * 0.35, size * rng.uniform(0.62, 0.82), 0.12, tone_for(1.0), puff, k % 2 == 0, dome=False)
    return p


def bush_a():
    return bush("bush_a", 2001, ("bush_a0", "bush_a1"), 0.80, 1.33, 0.56, 6, 50, 16, 5, 0.52, 5, 0.26, 1.0, -0.66)


def bush_b():
    return bush("bush_b", 2002, ("bush_b0", "bush_b1"), 0.66, 0.73, 0.28, 7, 42, 12, 4, 0.40, 4, 0.24, 0.90, -0.62)


def build(grass="quads"):
    plants = [bush_a(), bush_b(), fern_a(), grass_tuft_a(grass), grass_tuft_b(), flower_a(), reed_a()]
    return {p.name: p.arrays() for p in plants}
