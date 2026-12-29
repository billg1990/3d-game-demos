"""Fallen log, stump and timber footbridge from explicit dimensions, all on the one wood atlas.

Blender axes: x across, y along (glTF z = -y), z up. Every member carries its grain along its long
axis because U is always "metres along the member".
"""
import math

import numpy as np

from . import wood_texture as atlas
from .fields import lerp, smoothstep
from .meshkit import Solid, fbm

ALONG = 1.0 / atlas.WIDTH_M  # metres along the grain -> U


# ------------------------------------------------------------------ UV helpers


def disc_uv(disc, dx, dy):
    """Unit-disc coordinates on a ring disc -> UV."""
    cx, cy, r = disc
    return atlas.uv(cx + dx * r, cy - dy * r)


def end_uv(rng):
    """Cap mapper for sawn ends: the ring's own plane laid on the end-grain block at true scale."""
    x0, y0, x1, y1 = atlas.END_GRAIN

    def cap(ring):
        middle = ring.mean(0)
        a = ring[1] - ring[0]
        a = a / np.linalg.norm(a)
        normal = np.cross(ring[1] - ring[0], ring[2] - ring[0])
        b = np.cross(normal / np.linalg.norm(normal), a)
        flat = np.stack([(ring - middle) @ a, (ring - middle) @ b], -1) * atlas.PPM
        flat *= min(1.0, (x1 - x0) / np.ptp(flat[:, 0]), (y1 - y0) / np.ptp(flat[:, 1]))
        half = np.abs(flat).max(0)
        cx = rng.uniform(x0 + half[0], x1 - half[0] + 1e-6)
        cy = rng.uniform(y0 + half[1], y1 - half[1] + 1e-6)
        return [atlas.uv(cx + px, cy - py) for px, py in flat]

    return cap


# --------------------------------------------------------------------- timber


def member(solid, rings, rng, tint, strip=None, caps=(True, True)):
    """Beam, post or pole: lofted rings, grain along it. V runs up one side of a clean strip and back
    down the other, so there is no seam round the member."""
    rings = np.asarray(rings, float)
    centres = rings.mean(1)
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(centres, axis=0), axis=1))])
    offset = rng.uniform(0, 1)
    sides = rings.shape[1]
    edge = np.linalg.norm(np.roll(rings[0], -1, 0) - rings[0], axis=1)
    around = np.concatenate([[0], np.cumsum(edge)]) / edge.sum()
    fold = 1 - np.abs(1 - 2 * around)
    top, bottom = atlas.strip_rows(atlas.NAILED + int(rng.integers(atlas.CLEAN)) if strip is None else strip)
    span = min(edge.sum() / 2 * atlas.PPM, bottom - top)
    first = rng.uniform(top, bottom - span + 1e-6)

    def uv(s, k):
        return offset + along[s] * ALONG, 1 - (first + fold[k] * span) / atlas.HEIGHT_PX

    cap = end_uv(rng)
    solid.loft(rings, uv, lambda s, k: tint, cap if caps[0] else None, cap if caps[1] else None)


def tint_of(rng, low=0.80, high=1.0):
    """Every timber its own brightness and a hint of its own hue (multiplies the albedo)."""
    v = rng.uniform(low, high)
    warm = rng.uniform(-0.035, 0.035)
    return np.clip([v * (1 + warm), v, v * (1 - 1.6 * warm)], 0.55, 1.0)


def squared(width, height, chamfer):
    """Octagonal cross-section of a hewn beam (counter-clockwise)."""
    w, h, c = width / 2, height / 2, chamfer
    return np.array([(w, -h + c), (w, h - c), (w - c, h), (-w + c, h), (-w, h - c), (-w, -h + c), (-w + c, -h), (w - c, -h)])


def disc(radius, sides, rng, rough=0.07):
    a = (np.arange(sides) + 0.5) * 2 * math.pi / sides
    return np.stack([np.cos(a), np.sin(a)], -1) * (radius * (1 + rng.uniform(-rough, rough, sides)))[:, None]


