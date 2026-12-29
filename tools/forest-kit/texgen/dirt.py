"""Forest floor: crumbly dark soil, three generations of fallen leaves (decayed, brown, fresh), needles,
twigs, small stones, moss. Built bottom up with a depth buffer, so things half sink into the soil."""
from __future__ import annotations

import numpy as np

from .maps import cavity, flatten, halve, lin, match_mean, normals, palette, ridge
from .noise import blur, grid, jittered_points, smoothstep, spectral
from .stamp import Canvas, frame, pack

TILE, MEAN, SEED = 4.0, "#5d4c35", 6203
RELIEF = 0.02


def leaf(cv, x, y, ang, length, kind, z0, base, vein, rng, detail, contrast=1.0):
    """One fallen leaf. kind 'ovate' (birch, beech) or 'oak' (rounded lobes)."""
    width = length * (rng.uniform(0.56, 0.72) if kind == "ovate" else rng.uniform(0.50, 0.62))
    bend = rng.normal(0, 0.12)
    idx, dx, dy = cv.window(x, y, length * 0.72)
    a, b = frame(dx, dy, ang)
    s = a / length + 0.5
    sc = np.clip(s, 0, 1)
    b = b - bend * length * (sc - 0.5) ** 2 * 2
    if kind == "ovate":
        env = 2.05 * sc ** 0.62 * (1 - sc) ** 0.78
        env = env * (1 + 0.035 * np.sin(sc * 70 + np.sign(b) * 1.3))
    else:
        env = 1.75 * sc ** 0.72 * (1 - sc) ** 0.42
        env = env * (0.80 + 0.24 * np.sin(sc * 24.0 + 0.9 * np.sign(b) + 0.4))
    w = np.maximum(width * 0.5 * env, 1e-5)
    t = b / w
    at = np.abs(t)
    stem = (np.abs(b) < 0.0016) & (s > -0.20) & (s <= 0.04)
    body = (at < 1) & (s > 0) & (s < 1)
    curl, cup, tilt = rng.uniform(0.001, 0.0065), rng.normal(0.0015, 0.003), rng.normal(0, 0.05, 2)
    ribs = np.abs(np.sin(np.pi * (sc * (6.5 if kind == "ovate" else 4.6) - at * 0.95)))
    rib = np.exp(-(ribs / 0.16) ** 2) * np.clip(1.1 - at, 0, 1)
    mid = np.exp(-(b / 0.0016) ** 2)
    z = z0 + curl * at ** 2 + cup * (2 * sc - 1) ** 2 + tilt[0] * a + tilt[1] * b - 0.0010 * rib - 0.0016 * mid \
        + 0.0014 * (1 - ribs) * 0.5
    blot = detail[idx]
    half = 1 + rng.normal(0, 0.05) * np.sign(b)
    v = half * (1 + contrast * (0.20 * blot - 0.22 * smoothstep(0.62, 1.0, at) + 0.05 * (1 - at)))
    v = v * (1 + 0.10 * rng.normal(0, 1) * (sc - 0.5))
    col = base * v[..., None]
    k = (0.55 * np.maximum(rib * 0.6, mid) * contrast)[..., None]
    col = col * (1 - k) + vein * k
    col = np.where((stem & ~body)[..., None], vein * 0.7, col)
    cv.put(idx, body | stem, np.where(body, z, z0 + 0.001), col, 1)


def stick(cv, x, y, ang, length, width, bend, z0, col, taper=0.5, bark=0.0, seg=0.0):
    idx, dx, dy = cv.window(x, y, length * 0.55 + abs(bend) * length + width)
    a, b = frame(dx, dy, ang)
    s = a / length + 0.5
    sc = np.clip(s, 0, 1)
    b = b - bend * length * np.sin(np.pi * sc) - seg * length * np.abs(((sc * 2.3) % 1) - 0.5)
    w = width * 0.5 * (1 - taper * sc)
    t = b / w
    mask = (np.abs(t) < 1) & (s > 0) & (s < 1)
    rings = bark * np.sin(a / width * 5.0 + 2 * np.sin(a / width * 1.7))
    v = 0.80 + 0.30 * np.sqrt(np.clip(1 - t * t, 0, 1)) + rings
    cv.put(idx, mask, z0 + np.sqrt(np.clip(1 - t * t, 0, 1)) * w, col * v[..., None])


