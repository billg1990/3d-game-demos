"""Sky panorama: procedural stars and Milky Way, map equator = ecliptic, map longitude = ecliptic longitude.

The Milky Way is computed in galactic coordinates (real orientation) at half resolution and
enlarged; stars are drawn at full resolution as Gaussians of the ANGULAR distance, which makes
them round on the sky at any latitude. No catalog data: star positions are random, denser where
the Milky Way is bright.
"""
from __future__ import annotations

import numpy as np

from ..color import parse_color, to_uint8
from ..fields import ellipse, smoothstep
from ..grid import (angular_distance, direction, polar_lowpass, sample_equirect, scaled_size,
                    sphere_grid, tangent_frame, to_latlon)
from ..noise import billow, fbm, random_directions, ridged, warp

NAME = "starfield"
SEED = 8800

NORTH_GALACTIC_POLE = (29.81, 180.02)  # ecliptic lat, lon (J2000)
GALACTIC_CENTER = (-5.54, 266.84)
N_FIELD, N_BAND = 26000, 34000          # uniform stars, stars following the Milky Way
N_HALO = 36                            # brightest stars get a soft halo
FAINTEST, SLOPE = 0.030, 1.30           # linear peak of the faintest star; N(>flux) ~ flux^-SLOPE
SIGMA_PX = 0.62                        # Gaussian radius of a faint star, in map rows

# relative share, sRGB tint
TINTS = [(0.10, "#b4caff"), (0.22, "#d3e0ff"), (0.34, "#ffffff"), (0.17, "#fff3dc"), (0.11, "#ffdfb0"), (0.06, "#ffc48c")]


def to_ecliptic(ra, dec):
    """RA/Dec (degrees, J2000) -> ecliptic (lat, lon)."""
    e, a, d = np.radians(23.4393), np.radians(ra), np.radians(dec)
    lat = np.arcsin(np.sin(d) * np.cos(e) - np.cos(d) * np.sin(e) * np.sin(a))
    lon = np.arctan2(np.sin(a) * np.cos(e) + np.tan(d) * np.sin(e), np.cos(a))
    return float(np.degrees(lat)), float(np.degrees(lon))


def galactic(xyz):
    """Galactic (latitude, longitude) in degrees; longitude 0 = center, in [-180, 180]."""
    up = direction(*NORTH_GALACTIC_POLE)
    x = direction(*GALACTIC_CENTER)
    x = x - up * (x @ up)
    x /= np.linalg.norm(x)
    y = np.cross(up, x)
    # reuse to_latlon, whose axes are (x, up, -y)
    return to_latlon(xyz @ np.stack([x, up, -y], -1).astype(np.float32))