def sweep(sections, centres, axis):
    """Place 2D cross-sections along a line parallel to `axis` ('y' or 'z' or 'x').
    The section's first coordinate goes to the first remaining axis so that the ring stays
    counter-clockwise seen from the far end."""
    rings = []
    for section, centre in zip(sections, centres):
        zero = np.zeros(len(section))
        if axis == "y":  # looking back along -y ... section (a, b) -> x = -a, z = b
            local = np.stack([-section[:, 0], zero, section[:, 1]], -1)
        elif axis == "x":
            local = np.stack([zero, section[:, 0], section[:, 1]], -1)
        else:
            local = np.stack([section[:, 0], section[:, 1], zero], -1)
        rings.append(local + np.asarray(centre))
    return rings


def plank(solid, y0, y1, rng):
    """One deck plank across the bridge: chamfered top edges, tapered, slightly yawed and tilted."""
    left, right = -1.2 + rng.uniform(0, 0.030), 1.2 - rng.uniform(0, 0.030)
    lift = rng.uniform(-0.0030, 0.0030)
    tilt = rng.uniform(-0.0015, 0.0015)
    skew = rng.uniform(-0.004, 0.004, 4)
    c, d, thick = 0.012, 0.0055, 0.060
    ends = []
    for x, s0, s1, dz in ((left, skew[0], skew[1], -tilt), (right, skew[2], skew[3], tilt)):
        a, b, top = y0 + s0, y1 + s1, lift + dz
        ends.append([(x, a, top - thick), (x, b, top - thick), (x, b, top - d), (x, b - c, top), (x, a + c, top), (x, a, top - d)])
    ends = np.array(ends)
    strip = int(rng.integers(atlas.NAILED))
    r0, r1 = atlas.strip_rows(strip)
    flip_u, flip_v = rng.integers(2, size=2)
    width = (y1 - y0) * atlas.PPM
    middle = (r0 + r1) / 2

    def row(offset):
        return middle + (offset if flip_v else -offset)

    half = min(width / 2, (r1 - r0) / 2)
    side = 0.051 * atlas.PPM
    # per profile edge: rows of its two corners; the sides fold back into the strip
    rows = [(row(-half), row(half)),                    # underside
            (row(half - side), row(half)),              # far side, bottom -> top
            (row(half), row(half - c * atlas.PPM)),     # far chamfer
            (row(half - c * atlas.PPM), row(-half + c * atlas.PPM)),
            (row(-half + c * atlas.PPM), row(-half)),
            (row(-half), row(-half + side))]
    shade = [(0.62, 0.62), (0.56, 0.78), (0.86, 1.0), (1.0, 1.0), (1.0, 0.86), (0.78, 0.56)]
    tint = tint_of(rng, 0.74, 1.0)

    def u(x):
        value = 0.5 + x * ALONG
        return 1 - value if flip_u else value

    faces, uvs, colours = [], [], []
    for k in range(6):
        n = (k + 1) % 6
        faces.append((k, n, 6 + n, 6 + k))
        a, b = (1 - r / atlas.HEIGHT_PX for r in rows[k])
        uvs.append([(u(left), a), (u(left), b), (u(right), b), (u(right), a)])
        colours.append([np.clip(tint * shade[k][i], 0.45, 1) for i in (0, 1, 1, 0)])
    cap = end_uv(rng)
    for order, ring in ((range(5, -1, -1), 0), (range(6), 1)):
        flat = cap(ends[ring])
        faces.append(tuple(ring * 6 + k for k in order))
        uvs.append([flat[k] for k in order])
        colours.append([tint * (0.62 if k < 2 else 0.9) for k in order])
    solid.add(ends.reshape(-1, 3), faces, uvs, colours)


