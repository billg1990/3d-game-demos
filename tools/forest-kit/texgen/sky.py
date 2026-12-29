"""Equirect sky: vertical gradient, thin cirrus, and fair-weather cumulus ray-marched through a real
flat layer (base 1.3 km), so perspective, flat bases and the crowding towards the horizon come for free.

Everything is computed from the 3D view direction: no seam, no pole. Schema section 9:
u = 0.5 + atan2(d.x, -d.z) / 2 pi, v = 0.5 - asin(d.y) / pi.
"""
from __future__ import annotations

import numpy as np
from scipy import fft, ndimage

from .maps import lin, srgb
from .noise import blur, jittered_points, sample, smoothstep, spectral
from .stamp import Canvas

SEED = 1707
SUN = np.array([0.42, 0.67, 0.61]) / np.linalg.norm([0.42, 0.67, 0.61])
BASE, TOP, PERIOD = 1.30, 0.95, 26.0   # km: cloud base, layer thickness, repeat of the cloud field
VIEWER = (21.0, 16.0)                   # km: where in the cloud field we stand (picked: open sky overhead)
NOISE = 1.7                             # km: repeat of the billow noise volume
ZENITH, HORIZON, GROUND = lin("#3f78c8"), lin("#bcd6ea"), lin("#3c4a34")
LIT, SHADE = lin("#efece4"), lin("#8fa3bd")


def volume(n, seed, lo, hi, beta):
    rng = np.random.default_rng(seed)
    f = fft.fftn(rng.standard_normal((n, n, n)))
    k = fft.fftfreq(n) * n
    r = np.sqrt(k[:, None, None] ** 2 + k[None, :, None] ** 2 + k[None, None, :] ** 2)
    r[0, 0, 0] = 1
    f *= np.where((r >= lo) & (r <= hi), r ** (-beta - 1.0), 0)
    v = fft.ifftn(f).real
    return (v / v.std()).astype(np.float32)


def cloud_tops(n):
    """Height of the cloud top above the flat base (km) as a map: every cloud is a heap of half spheres."""
    rng = np.random.default_rng(SEED)
    cv = Canvas(n, PERIOD, 0.0, 0.0)
    for px, py in jittered_points(256, PERIOD, rng, 1.25):
        size = 0.20 + 0.66 * rng.beta(1.5, 2.2)
        if rng.random() < 0.08:
            continue
        ang, asp = rng.uniform(0, np.pi), rng.uniform(0.5, 1.0)
        for _ in range(int(8 + 34 * size)):
            rr, a = size * np.sqrt(rng.random()), rng.uniform(0, 6.283)
            u, v = rr * np.cos(a), rr * np.sin(a) * asp
            x, y = px + u * np.cos(ang) - v * np.sin(ang), py + u * np.sin(ang) + v * np.cos(ang)
            r = size * (0.20 + 0.34 * rng.random()) * (1.25 - 0.75 * rr / size)
            idx, dx, dy = cv.window(x, y, r)
            z = np.sqrt(np.clip(1 - (dx * dx + dy * dy) / (r * r), 0, 1)) * r * 1.05 + 0.30 * size * (1 - rr / size)
            z = np.where(dx * dx + dy * dy < r * r, z, 0)
            cv.h[idx] = np.maximum(cv.h[idx], z)
    return blur(np.minimum(cv.h, 0.88), 1.0)


