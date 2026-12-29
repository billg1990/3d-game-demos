"""Quick numpy previews: tiled views, lit views. The eye-height Cycles render is preview_eye.py."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .maps import decode_normal, lin, load, srgb, to8


def shade(alb8, nrm8, elev=30.0, azim=315.0, sun=1.5, amb=0.32):
    """Lambert under a low sun; azim is the compass direction of the sun (0 = image up)."""
    e, a = np.radians(elev), np.radians(azim)
    d = np.array([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)], np.float32)
    v = decode_normal(nrm8)
    v = v / np.linalg.norm(v, axis=-1, keepdims=True)
    lit = np.clip(v @ d, 0, None)[..., None] * lin("#fff1d6") * sun + amb * lin("#cfdcea") * (0.6 + 0.4 * v[..., 2:3])
    return to8(srgb(lin(np.asarray(alb8, np.float32) / 255) * lit))


def tiled(a8, reps=3, px=1280, margin=14):
    """reps x reps repeats with tick marks at the tile borders in the margin only."""
    t = np.tile(a8, (reps, reps, 1))
    im = Image.fromarray(t).resize((px, px), Image.LANCZOS)
    out = Image.new("RGB", (px + 2 * margin, px + 2 * margin), (20, 20, 20))
    out.paste(im, (margin, margin))
    dr = ImageDraw.Draw(out)
    for i in range(reps + 1):
        p = margin + i * px // reps
        for q in ((p, 0, p, margin - 3), (p, px + margin + 3, p, px + 2 * margin), (0, p, margin - 3, p),
                  (px + margin + 3, p, px + 2 * margin, p)):
            dr.line(q, fill=(255, 220, 60), width=2)
    return out


def side_by_side(*ims):
    w, h = sum(i.width for i in ims), max(i.height for i in ims)
    out = Image.new("RGB", (w, h))
    x = 0
    for i in ims:
        out.paste(i, (x, 0))
        x += i.width
    return out


def sky_view(sky8, yaw, pitch, w=640, h=360, fov=70.0):
    """Perspective view (vertical fov) from inside the panorama; yaw is the compass direction, 90 = east."""
    f = np.tan(np.radians(fov / 2))
    X, Y = np.meshgrid(((np.arange(w) + 0.5) / w * 2 - 1) * f * w / h, -((np.arange(h) + 0.5) / h * 2 - 1) * f)
    p, y = np.radians(pitch), np.radians(yaw)
    fy, fz = np.sin(p) + Y * np.cos(p), np.cos(p) - Y * np.sin(p)
    d = np.stack([np.sin(y) * fz + np.cos(y) * X, fy, -np.cos(y) * fz + np.sin(y) * X], -1)
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    H, W = sky8.shape[:2]
    u = (0.5 + np.arctan2(d[..., 0], -d[..., 2]) / (2 * np.pi)) * W - 0.5
    v = np.clip((0.5 - np.arcsin(np.clip(d[..., 1], -1, 1)) / np.pi) * H - 0.5, 0, H - 1)
    pad = np.concatenate([sky8[:, -1:], sky8, sky8[:, :1]], 1).astype(np.float32)
    return Image.fromarray(np.stack([ndimage.map_coordinates(pad[..., c], [v, u + 1], order=1) for c in range(3)], -1).astype(np.uint8))


def sheet(name, tex, out):
    """The committed numpy preview of one texture set, read back from the shipped JPEGs."""
    if name == "sky":
        s = load(tex / "sky_equirect.jpg")
        views = [("north, 15 deg up", 0, 15), ("east", 90, 15), ("south", 180, 15), ("west", 270, 15),
                 ("straight up", 0, 90), ("across the wrap seam (south), 40 deg up", 180, 40)]
        im = Image.new("RGB", (1920, 720 + 480))
        d = ImageDraw.Draw(im)
        for i, (label, yaw, pitch) in enumerate(views):
            at = (i % 3 * 640, i // 3 * 360)
            im.paste(sky_view(s, yaw, pitch), at)
            d.text((at[0] + 8, at[1] + 6), label, fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
        im.paste(Image.fromarray(s).resize((960, 480), Image.LANCZOS), (480, 720))
        im.save(out / "tex_sky_views.jpg", quality=86)
        return
    if name == "water":
        n = load(tex / "water_normal.jpg")
        flat = np.broadcast_to(np.uint8([60, 125, 130]), n.shape)
        side_by_side(tiled(n, 3, 760), tiled(shade(flat, n, 20), 3, 760)).save(out / "tex_water_normal.jpg", quality=88)
        return
    a, n = load(tex / f"ground_{name}_albedo.jpg"), load(tex / f"ground_{name}_normal.jpg")
    side_by_side(tiled(a, 3, 900), tiled(shade(a, n), 3, 900)).save(out / f"tex_{name}_tile.jpg", quality=72)
    # 1.5 m of ground at one texel per pixel: albedo, lit, normal map
    c = slice(0, 384)
    side_by_side(*[Image.fromarray(np.ascontiguousarray(q[c, c])).resize((576, 576), Image.LANCZOS) for q in (a, shade(a, n), n)]
                 ).save(out / f"tex_{name}_close.jpg", quality=84)
