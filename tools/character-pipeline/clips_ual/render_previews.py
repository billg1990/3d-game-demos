"""Contact sheets for every clip in clips_ual.glb, played on the UAL mannequin with the sword.

    python render_previews.py                # all sheets into previews/clips_ual/
    python render_previews.py run attack_1   # only these;  `blends` = cross-fades into attack_1
    python render_previews.py movie:run      # also a small MP4 for people
    python render_previews.py --ual2         # the attacks of clips_ual2.glb
"""

import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from charlib import gltf_io as g, motion, render, rigdef  # noqa: E402

UAL2 = "--ual2" in sys.argv
LIBRARY = HERE / ("clips_ual2.glb" if UAL2 else "clips_ual.glb")
PREFIX = "ual2_" if UAL2 else ""
SWORD = HERE.parents[2] / "demos/02-action-rpg/assets/character/sword.glb"
OUT = HERE.parent / "previews/clips_ual"
# clip -> (frames per row, loop, views)
SHEETS = {
    "idle": (5, True, ("threequarter", "right")),
    "walk": (8, True, ("threequarter", "right", "back")),
    "run": (8, True, ("threequarter", "right", "back")),
    "jump_start": (10, False, ("right",)),
    "fall": (5, True, ("threequarter", "right")),
    "land": (10, False, ("right",)),
    "attack_1": (11, False, ("right_threequarter", "right", "back")),
    "attack_2": (11, False, ("right_threequarter", "right", "back")),
    "sprint": (8, True, ("threequarter", "right")),
    "sword_idle": (5, True, ("threequarter", "right")),
    "roll": (10, False, ("right",)),
}


def with_mannequin(extra=()):
    """Temporary file: mannequin + all clips of the library (+ test clips)."""
    from assemble_character import assemble

    path = Path(tempfile.mkdtemp()) / "preview.glb"
    assemble(rigdef.RIG_FILE, [LIBRARY], path, log=lambda *_: None)
    if extra:
        model = g.Gltf.load(path)
        for clip in extra:
            g.write_clip(model, clip)
        model.save(path)
    return path


def crossfades(fade=0.1, shown=0.3):
    """What an engine draws when attack_1 starts from idle or mid-run with a linear 0.1 s fade."""
    lib = g.Gltf.load(LIBRARY)
    rig = g.Rig.from_gltf(lib)
    attack = g.read_clip(lib, "attack_1", rig)
    at = np.arange(int(shown * 30) + 1) / 30
    out = []
    for base, start in (("idle", 0.0), ("run", 0.2), ("run", 0.667)):
        clip = g.read_clip(lib, base, rig)
        q, t = motion.mix(rig, motion.sample(clip, at + start, period=clip.length), motion.sample(attack, at),
                          np.clip(at / fade, 0, 1), feet=False)
        out.append(g.Clip(f"{base}@{start:.2f}s to attack_1", 30, g.qcontinuous(q), t, clip.bones))
    return out


def main():
    wanted = [a for a in sys.argv[1:] if a != "--ual2"]
    if not wanted:
        wanted = ["attack_1", "attack_2", "blends"] if UAL2 else [*(n for n in SHEETS if n != "attack_2"), "blends"]
    fades = crossfades() if "blends" in wanted else []
    stage = render.Stage(with_mannequin(fades), SWORD, (200, 290), 10)
    for name in wanted:
        if name == "blends":
            rows = [render.render_contact_sheet(None, c.name, OUT / f"_{i}.png", 10, views=("right_threequarter",),
                                                stage=stage, note="linear 0.10 s cross-fade") for i, c in enumerate(fades)]
            pics = [render.Image.open(r).convert("RGB") for r in rows]
            sheet = render.Image.new("RGB", (pics[0].width, sum(p.height for p in pics)))
            y = 0
            for p in pics:
                sheet.paste(p, (0, y))
                y += p.height
            sheet.save(OUT / f"{PREFIX}blends_into_attack.jpg", quality=86)
            for r in rows:
                r.unlink()
        elif name.startswith("movie:"):
            clip = name.split(":")[1]
            view = "right_threequarter" if clip.startswith("attack") else "threequarter"
            stage.scene.render.resolution_x = 240
            render.render_movie(None, clip, OUT / f"{PREFIX}{clip}.mp4", view=view, stage=stage,
                                repeat=1 if len(wanted) > 30 else 3)
            stage.scene.render.resolution_x = 200
        else:
            n, loop, views = SHEETS[name]
            render.render_contact_sheet(None, name, OUT / f"{PREFIX}{name}.jpg", n, views=views, loop=loop, stage=stage)
        print("done", name, flush=True)


if __name__ == "__main__":
    main()