def bridge_a(material):
    """12.0 x 2.4 m footbridge; the deck's top surface is z = 0, posts reach z = -2.5."""
    rng = np.random.default_rng(12)
    solid = Solid()
    # planks: random widths, then scaled so that the first and last edge sit exactly at y = -+6
    widths = rng.uniform(0.225, 0.262, 48)
    gap = rng.uniform(0.005, 0.010, 47)
    widths *= (12.0 - gap.sum()) / widths.sum()
    y = -6.0
    for i, w in enumerate(widths):
        plank(solid, y + (0.004 if i == 0 else 0), y + w - (0.004 if i == 47 else 0), rng)
        y += w + (gap[i] if i < 47 else 0)
    planks = solid.part

    dark = lambda: tint_of(rng, 0.70, 0.86)
    for x in atlas.NAIL_X:  # longitudinal beams, 0.2 m below the deck surface in total
        stations = (-5.97, -2.6, 0.3, 2.9, 5.97) if x else (-5.97, 0.0, 5.97)
        section = squared(0.17, 0.145, 0.018)
        centres = [(x + rng.uniform(-0.010, 0.010), s, -0.1275 + rng.uniform(-0.003, 0.003)) for s in stations]
        member(solid, sweep([section * rng.uniform(0.95, 1.05) for _ in stations], centres, "y"), rng, dark())

    for y in (-2.0, 2.0):  # two trestles in the water: cross-head, two piles, crossed braces
        section = [disc(0.105, 8, rng) for _ in range(2)]
        member(solid, sweep(section, [(-1.28, y, -0.285), (1.28, y, -0.292)], "x"), rng, dark())
        for side in (-1, 1):
            centres = [(side * 0.98, y + rng.uniform(-0.02, 0.02), -2.5), (side * 0.80, y, -0.30)]
            member(solid, sweep([disc(0.125, 8, rng), disc(0.105, 8, rng)], centres, "z"), rng, dark(), caps=(False, False))
            low, high = np.array([-side * 1.02, y + side * 0.125, -1.45]), np.array([side * 0.96, y + side * 0.125, -0.42])
            plate = np.array([(-0.055, -0.02), (-0.055, 0.02), (0.055, 0.02), (0.055, -0.02)])
            axis = (high - low) / np.linalg.norm(high - low)
            across = np.cross(axis, (0, 1, 0))
            rings = [c + np.outer(plate[:, 0], across) + np.outer(plate[:, 1], (0, 1, 0)) for c in (low, high)]
            member(solid, rings, rng, dark())

    posts = (-5.80, -3.50, -1.18, 1.18, 3.50, 5.80)
    for side in (-1, 1):
        for y in posts:  # square posts through the deck edge, under the handrail
            lean = rng.uniform(-0.006, 0.006, 2)
            section = squared(0.112, 0.118, 0.016)
            centres = [(side * 1.1, y, -2.5), (side * 1.1, y, 0.0), (side * 1.1 + lean[0], y + lean[1], 0.945)]
            member(solid, sweep([section * 1.03, section, section * 0.97], centres, "z"), rng, tint_of(rng, 0.78, 0.95), caps=(False, False))
        # handrail: flat hewn poles meeting over a post; lower rail: round poles through the posts
        for stations in ((-6.0, -4.7, -3.5, -2.2, -1.0), (-0.985, 0.2, 1.4, 2.6, 3.7), (3.715, 4.9, 6.0)) if side < 0 else \
                ((-6.0, -4.8, -3.7), (-3.685, -2.4, -1.2, 0.0, 1.1), (1.115, 2.4, 3.5, 4.8, 6.0)):
            sections = [squared(0.112, 0.068, 0.018) * rng.uniform(0.93, 1.05) for _ in stations]
            sag = lambda i: 0.0 if i in (0, len(stations) - 1) else rng.uniform(-0.006, 0.004)
            centres = [(side * 1.1 + rng.uniform(-0.007, 0.007), s, 0.963 + sag(i)) for i, s in enumerate(stations)]
            member(solid, sweep(sections, centres, "y"), rng, tint_of(rng, 0.84, 1.0))
        for stations in ((-5.95, -4.6, -2.4, 0.1), (-0.2, 2.3, 4.7, 5.95)):
            sections = [disc(r, 7, rng, 0.05) for r in np.linspace(0.047, 0.037, len(stations))]
            shift = 0.018 if stations[0] < -1 else -0.018
            centres = [(side * 1.1 + shift * (1 if abs(s) < 0.5 else 0.2), s, 0.50 + rng.uniform(-0.018, 0.018)) for s in stations]
            if stations[0] > -1:
                centres[0] = (centres[0][0], centres[0][1], centres[0][2] - 0.02)
            member(solid, sweep(sections, centres, "y"), rng, tint_of(rng, 0.78, 0.95))
    solid.shade(0.75, reach=0.7, only=lambda part: part >= planks, rays=48)
    return solid.to_object("bridge_a", material, 30)


