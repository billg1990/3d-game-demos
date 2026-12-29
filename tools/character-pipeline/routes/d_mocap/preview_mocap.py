"""Contact sheets: one gait or attack from several clip files on the same mesh, one row per source.

    python preview_mocap.py --mesh knight.glb --clip run --view side --out sheet.jpg \\
        "mocap=clips_mocap.glb" "library=clips_ual.glb" [--sword sword.glb] [-n 7] [--loop]

Blender Cycles, 6 samples + denoiser, 2 threads.  In loops the first picture is the LAST frame.
"""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from assemble_character import assemble  # noqa: E402
from charlib import render  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("sources", nargs="+", help="label=clips.glb")
    p.add_argument("--mesh", type=Path, required=True)
    p.add_argument("--clip", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--sword", type=Path)
    p.add_argument("--view", default="side")
    p.add_argument("-n", type=int, default=7)
    p.add_argument("--loop", action="store_true")
    args = p.parse_args()
    pics, labels = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for k, source in enumerate(args.sources):
            label, clips = source.split("=", 1)
            glb = Path(tmp) / f"{k}.glb"
            assemble(args.mesh, [clips], glb, only=[args.clip], log=lambda *_: None)
            stage = render.Stage(glb, args.sword, (200, 270), 6)
            stage.scene.cycles.use_denoising = True
            first, last = stage.play(args.clip)
            fps = stage.scene.render.fps
            at = [first + (last - first) * i / (args.n - 1) for i in range(args.n - args.loop)]
            stage.aim(render.VIEWS[args.view], (0, 0, 1.0), 2.5)
            for i, frame in enumerate(([last] if args.loop else []) + at):
                stage.set_frame(frame)
                pics.append(stage.shot(Path(tmp) / "f.png"))
                head = "END " if args.loop and i == 0 else ""
                labels.append((f"{label}: " if i == 0 else "") + f"{head}{(frame - first) / fps:.2f}s")
    title = f"{args.clip}, {args.view} view, one row per source"
    render.tile(pics, labels, args.out, columns=args.n, title=title)


if __name__ == "__main__":
    main()