def stone(cv, x, y, r, z0, tall, base, rng, detail, flat=2.6, tag=2):
    """Rounded pebble: a circle deformed by three harmonics, squashed, with a soft shoulder."""
    asp, ang = rng.uniform(0.68, 1.0), rng.uniform(0, 6.283)
    idx, dx, dy = cv.window(x, y, r * 1.25)
    a, b = frame(dx, dy, ang)
    b = b / asp
    th = np.arctan2(b, a)
    rad = r * (1 + sum(rng.normal(0, s) * np.cos(k * th + rng.uniform(0, 6.283)) for k, s in ((2, .05), (3, .05), (5, .025))))
    q = np.hypot(a, b) / rad
    dome = np.clip(1 - q ** flat, 0, 1) ** 0.55
    tilt = rng.normal(0, 0.10, 2)
    z = z0 + tall * dome + tilt[0] * a + tilt[1] * b
    v = 1 + 0.13 * detail[idx] - 0.16 * smoothstep(0.70, 1.0, q) + 0.06 * dome
    cv.put(idx, q < 1, z, base * v[..., None], tag)


def generate(size=1024, ss=2):
    n = size * ss
    rng = np.random.default_rng(SEED)
    lump, crumb, fine = spectral(n, SEED + 1, 5, 30, 1.0), spectral(n, SEED + 2, 25, 130, 0.5), spectral(n, SEED + 3, 90, 380, 0.4)
    blot = np.clip(spectral(n, SEED + 4, 30, 260, 0.9), -2, 2)
    h = 0.0035 * lump + 0.0022 * np.tanh(crumb * 1.2) + 0.0006 * fine
    cv = Canvas(n, TILE, h, 0)
    m = smoothstep(-1.2, 1.4, crumb + 0.5 * lump)[..., None]
    soil = lin("#4a3c2a") * (1 - m) + lin("#64513a") * m
    cv.c[:] = soil * (1 + 0.13 * np.clip(fine, -2, 2))[..., None]

    # clods and grit
    clod = palette("#57462f", "#66533b", "#4a3b29", "#746046")
    for px, py in jittered_points(15000, TILE, rng, 1.8):
        r = 0.0035 + 0.0085 * rng.beta(1.2, 3.2)
        stone(cv, px, py, r, cv.height_at(h, px, py) - 0.001, r * 0.8, clod[rng.integers(4)] * rng.uniform(0.68, 1.38), rng, blot, 2.0, 0)

    # moss cushions: raise the soil where a noise field is high, fuzzy bumps on top
    mo = spectral(n, SEED + 5, 10, 60, 0.6)
    mm = smoothstep(1.2, 2.1, mo + 0.25 * crumb)
    fuzz = spectral(n, SEED + 6, 110, 400, 0.2)
    up = mm * (0.006 + 0.0018 * fuzz + 0.002 * crumb)
    cv.h += np.maximum(up, 0)
    tuft = np.clip(0.5 + 0.28 * fuzz + 0.15 * crumb, 0, 1)[..., None]
    moss = lin("#434a28") * (1 - tuft) + lin("#6a713e") * tuft
    cv.c = cv.c * (1 - mm[..., None]) + moss * mm[..., None]

    ground = blur(cv.h, 0.012 * cv.ppm).copy()
    drift = spectral(256, SEED + 7, 5, 22, 0.7)  # litter gathers in drifts of 20-80 cm
    dens = lambda px, py: float(drift[int(py / TILE * 256) % 256, int(px / TILE * 256) % 256])

    old = palette("#5a4630", "#68523a", "#70583b", "#503f2b", "#785f45")
    brown = palette("#7a5a34", "#84623a", "#6c4e2e", "#8a6a45", "#775236", "#91754e")
    fresh = palette("#9a7440", "#a0834c", "#93683c", "#8a5a38", "#a58c58")
    needle = palette("#7d5c36", "#8c6b42", "#6a4c2d", "#947a50")

    def litter(count, cols, l0, l1, z0, z1, thr, vein, contrast):
        pts = jittered_points(count, TILE, rng, 1.8)
        for px, py in pts[rng.permutation(len(pts))]:
            if dens(px, py) + rng.normal(0, 0.7) < thr:
                continue
            kind = "ovate" if rng.random() < 0.62 else "oak"
            L = rng.uniform(l0, l1) * (1.18 if kind == "oak" else 1.0)
            c = cols[rng.integers(len(cols))] * rng.uniform(0.85, 1.12)
            leaf(cv, px, py, rng.uniform(0, 6.283), L, kind, cv.height_at(ground, px, py) + rng.uniform(z0, z1), c,
                 c * vein, rng, blot, contrast)

    litter(7000, old, 0.032, 0.070, -0.0015, 0.0035, -0.9, 0.72, 1.0)
    for px, py in jittered_points(1800, TILE, rng, 1.8):
        stick(cv, px, py, rng.uniform(0, 6.283), rng.uniform(0.035, 0.075), rng.uniform(0.0035, 0.0048), rng.normal(0, 0.06),
              cv.height_at(ground, px, py) + rng.uniform(0.001, 0.006), needle[rng.integers(4)] * rng.uniform(0.7, 1.0), 0.3)
    litter(4600, brown, 0.042, 0.080, 0.002, 0.009, -0.35, 1.28, 1.0)
    grey = palette("#77746a", "#6a655a", "#847c6c", "#5f5a50")
    for px, py in jittered_points(300, TILE, rng, 1.8):
        r = 0.006 + 0.013 * rng.beta(1.3, 2.6)
        stone(cv, px, py, r, cv.height_at(ground, px, py) + 0.001, r * 0.75, grey[rng.integers(4)] * rng.uniform(0.85, 1.1), rng, blot)
    wood = palette("#5d4a37", "#6b5846", "#4d3b2a")
    for px, py in jittered_points(190, TILE, rng, 1.6):
        L = rng.uniform(0.06, 0.155)
        stick(cv, px, py, rng.uniform(0, 6.283), L, 0.005 + 0.028 * L * rng.uniform(0.7, 1.3), rng.normal(0, 0.05),
              cv.height_at(ground, px, py) + rng.uniform(0.002, 0.008), wood[rng.integers(3)] * rng.uniform(0.85, 1.1), 0.45, 0.10,
              rng.normal(0, 0.03))
    litter(1000, fresh, 0.044, 0.078, 0.006, 0.013, -0.1, 1.22, 1.0)
    for px, py in jittered_points(700, TILE, rng, 1.8):
        stick(cv, px, py, rng.uniform(0, 6.283), rng.uniform(0.035, 0.07), rng.uniform(0.0035, 0.0045), rng.normal(0, 0.06),
              cv.height_at(ground, px, py) + rng.uniform(0.008, 0.014), needle[rng.integers(4)] * rng.uniform(0.85, 1.1), 0.3)

    ao = cavity(cv.h, cv.ppm, (0.005, 0.015, 0.045), (0.004, 0.008, 0.014))
    col = cv.c * (1 - 0.50 * ao + 0.08 * ridge(cv.h, cv.ppm))[..., None]
    alb = match_mean(flatten(halve(col, ss), 0.25 * size / TILE, 0.85), MEAN)
    return alb, normals(cv.h, TILE, 1.3, 1.2, ss, 0.9), {"relief_m": RELIEF, "h": cv.h}