def generate(width=2048):
    w, h = width, width // 2
    lon = (np.arange(w) + 0.5) / w * 2 * np.pi - np.pi
    lat = np.pi / 2 - (np.arange(h) + 0.5) / h * np.pi
    d = np.stack([np.cos(lat)[:, None] * np.sin(lon), np.broadcast_to(np.sin(lat)[:, None], (h, w)),
                  -np.cos(lat)[:, None] * np.cos(lon)], -1).astype(np.float32)
    e = np.degrees(lat)[:, None].astype(np.float32)

    # clear sky: deep blue overhead, pale haze towards the horizon, a breath of warmth around the sun
    up = np.clip(d[..., 1], 0, 1)
    t = (1 - up) ** 2.6
    sky = ZENITH * (1 - t)[..., None] + HORIZON * t[..., None]
    glow = np.clip(d @ SUN.astype(np.float32), 0, 1) ** 9
    sky = sky + (lin("#dfe6ea") - sky) * (0.16 * glow)[..., None]

    # cirrus on a plane 9 km up, combed in one direction
    vis = d[..., 1] > 0.02
    k = 9.0 / np.maximum(d[..., 1], 0.02)
    cx, cz = d[..., 0] * k, d[..., 2] * k
    per = 160.0
    c1, c2 = spectral(1024, SEED + 1, 3, 40, 0.8), spectral(1024, SEED + 2, 3, 200, 0.7)
    a, b = 0.86 * cx + 0.5 * cz, -0.5 * cx + 0.86 * cz
    bend = 0.5 * sample(c1, a, b, per)
    ci = sample(c2, a * 0.22 + 0.4 * bend, b + bend, per) + 0.9 * sample(c1, cx * 0.5 + 31, cz * 0.5, per)
    ci = smoothstep(0.7, 3.4, ci) * smoothstep(0.02, 0.35, d[..., 1]) * 0.34 * vis
    sky = sky + (lin("#dcebf7") - sky) * ci[..., None]

    # cumulus
    tops = cloud_tops(2048)
    billow = 1 - 2.0 * np.abs(volume(96, SEED + 3, 2, 30, 1.05)).clip(0, 1.6)
    wob = volume(96, SEED + 4, 2, 10, 1.7)
    look3 = lambda v, x, y, z: ndimage.map_coordinates(v, [x / NOISE * 96, y / NOISE * 96, z / NOISE * 96], order=1, mode="grid-wrap")

    def body(x, y, z, fine=True):
        """> 0 inside a cloud; roughly a distance in km. y counts from the cloud base."""
        if fine:
            q = look3(wob, x, y, z)
            x, z = x + 0.045 * q, z - 0.040 * q
        s = sample(tops, x, z, PERIOD)
        if not fine:
            return np.minimum(s - y, y + 0.02)
        b = look3(billow, x, y, z)
        return np.where(s > 0.01, np.minimum(s - y + 0.075 * (b - 0.35), 1.2 * y + 0.012 + 0.018 * b), -1)

    out = sky.reshape(-1, 3).copy()
    flat = d.reshape(-1, 3)
    rows = np.degrees(lat)
    for lo, hi, steps in ((0.6, 3, 300), (3, 8, 190), (8, 18, 120), (18, 40, 84), (40, 90.1, 64)):
        ids = (np.nonzero((rows >= lo) & (rows < hi))[0][:, None] * w + np.arange(w)).ravel()
        v = flat[ids]
        dh = TOP / steps
        trans = np.ones(len(ids), np.float32)
        acc = np.zeros((len(ids), 3), np.float32)
        far = np.zeros(len(ids), np.float32)
        for i in range(steps):
            y = (i + 0.5) * dh
            s = (BASE + y) / v[:, 1]
            x, z = v[:, 0] * s + VIEWER[0], v[:, 2] * s + VIEWER[1]
            maybe = np.nonzero((sample(tops, x, z, PERIOD) + 0.10 > y) & (trans > 0.01))[0]
            if not len(maybe):
                continue
            px, pz, yy = x[maybe], z[maybe], np.full(len(maybe), y, np.float32)
            f = body(px, yy, pz)
            hit = f > 0
            if not hit.any():
                continue
            m, px, pz, yy, f = maybe[hit], px[hit], pz[hit], yy[hit], f[hit]
            dens = np.clip(f / 0.035, 0, 1)
            alpha = 1 - np.exp(-dens * 34.0 * dh / v[m, 1])
            tau = 0
            for g in (0.05, 0.13, 0.27, 0.5):
                tau = tau + np.clip(body(px + SUN[0] * g, yy + SUN[1] * g, pz + SUN[2] * g, g < 0.1) / 0.07, 0, 1) * g
            sun = 0.62 * np.exp(-3.4 * tau) + 0.38 * np.exp(-0.9 * tau)
            light = np.clip(0.08 + 0.80 * sun + 0.22 * smoothstep(0.0, 0.6, yy), 0, 1)
            col = SHADE * (1 - light)[:, None] + LIT * light[:, None]
            acc[m] += (trans[m] * alpha)[:, None] * col
            far[m] += trans[m] * alpha * s[m]
            trans[m] *= 1 - alpha
        cover = 1 - trans
        dist = far / np.maximum(cover, 1e-4)
        haze = np.exp(-(dist / 17.0) ** 1.3)
        col = acc / np.maximum(cover, 1e-4)[:, None]
        base = out[ids]
        # far clouds sink into the haze: they lose contrast and then opacity
        col = col * haze[:, None] + (0.35 * LIT + 0.65 * HORIZON) * (1 - haze)[:, None]
        cover = cover * smoothstep(0.03, 0.45, haze)
        out[ids] = base * (1 - cover)[:, None] + col * cover[:, None]
    img = out.reshape(h, w, 3)
    g = smoothstep(0.4, -3.0, e)[..., None]
    img = img * (1 - g) + GROUND * g
    s = np.minimum(srgb(img), 240 / 255)
    dither = np.random.default_rng(SEED + 9).uniform(-0.5, 0.5, (h, w, 1)).astype(np.float32) / 255
    return s + dither * (1 - g)
