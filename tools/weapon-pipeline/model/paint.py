"""Texture painting in numpy: turns baked geometry masks into base colour, normal and ORM images.

Works like a layer stack in a texturing program.  Every texel knows its 3D position, facing,
surface type and masks (occlusion, cavity, convex edge), so paint, wear, dust and engraved
markings are functions of 3D space and never show UV seams.
"""
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, map_coordinates

import rifle_spec as S


@dataclass
class Surface:
    color: tuple             # sRGB 0..1
    metallic: float
    roughness: float
    wear: float = 0.0        # how much bare metal (or polish on polymer) shows on convex edges
    bare: tuple = (0.62, 0.62, 0.63)      # colour under the coating
    bare_metallic: float = 1.0
    bare_roughness: float = 0.33
    mottle: float = 0.05     # large soft variation of brightness and roughness
    grain: float = 0.00001   # height of the fine surface grain, metres
    dust: float = 0.35       # how much dirt collects in cavities


# Coated metals are deliberately only half metallic: fully metallic dark paint goes black in a game
# scene that has little to reflect (checked in Three.js at two environment strengths).
SURFACES = {
    "receiver": Surface((0.335, 0.360, 0.385), 0.45, 0.50, wear=0.75, grain=0.000008),
    "metal_black": Surface((0.225, 0.232, 0.245), 0.45, 0.48, wear=0.70, grain=0.000006),
    "barrel": Surface((0.255, 0.255, 0.265), 0.70, 0.40, wear=0.55, grain=0.000003),
    "steel": Surface((0.640, 0.635, 0.620), 1.0, 0.32, wear=0.25, bare=(0.75, 0.75, 0.74), grain=0.000003, dust=0.45),
    "steel_dark": Surface((0.300, 0.305, 0.315), 0.80, 0.38, wear=0.75, grain=0.000003),
    "polymer": Surface((0.435, 0.345, 0.255), 0.0, 0.66, wear=0.35, bare=(0.560, 0.465, 0.365), bare_metallic=0.0, bare_roughness=0.48,
                       mottle=0.06, grain=0.000016, dust=0.45),
    "mag_polymer": Surface((0.435, 0.345, 0.255), 0.0, 0.62, wear=0.40, bare=(0.560, 0.465, 0.365), bare_metallic=0.0, bare_roughness=0.45,
                           mottle=0.06, grain=0.000016, dust=0.45),
    "mag_metal": Surface((0.270, 0.275, 0.285), 0.75, 0.42, wear=0.90, grain=0.000004),
    "rubber": Surface((0.125, 0.125, 0.130), 0.0, 0.82, wear=0.20, bare=(0.21, 0.21, 0.21), bare_metallic=0.0, bare_roughness=0.70, grain=0.000014, dust=0.5),
    "brass": Surface((0.840, 0.640, 0.330), 1.0, 0.27, wear=0.10, bare=(0.92, 0.76, 0.45), grain=0.000001, dust=0.25),
    "copper": Surface((0.780, 0.460, 0.320), 1.0, 0.30, wear=0.10, bare=(0.88, 0.58, 0.44), grain=0.000001, dust=0.25),
    "accent": Surface((0.760, 0.300, 0.090), 0.55, 0.38, wear=0.65, grain=0.000003),
    "optic": Surface((0.195, 0.203, 0.217), 0.30, 0.44, wear=0.60, grain=0.000006),
    "lens_dark": Surface((0.060, 0.030, 0.070), 0.0, 0.08, grain=0.0, dust=0.0),
}
SURFACE_INDEX = {name: i for i, name in enumerate(SURFACES)}
DUST = np.array((0.400, 0.350, 0.285), np.float32)


# ---------------------------------------------------------------------- noise


def _hash(ix, iy, iz, seed):
    """Repeatable pseudo-random value 0..1 per integer lattice point (integer overflow is intended)."""
    h = ix.astype(np.uint32) * np.uint32(374761393) ^ iy.astype(np.uint32) * np.uint32(668265263)
    h ^= iz.astype(np.uint32) * np.uint32(2246822519) ^ np.uint32(seed * 1013 + 17)
    h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
    h = (h ^ (h >> np.uint32(16))) * np.uint32(2654435761)
    return ((h ^ (h >> np.uint32(15))) >> np.uint32(8)).astype(np.float32) / np.float32(1 << 24)