def milky_way(w, h):
    """Linear RGB glow of the unresolved stars."""
    g = sphere_grid(w, h)
    p = g.xyz
    b, l = galactic(warp(p, 0.10, freq=2.2, octaves=3, seed=SEED + 1))
    c = 0.5 + 0.5 * np.cos(np.radians(l))                     # 1 at the center, 0 at the anticenter
    width = 5.0 + 5.5 * c ** 2
    disk = np.exp(-np.abs(b / width) ** 1.35) * (0.13 + 0.62 * c ** 1.8)
    # bright arms toward Cygnus and Carina
    disk *= 1 + 0.55 * np.exp(-((l - 76) / 16) ** 2) + 0.65 * np.exp(-((l + 72) / 17) ** 2)
    bulge = 0.85 * np.exp(-((l / 15) ** 2 + ((b + 0.8) / 7.5) ** 2) ** 0.8)

    clouds = fbm(warp(p, 0.12, freq=4, seed=SEED + 2), 6, 5, gain=0.6, seed=SEED + 3)
    puffs = billow(warp(p, 0.06, freq=9, seed=SEED + 4), 5, 9, gain=0.6, seed=SEED + 5)
    light = (disk + bulge) * np.exp(1.5 * clouds) * (0.72 + 1.1 * puffs)

    # dust: a clumpy lane near the plane; the Great Rift splits the band from the center to Cygnus
    q = warp(p, 0.09, freq=7, octaves=4, seed=SEED + 6, gain=0.6)
    db, dl = galactic(q)
    lane = np.exp(-(db / (1.6 + 1.6 * c)) ** 2)
    rift = np.exp(-((db - 1.5 - 0.035 * np.clip(dl, 0, 80)) / 3.3) ** 2) * smoothstep(-25, 5, dl) * smoothstep(98, 70, dl)
    clump = fbm(q, 6, 6, gain=0.62, seed=SEED + 7)
    wisps = ridged(q, 5, 7, gain=0.6, seed=SEED + 8)
    reach = np.exp(-np.abs(db / 13) ** 2)
    tau = 1.7 * lane * smoothstep(-0.30, 0.45, clump) + 2.4 * rift * smoothstep(-0.55, 0.20, clump) \
        + 1.3 * reach * smoothstep(0.50, 0.95, wisps) * smoothstep(-0.2, 0.4, clump)

    warm, cool, core = parse_color("#ffe9cc"), parse_color("#dbe4ff"), parse_color("#ffdcae")
    t = np.clip(c ** 3, 0, 1)[..., None]
    k = (bulge / (bulge + disk + 1e-4))[..., None]
    tint = (cool * (1 - t) + warm * t) * (1 - k) + core * k
    col = (light * 0.075)[..., None] * tint * np.exp(-tau[..., None] * np.array([0.92, 1.0, 1.12], np.float32))

    # Magellanic Clouds and Andromeda analogues (real places, invented shapes)
    n = fbm(p, 4, 16, gain=0.6, seed=SEED + 9)
    for (ra, dec), a, bb, rot, amp in [((80.9, -69.8), 2.9, 1.8, 30, 0.017), ((13.2, -72.8), 1.7, 1.0, 60, 0.012),
                                       ((10.7, 41.3), 1.3, 0.35, 40, 0.012)]:
        lat, lon = to_ecliptic(ra, dec)
        d = ellipse(p, lat, lon, a, bb, rot) / bb
        col += (amp * smoothstep(-0.9, 1.0, d + 1.1 * n) ** 1.5)[..., None] * parse_color("#f0efff")
    col = np.maximum(col - 0.0011, 0)                          # empty sky is exactly black
    # soft ceiling: the core stays below about 35 % grey (0.1 linear) so it never competes with planets
    top = col.max(-1, keepdims=True)
    col *= np.where(top > 0.045, 0.045 + 0.055 * np.tanh((top - 0.045) / 0.055), top) / np.maximum(top, 1e-9)
    return polar_lowpass(col)


def star_list(glow):
    """Directions, linear peak flux (may exceed 1) and tint of all stars, faint to bright."""
    rng = np.random.default_rng(SEED + 20)
    lum = glow @ np.array([0.2, 0.7, 0.1], np.float32)
    lum = lum / np.percentile(lum, 99.8)
    cand = random_directions(N_BAND * 24, SEED + 21).astype(np.float32)
    keep = rng.random(len(cand)) < np.clip(sample_equirect(lum, cand), 0, 1) ** 0.8
    band = cand[keep][:N_BAND]
    dirs = np.concatenate([random_directions(N_FIELD, SEED + 22).astype(np.float32), band])
    flux = FAINTEST * (1 - rng.random(len(dirs))) ** (-1 / SLOPE)
    flux[N_FIELD:] = np.minimum(flux[N_FIELD:], 0.7 + 0.3 * rng.random(len(band)))  # bright stars are nearby: everywhere
    # a few small open clusters near the band
    extra_d, extra_f = [], []
    spots = band[rng.integers(0, len(band), 9)]
    for i, center in enumerate(spots):
        n = int(rng.integers(14, 45))
        lat, lon = to_latlon(center)
        e, nn, _ = tangent_frame(lat, lon)
        off = np.radians(rng.normal(size=(n, 2)) * rng.uniform(0.35, 0.9))
        extra_d.append(center + off[:, :1] * e + off[:, 1:] * nn)
        extra_f.append(FAINTEST * 1.6 * (1 - rng.random(n)) ** -0.8)
    dirs = np.concatenate([dirs, *extra_d])
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    flux = np.concatenate([flux, *extra_f])
    share = np.cumsum([t[0] for t in TINTS])
    tint = np.stack([parse_color(t[1]) for t in TINTS])[np.searchsorted(share / share[-1], rng.random(len(dirs)))]
    order = np.argsort(flux, kind="stable")
    return dirs[order], flux[order], tint[order]


