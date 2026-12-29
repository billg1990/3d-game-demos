"""The path of the blade tip in the attacks: a table, and a picture seen from above and from behind.

  python measure.py CLIPS.glb [clip ...] [--plot tip_path.jpg]

Per attack: tip speed, height and direction of the tip over the hit window, whether the edge leads, how far the planted feet
drift, and the wrist angles.  Hit windows come from the .json next to the clip file (else the 15 m/s rule).
Loops, ground speed, sliding feet and pops are measured by ../qa/anim_metrics.py, distances to the armour by clearance.py.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from charlib import measure as charmeasure  # noqa: E402
import clearance  # noqa: E402
import preview  # noqa: E402

INK, GRID, PALE, HOT, BODY = (40, 42, 46), (214, 214, 208), (150, 156, 166), (208, 62, 38), (120, 128, 140)


def window(path, name, speed, fps):
    side = Path(path).with_suffix(".json")
    if side.exists():
        data = json.loads(side.read_text())
        row = data.get("clips", data).get(name, {})
        if "hit_start_s" in row:
            return row["hit_start_s"], row["hit_end_s"]
    hot = np.nonzero(speed > 15)[0]
    return hot[0] / fps, hot[-1] / fps


def foot_drift(rig, clip):
    """Largest horizontal travel of a ball of the foot while it is down (cm), left and right, stretch by stretch."""
    p = charmeasure.foot_points(rig, clip)[:, :, 1]
    out = []
    for s in range(2):
        worst, start = 0.0, None
        for i in range(len(clip)):
            if p[i, s, 1] < .012:
                start = i if start is None else start
                worst = max(worst, float(np.linalg.norm(p[i, s, [0, 2]] - p[start, s, [0, 2]])))
            else:
                start = None
        out.append(100 * worst)
    return out


def row(path, rig, clip):
    speed, tip, edge = charmeasure.swing(rig, clip)
    a, b = window(path, clip.name, speed, clip.fps)
    hit = slice(int(round(a * clip.fps)), int(round(b * clip.fps)) + 1)
    turn = np.degrees(np.unwrap(np.arctan2(tip[hit, 0], tip[hit, 2])))
    _, rot = rig.fk(clip.q, clip.t)
    twist, ext, ulnar = clearance.arm_angles(rig, rot)
    drift = foot_drift(rig, clip)
    print(f"{clip.name:<10} {clip.length:.2f} s  hit {a:.3f}-{b:.3f} s: tip {speed[hit].min():.0f}..{speed.max():.0f} m/s, height "
          f"{tip[hit, 1].min():.2f}..{tip[hit, 1].max():.2f} m, sweeps {abs(turn[-1] - turn[0]):.0f} deg to the "
          f"{'left' if turn[-1] > turn[0] else 'right'}, reach {np.hypot(tip[hit, 0], tip[hit, 2]).max():.2f} m, edge leads {edge[hit].min():+.2f}..{edge[hit].max():+.2f}; "
          f"feet drift L {drift[0]:.1f} R {drift[1]:.1f} cm; twist {twist.min():.0f}..{twist.max():.0f}, wrist {ext.min():.0f}..{ext.max():.0f} / {ulnar.min():.0f}..{ulnar.max():.0f}")
    return tip, hit


def plot(items, out, size=430):
    """One column per clip: the tip from above (camera at the bottom) and from behind."""
    font = ImageFont.load_default(size=13)
    img = Image.new("RGB", (size * len(items), size * 2), (250, 250, 247))
    d = ImageDraw.Draw(img)
    for k, (rig, clip, tip, hit) in enumerate(items):
        pos, _ = rig.fk(clip.q, clip.t)
        grip = pos[:, rig.index["weapon_r"]]
        for r, (title, u, v, cy) in enumerate((("from above (camera below)", 0, 2, .56), ("from behind", 0, 1, .87))):
            zoom = size / 3.9
            def at(p):   # the character's left is +X and lies on the left of a camera behind it
                return (k * size + size / 2 - p[u] * zoom, r * size + size * cy - p[v] * zoom)
            for m in range(-2, 3):
                x = k * size + size / 2 + m * zoom
                d.line([(x, r * size + 24), (x, (r + 1) * size - 4)], fill=GRID)
                y = r * size + size * cy - m * zoom
                if r * size + 24 < y < (r + 1) * size:
                    d.line([(k * size + 4, y), ((k + 1) * size - 4, y)], fill=GRID)
            joints = ("DEF-head", "DEF-upper_arm.L", "DEF-upper_arm.R", "DEF-foot.L", "DEF-foot.R")
            mid = (hit.start + hit.stop) // 2
            for j in joints:
                x, y = at(pos[mid, rig.index[j]])
                w = 12 if j == "DEF-head" else 7
                d.ellipse([x - w, y - w, x + w, y + w], outline=BODY, width=2)
            for i in range(0, len(clip)):
                inside = hit.start <= i < hit.stop
                d.line([at(grip[i]), at(tip[i])], fill=(236, 178, 166) if inside else (226, 228, 228), width=2)
            for i in range(len(clip) - 1):
                inside = hit.start <= i < hit.stop - 1
                d.line([at(tip[i]), at(tip[i + 1])], fill=HOT if inside else PALE, width=4 if inside else 2)
            for i in range(0, len(clip), 1):
                x, y = at(tip[i])
                d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=HOT if hit.start <= i < hit.stop else PALE)
                if i in (0, hit.start, hit.stop - 1, len(clip) - 1):
                    d.text((x + 5, y - 6), f"{i / clip.fps:.2f} s", fill=INK, font=font)
            d.text((k * size + 8, r * size + 5), f"{clip.name}, {title}; grid 1 m; red = hit window", fill=INK, font=font)
    img.save(out, quality=88)
    print(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb", type=Path)
    ap.add_argument("clips", nargs="*")
    ap.add_argument("--plot", type=Path)
    a = ap.parse_args()
    rig, clips = preview.load_clips(a.glb)
    items = [(rig, clips[n], *row(a.glb, rig, clips[n])) for n in (a.clips or [n for n in clips if n.startswith("attack")])]
    if a.plot:
        plot(items, a.plot)


if __name__ == "__main__":
    main()