def noise(p, cell, seed=0):
    """Smooth value noise 0..1 over points (N, 3); `cell` = feature size in metres, one or per axis."""
    q = p / np.asarray(cell, np.float32)
    base = np.floor(q)
    f = q - base
    f = f * f * (3 - 2 * f)
    i = base.astype(np.int32)
    out = np.zeros(len(p), np.float32)
    for corner in range(8):
        d = [corner >> k & 1 for k in range(3)]
        weight = np.prod([f[:, k] if d[k] else 1 - f[:, k] for k in range(3)], axis=0)
        out += weight * _hash(i[:, 0] + d[0], i[:, 1] + d[1], i[:, 2] + d[2], seed)
    return out


def fractal(p, cell, octaves=3, seed=0):
    cell = np.asarray(cell, np.float32)
    parts = [0.5 ** k * noise(p, cell / 2.03 ** k, seed + 31 * k) for k in range(octaves)]
    return sum(parts) / sum(0.5 ** k for k in range(octaves))


def ramp(x, lo, hi):
    """Smooth step from 0 at lo to 1 at hi."""
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def near(p, lo, hi, fade):
    """1 inside the box lo..hi, falling to 0 over `fade` metres outside it."""
    outside = np.maximum(np.maximum(np.asarray(lo, np.float32) - p, p - np.asarray(hi, np.float32)), 0)
    return 1 - ramp(np.linalg.norm(outside, axis=1), 0, fade)


# ------------------------------------------------------------------- markings


@dataclass
class Marking:
    """A small drawing, engraved and filled with paint, projected onto the rifle against `normal`."""
    draw: object             # function(canvas, width px, height px)
    centre: tuple            # body space, metres
    size: tuple              # width, height in metres
    along: tuple = (0, -1, 0)             # reading direction; default: left side, from front to back
    normal: tuple = (-1, 0, 0)
    depth: float = 0.00012                # metres
    color: tuple = (0.78, 0.78, 0.75)     # sRGB
    amount: float = 0.80
    node: str = S.BODY


