"""Texture painting in numpy: turns baked geometry masks into base colour, normal and ORM images.

Works like a layer stack in a texturing program.  Every texel knows its 3D position, facing,
surface type, masks (occlusion, cavity) and distance to the nearest edge, so paint, wear, dust and engraved
markings are functions of 3D space and never show UV seams.
"""
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, map_coordinates

import rifle_spec as S
from .parts import OPTIC_REAR, optic_panel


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


# Coated metals are deliberately only partly metallic: fully metallic dark paint goes black in a game
# scene that has little to reflect (checked in Three.js at two environment strengths).  No base colour
# is darker than about 0.15 for the same reason.
TAN, TAN_WORN = (0.435, 0.345, 0.255), (0.590, 0.500, 0.400)
SURFACES = {
    "receiver": Surface((0.330, 0.358, 0.388), 0.58, 0.46, wear=0.85, grain=0.000008),
    "receiver_lower": Surface((0.352, 0.366, 0.376), 0.55, 0.50, wear=0.85, grain=0.000009),     # another anodising batch
    "metal_black": Surface((0.245, 0.250, 0.260), 0.55, 0.45, wear=0.85, grain=0.000006),
    "barrel": Surface((0.270, 0.268, 0.272), 0.75, 0.38, wear=0.60, grain=0.000003),
    "steel": Surface((0.640, 0.635, 0.620), 1.0, 0.32, wear=0.25, bare=(0.75, 0.75, 0.74), grain=0.000003, dust=0.45),
    "steel_dark": Surface((0.315, 0.318, 0.325), 0.80, 0.36, wear=0.80, grain=0.000003),
    "polymer": Surface(TAN, 0.0, 0.66, wear=0.45, bare=TAN_WORN, bare_metallic=0.0, bare_roughness=0.46, mottle=0.06, grain=0.000016, dust=0.45),
    "mag_polymer": Surface(TAN, 0.0, 0.62, wear=0.50, bare=TAN_WORN, bare_metallic=0.0, bare_roughness=0.44, mottle=0.06, grain=0.000016, dust=0.45),
    "mag_metal": Surface((0.270, 0.275, 0.285), 0.75, 0.42, wear=0.95, grain=0.000004),
    "rubber": Surface((0.155, 0.155, 0.158), 0.0, 0.80, wear=0.25, bare=(0.25, 0.25, 0.25), bare_metallic=0.0, bare_roughness=0.66, grain=0.000014, dust=0.5),
    "brass": Surface((0.840, 0.640, 0.330), 1.0, 0.27, wear=0.10, bare=(0.92, 0.76, 0.45), grain=0.000001, dust=0.25),
    "copper": Surface((0.780, 0.460, 0.320), 1.0, 0.30, wear=0.10, bare=(0.88, 0.58, 0.44), grain=0.000001, dust=0.25),
    "accent": Surface((0.760, 0.300, 0.090), 0.55, 0.38, wear=0.65, grain=0.000003),
    "optic": Surface((0.262, 0.270, 0.285), 0.50, 0.40, wear=0.80, grain=0.000005),
    "armor": Surface((0.265, 0.222, 0.180), 0.0, 0.72, wear=0.45, bare=(0.42, 0.36, 0.30), bare_metallic=0.0, bare_roughness=0.55, grain=0.000016, dust=0.4),
    "label": Surface((0.600, 0.605, 0.595), 0.60, 0.42, wear=0.10, grain=0.000002, dust=0.2),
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


def _plus(canvas, w, h):
    canvas.rectangle((0, h * 0.38, w, h * 0.62), fill=255)
    canvas.rectangle((w * 0.38, 0, w * 0.62, h), fill=255)


def _dial(canvas, w, h):
    """Index marks around the elevation dial: a tick every 22.5 degrees, longer ones every 90."""
    for i in range(16):
        a, inner = 2 * math.pi * i / 16, 0.385 if i % 4 == 0 else 0.43
        canvas.line([(w * (0.5 + r * math.sin(a)), h * (0.5 - r * math.cos(a))) for r in (inner, 0.48)], fill=255, width=int(w * (0.030 if i % 4 == 0 else 0.018)))


def _up(canvas, w, h):
    """Curved arrow with UP, the turning direction of the dial."""
    canvas.arc((w * 0.06, h * 0.06, w * 0.94, h * 0.94), 200, 330, fill=255, width=int(w * 0.07))
    canvas.polygon([(w * 0.80, h * 0.12), (w * 0.99, h * 0.16), (w * 0.90, h * 0.36)], fill=255)


def _ticks(canvas, w, h):
    """Windage scale: seven strokes, the middle one full height."""
    for i in range(7):
        x = w * (0.03 + 0.94 * i / 6)
        canvas.line((x, h * (0.0 if i == 3 else 0.4), x, h), fill=255, width=max(2, int(w * 0.05)))


def _scale_plate(canvas, w, h):
    """The optic's data plate: name, a rule, two lines of small print."""
    font = ImageFont.load_default
    canvas.text((w / 2, h * 0.27), "KITE-1", fill=255, font=font(int(h * 0.37)), anchor="mm", stroke_width=int(h * 0.012), stroke_fill=255)
    canvas.rectangle((w * 0.06, h * 0.50, w * 0.94, h * 0.535), fill=255)
    canvas.text((w / 2, h * 0.78), "2 MOA  3V", fill=255, font=font(int(h * 0.23)), anchor="mm", stroke_width=int(h * 0.008), stroke_fill=255)


def markings():
    red, quiet, ink = (0.80, 0.16, 0.10), (0.62, 0.62, 0.60), (0.07, 0.07, 0.075)
    wall, lower = -S.HALF_W, -S.HALF_W + 0.0014
    _, y, z = S.SELECTOR_ORIGIN
    y1 = S.OPTIC_Y[1]
    zr = S.RAIL_Z[1]
    marks = [
        # left side: name plate, calibre on the magazine well, serial number, selector symbols
        Marking(_feathers, (wall, -0.0125, 0.0600), (0.0120, 0.0085), color=(0.80, 0.36, 0.13), amount=0.95),
        Marking(_text("FR-27"), (wall, -0.0345, 0.0628), (0.0235, 0.0075)),
        Marking(_text("KESTREL"), (wall, -0.0362, 0.0548), (0.0210, 0.0036)),
        Marking(_text("6.2x40"), (lower, 0.1290, 0.0305), (0.0240, 0.0056), color=quiet),
        Marking(_text("CARBINE"), (lower, 0.1335, 0.0236), (0.0150, 0.0030), color=quiet),
        Marking(_text("No. 0027-K"), (lower, 0.0440, 0.0338), (0.0200, 0.0030), color=quiet),
        Marking(_dot, (lower, y + 0.0252, z + 0.0004), (0.0026, 0.0026)),
        Marking(_round_crossed, (lower, y + 0.0330, z + 0.0004), (0.0095, 0.0045)),
        Marking(_dot, (lower, y + 0.0205, z + 0.0118), (0.0026, 0.0026), color=red, amount=0.95),
        Marking(_round, (lower, y + 0.0280, z + 0.0118), (0.0090, 0.0036), color=red, amount=0.95),
        Marking(_text("LOCK"), (lower + 0.0010, -0.0665, 0.0290), (0.0080, 0.0026), color=quiet),
        # right side
        Marking(_text("FR-27"), (-wall + 0.0006, 0.0050, 0.0625), (0.0225, 0.0066), along=(0, 1, 0), normal=(1, 0, 0)),
        Marking(_text("6.2x40  LOT 0027"), (-wall + 0.0006, 0.0050, 0.0548), (0.0225, 0.0025), along=(0, 1, 0), normal=(1, 0, 0), color=quiet),
        Marking(_text("KEEP CLOSED"), (-lower, 0.1280, 0.0222), (0.0240, 0.0030), along=(0, 1, 0), normal=(1, 0, 0), color=quiet),
        # optic: the control panel facing the shooter, the battery cap, the dial, the armour
        Marking(_dial, (-0.0194, y1 - 0.0110, zr + 0.0030), (0.0192, 0.0192), depth=0.00008),
        Marking(_up, (-0.0255, y1 - 0.0110, zr + 0.0030), (0.0108, 0.0108), depth=0.00008),
        Marking(_text("3V"), (0.0, OPTIC_REAR + 0.0210 + 0.0037, zr + 0.0122), (0.0052, 0.0030), along=(1, 0, 0), normal=(0, 0, 1)),
        Marking(_text("OPEN"), (0.0, OPTIC_REAR + 0.0210 - 0.0036, zr + 0.0122), (0.0082, 0.0026), along=(1, 0, 0), normal=(0, 0, 1)),
        Marking(_text("KITE-1"), (-0.0221, y1 - 0.0060, S.OPTIC_WINDOW_Z + 0.0060), (0.0096, 0.0030), color=quiet),
        # rear sight: windage scale and two dots beside the aperture
        Marking(_ticks, (0.0098, S.REAR_SIGHT_Y, zr + 0.0058), (0.0044, 0.0040), along=(1, 0, 0), normal=(0, 0, 1)),
        Marking(_ticks, (-0.0098, S.REAR_SIGHT_Y, zr + 0.0058), (0.0044, 0.0040), along=(1, 0, 0), normal=(0, 0, 1)),
    ]
    panel = optic_panel()
    right, up_slope, out = (tuple(panel.col[i][:3]) for i in range(3))
    at = lambda u, v, w: tuple(panel @ Vector((u, v, w)))
    marks += [
        Marking(_bar, at(-0.0090, 0, 0.0007), (0.0036, 0.0009), along=right, normal=out, amount=0.95),
        Marking(_plus, at(0.0090, 0, 0.0007), (0.0036, 0.0036), along=right, normal=out, amount=0.95),
        Marking(_scale_plate, at(0, 0, 0.0), (0.0074, 0.0060), along=right, normal=out, color=ink, amount=0.95, depth=0.00004),
    ]
    for x in (-0.0042, 0.0042):
        marks.append(Marking(_dot, (x, S.REAR_SIGHT_Y - 0.0122, zr + 0.0046), (0.0015, 0.0015), along=(1, 0, 0), normal=(0, 0, 1), amount=0.95))
    # slot numbers on every other tooth of the rear rail
    for i in (-6, -4, 6, 8, 10, 12, 14, 16, 18):
        marks.append(Marking(_text(f"{i // 2 + 4}"), (-0.0044, i * 0.010 + 0.0076, S.RAIL_Z[1]), (0.0034, 0.0030), along=(1, 0, 0), normal=(0, 0, 1), color=quiet, depth=0.0002))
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


def _stamp(mark, p, facing, node, texel):
    """Coverage 0..1 of one marking for the points p, smoothed to the texel size so that small print does not alias."""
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
    drawing = gaussian_filter(np.asarray(image, np.float32) / 255, 0.36 * float(np.median(texel[hit])) * scale, mode="constant")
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


# Where things rub, body space: box corners, fade distance, strength.  Hands, the sliding handle, the
# magazine and ejected cases touch these places on every use; elsewhere the coating is nearly intact.
_y0, _y1 = S.HANDLE_SLOT_Y
_w0, _w1 = S.MAGWELL_Y
_p0, _p1 = S.EJECTION_PORT_Y
RUBBED = (
    ((-0.030, _y0 - 0.002, S.HANDLE_Z - 0.0065), (-0.0205, _y1 + 0.002, S.HANDLE_Z + 0.0065), 0.005, 1.0),       # rails of the handle slot
    ((-0.030, _w0 - 0.012, S.MAGWELL_MOUTH_Z - 0.006), (0.030, _w1 + 0.014, S.MAGWELL_MOUTH_Z + 0.003), 0.006, 1.0),     # mouth of the magazine well
    ((0.0185, _p0 - 0.004, S.EJECTION_PORT_Z[0] - 0.003), (0.030, _p1 + 0.004, S.EJECTION_PORT_Z[1] + 0.003), 0.006, 0.9),       # rim of the port
    ((0.0195, 0.0600, 0.0540), (0.032, 0.0835, 0.0830), 0.004, 0.9),             # deflector
    ((-0.030, 0.0660, 0.0060), (-0.019, 0.0910, 0.0370), 0.004, 0.7),            # bolt catch, slapped by the thumb
    ((-0.030, -0.0230, 0.0110), (-0.019, 0.0090, 0.0400), 0.004, 0.7),           # selector
    ((-0.030, -0.0920, 0.0080), (-0.018, -0.0610, 0.0330), 0.004, 0.6),          # takedown lever
    ((-0.011, -0.0600, 0.0995), (0.011, 0.2100, 0.1020), 0.002, 0.35),           # tops of the rear rail
    ((-0.030, S.MUZZLE_DEVICE_Y[0] - 0.01, 0.03), (0.030, S.MUZZLE_DEVICE_Y[1] + 0.01, 0.09), 0.004, 0.8),
    ((-0.028, -0.0320, 0.0920), (0.028, 0.0540, 0.1400), 0.003, 0.5),            # optic, handled most of all
    ((-0.010, 0.0000, -0.0600), (0.010, 0.0940, -0.0300), 0.008, 0.5),           # bottom of the trigger guard
    ((-0.030, 0.2100, 0.0280), (0.030, 0.3900, 0.0420), 0.006, 0.6),             # lower edges of the handguard
)


def _lines(p, facing, angle, width, length, seed):
    """Thin straight lines lying in the surface, as noise 0..1 stretched along `angle` from the barrel."""
    c, s = math.cos(angle), math.sin(angle)
    side = np.abs(facing[:, 0]) > 0.6                # on side walls use (y, z), elsewhere (y, x)
    across = np.where(side, p[:, 2], p[:, 0])
    q = np.stack([(across * c - p[:, 1] * s) / width, (p[:, 1] * c + across * s) / length, 9.0 * side], axis=1)
    return noise(q.astype(np.float32), 1.0, seed)


def _scratches(p, facing):
    """Fine directional scratches of three origins, 0..1: along the barrel, and two sets of stray ones."""
    out = np.zeros(len(p), np.float32)
    for angle, width, length, seed, lo in ((0.03, 0.00022, 0.030, 41, 0.86), (0.55, 0.00018, 0.014, 42, 0.90), (-0.38, 0.00020, 0.018, 43, 0.90)):
        where = ramp(noise(p, 0.013, seed + 10), 0.45, 0.70)
        out = np.maximum(out, ramp(_lines(p, facing, angle, width, length, seed), lo, 0.97) * where)
    return out


def _wear(p, facing, node, surface, edge, exposed, broad, medium, fine, metal, texel):
    """How much of the coating is gone, 0..1, before the surface's own `wear` factor."""
    handled = np.zeros(len(p), np.float32)
    for lo, hi, fade, strength in RUBBED:
        handled = np.maximum(handled, strength * near(p, lo, hi, fade))
    handled *= node == 0
    handled = np.maximum(handled, 0.8 * np.isin(node, [S.ANIMATED_NODES.index(n) for n in (S.CHARGING_HANDLE, S.SELECTOR, S.TRIGGER)]))
    # edges lose their coating in patches: a thin line, wider where handled, missing where nothing touches
    patchy = ramp(broad + 0.6 * medium + 0.45 * handled, 0.62, 1.05)
    reach = 0.00016 + 0.00055 * ramp(medium + 0.3 * (fine - 0.5), 0.35, 0.85) * (0.35 + 0.65 * patchy) + 0.00050 * handled * medium
    soft = np.maximum(0.35 * reach, 0.6 * texel)             # never sharper than a texel, or thin lines turn into dots
    rubbed = (1 - ramp(edge, reach - soft, reach + soft)) * np.minimum(1, reach / texel) * (0.22 + 0.78 * patchy) * exposed
    # chips: small bites into the coating, close to edges
    bite = noise(p, 0.0011, 51) + 0.5 * noise(p, 0.0005, 52) - 0.75
    chips = ramp(bite + 0.35 * (medium - 0.5) + 0.12 * handled - 260 * edge, 0.25, 0.36) * metal * exposed
    # flats that slide or get wiped show bare streaks
    streaks = ramp(_lines(p, facing, 0.02, 0.00035, 0.020, 61), 0.62, 0.90) * ramp(handled, 0.45, 1.0) * ramp(medium + 0.4 * broad, 0.55, 0.95)
    out = np.maximum.reduce([rubbed, chips, 0.75 * streaks * metal])

    # the magazine's guide faces are scoured along the way in
    rake = math.radians(S.MAG_RAKE_DEG)
    d = p - np.array(S.MAG_ORIGIN, np.float32)
    down, back = d[:, 1] * math.sin(rake) - d[:, 2] * math.cos(rake), d[:, 1] * math.cos(rake) + d[:, 2] * math.sin(rake)
    q = np.stack([(back + 0.7 * d[:, 0]) / 0.00070, down / 0.030, 5.0 * (np.abs(facing[:, 0]) > 0.6)], axis=1).astype(np.float32)
    guide = 0.75 * ramp(noise(q, 1.0, 71) + 0.6 * noise(p, 0.010, 72), 0.80, 1.35) * (surface == SURFACE_INDEX["mag_metal"]) * ramp(-down, 0.0, 0.020) * (-down < S.MAG_INSERT_DEPTH - 0.0062)      # not the feed lips
    # the selector's lever has drawn arcs on the wall
    _, y, z = S.SELECTOR_ORIGIN
    radius, angle = np.hypot(p[:, 1] - y, p[:, 2] - z), np.degrees(np.arctan2(p[:, 2] - z, p[:, 1] - y))
    arc = ramp(noise(np.stack([radius / 0.00025, angle / 60, 0 * radius], axis=1).astype(np.float32), 1.0, 81), 0.55, 0.85)
    arc *= (radius > 0.0100) * (radius < 0.0186) * ramp(angle, -12, 0) * (1 - ramp(angle, 45, 57)) * (p[:, 0] < -S.HALF_W + 0.0020) * (node == 0)
    return np.clip(np.maximum.reduce([out, 0.85 * guide, 0.65 * arc]), 0, 1), handled


def _soot(p, node, medium, fine):
    """Powder fouling at the brake's ports and around the ejection port, 0..1."""
    front = near(p, (-0.02, S.MUZZLE_DEVICE_Y[0] + 0.022, 0.04), (0.02, S.MUZZLE_DEVICE_Y[1], 0.09), 0.018)
    port = near(p, (0.010, _p0 - 0.004, 0.0520), (0.030, _p1, 0.0770), 0.012) * (node == 0)
    return np.clip(np.maximum(0.75 * front, 0.45 * port) * ramp(medium + 0.4 * fine, 0.25, 0.95), 0, 1)


def _brass_smears(p, facing, node, medium):
    """Yellow kisses of ejected cases on the deflector and the wall behind it, 0..1."""
    on = near(p, (0.0200, 0.0640, 0.0580), (0.0330, 0.0820, 0.0790), 0.0015) + 0.45 * near(p, (0.0205, 0.0300, 0.0600), (0.0230, 0.0640, 0.0780), 0.004)
    blots = 0.75 * fractal(p, 0.0050, 4, 91) + 0.25 * _lines(p, facing, 0.25, 0.0016, 0.007, 92)
    return np.clip(on, 0, 1) * ramp(blots, 0.42, 0.80) * (node == 0) * (facing[:, 0] > 0.2)


def paint(maps, work_dir):
    """Compose and save the three textures; return their paths."""
    size = maps["ids"].shape[0]
    valid = maps["ids"][..., 0] >= 0
    p, facing = maps["position"][valid], maps["facing"][valid]
    surface, node, part = (maps["ids"][valid][:, i].astype(np.int32) for i in range(3))
    occlusion, open_4mm = (np.clip(_smooth(maps["masks"][..., i], valid)[valid], 0, 1) for i in range(2))
    table = list(SURFACES.values())
    get = lambda field: np.array([getattr(s, field) for s in table], np.float32)[surface]

    texel = _texel_size(maps["position"], valid)
    broad, medium, fine = fractal(p, 0.030, 3, 1), fractal(p, 0.0060, 3, 2), fractal(p, 0.0014, 2, 3)
    color, metallic, roughness = get("color"), get("metallic"), get("roughness")
    metal = (get("bare_metallic") > 0).astype(np.float32)
    tone = 1 + get("mottle") * (broad - 0.5) * 2.4 + 0.05 * (medium - 0.5) + 0.06 * (_hash(part, part * 7, part * 13, 5) - 0.5)
    color = color * tone[:, None]

    # the sheen tells metal from paint: oily smudges, wiped streaks and hairline scratches, nearly invisible in the colour
    smudge = ramp(fractal(p, 0.016, 3, 6), 0.48, 0.66)
    wiped = _lines(p, facing, 0.10, 0.0011, 0.040, 7) - 0.5
    scratches = _scratches(p, facing)
    roughness = roughness + 0.10 * (broad - 0.5) + 0.08 * (medium - 0.5) + metal * (0.10 * wiped - 0.13 * smudge)
    color = color + (metal * (0.045 * scratches - 0.012 * smudge) + (1 - metal) * 0.08 * scratches)[:, None]
    roughness = roughness + scratches * np.where(metal > 0, -0.12, -0.16)

    # polymer: skin grease darkens and polishes what the hands hold, scuffs leave paler matt patches
    held = np.maximum(near(p, (-0.03, -0.08, -0.11), (0.03, 0.02, -0.01), 0.004), 0.8 * near(p, (-0.03, 0.225, 0.028), (0.03, 0.340, 0.050), 0.012)) * (1 - metal)
    grease = held * ramp(broad + 0.5 * medium, 0.45, 0.95)
    scuffs = (1 - metal) * ramp(fractal(p, 0.005, 4, 8) + 0.25 * noise(p, 0.0012, 9), 0.62, 0.86)
    color = color * (1 - 0.11 * grease + 0.035 * scuffs)[:, None]
    roughness = roughness - 0.14 * grease + 0.07 * scuffs

    exposed = ramp(open_4mm, 0.62, 0.86)                     # an edge that touches a neighbouring part is protected
    worn, handled = _wear(p, facing, node, surface, maps["edge"][valid][:, 0], exposed, broad, medium, fine, metal, texel)
    wear = np.clip(get("wear") * (worn + 0.30 * scratches * metal * (0.25 + handled)), 0, 1)
    color = color + (get("bare") - color) * wear[:, None]
    metallic = metallic + (get("bare_metallic") - metallic) * wear
    roughness = roughness + (get("bare_roughness") + 0.12 * (fine - 0.5) - roughness) * wear

    smear = _brass_smears(p, facing, node, medium)
    color = color + (np.array((0.72, 0.56, 0.30), np.float32) - color) * (0.45 * smear)[:, None]
    metallic, roughness = metallic + (1 - metallic) * 0.7 * smear, roughness + (0.36 - roughness) * 0.7 * smear

    # dirt settles in cavities and, faintly, on faces that look up; soot is darker and swallows the shine
    height, stippled = _grip_texture(p, surface, node)
    cavity = np.maximum(ramp(1 - open_4mm, 0.18, 0.75), 0.6 * ramp(1 - occlusion, 0.45, 0.95))
    dirt = np.clip(get("dust") * (cavity * (0.35 + 1.1 * medium) + 0.12 * ramp(facing[:, 2], 0.5, 1.0) * broad), 0, 1)
    color = color + (DUST * (0.45 + 0.55 * occlusion)[:, None] - color) * (dirt * 0.75)[:, None]
    metallic, roughness = metallic * (1 - 0.8 * dirt), roughness + (0.88 - roughness) * dirt
    color = color * (1 - 0.30 * cavity)[:, None]
    soot = _soot(p, node, medium, fine)
    color = color + (np.array((0.095, 0.090, 0.085), np.float32) - color) * (0.80 * soot)[:, None]
    metallic, roughness = metallic * (1 - 0.8 * soot), roughness + (0.82 - roughness) * 0.8 * soot

    height = height + get("grain") * (noise(p, 0.00055, 21) - 0.5) * 2 * (1 - 0.7 * wear) - 0.000012 * wear * metal - 0.000006 * scratches
    roughness = roughness + 0.05 * stippled
    for mark in markings():
        cover = _stamp(mark, p, facing, node, texel)
        height = height - mark.depth * cover
        amount = cover * mark.amount * (1 - 0.45 * ramp(worn, 0.3, 0.9)) * (0.88 + 0.12 * ramp(fine + medium, 0.6, 0.9))
        color = color + (np.array(mark.color, np.float32) - color) * np.clip(amount, 0, 1)[:, None]
        metallic, roughness = metallic * (1 - amount), roughness + (0.60 - roughness) * amount

    heights = np.zeros((size, size), np.float32)
    heights[valid] = height
    normal = _add_detail(maps, valid, heights)
    orm = np.stack([0.08 + 0.92 * occlusion ** 0.9, np.clip(roughness, 0.05, 1), np.clip(metallic, 0, 1)], 1)
    out, folder = {}, Path(work_dir)
    for name, values, filler, quality in (("color", np.clip(color, 0, 1), (0.25, 0.25, 0.26), 89), ("normal", normal[valid], (0.5, 0.5, 1.0), 91),
                                          ("orm", orm, (1.0, 0.6, 0.0), 80)):
        image = np.empty((size, size, 3), np.float32)
        image[:] = filler
        image[valid] = values
        out[name] = folder / f"rifle_{name}.jpg"
        Image.fromarray((image * 255 + 0.5).astype(np.uint8)).save(out[name], quality=quality, subsampling=0, optimize=True)
    return out


def paint_lens(work_dir, size=128):
    """Colour and opacity of the sight's window: nearly clear in the middle, denser and more violet
    towards the frame like a coated lens, with one soft diagonal sheen. Returns the path of the PNG."""
    v, u = np.mgrid[0:size, 0:size].astype(np.float32) / (size - 1)
    rim = 1 - ramp(np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v)), 0.0, 0.20)
    band = np.exp(-(((u + 0.55 * v) - 0.62) / 0.10) ** 2) + 0.6 * np.exp(-(((u + 0.55 * v) - 0.90) / 0.035) ** 2)
    centre, edge, sheen = (np.array(c, np.float32) for c in ((0.42, 0.62, 0.62), (0.26, 0.24, 0.50), (0.75, 0.88, 0.90)))
    alpha = 0.035 + 0.26 * rim + 0.030 * band
    color = centre + (edge - centre) * rim[..., None]
    color = color + (sheen - color) * np.clip(band * (1 - rim), 0, 1)[..., None] * 0.7
    path = Path(work_dir) / "lens.png"
    Image.fromarray((np.dstack([color, alpha]) * 255 + 0.5).astype(np.uint8), "RGBA").save(path, optimize=True)
    return path


def _texel_size(position, valid):
    """Metres per texel at every valid texel."""
    step = np.minimum(np.linalg.norm(np.roll(position, -1, 1) - position, axis=2), np.linalg.norm(np.roll(position, 1, 1) - position, axis=2))
    return np.maximum(step[valid], 1e-6)


def _smooth(mask, valid):
    """Blur away bake noise without mixing in the empty texels around the islands."""
    weight = gaussian_filter(valid.astype(np.float32), 0.7)
    return gaussian_filter(np.where(valid, mask, 0), 0.7) / np.maximum(weight, 1e-3)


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
