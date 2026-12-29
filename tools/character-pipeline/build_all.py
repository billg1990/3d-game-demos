"""Rebuild everything the character pipeline ships today, offline, in a few seconds.

    python build_all.py              # sword.glb, both clip libraries, placeholder warrior.glb
    python build_all.py --verify     # build into a temp folder and compare with the files on disk
    python build_all.py --mesh X.glb # assemble another mesh instead of the mannequin
Previews are separate because they take minutes: sword/render_previews.py, clips_ual/render_previews.py.
"""

import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / "demos/02-action-rpg/assets/character"
CLIPS, CLIPS2 = HERE / "clips_ual/clips_ual.glb", HERE / "clips_ual/clips_ual2.glb"

# the libraries' `sprint` (legs jump between single frames) and `roll` (the sword cuts the ground) stay out of the game file
SHIP = "idle,walk,run,jump_start,fall,land,attack_1,attack_2,sword_idle"


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--mesh", type=Path, default=HERE / "data/ual_subset.glb")
    p.add_argument("--clips", type=Path, action="append", default=[], help="extra clip libraries (later ones win)")
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    shipped = [ASSETS / "sword.glb", CLIPS, CLIPS2, ASSETS / "warrior.glb"]
    with tempfile.TemporaryDirectory() as tmp:
        sword, clips, _, warrior = built = [Path(tmp) / f.name for f in shipped] if a.verify else shipped
        run(HERE / "sword/build_sword.py", sword)
        run(HERE / "clips_ual/build_clips.py", clips.parent)
        extra = [x for c in a.clips for x in ("--clips", c)]
        run(HERE / "assemble_character.py", "--mesh", a.mesh, "--clips", clips, *extra, "--only", SHIP, "--out", warrior)
        bad = 0
        for new, old in zip(built, shipped):
            digest = hashlib.sha256(new.read_bytes()).hexdigest()
            state = ""
            if a.verify:
                same = old.exists() and old.read_bytes() == new.read_bytes()
                bad += not same
                state = "identical" if same else "DIFFERENT"
            print(f"{digest}  {old.relative_to(HERE.parents[1])}  {state}")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