def _text(message):
    def draw(canvas, w, h):
        size = 8
        while canvas.textbbox((0, 0), message, font=ImageFont.load_default(size + 2))[2] < w * 0.98 and size * 0.74 < h:
            size += 2
        canvas.text((w / 2, h / 2), message, fill=255, font=ImageFont.load_default(size), anchor="mm", stroke_width=max(1, size // 40), stroke_fill=255)
    return draw


def _feathers(canvas, w, h):
    """The maker's mark: three leaning feathers of falling height."""
    for i in range(3):
        x, top = w * (0.02 + 0.27 * i), h * (0.04 + 0.20 * i)
        lean = w * 0.24 * (h - top) / h
        canvas.polygon([(x, h * 0.97), (x + w * 0.17, h * 0.97), (x + w * 0.17 + lean, top), (x + lean, top + h * 0.12)], fill=255)


def _round(canvas, w, h):
    """Cartridge pictogram, bullet to the left (towards the muzzle)."""
    canvas.rounded_rectangle((w * 0.42, h * 0.20, w * 0.97, h * 0.80), h * 0.08, fill=255)
    canvas.polygon([(w * 0.37, h * 0.22), (w * 0.20, h * 0.29), (w * 0.03, h * 0.5), (w * 0.20, h * 0.71), (w * 0.37, h * 0.78)], fill=255)


def _round_crossed(canvas, w, h):
    _round(canvas, w, h)
    canvas.line((w * 0.10, h, w * 0.90, 0), fill=0, width=int(h * 0.30))
    canvas.line((w * 0.10, h, w * 0.90, 0), fill=255, width=int(h * 0.13))


def _dot(canvas, w, h):
    canvas.ellipse((w * 0.05, h * 0.05, w * 0.95, h * 0.95), fill=255)


def _bar(canvas, w, h):
    canvas.rectangle((0, 0, w, h), fill=255)


def markings():
    red, quiet = (0.80, 0.16, 0.10), (0.60, 0.60, 0.58)
    wall, lower = -S.HALF_W, -S.HALF_W + 0.0014
    _, y, z = S.SELECTOR_ORIGIN
    y0, y1 = S.OPTIC_Y
    zr = S.RAIL_Z[1]
    marks = [
        Marking(_feathers, (wall, -0.0125, 0.0600), (0.0120, 0.0085), color=(0.80, 0.36, 0.13), amount=0.95),
        Marking(_text("FR-27"), (wall, -0.0345, 0.0628), (0.0235, 0.0075)),
        Marking(_text("KESTREL"), (wall, -0.0362, 0.0548), (0.0210, 0.0036)),
        Marking(_text("CARBINE 6.2x40"), (lower, 0.1880, 0.0374), (0.0300, 0.0028), color=quiet),
        Marking(_text("No. 0027-K"), (lower, 0.0440, 0.0345), (0.0190, 0.0028), color=quiet),
        Marking(_dot, (lower, y + 0.0225, z + 0.0004), (0.0026, 0.0026)),
        Marking(_round_crossed, (lower, y + 0.0305, z + 0.0004), (0.0095, 0.0045)),
        Marking(_dot, (lower, y + 0.0160, z + 0.0142), (0.0026, 0.0026), color=red, amount=0.95),
        Marking(_round, (lower, y + 0.0235, z + 0.0142), (0.0090, 0.0036), color=red, amount=0.95),
        Marking(_text("KITE-1"), (-0.0205, y1 - 0.0060, S.OPTIC_WINDOW_Z + 0.0010), (0.0110, 0.0032)),
        Marking(_bar, (-0.0192, y0 + 0.0040, zr + 0.0033), (0.0030, 0.0007), amount=0.9),
        Marking(_bar, (-0.0192, y0 + 0.0040, zr + 0.0033), (0.0007, 0.0030), amount=0.9),
        Marking(_bar, (-0.0192, y0 + 0.0125, zr + 0.0033), (0.0030, 0.0007), amount=0.9),
    ]
    # the sloped shoulder beside the rail, which the player looks at all the time
    slope = np.array((-0.0122, 0.0, 0.0085)) / math.hypot(0.0122, 0.0085)
    for start, end in ((-0.0780, -0.0220), (0.0120, 0.0800)):
        marks.append(Marking(_bar, (-0.01675, (start + end) / 2, 0.0861), (end - start, 0.0008), normal=tuple(slope), color=(0.14, 0.15, 0.16),
                             amount=0.6, depth=0.00035))
    marks.append(Marking(_text("KESTREL  MK I"), (-0.01675, -0.0050, 0.0861), (0.0260, 0.0034), normal=tuple(slope), color=quiet))
    # round counts beside the witness holes of the magazine, in its raked frame
    rake = math.radians(S.MAG_RAKE_DEG)
    down, back = np.array((0, math.sin(rake), -math.cos(rake))), np.array((0, -math.cos(rake), -math.sin(rake)))
    side = S.MAG_SECTION[0] / 2 + 0.0016
    for i, count in enumerate(("30", "20", "10", "5")):
        centre = np.array(S.MAG_ORIGIN) + down * (0.0290 + 0.0210 * i) + back * 0.0264
        for sign in (-1, 1):
            marks.append(Marking(_text(count), (sign * side, centre[1], centre[2]), (0.0050, 0.0030), along=tuple(-sign * back), normal=(sign, 0, 0),
                                 node=S.MAGAZINE))
    return marks


def _stamp(mark, p, facing, node):
    """Coverage 0..1 of one marking for the points p."""
    normal, along = np.array(mark.normal, np.float32), np.array(mark.along, np.float32)
    up = np.cross(normal, along)
    d = p - np.array(mark.centre, np.float32)
    w, h = mark.size
    u, v = d @ along, d @ up
    hit = (np.abs(d @ normal) < 0.0008) & (np.abs(u) < w / 2) & (np.abs(v) < h / 2) & (facing @ normal > 0.85) & (node == S.ANIMATED_NODES.index(mark.node))
    out = np.zeros(len(p), np.float32)
    if not hit.any():
        print("marking hits no surface:", mark.centre)
        return out
    scale = 60000                                    # 60 px per millimetre
    image = Image.new("L", (round(w * scale), round(h * scale)), 0)
    mark.draw(ImageDraw.Draw(image), *image.size)
    drawing = gaussian_filter(np.asarray(image, np.float32) / 255, 3.0)
    rows, cols = (h / 2 - v[hit]) * scale, (u[hit] + w / 2) * scale
    out[hit] = map_coordinates(drawing, [rows, cols], order=1, mode="constant")
    return out


# ------------------------------------------------------------------- the layers


def _grip_texture(p, surface, node):
    """Raised dots in a panel on the grip's cheeks and grooves on its spine: (height, inside mask)."""
    c, s_ = math.cos(math.radians(S.GRIP_RAKE_DEG)), math.sin(math.radians(S.GRIP_RAKE_DEG))
    along, depth = p[:, 1] * c - p[:, 2] * s_, -(p[:, 1] * s_ + p[:, 2] * c)          # into the raked grip frame
    on = (surface == SURFACE_INDEX["polymer"]) & (node == 0) & (p[:, 2] < -0.004) & (p[:, 1] > -0.10) & (p[:, 1] < 0.02)
    edge = np.minimum(np.minimum(along + 0.0400, -0.0060 - along), np.minimum(depth - 0.0200, 0.0920 - depth))
    inside = ramp(edge, 0.0, 0.0006) * on
    s = 0.0017                                       # hexagonal dot spacing
    a, b = along / s, depth / (s * 0.866)
    row = np.floor(b)
    a = a + 0.5 * (row % 2)
    r = np.hypot(a - np.floor(a) - 0.5, (b - row - 0.5) * 0.866)
    dots = 1 - ramp(r, 0.18, 0.42)
    border = np.exp(-(edge / 0.0005) ** 2) * on
    spine = on * (along < -0.0420) * (depth > 0.020) * (depth < 0.092) * ramp(np.abs((depth / 0.0045) % 1 - 0.5), 0.12, 0.28)
    return 0.00016 * dots * inside - 0.00020 * border - 0.00022 * spine, inside


def paint(maps, work_dir):
    """Compose and save the three textures; return their paths."""
    size = maps["ids"].shape[0]
    valid = maps["ids"][..., 0] >= 0
    p, facing = maps["position"][valid], maps["facing"][valid]
    surface, node, part = (maps["ids"][valid][:, i].astype(np.int32) for i in range(3))
    occlusion, open_4mm, solid = (np.clip(_smooth(maps["masks"][..., i], valid)[valid], 0, 1) for i in range(3))
    table = list(SURFACES.values())
    get = lambda field: np.array([getattr(s, field) for s in table], np.float32)[surface]

    broad, medium, fine = fractal(p, 0.030, 3, 1), fractal(p, 0.0060, 3, 2), fractal(p, 0.0014, 2, 3)
    color, metallic, roughness = get("color"), get("metallic"), get("roughness")
    tone = 1 + get("mottle") * (broad - 0.5) * 2.4 + 0.05 * (medium - 0.5) + 0.05 * (_hash(part, part * 7, part * 13, 5) - 0.5)
    color = color * tone[:, None]
    roughness = roughness + 0.16 * (broad - 0.5) + 0.10 * (medium - 0.5)

    # wear: the coating is rubbed off convex edges, more where hands and parts slide
    edge = (1 - solid) * ramp(open_4mm, 0.60, 0.88)          # where two solids meet in a corner, "solid" is low as well
    y0, y1 = S.HANDLE_SLOT_Y
    handled = np.maximum.reduce([
        near(p, (-0.03, y0, S.HANDLE_Z - 0.006), (-0.0205, y1, S.HANDLE_Z + 0.006), 0.006),
        near(p, (-0.03, S.MAGWELL_Y[0] - 0.01, S.MAGWELL_MOUTH_Z - 0.004), (0.03, S.MAGWELL_Y[1] + 0.01, S.MAGWELL_MOUTH_Z + 0.002), 0.008),
        near(p, (0.018, S.EJECTION_PORT_Y[0], S.EJECTION_PORT_Z[0]), (0.03, S.EJECTION_PORT_Y[1], S.EJECTION_PORT_Z[1]), 0.008),
    ]) * (node == 0)
    rubbed = ramp(edge * (0.62 + 0.75 * medium + 0.25 * fine) + 0.07 * handled, 0.21, 0.44)
    rubbed *= 0.35 + 0.65 * ramp(broad + 0.25 * handled, 0.35, 0.65)
    streaks = noise(p @ _tilt(0.13), (0.0006, 0.022, 0.0006), 11) * ramp(medium, 0.45, 0.75)
    scratches = ramp(streaks, 0.80, 0.92) * 0.35 * (get("bare_metallic") > 0)
    wear = np.clip(get("wear") * (rubbed + scratches * (0.4 + 0.6 * handled)), 0, 1)
    color = color + (get("bare") - color) * wear[:, None]
    metallic = metallic + (get("bare_metallic") - metallic) * wear
    roughness = roughness + (get("bare_roughness") - roughness) * wear

    # dirt settles in cavities and, faintly, on faces that look up
    height, stippled = _grip_texture(p, surface, node)
    cavity = np.maximum(ramp(1 - open_4mm, 0.18, 0.75), 0.6 * ramp(1 - occlusion, 0.45, 0.95))
    dirt = np.clip(get("dust") * (cavity * (0.45 + 1.0 * medium) + 0.12 * ramp(facing[:, 2], 0.5, 1.0) * broad), 0, 1)
    color = color + (DUST * (0.45 + 0.55 * occlusion)[:, None] - color) * (dirt * 0.75)[:, None]
    metallic, roughness = metallic * (1 - 0.8 * dirt), roughness + (0.88 - roughness) * dirt
    color = color * (1 - 0.30 * cavity)[:, None]

    height = height + get("grain") * (noise(p, 0.00055, 21) - 0.5) * 2 * (1 - 0.7 * wear)
    roughness = roughness + 0.05 * stippled
    for mark in markings():
        cover = _stamp(mark, p, facing, node)
        height = height - mark.depth * cover
        amount = cover * mark.amount * (0.75 + 0.35 * medium)
        color = color + (np.array(mark.color, np.float32) - color) * np.clip(amount, 0, 1)[:, None]
        metallic, roughness = metallic * (1 - amount), roughness + (0.60 - roughness) * amount

    heights = np.zeros((size, size), np.float32)
    heights[valid] = height
    normal = _add_detail(maps, valid, heights)
    orm = np.stack([0.08 + 0.92 * occlusion ** 0.9, np.clip(roughness, 0.05, 1), np.clip(metallic, 0, 1)], 1)
    out, folder = {}, Path(work_dir)
    for name, values, filler, quality in (("color", np.clip(color, 0, 1), (0.25, 0.25, 0.26), 90), ("normal", normal[valid], (0.5, 0.5, 1.0), 93),
                                          ("orm", orm, (1.0, 0.6, 0.0), 82)):
        image = np.empty((size, size, 3), np.float32)
        image[:] = filler
        image[valid] = values
        out[name] = folder / f"rifle_{name}.jpg"
        Image.fromarray((image * 255 + 0.5).astype(np.uint8)).save(out[name], quality=quality, subsampling=0, optimize=True)
    return out


def _smooth(mask, valid):
    """Blur away bake noise without mixing in the empty texels around the islands."""
    weight = gaussian_filter(valid.astype(np.float32), 0.7)
    return gaussian_filter(np.where(valid, mask, 0), 0.7) / np.maximum(weight, 1e-3)


def _tilt(angle):
    """Rotation about x, so that scratches do not run exactly along the barrel."""
    c, s = math.cos(angle), math.sin(angle)
    return np.array(((1, 0, 0), (0, c, -s), (0, s, c)), np.float32)


def _add_detail(maps, valid, heights):
    """Bend the baked tangent-space normal by the gradient of a height field given in metres."""
    position, part = maps["position"], maps["ids"][..., 2]
    slopes = []
    for axis in (1, 0):
        ahead, behind = np.roll(heights, -1, axis), np.roll(heights, 1, axis)
        texel = np.linalg.norm(np.roll(position, -1, axis) - np.roll(position, 1, axis), axis=2)
        same = valid & (np.roll(part, -1, axis) == part) & (np.roll(part, 1, axis) == part)
        # at island borders neighbouring texels are not neighbours on the surface: leave them flat
        typical = np.median(texel[same])
        same &= (texel > typical * 0.25) & (texel < typical * 3)
        slopes.append(np.where(same, (ahead - behind) / np.maximum(texel, 1e-9), 0))
    normal = maps["normal"] * 2 - 1
    normal[..., 0] -= np.clip(slopes[0], -1, 1)
    normal[..., 1] += np.clip(slopes[1], -1, 1)      # rows run down, v runs up
    normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-6)
    return normal * 0.5 + 0.5
