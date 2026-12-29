"""2D pictures of the finished map (Pillow only). They read the map files, not the generator."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

from .mapio import height_at, iter_instances, load_heights, load_map
from .walk import Walk

GROUND = {"grass": "#648f37", "dirt": "#7a6242", "rock": "#8a8a82", "sand": "#b9a67c"}
TREE = {"tree_oak_a": "#4f8a2e", "tree_oak_b": "#5f9a36", "tree_birch_a": "#a3bf4e", "tree_pine_a": "#2f5d3a", "tree_pine_b": "#3c6f47"}
MAX_BYTES = 600_000


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def save_jpg(img, path, quality=90):
    while True:
        img.save(path, quality=quality, optimize=True)
        if Path(path).stat().st_size <= MAX_BYTES or quality < 60:
            return
        quality -= 5


def shade(H, cell, sun):
    gz, gx = np.gradient(H, cell)
    n = np.stack([-gx, np.ones_like(gx), -gz], -1)
    return np.clip((n / np.linalg.norm(n, axis=-1, keepdims=True)) @ np.asarray(sun), 0, 1)


def ground_colour(m, folder, X, Z, tint=True):
    t, size = m["terrain"], m["world"]["size_m"]

    def img_at(name):
        a = np.asarray(Image.open(folder / name)).astype(float)
        i = np.clip(((X + size / 2) / size * a.shape[1]).astype(int), 0, a.shape[1] - 1)
        j = np.clip(((Z + size / 2) / size * a.shape[0]).astype(int), 0, a.shape[0] - 1)
        return a[j, i]
    w = img_at(t["splat_file"]) / 255
    col = (1 - w.sum(-1))[..., None] * rgb(GROUND[t["base_layer"]])
    for k, name in enumerate(t["splat_channels"]):
        col = col + w[..., k:k + 1] * rgb(GROUND[name])
    if tint and "tint_file" in t:
        col = col * img_at(t["tint_file"]) / 128
    return col


def text(d, xy, s, f, fill="white", anchor="la"):
    d.text(xy, s, font=f, fill=fill, anchor=anchor, stroke_width=2, stroke_fill="#1c1c1c")


def overview(m, H, folder, path, px=2048):
    size = m["world"]["size_m"]
    k = px / size
    c = -size / 2 + (np.arange(px) + 0.5) / k
    X, Z = np.meshgrid(c, c)
    h = height_at(H, m, X, Z)
    sun = m["environment"]["sun"]["direction"]
    col = ground_colour(m, folder, X, Z) * (0.45 + 0.75 * shade(gaussian_filter(h, 2), 1 / k, sun))[..., None]
    dep = m["water"]["level_m"] - h
    a = np.where(dep > 0, 0.35 + 0.55 * np.clip(dep, 0, 1), 0)[..., None]
    wat = rgb("#5fa39a") + (rgb("#1f4d55") - rgb("#5fa39a")) * np.clip(dep, 0, 1)[..., None]
    img = Image.fromarray(np.clip(col * (1 - a) + wat * a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, "RGBA")
    P = lambda x, z: ((x + size / 2) * k, (z + size / 2) * k)

    def disc(x, z, r, fill, outline=None):
        u, v = P(x, z)
        r *= k
        d.ellipse([u - r, v - r, u + r, v + r], fill=fill, outline=outline)

    inst = dict(iter_instances(m))
    for mid, cl, r in (("grass_tuft_a", (150, 190, 80, 200), 0.13), ("grass_tuft_b", (196, 186, 96, 220), 0.15), ("fern_a", (70, 130, 50, 220), 0.4),
                       ("flower_a", (255, 246, 190, 255), 0.2), ("reed_a", (190, 176, 80, 255), 0.22), ("rock_d", (150, 150, 142, 255), 0.4), ("rock_e", (176, 170, 150, 255), 0.45)):
        for (x, _, z, _, s) in inst.get(mid, ()):
            disc(x, z, r * s, cl)
    for mid in ("rock_a", "rock_b", "rock_c", "stump_a"):
        for (x, _, z, _, s) in inst.get(mid, ()):
            disc(x, z, m["models"][mid]["bounds"]["radius_m"] * s, (128, 86, 50, 255) if mid == "stump_a" else (160, 160, 152, 255), (60, 60, 56, 255))
    for mid in ("log_a", "bridge_a"):
        for (x, _, z, yaw, s) in inst.get(mid, ()):
            L, W = (4.0, 0.6) if mid == "log_a" else (12.0, 2.4)
            ax, sd = np.array([math.sin(yaw), math.cos(yaw)]), np.array([math.cos(yaw), -math.sin(yaw)])
            q = [np.array([x, z]) + ax * a * L * s / 2 + sd * b * W * s / 2 for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
            d.polygon([P(*p) for p in q], fill=(139, 107, 71, 255), outline=(50, 36, 22, 255))
    for mid in ("bush_a", "bush_b"):
        for (x, _, z, _, s) in inst.get(mid, ()):
            disc(x, z, 0.85 * s, (104, 150, 60, 255) if mid == "bush_a" else (150, 110, 60, 255), (40, 60, 24, 255))
    trees = [(mid, *r) for mid in TREE for r in inst.get(mid, ())]
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d2 = ImageDraw.Draw(layer)
    for (mid, x, y, z, yaw, s) in sorted(trees, key=lambda r: r[2]):
        r = m["models"][mid]["bounds"]["radius_m"] * s * k
        u, v = P(x, z)
        cl = tuple(int(c) for c in rgb(TREE[mid]))
        d2.ellipse([u - r, v - r, u + r, v + r], fill=cl + (150,), outline=(25, 40, 20, 170))
        d2.ellipse([u - 2.5, v - 2.5, u + 2.5, v + 2.5], fill=(40, 26, 16, 255))
    img.paste(layer, (0, 0), layer)
    d = ImageDraw.Draw(img, "RGBA")
    f, fb = font(22), font(30)
    for p in m["gameplay"]["paths"]:
        d.line([P(*q) for q in p["points"]], fill=(255, 226, 150, 130), width=3)
    (x0, z0), (x1, z1) = m["world"]["playable_min"], m["world"]["playable_max"]
    d.rectangle([*P(x0, z0), *P(x1, z1)], outline=(255, 255, 255, 190), width=2)
    for v in m["views"]:
        if v["name"].startswith("overview"):
            continue
        (x, _, z), (tx, _, tz) = v["position"], v["target"]
        n = math.hypot(tx - x, tz - z)
        u = P(x, z)
        e = P(x + (tx - x) / n * 5, z + (tz - z) / n * 5)
        d.line([u, e], fill=(120, 220, 255, 255), width=4)
        d.ellipse([u[0] - 6, u[1] - 6, u[0] + 6, u[1] + 6], fill=(120, 220, 255, 255))
        text(d, (u[0] + 9, u[1] + 6), v["name"], font(17), "#bff0ff")
    for i, t in enumerate(m["gameplay"]["targets"]):
        u = P(t["position"][0], t["position"][2])
        d.ellipse([u[0] - 11, u[1] - 11, u[0] + 11, u[1] + 11], fill=(230, 40, 40, 255), outline=(255, 255, 255, 255), width=3)
        text(d, (u[0] + 14, u[1] - 12), f"T{i}", f, "#ffd0d0")
    for l in m["gameplay"]["landmarks"]:
        u = P(l["position"][0], l["position"][2])
        r = l["radius_m"] * k
        d.ellipse([u[0] - r, u[1] - r, u[0] + r, u[1] + r], outline=(255, 210, 90, 255), width=3)
        text(d, (u[0], u[1] - r - 6), l["name"], fb, "#ffe6a0", "mb")
    s = m["gameplay"]["spawn"]
    x, _, z = s["position"]
    fx, fz = math.sin(s["yaw"]), math.cos(s["yaw"])
    d.polygon([P(x + fx * 3.5, z + fz * 3.5), P(x - fx * 1.5 + fz * 1.6, z - fz * 1.5 - fx * 1.6), P(x - fx * 1.5 - fz * 1.6, z - fz * 1.5 + fx * 1.6)],
              fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
    # legend, scale bar, north arrow
    items = [("oak a / b", TREE["tree_oak_a"]), ("birch", TREE["tree_birch_a"]), ("pine a / b", TREE["tree_pine_a"]), ("rocks", "#a0a098"), ("bush", "#68963c"), ("grass tufts", "#96be50"),
             ("flowers", "#fff6be"), ("reeds", "#beb050"), ("target", "#e62828"), ("camera view", "#78dcff")]
    d.rectangle([16, 16, 252, 40 + 30 * len(items)], fill=(20, 24, 18, 200))
    for i, (name, cl) in enumerate(items):
        d.ellipse([30, 30 + 30 * i, 50, 50 + 30 * i], fill=cl)
        d.text((62, 28 + 30 * i), name, font=f, fill="white")
    bx, by = px - 60 - 50 * k, px - 60
    d.rectangle([bx - 16, by - 44, px - 40, by + 18], fill=(20, 24, 18, 200))
    d.rectangle([bx, by, bx + 25 * k, by + 8], fill="white")
    d.rectangle([bx + 25 * k, by, bx + 50 * k, by + 8], fill=(150, 150, 150, 255))
    d.text((bx, by - 34), "0          25          50 m", font=f, fill="white")
    d.polygon([(px - 60, 30), (px - 76, 84), (px - 44, 84)], fill="white", outline="black")
    text(d, (px - 60, 90), "N", fb, "white", "ma")
    save_jpg(img, path, 88)


def heat(v, stops):
    v = np.clip(v, 0, 1)
    pos = np.linspace(0, 1, len(stops))
    c = np.array([rgb(s) for s in stops])
    return np.stack([np.interp(v, pos, c[:, k]) for k in range(3)], -1)


def height_picture(m, H, path):
    t = m["terrain"]
    lvl = m["water"]["level_m"]
    v = (H - lvl) / (t["height_max_m"] - lvl)
    a = heat(v, ["#2c5a3a", "#6f9a3c", "#c9b968", "#b98a54", "#efe9df"])
    a = np.where((H < lvl)[..., None], heat((lvl - H) / 1.2, ["#8fd0d0", "#123c5c"]), a)
    a = a * (0.45 + 0.75 * shade(H.astype(float), 0.5, m["environment"]["sun"]["direction"]))[..., None]
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).resize((1203, 1203), Image.BICUBIC)
    d = ImageDraw.Draw(img)
    big = np.asarray(Image.fromarray(H.astype(np.float32)).resize((1203, 1203), Image.BICUBIC))
    lines = np.floor(big / 1.0)
    e = np.zeros(big.shape, bool)
    e[:-1] |= lines[:-1] != lines[1:]
    e[:, :-1] |= lines[:, :-1] != lines[:, 1:]
    arr = np.asarray(img).copy()
    arr[e] = (arr[e] * 0.72).astype(np.uint8)
    img = Image.fromarray(arr)
    d = ImageDraw.Draw(img)
    text(d, (12, 10), f"height {H.min():.1f} .. {H.max():.1f} m, contour every 1 m, water level {lvl} m", font(20))
    img.convert("P", palette=Image.ADAPTIVE, colors=128).save(path, optimize=True)


def splat_picture(m, folder, path):
    a = np.asarray(Image.open(folder / m["terrain"]["splat_file"])).astype(float) / 255
    c = (1 - a.sum(-1))[..., None] * rgb("#4f9a3a") + a[..., 0:1] * rgb("#8a4b1e") + a[..., 1:2] * rgb("#c8c8d8") + a[..., 2:3] * rgb("#ffd75a")
    img = Image.fromarray(np.clip(c, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    text(d, (12, 10), "green grass (rest) | brown dirt (R) | grey rock (G) | yellow sand (B)", font(18))
    img.convert("P", palette=Image.ADAPTIVE, colors=128).save(path, optimize=True)


def walk_picture(m, W, reach, path):
    a = np.zeros(W.X.shape + (3,)) + rgb("#7a3b3b")                        # too steep
    a[W.wet & ~reach] = rgb("#23506e")                                      # deep water
    a[W.walkable & ~reach] = rgb("#e0a030")                                 # walkable but cut off
    a[reach] = rgb("#6fae5a")
    a[reach & W.wet] = rgb("#7fd0c8")
    a[W.deck & reach] = rgb("#e6d3a8")
    a[W.collider] = rgb("#262626")
    s = 4
    img = Image.fromarray(a.astype(np.uint8)).resize((a.shape[1] * s, a.shape[0] * s), Image.NEAREST)
    d = ImageDraw.Draw(img)
    P = lambda x, z: ((x - W.lo[0]) / 0.5 * s, (z - W.lo[1]) / 0.5 * s)
    for i, t in enumerate(m["gameplay"]["targets"]):
        u = P(t["position"][0], t["position"][2])
        d.ellipse([u[0] - 6, u[1] - 6, u[0] + 6, u[1] + 6], fill="red", outline="white")
    for l in m["gameplay"]["landmarks"]:
        text(d, P(l["position"][0], l["position"][2]), l["name"], font(18), "white", "mm")
    text(d, (10, 8), "green reachable | teal wading | blue too deep | red-brown too steep | black collider + 0.4 m | orange cut off", font(18))
    img.convert("P", palette=Image.ADAPTIVE, colors=32).save(path, optimize=True)


def density_picture(m, path):
    size, n = m["world"]["size_m"], 500
    c = -size / 2 + size * (np.arange(n) + 0.5) / n
    X, Z = np.meshgrid(c, c)
    trees, tufts = np.zeros((n, n)), np.zeros((n, n))
    for mid, r in iter_instances(m):
        i, j = np.clip(((r[:, 0] + size / 2) / size * n).astype(int), 0, n - 1), np.clip(((r[:, 2] + size / 2) / size * n).astype(int), 0, n - 1)
        if mid.startswith("tree"):
            np.add.at(trees, (j, i), 1)
        elif mid.startswith("grass_tuft"):
            np.add.at(tufts, (j, i), 1)
    cell = (size / n) ** 2
    out = []
    for a, sig, top, name, stops in ((trees, 10, 0.05, "trees per 100 m2 (0 .. 5)", ["#10160e", "#2f5d3a", "#7fb23e", "#f3f7c0"]),
                                     (tufts, 3, 2.0, "grass tufts per m2 (0 .. 2)", ["#10160e", "#4a6a24", "#a8b84e", "#fbf6c8"])):
        v = gaussian_filter(a / cell, sig) / top
        im = Image.fromarray(heat(v, stops).astype(np.uint8)).resize((800, 800), Image.BICUBIC)
        text(ImageDraw.Draw(im), (10, 8), name, font(20))
        out.append(im)
    img = Image.new("RGB", (1610, 800), "white")
    img.paste(out[0], (0, 0))
    img.paste(out[1], (810, 0))
    img.convert("P", palette=Image.ADAPTIVE, colors=96).save(path, optimize=True)


def river_sections(m, H, path):
    pts = np.array(m["water"]["river"]["points"], float)
    lvl = m["water"]["level_m"]
    lm = {l["name"]: l["position"] for l in m["gameplay"]["landmarks"]}
    i_b = int(np.argmin(np.hypot(pts[:, 0] - lm["bridge"][0], pts[:, 1] - lm["bridge"][2])))
    i_f = int(np.argmin(np.hypot(pts[:, 0] - lm["ford"][0], pts[:, 1] - lm["ford"][2])))
    t = np.gradient(pts[:, :2], axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    turn = np.abs(np.cross(np.c_[t[:-1], np.zeros(len(t) - 1)], np.c_[t[1:], np.zeros(len(t) - 1)])[:, 2])
    inner = np.abs(pts[:-1, 0]) < 65
    far = (np.abs(np.arange(len(turn)) - i_b) > 3) & (np.abs(np.arange(len(turn)) - i_f) > 5) & inner
    i_bend, i_str = int(np.argmax(np.where(far, turn, -1))), int(np.argmin(np.where(far, turn, 9)))
    W, h1 = 1500, 330
    img = Image.new("RGB", (W, h1 * 4), "#f4f4ef")
    d = ImageDraw.Draw(img)
    f, k = font(18), 50.0
    for row, (name, i) in enumerate((("sharpest bend", i_bend), ("straight reach", i_str), ("bridge site", i_b), ("ford", i_f))):
        p, q = pts[i, :2], np.array([-t[i, 1], t[i, 0]])
        if name == "bridge site":
            r = dict(iter_instances(m))["bridge_a"][0]
            p, q = r[[0, 2]], np.array([math.sin(r[3]), math.cos(r[3])])
        if name == "ford":
            p = np.array([lm["ford"][0], lm["ford"][2]])
        s = np.linspace(-W / 2 / k, W / 2 / k, 600)
        h = height_at(H, m, p[0] + q[0] * s, p[1] + q[1] * s)
        oy = h1 * row + 190
        S = lambda a, b: (W / 2 + a * k, oy - (b - lvl) * k)
        wet = h < lvl
        for a0, a1, hh, w in zip(s[:-1], s[1:], h, wet):
            if w and abs(a0) < 9:
                d.rectangle([S(a0, lvl), (S(a1, 0)[0], S(0, hh)[1])], fill="#8cc4c4")
        d.polygon([S(a, b) for a, b in zip(s, h)] + [(W, h1 * row + h1 - 4), (0, h1 * row + h1 - 4)], fill="#8a7350", outline="#4a3a24")
        if name == "bridge site":
            y = lm["bridge"][1]
            d.rectangle([S(-6, y), S(6, y - 0.2)], fill="#5a4028")
            for a in (-6, -3, 0, 3, 6):
                d.line([S(a, y), S(a, y + 1.0)], fill="#5a4028", width=5)
            d.line([S(-6, y + 1), S(6, y + 1)], fill="#5a4028", width=5)
        d.rectangle([20, h1 * row + h1 - 26, 20 + 2 * k, h1 * row + h1 - 20], fill="black")
        sl = np.degrees(np.arctan(np.abs(np.gradient(h, s))))[np.abs(s) < 8].max()
        d.text((12, h1 * row + 8), f"{name}: x {p[0]:.0f}, z {p[1]:.0f}; water {(wet & (abs(s) < 9)).sum() * (s[1] - s[0]):.1f} m wide, {max(0, (lvl - h[abs(s) < 9]).max()):.2f} m deep; "
               f"steepest slope {sl:.0f} deg. Left = left bank looking downstream. True scale, bar 2 m", font=f, fill="black")
        d.line([(0, h1 * (row + 1) - 2), (W, h1 * (row + 1) - 2)], fill="#999999")
    img.convert("P", palette=Image.ADAPTIVE, colors=32).save(path, optimize=True)


def make_all(folder, out):
    folder, out = Path(folder), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    m = load_map(folder)
    H = load_heights(m, folder)
    overview(m, H, folder, out / "level_overview.jpg")
    height_picture(m, H, out / "level_height.png")
    splat_picture(m, folder, out / "level_splat.png")
    W = Walk(m, H)
    sp = m["gameplay"]["spawn"]["position"]
    walk_picture(m, W, W.fill((sp[0], sp[2])), out / "level_walkable.png")
    density_picture(m, out / "level_density.png")
    river_sections(m, H, out / "level_river_sections.png")
    print("2D previews in", out)