def draw_stars(img, dirs, flux, tint):
    """Add every star as a Gaussian of angular distance (wraps over the seam and the poles)."""
    h, w = img.shape[:2]
    row = np.pi / h
    flat = img.reshape(-1, 3)
    lat, lon = (np.radians(a.astype(np.float64)) for a in to_latlon(dirs))
    peak = np.minimum(flux, 1.0)
    # beyond saturation, brightness shows as size
    sigma = SIGMA_PX * row * (1 + 0.20 * np.log2(np.maximum(flux / 0.35, 1)))
    # Bilinear lookup blurs by about 1/6 texel^2 per axis. Texels narrow toward the poles, so without
    # this correction stars there would look about 17 % longer north-south than east-west.
    sigma_ew = np.sqrt(sigma ** 2 + row ** 2 * np.sin(lat) ** 2 / 6)
    reach = 3.7 * sigma_ew
    y0 = np.floor((np.pi / 2 - lat - reach) / row - 0.5).astype(int) + 1
    y1 = np.floor((np.pi / 2 - lat + reach) / row - 0.5).astype(int)
    colat_min = np.maximum(np.pi / 2 - np.abs(lat) - reach, 1e-9)
    hw = np.where(np.sin(colat_min) > np.sin(reach) * 1.05,
                  np.ceil(np.arcsin(np.minimum(1, np.sin(reach) / np.maximum(np.cos(lat), 1e-9))) / row), w)
    hw = np.minimum(hw + 1, w // 2).astype(int)
    size = np.minimum(np.where(hw < 8, hw, 2 ** np.ceil(np.log2(np.maximum(hw, 1)))), w // 2).astype(int)
    nrow = (y1 - y0 + 1)
    x = (lon + np.pi) / (2 * np.pi) * w - 0.5
    for s in np.unique(size):
        dx = np.arange(-s, s if 2 * s >= w else s + 1)
        ids = np.flatnonzero(size == s)
        for part in np.array_split(ids, len(ids) * len(dx) // 2_000_000 + 1):
            cx = np.rint(x[part]).astype(int)[:, None] + dx
            dlon = (cx - x[part][:, None]) * (2 * np.pi / w)
            cx %= w
            for r in range(nrow[part].max()):
                yy = y0[part] + r
                ok = (r < nrow[part]) & (yy >= 0) & (yy < h)    # rows over a pole: covered by the wide columns
                if not ok.any():
                    continue
                j = part[ok]
                la = np.pi / 2 - (yy[ok] + 0.5) * row
                # haversine split into its north-south and east-west parts
                ns = (np.sin((la - lat[j]) / 2) / sigma[j]) ** 2
                ew = (np.cos(la) * np.cos(lat[j]) / sigma_ew[j] ** 2)[:, None] * np.sin(dlon[ok] / 2) ** 2
                q = 2 * (ns[:, None] + ew)
                a = np.where(q < 6.5, peak[j][:, None] * np.exp(-q), 0)
                idx = (yy[ok][:, None] * w + cx[ok]).ravel()
                nz = a.ravel() > 1e-4
                for ch in range(3):
                    flat[:, ch] += np.bincount(idx[nz], (a * tint[j][:, None, ch]).ravel()[nz], len(flat)).astype(np.float32)


def draw_halos(img, xyz, dirs, flux, tint):
    h = img.shape[0]
    for d, f, t in zip(dirs, flux, tint):
        lat, lon = to_latlon(d)
        r = 0.15 + 0.035 * np.log2(max(f, 1))                      # degrees
        y0, y1 = (int(np.clip((90 - lat + s * r * 5) / 180 * h, 0, h)) for s in (-1, 1))
        q = angular_distance(xyz[y0:y1], lat, lon) / r
        glow = 0.085 * np.exp(-0.5 * q ** 2) + 0.011 * np.exp(-0.5 * (q / 2) ** 2)
        img[y0:y1] += (np.maximum(glow - 0.0006, 0) * min(f / 8, 1.0))[..., None] * t


def generate(scale: float = 1.0) -> dict[str, np.ndarray]:
    w, h = scaled_size(4096, 2048, scale)
    glow = milky_way(w // 2, h // 2)
    g = sphere_grid(w, h)
    img = sample_equirect(glow, lat=g.lat, lon=g.lon)
    dirs, flux, tint = star_list(glow)
    print(f"  starfield: {len(dirs)} stars, {int((flux >= 1).sum())} saturated", flush=True)
    draw_stars(img, dirs, flux, tint)
    draw_halos(img, g.xyz, dirs[-N_HALO:], flux[-N_HALO:], tint[-N_HALO:])
    return {"skybox/starfield.png": to_uint8(img)}
