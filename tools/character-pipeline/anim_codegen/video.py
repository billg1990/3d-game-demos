"""Small MP4s for people: one character seen by the game camera (close up) or any other view of preview.py.  Needs ffmpeg.

  python video.py CHARACTER.glb SCENE --clips CLIPS.glb --out x.mp4 [--view gamezoom] [--size 480x480]

SCENE: clips in order, comma separated, each with an optional duration:  idle:1.5,walk:2,run:2,attack_1:0.6,attack_2
Loops run for their duration at their own speed; neighbours are cross-faded over 0.12 s, gaits keep their phase.
The floor scrolls at the ground speed of the .json next to CLIPS.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from charlib import gltf_io as g  # noqa: E402
import preview  # noqa: E402

GAITS, FADE, FPS = ("walk", "run", "sprint"), .12, 30


def frames(clips, speeds, scene):
    """(q, t, metres walked) per video frame."""
    q, t, way = [], [], 0.0
    last, phase, travel = None, 0.0, []
    for name, seconds in scene:
        clip = clips[name]
        start = phase * clip.length if name in GAITS and last in GAITS else 0.0
        tail = (q[-1], t[-1]) if q else None
        for i in range(int(round(seconds * FPS))):
            at = start + i / FPS
            a, b = preview.at_time(clip, at % clip.length if clip.loop else at)
            w = min(1.0, i / FPS / FADE)
            if tail and w < 1:
                a, b = g.qslerp(tail[0], a, np.full(len(a), w)), tail[1] + (b - tail[1]) * w
            way += w * speeds.get(name, 0) / FPS
            q.append(a), t.append(b), travel.append(way)
        phase, last = ((start + seconds) / clip.length) % 1, name
    return np.array(q), np.array(t), travel


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("character")
    ap.add_argument("scene")
    ap.add_argument("--clips", type=Path, required=True)
    ap.add_argument("--view", default="gamezoom")
    ap.add_argument("--size", type=lambda s: tuple(int(x) for x in s.split("x")), default=(480, 480))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rig, clips = preview.load_clips(a.clips)
    rows = json.loads(a.clips.with_suffix(".json").read_text())
    speeds = {n: r.get("ground_speed_mps", 0) for n, r in rows.get("clips", rows).items()}
    scene = [(n, float(s) if s else clips[n].length) for n, _, s in (p.partition(":") for p in a.scene.split(","))]
    q, t, way = frames(clips, speeds, scene)
    figure = preview.Figure(a.character)
    pos, rot = figure.pose(rig, g.Clip("film", FPS, q, t, rig.names))
    pipe = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % a.size, "-r", str(FPS),
                             "-i", "-", "-threads", "2", "-pix_fmt", "yuv420p", "-crf", "27", "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
    for p, r, w in zip(pos, rot, way):
        pipe.stdin.write(preview.picture(figure.scene(p, r), a.view, a.size, scroll=w).tobytes())
    pipe.stdin.close()
    if pipe.wait():
        raise SystemExit("ffmpeg failed")
    print(a.out, f"{len(pos) / FPS:.1f} s, {Path(a.out).stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
