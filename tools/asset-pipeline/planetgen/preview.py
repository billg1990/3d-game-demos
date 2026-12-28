"""Judge textures as they look on a sphere: renderer, per-body sheet, contact sheet,
and seam / pole metrics. Everything is plain numpy, no GPU and no Blender."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .color import linear_to_srgb, srgb_to_linear
from .grid import direction, sample_equirect, tangent_frame, to_latlon
from .imageio import load_png, resize, save_preview

ORDER = ["sun", "mercury", "venus", "earth", "moon", "mars", "jupiter", "saturn", "uranus", "neptune"]
RING_INNER, RING_OUTER = 1.22, 2.34  # planet radii at U=0 and U=1 of the ring strip (game contract)
KEY_LIGHT = (-0.45, 0.35, 0.82)
_SS = 3  # supersampling


def _lin(img):
    """uint8 sRGB (H, W, 3+) or linear float -> linear float RGB."""
    a = np.asarray(img)[..., :3]
    return srgb_to_linear(a / np.float32(255)) if a.dtype == np.uint8 else a.astype(np.float32)


def _shrink(a, size, ss):
    """Mip-like prefilter so a big map does not alias on a small sphere."""
    f = int(a.shape[1] // (np.pi * size * ss))
    if f < 2 or a.shape[0] % f or a.shape[1] % f:
        return a
    return a.reshape(a.shape[0] // f, f, a.shape[1] // f, f, -1).mean(axis=(1, 3))


def render_sphere(albedo, size=256, lon0=0.0, lat0=0.0, sun_dir=KEY_LIGHT, normal_map=None,
                  clouds=None, night=None, emissive=False, ambient=0.06, ring=None,
                  zoom=1.0, normal_strength=1.0):
    """Orthographic view of a textured sphere, uint8 (size, size, 3), black background.

    albedo/clouds/night/normal_map: uint8 equirect maps (clouds RGBA). The camera looks
    at (lat0, lon0) with north up. sun_dir is in CAMERA space: +x right, +y up, +z toward
    the viewer; (0, 0, 1) is full phase. emissive=True ignores lighting (Sun).
    ring: RGBA strip (inner -> outer), drawn in the equatorial plane; the sphere is then
    shrunk to fit. zoom > 1 enlarges the sphere (crop to inspect details)."""
    n = size * _SS
    fit = 0.97 / zoom if ring is None else RING_OUTER * 1.03
    a = (np.arange(n) + 0.5) / n * 2 - 1
    X, Y = np.meshgrid(a * fit, -a * fit)
    if ring is None:
        X, Y = X / 0.97 ** 2, Y / 0.97 ** 2
    r2 = X * X + Y * Y
    hit = r2 < 1
    east, north, up = tangent_frame(lat0, lon0)
    x, y = X[hit], Y[hit]
    z = np.sqrt(1 - x * x - y * y)
    p = x[:, None] * east + y[:, None] * north + z[:, None] * up
    lat, lon = to_latlon(p)
    look = lambda m: sample_equirect(m, lat=lat, lon=lon)
    eff = size * zoom
    col = look(_shrink(_lin(albedo), eff, _SS))
    sun = np.asarray(sun_dir, float) / np.linalg.norm(sun_dir)
    sun_w = sun[0] * east + sun[1] * north + sun[2] * up
    if not emissive:
        geo = p @ sun_w
        nrm = p
        if normal_map is not None:
            t = look(_shrink(normal_map[..., :3].astype(np.float32), eff, _SS)) / 127.5 - 128 / 127.5
            e, nn, _ = tangent_frame(lat, lon)
            nrm = normal_strength * (t[:, :1] * e + t[:, 1:2] * nn) + t[:, 2:3] * p
            nrm = nrm / np.linalg.norm(nrm, axis=1, keepdims=True)
        lit = np.maximum(nrm @ sun_w, 0) * np.clip(geo * 8 + 0.6, 0, 1)
        if clouds is not None:
            c = clouds.astype(np.float32) / 255
            alpha = look(_shrink(c[..., 3:4], eff, _SS))
            col = col * (1 - alpha) + look(_shrink(_lin(clouds), eff, _SS)) * alpha
            lit = lit * (1 - alpha[:, 0]) + np.maximum(geo, 0) * alpha[:, 0]
        col = col * (lit * (1 - ambient) + ambient)[:, None]
        if night is not None:
            col = col + look(_shrink(_lin(night), eff, _SS)) * np.clip(-geo * 6 + 0.3, 0, 1)[:, None]
    img = np.zeros((n, n, 3), np.float32)
    img[hit] = col
    if ring is not None:
        img = _composite_ring(img, ring, X, Y, r2, up, north, sun_w)
    img = img.reshape(size, _SS, size, _SS, 3).mean(axis=(1, 3))
    return (linear_to_srgb(img) * 255 + 0.5).astype(np.uint8)


def _composite_ring(img, ring, X, Y, r2, up, north, sun_w):
    if abs(up[1]) < 1e-3:
        return img
    z = -Y * north[1] / up[1]  # depth where the view ray meets the equatorial plane
    r = np.sqrt(X * X + Y * Y + z * z)
    u = (r - RING_INNER) / (RING_OUTER - RING_INNER)
    m = (u >= 0) & (u < 1) & ((r2 >= 1) | (z > 0))
    strip = ring.astype(np.float32).mean(axis=0)
    i = np.minimum((u[m] * len(strip)).astype(int), len(strip) - 1)
    alpha = strip[i, 3:4] / 255
    img[m] = img[m] * (1 - alpha) + srgb_to_linear(strip[i, :3] / 255) * alpha * 0.9
    return img


def render_sky(sky, width=320, height=200, lon0=0.0, lat0=0.0, fov=75.0):
    """Rectilinear camera view from INSIDE an equirect sky (longitude grows to the left,
    as when looking outward at the map's own directions). fov: horizontal, degrees."""
    ss = 2
    f = np.tan(np.radians(fov) / 2)
    X, Y = np.meshgrid(((np.arange(width * ss) + 0.5) / (width * ss) * 2 - 1) * f,
                       -((np.arange(height * ss) + 0.5) / (height * ss) * 2 - 1) * f * height / width)
    east, north, fwd = tangent_frame(lat0, lon0)
    d = fwd - X[..., None] * east + Y[..., None] * north
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    c = sample_equirect(_lin(sky), d.astype(np.float32))
    c = c.reshape(height, ss, width, ss, 3).mean(axis=(1, 3))
    return (linear_to_srgb(c) * 255 + 0.5).astype(np.uint8)


def ring_strip(ring, width=768, height=64):
    """The RGBA ring strip over a checkerboard, so alpha gaps are visible."""
    r = np.asarray(Image.fromarray(ring).resize((width, height), Image.BILINEAR), np.float32)
    yy, xx = np.mgrid[0:height, 0:width]
    chk = np.where(((yy // 8) + (xx // 8)) % 2, 90.0, 150.0)[..., None]
    a = r[..., 3:4] / 255
    return (r[..., :3] * a + chk * (1 - a) + 0.5).astype(np.uint8)


# ---------------------------------------------------------------- metrics

def seam_metric(img) -> float:
    """Mean |column 0 - column W-1| over the mean of the same quantity for adjacent interior
    columns. About 1 = seamless; well above 1.5 = visible seam."""
    a = np.asarray(img, np.float32)
    seam = float(np.abs(a[:, 0] - a[:, -1]).mean())
    inner = np.abs(np.diff(a, axis=1)).reshape(a.shape[0], a.shape[1] - 1, -1).mean(axis=(0, 2))
    return seam / max(float(np.mean(inner)), 1e-6)


def pole_metric(img) -> tuple[float, float]:
    """Std (8-bit levels, worst channel) along the top and bottom rows. A pole is one
    point, so color maps should give small values (below about 3). Not meaningful for
    normal maps, whose tangent frame turns around the pole."""
    a = np.asarray(img, np.float32)
    a = a.reshape(*a.shape[:2], -1)
    return float(a[0].std(axis=0).max()), float(a[-1].std(axis=0).max())


# ---------------------------------------------------------------- sheets

def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _label(tile, text):
    """Tile with a caption strip above it."""
    h, w = tile.shape[:2]
    im = Image.new("RGB", (w, h + 18), (24, 24, 28))
    im.paste(Image.fromarray(tile), (0, 18))
    ImageDraw.Draw(im).text((5, 2), text, fill=(225, 225, 225), font=_font(12))
    return np.asarray(im)


def _pad_to(a, h, w):
    out = np.full((h, w, 3), 24, np.uint8)
    out[:a.shape[0], :a.shape[1]] = a
    return out


def _rows(rows):
    """Stack rows of equally high tiles into one image."""
    rows = [np.concatenate(r, axis=1) for r in rows]
    w = max(r.shape[1] for r in rows)
    return np.concatenate([_pad_to(r, r.shape[0], w) for r in rows], axis=0)


def _load(assets_dir, rel):
    p = Path(assets_dir) / rel
    return load_png(p) if p.exists() else None


def _maps(name, assets_dir):
    """Every known map of a body, None when missing."""
    m = {k: _load(assets_dir, f"textures/{name}_{k}.png") for k in ("albedo", "normal", "clouds", "night", "spec")}
    m["ring"] = _load(assets_dir, f"textures/{name}_ring.png")
    return m


def body_sheet(name, assets_dir, tile=256):
    """Labeled views of one body: lon 0 / 90 / 180 (wrap seam in the middle) / -90, both
    poles, the flat map, and extra tiles when normal, clouds, night or ring maps exist.
    Returns the uint8 image, or None if there is no albedo. name 'starfield' gives
    interior sky views."""
    if name == "starfield":
        return _sky_sheet(assets_dir)
    m = _maps(name, assets_dir)
    if m["albedo"] is None:
        return _label(ring_strip(m["ring"], tile * 4, 96), f"{name} ring only") if m["ring"] is not None else None
    al, em = m["albedo"], name == "sun"
    v = lambda lon, lat=0, **k: render_sphere(al, tile, lon, lat, emissive=em, **k)
    rows = [[_label(v(0), f"{name}  lon 0"), _label(v(90), "lon 90"),
             _label(v(180), "lon 180 (wrap seam at center)"), _label(v(-90), "lon -90")],
            [_label(v(0, 90), "north pole"), _label(v(0, -90), "south pole"),
             _label(resize(al, tile * 2, tile), "equirect map")]]
    extra = []
    if m["normal"] is not None and not em:
        side = (-0.93, 0.15, 0.33)
        extra += [_label(v(0, normal_map=m["normal"], sun_dir=side), "normal map, low sun, lon 0"),
                  _label(v(180, normal_map=m["normal"], sun_dir=side), "normal map, low sun, lon 180")]
    if m["clouds"] is not None:
        extra += [_label(v(0, 20, clouds=m["clouds"]), "clouds, lon 0"),
                  _label(v(180, clouds=m["clouds"]), "clouds, lon 180")]
    if m["night"] is not None:
        extra += [_label(v(10, 25, night=m["night"], sun_dir=(-1, 0.1, -0.35), ambient=0.01), "night side, lon 10"),
                  _label(v(-90, 30, night=m["night"], sun_dir=(-1, 0.1, -0.35), ambient=0.01), "night side, lon -90")]
    if m["spec"] is not None:
        extra += [_label(render_sphere(m["spec"], tile, *at, emissive=True), f"water mask, {t}")
                  for at, t in [((0, 0), "lon 0"), ((0, 90), "north pole")]]
    if m["ring"] is not None:
        extra += [_label(v(0, 20, ring=m["ring"]), "ring, tilt 20"),
                  _label(v(0, 60, ring=m["ring"]), "ring, tilt 60")]
    rows += [extra[i:i + 4] for i in range(0, len(extra), 4)]
    if m["ring"] is not None:
        rows.append([_label(ring_strip(m["ring"], tile * 4, 64), "ring strip over checkerboard (inner -> outer)")])
    return _rows(rows)


def _sky_views(sky, w, h):
    return [(render_sky(sky, w, h, *a), t) for a, t in
            [((0, 0), "sky lon 0"), ((90, 0), "sky lon 90"), ((180, 0), "sky lon 180 (wrap seam)"),
             ((-90, 0), "sky lon -90"), ((0, 88), "sky north pole"), ((0, -88), "sky south pole")]]


def _sky_sheet(assets_dir):
    sky = _load(assets_dir, "skybox/starfield.png")
    if sky is None:
        return None
    t = [_label(*x) for x in _sky_views(sky, 340, 220)]
    return _rows([t[:3], t[3:], [_label(resize(sky, 1020, 510), "equirect map")]])


def contact_sheet(assets_dir, tile=200):
    """All bodies found: lon 0 and lon 180 (seam) of each, Saturn with its ring, and sky
    views. Missing bodies are labeled as such. Returns a uint8 image."""
    tex = Path(assets_dir) / "textures"
    found = {p.name[:-len("_albedo.png")] for p in tex.glob("*_albedo.png")}
    names = ORDER + sorted(found - set(ORDER))
    cells = []
    for n in names:
        if n not in found:
            blank = np.full((tile, tile * 2, 3), 12, np.uint8)
            cells.append(_label(blank, f"{n} (missing)"))
            continue
        m = _maps(n, assets_dir)
        kw = dict(normal_map=m["normal"], clouds=m["clouds"], emissive=n == "sun")
        a = render_sphere(m["albedo"], tile, 0, 20 if m["ring"] is not None else 0, ring=m["ring"], **kw)
        b = render_sphere(m["albedo"], tile, 180, 0, **kw)
        cells.append(np.concatenate([_label(a, n), _label(b, "lon 180")], axis=1))
    rows = [cells[i:i + 3] for i in range(0, len(cells), 3)]
    ring = _load(assets_dir, "textures/saturn_ring.png")
    if ring is not None:
        rows.append([_label(ring_strip(ring, tile * 6, 40), "saturn_ring")])
    sky = _load(assets_dir, "skybox/starfield.png")
    if sky is not None:
        rows.append([_label(*x) for x in _sky_views(sky, tile, tile)])
    return _rows(rows)


def write_previews(names, assets_dir, out_dir, contact=True):
    """Write <name>_sheet.png for each name plus contact_sheet.png; yields (path, bytes)."""
    for n in names:
        s = body_sheet(n, assets_dir)
        if s is not None:
            p = Path(out_dir) / f"{n}_sheet.png"
            yield p, save_preview(p, s, 400_000)
    if contact:
        p = Path(out_dir) / "contact_sheet.png"
        yield p, save_preview(p, contact_sheet(assets_dir), 1_500_000)
