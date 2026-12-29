"""Small side-by-side MP4s: ours left, the UAL counterpart right (side view above, view from behind below).

  python video.py --out <dir> [clip ...]          needs ffmpeg

A z-buffer point rasteriser in numpy is enough for a grey mannequin and takes well under a second per frame. Ground tiles scroll
at the clip's ground speed, so a sliding foot would be visible.
"""
import argparse
import os
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure
import motion
import rig_cache
from preview import COL, Skinner, VIEWS

SS, H, PW = 2, 240, 300          # supersampling, panel height, panel width
SCALE = H * SS / 2.45            # px per metre
TILT = np.radians(12)
LIGHT = np.array([.35, -.55, .76]) / np.linalg.norm([.35, -.55, .76])


def ground(ang, scroll):
    a = np.radians(ang)
    R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    w, h = PW * SS, H * SS
    x0, z0, t = w / 2, h - .28 * SCALE, TILT
    img = np.ones((h, w, 3)) * [.80, .85, .92]
    # ground: tiles of 0.5 m
    ys, xs = np.mgrid[0:h, 0:w]
    gy = (ys - z0) / SCALE / np.sin(t)          # towards the viewer
    gx = (xs - x0) / SCALE
    m = (gy > -1.1) & (gy < 1.1)
    p = np.stack([gx, -gy, np.zeros_like(gx)], -1) @ R  # back into the figure's axes
    tile = (np.floor((p[..., 1] - scroll) / .5) + np.floor(p[..., 0] / .5)) % 2
    img[m] = np.where(tile[m][:, None] > 0, [[.40, .47, .37]], [[.46, .53, .42]])
    return img


def figure_layer(fig):
    """(colour, figure mask, shadow mask); independent of the ground, so repeated cycles come from a cache."""
    v, f, cols, ang = fig
    a = np.radians(ang)
    R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    w, h = PW * SS, H * SS
    x0, z0, t = w / 2, h - .28 * SCALE, TILT
    v = v @ R.T
    shadow = np.zeros((h, w), bool)
    img = np.zeros((h, w, 3)); mask = np.zeros(h * w, bool)
    # blob shadow straight down
    sx = (x0 + v[:, 0] * SCALE).astype(int); sy = (z0 - v[:, 1] * np.sin(t) * SCALE).astype(int)
    ok = (sx >= 0) & (sx < w - 2) & (sy >= 0) & (sy < h - 2)
    for d in (0, 1):
        shadow[sy[ok] + d, sx[ok]] = True; shadow[sy[ok], sx[ok] + d] = True
    T = v[f]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    area = np.linalg.norm(n, axis=1)
    n /= np.maximum(area, 1e-12)[:, None]
    lam = .42 + .62 * np.clip(np.abs(n @ LIGHT) * np.sign((n @ LIGHT)), 0, 1)
    rgb = np.array([COL[c] for c in cols]) ** .6 * lam[:, None]
    edge = np.sqrt(np.maximum(((T - T[:, [1, 2, 0]]) ** 2).sum(2).max(1), 0)) * SCALE
    pts, src = [], []
    for lo, hi, k in ((0, 4, 4), (4, 10, 9), (10, 24, 20), (24, 60, 48), (60, 1e9, 400)):
        i = np.where((edge >= lo) & (edge < hi))[0]
        if not len(i):
            continue
        u, q = np.meshgrid(np.linspace(0, 1, k), np.linspace(0, 1, k))
        u, q = u[u + q <= 1.0001], q[u + q <= 1.0001]
        B = np.stack([1 - u - q, u, q], 1)
        pts.append(np.einsum("sb,tbk->tsk", B, T[i]).reshape(-1, 3)); src.append(np.repeat(i, len(B)))
    pts, src = np.concatenate(pts), np.concatenate(src)
    px = (x0 + pts[:, 0] * SCALE).astype(int)
    py = (z0 - (pts[:, 2] * np.cos(t) + pts[:, 1] * np.sin(t)) * SCALE).astype(int)
    dep = -pts[:, 1] * np.cos(t) + pts[:, 2] * np.sin(t)
    ok = (px >= 0) & (px < w) & (py >= 0) & (py < h)
    k = (py * w + px)[ok]; dep = dep[ok]; src = src[ok]
    o = np.argsort(dep, kind="stable")
    flat = img.reshape(-1, 3)
    flat[k[o]] = rgb[src[o]]          # painter's order: the nearest sample is written last
    mask[k] = True
    return (np.clip(img, 0, 1) * 255).astype(np.uint8), mask.reshape(h, w), shadow


def compose(layer, ang, scroll):
    rgb, mask, shadow = layer
    img = ground(ang, scroll)
    img[shadow] = [.25, .30, .24]
    img[mask] = rgb[mask] / 255.0
    img = img.reshape(H, SS, PW, SS, 3).mean((1, 3))
    return (np.clip(img, 0, 1) * 255).astype(np.uint8)


def lerp_pose(s, t, loop):
    n = len(s["D"]) - 1
    x = t * s["fps"]
    x = x % n if loop else min(x, n)
    i = min(int(x), n - 1); a = x - i
    D = s["D"][i] * (1 - a) + s["D"][i + 1] * a     # close enough for a preview
    return D, s["P"][i] * (1 - a) + s["P"][i + 1] * a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="*"); ap.add_argument("--out", required=True); ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    sk = Skinner(); ref = rig_cache.load_reference()
    for name in a.clips or motion.CLIPS:
        c = motion.CLIPS[name]
        ours = motion.sample(sk.rig, c)
        sets = [("code-keyed: " + name, ours, c.speed or 0)]
        if name in ref:
            r = ref[name]
            sets.append(("library: " + r["source"], r, measure.natural_speed(sk.rig, r) if c.speed else 0))
        longest = max((len(s["D"]) - 1) / s["fps"] for _, s, _ in sets)
        dur = (c.length if c.length > 3 else 3 * c.length) if c.loop else 3 * (longest + .35)
        path = os.path.join(a.out, name + ".mp4")
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{PW * len(sets)}x{H * 2}",
                               "-r", str(a.fps), "-i", "-", "-threads", "2", "-c:v", "libx264", "-crf", "26", "-pix_fmt", "yuv420p",
                               "-movflags", "+faststart", path], stdin=subprocess.PIPE)
        cache = {}
        for i in range(int(dur * a.fps)):
            t = i / a.fps
            cols = []
            for label, s, v in sets:
                L = (len(s["D"]) - 1) / s["fps"]
                q = round((t % L if c.loop else min(t % (longest + .35), L)) * a.fps) / a.fps
                if (label, q) not in cache:
                    D, P = lerp_pose(s, q, c.loop)
                    cache[label, q] = [figure_layer(sk.figure(D, P, vw)) for vw in ("side", "back")]
                cols.append(np.concatenate([compose(l, VIEWS[vw], v * t) for l, vw in zip(cache[label, q], ("side", "back"))]))
            fr = Image.fromarray(np.concatenate(cols, 1)); d = ImageDraw.Draw(fr)
            for j, (label, _, v) in enumerate(sets):
                d.text((6 + j * PW, 5), label + (f"  {v:.1f} m/s" if v else ""), fill=(20, 20, 30))
            ff.stdin.write(np.asarray(fr).tobytes())
            if i == int(.36 * a.fps):
                fr.save(os.path.join(a.out, name + "_check.png"))
        ff.stdin.close(); ff.wait()
        print(path, os.path.getsize(path) // 1024, "KB")


if __name__ == "__main__":
    main()