# ------------------------------------------------------------------ bark things


def bark_uv(turn, along):
    """turn 0..1 once round the trunk (0.5 = moss side), metres along the grain."""
    row = 2 + turn * (atlas.BARK_PX - 4)
    return along * ALONG, 1 - row / atlas.HEIGHT_PX


def log_a(material):
    """Fallen trunk, 4 m along y: sawn at +y, snapped and splintered at -y, two broken branches."""
    rng = np.random.default_rng(31)
    solid = Solid()
    sides = 14
    # k = 0 is straight down, so the UV seam lies on the ground; counter-clockwise seen from +y
    angle = -math.pi / 2 - np.arange(sides) * 2 * math.pi / sides
    stations = np.array([-1.72, -1.45, -1.1, -0.7, -0.3, 0.1, 0.5, 0.9, 1.3, 1.65, 1.93, 1.995])
    ring_dir = np.stack([np.cos(angle), np.zeros(sides), np.sin(angle)], -1)

    def radius(y, k):
        p = np.stack([np.cos(angle[k]) * 0.55, y * 0.55, np.sin(angle[k]) * 0.55], -1)
        lobes = 1 + 0.15 * fbm(p, 1.7, 3, 32) + 0.030 * np.cos(3 * angle[k] + 0.6 * y)
        taper = lerp(0.275, 0.312, (y + 2) / 4)
        swell = 0.045 * np.exp(-((y + 0.62) / 0.22) ** 2) * np.maximum(0, np.cos(angle[k] - 0.6)) \
            + 0.040 * np.exp(-((y - 0.95) / 0.20) ** 2) * np.maximum(0, np.cos(angle[k] - 2.45))
        return taper * lobes + swell

    def centre(y):
        return np.stack([0.11 * np.cos(y * 0.85) - 0.065, y, 0.232 + 0.012 * np.cos(y * 1.3)], -1)

    everyone = np.arange(sides)
    rings = []
    for y in stations:
        r = radius(np.full(sides, y), everyone)
        if y > 1.97:
            r = r * 0.965  # worn rim at the saw cut
        rings.append(centre(y) + ring_dir * r[:, None])
    rings = np.array(rings)
    rings[..., 2] = np.where(rings[..., 2] < -0.065, -0.065 + 0.25 * (rings[..., 2] + 0.065), rings[..., 2])

    # snapped end: bark tongues of different length, then torn wood stepping back to a hollow
    tongue = np.array([0.10, 0.24, 0.05, 0.16, 0.30, 0.12, 0.02, 0.19, 0.07, 0.27, 0.14, 0.03, 0.22, 0.09])
    outer = centre(-1.72) + ring_dir * (radius(np.full(sides, -1.80), everyone) * 0.97)[:, None]
    outer[:, 1] -= tongue
    outer[:, 2] = np.maximum(outer[:, 2], -0.07)
    lap = np.linspace(0, 1, sides + 1)

    def shade(z):
        return lerp(0.62, 1.0, smoothstep(-0.05, 0.30, z))

    body = np.concatenate([outer[None], rings])

    def uv(s, k):
        return bark_uv(lap[k], body[s, k % sides, 1] + 2.2)

    solid.loft(body, uv, lambda s, k: shade(body[s, k % sides, 2]))

    # sawn face: ring disc as a fan round a slightly domed centre
    rim = rings[-1]
    hub = centre(1.995) + (0.0, 0.012, 0.004)
    flat = [disc_uv(atlas.DISC_LOG, -math.cos(a) * 0.985, math.sin(a) * 0.985) for a in angle]
    mid = disc_uv(atlas.DISC_LOG, 0, 0)
    faces = [(k, (k + 1) % sides, sides) for k in range(sides)]
    solid.add([*rim, hub], faces, [[flat[f[0]], flat[f[1]], mid] for f in faces],
              [[0.92 * shade(rim[f[0], 2]), 0.92 * shade(rim[f[1], 2]), 1.0] for f in faces])

    # torn heartwood
    sx0, sy0, sx1, sy1 = atlas.SPLINTER
    spikes = np.array([0.02, 0.20, -0.06, 0.12, 0.34, 0.0, 0.15, -0.05, 0.26, 0.05, 0.17, -0.02, 0.10, 0.22])
    second = centre(-1.72) + ring_dir * (radius(np.full(sides, -1.80), everyone) * 0.70)[:, None]
    second[:, 1] -= spikes
    third = centre(-1.55) + ring_dir[::2] * 0.085
    third[:, 1] += np.array([0.06, -0.10, 0.04, -0.04, 0.10, -0.12, 0.0])
    pts = np.concatenate([outer, second, third, [centre(-1.42)]])

    def torn(turn, depth):
        return atlas.uv(sx0 + (sx1 - sx0) * (1 - abs(1 - 2 * turn)), sy0 + 20 + depth * atlas.PPM)

    faces, uvs, colours = [], [], []

    def add(index, coords, values):
        faces.append(index)
        uvs.append([torn(*c) for c in coords])
        colours.append(values)

    for k in range(sides):
        n = (k + 1) % sides
        add((n, k, sides + k, sides + n), [(lap[k + 1], 0), (lap[k], 0), (lap[k], 0.18), (lap[k + 1], 0.18)], [0.80, 0.80, 0.95, 0.95])
        a, b = 2 * sides + k // 2, 2 * sides + ((k + 1) // 2) % 7
        ta, tb = (k // 2 * 2) / sides, ((k + 1) // 2 * 2) / sides
        if a == b:
            add((sides + n, sides + k, a), [(lap[k + 1], 0.18), (lap[k], 0.18), (ta, 0.45)], [0.95, 0.95, 0.60])
        else:
            add((sides + n, sides + k, a, b), [(lap[k + 1], 0.18), (lap[k], 0.18), (ta, 0.45), (tb, 0.45)], [0.95, 0.95, 0.60, 0.60])
    for k in range(7):
        add((2 * sides + (k + 1) % 7, 2 * sides + k, 2 * sides + 7), [((k + 1) / 7, 0.45), (k / 7, 0.45), ((k + 0.5) / 7, 0.58)], [0.60, 0.60, 0.55])
    solid.add(pts, faces, uvs, colours)

    for y, a, reach, thick in ((-0.62, 0.62, 0.38, 0.062), (0.95, 2.42, 0.20, 0.080)):  # branch stubs
        out = np.array([math.cos(a), 0.0, math.sin(a)])
        axis = np.array([out[0] * 0.80, 0.52, out[2] * 0.85 + 0.12])
        axis /= np.linalg.norm(axis)
        side = np.cross(axis, (0, 0, 1.0))
        side /= np.linalg.norm(side)
        up = np.cross(side, axis)
        start = centre(y) + out * 0.24
        stub, lengths = [], (0.0, 0.22, 0.6, 1.0)
        for t in lengths:
            c = start + axis * (t * (reach + 0.05)) + np.array([0, 0, 0.09 * t * t])
            r = thick * (1 - 0.30 * t + 1.1 * max(0.0, 1 - t / 0.22) ** 1.5)  # collar where it leaves the trunk
            ring = [c + (side * math.cos(q) + up * math.sin(q)) * r * (1 + 0.10 * math.sin(3 * q + y)) for q in np.arange(7) * -2 * math.pi / 7]
            if t == 1.0:
                ring = [p + axis * d for p, d in zip(ring, (0.0, 0.035, 0.015, 0.05, 0.0, 0.03, 0.01))]
            stub.append(ring)
        solid.loft(stub, lambda s, k: bark_uv(0.03 + 0.20 * (1 - abs(1 - 2 * k / 7)), y + lengths[s] * 0.5),
                   lambda s, k: 0.9,
                   end=lambda ring: [disc_uv(atlas.DISC_LOG, 0.55 * math.cos(q), 0.55 * math.sin(q)) for q in np.arange(7) * 2 * math.pi / 7])
    solid.shade(0.6, reach=0.45, ground=0.0, rays=48)
    return solid.to_object("log_a", material, 48)


def stump_a(material):
    """Cut stump, trunk radius 0.42 m, 0.5 m high, five roots that run into the ground."""
    rng = np.random.default_rng(53)
    solid = Solid()
    sides = 30
    angle = np.arange(sides) * 2 * math.pi / sides + rng.uniform(-0.04, 0.04, sides)
    # roots sit on every sixth column, valleys between them; strength and width vary
    reach = np.array([0.30, 0.20, 0.27, 0.17, 0.24])
    lobe = np.zeros(sides)
    for i, amount in enumerate(reach):
        k = 6 * i + (0, 1, 0, -1, 0)[i]
        for step, share in ((-2, 0.10), (-1, 0.76), (0, 1.0), (1, 0.66), (2, 0.05)):
            lobe[(k + step) % sides] = max(lobe[(k + step) % sides], amount * share)
    valley = np.where(lobe == 0, 1.0, 0.0)
    around = np.stack([np.cos(angle), np.sin(angle)], -1)
    trunk = 0.405 * (1 + 0.05 * fbm(np.c_[around * 0.6, np.zeros(sides)], 1.6, 2, 54))
    levels = np.array([-0.28, -0.10, 0.02, 0.12, 0.27, 0.455, 0.492])
    flare = np.array([1.25, 1.12, 0.92, 0.50, 0.14, 0.0, 0.0])
    pinch = np.array([0.10, 0.09, 0.075, 0.055, 0.025, 0.0, 0.0])
    slope = around @ np.array([0.012, -0.018])  # the saw did not run level
    rings = []
    for i, z in enumerate(levels):
        r = trunk + lobe * flare[i] - valley * pinch[i]
        r = r - (0.022 if i == len(levels) - 1 else 0)
        height = np.full(sides, z)
        height += slope * smoothstep(0.2, 0.45, z)
        if 0 < i < 4:
            height += 0.10 * lobe / 0.3 * (1 - i * 0.2)  # root backs are higher than the hollows between
        rings.append(np.c_[around * r[:, None], height])
    rings = np.array(rings)
    turn = np.concatenate([angle - angle[0], [2 * math.pi]]) / (2 * math.pi)
    turn = (turn + 0.02)
    path = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rings, axis=0), axis=2).mean(1))])

    def uv(s, k):
        # the bark band is 1.95 m, the trunk 2.6 m round: same 1.33 stretch along the grain
        return bark_uv(turn[k], path[s] / 1.33 + 0.35)

    def shade(s, k):
        z = rings[s, k % sides, 2]
        return lerp(0.60, 1.0, smoothstep(-0.05, 0.28, z)) * (0.80 if valley[k % sides] and s < 5 else 1.0)

    solid.loft(rings, uv, shade)
    solid.faces.append(tuple(range(sides))[::-1])  # buried underside
    solid.uvs.append([atlas.uv(atlas.SPLINTER[0] + 50 + 40 * c, atlas.SPLINTER[1] + 60 + 40 * s) for c, s in around[::-1]])
    solid.colours.append([(0.55,) * 3] * sides)
    solid.parts.append(solid.part)

    # cut face: rim, middle ring, hub; the back third was torn rather than sawn and stands 3 cm proud
    rim = rings[-1]
    inner = around * trunk[:, None] * 0.52
    level = lambda xy: 0.497 + xy @ np.array([0.012, -0.018]) / 0.405
    inner = np.c_[inner, level(inner) + rng.uniform(-0.004, 0.006, sides)]
    hub = np.array([0.02, -0.01, level(np.array([0.02, -0.01]))])
    size = np.linalg.norm(rim[:, :2], axis=1)
    disc = atlas.DISC_STUMP
    uv_rim = [disc_uv(disc, *(c * 0.985)) for c in around]
    uv_inner = [disc_uv(disc, *(p[:2] / s * 0.985)) for p, s in zip(inner, size)]
    uv_hub = disc_uv(disc, *(hub[:2] / size.mean()))
    faces, uvs, colours = [], [], []
    for k in range(sides):
        n = (k + 1) % sides
        faces += [(k, n, sides + n, sides + k), (sides + k, sides + n, 2 * sides)]
        uvs += [[uv_rim[k], uv_rim[n], uv_inner[n], uv_inner[k]], [uv_inner[k], uv_inner[n], uv_hub]]
        colours += [[0.9, 0.9, 1.0, 1.0], [1.0, 1.0, 1.0]]
    solid.add([*rim, *inner, hub], faces, uvs, colours)
    solid.shade(0.55, reach=0.5, ground=0.0, rays=48)
    return solid.to_object("stump_a", material, 50)
