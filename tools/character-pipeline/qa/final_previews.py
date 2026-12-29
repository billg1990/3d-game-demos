#!/opt/venvs/asset-pipeline/bin/python
"""The pictures in previews/final/: every shipped character in the engine, from the game camera and side by side.

    qa/final_previews.py WORKDIR [--out ../previews/final]

Runs run_godot_check.py on every character of characters.py that has no finished check in WORKDIR yet (one to four minutes each), then
cuts its pictures into one strip per character, copies the default's contact sheets and draws the line-up of all five.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from characters import CHARACTERS  # noqa: E402

ASSETS = HERE.parents[2] / "demos/02-action-rpg/assets/character"
DEFAULT = "warrior.glb"
# (picture of run_godot_check.py, caption); a character without the clip gets an empty tile
STRIP = (("idle_game", "idle"), ("walk_1_game", "walk"), ("run_1_game", "run"), ("sprint_1_game", "sprint"),
         ("attack_1_wind_up_game", "attack: wind-up"), ("attack_2_hit_game", "attack: hit"), ("attack_3_follow_through_game", "attack: follow-through"))
TILE = (330, 400)
CROP = (264, 110, 760, 625)   # of the 1024 x 640 game-camera picture


def font(size):
    for name in ("DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def save(image, path, limit=390_000):
    quality = 90
    while True:
        image.save(path, quality=quality, optimize=True)
        if path.stat().st_size < limit or quality < 50:
            print(f"{path.name}: {image.width} x {image.height}, {path.stat().st_size // 1000} KB")
            return
        quality -= 5


def sword_of(spec):
    return ASSETS / spec.get("sword_file", "sword.glb")


def check(file, spec, folder):
    """Engine check with pictures, unless WORKDIR has it already."""
    if not (folder / "summary.json").exists():
        sheets = [] if file == DEFAULT else ["--no-sheets"]
        subprocess.run([sys.executable, HERE / "run_godot_check.py", ASSETS / file, "--sword", sword_of(spec), "--out", folder,
                        "--threads", "2", "--timeout", "2400", *sheets], check=False)


def strip(spec, folder, out):
    moments = json.loads((folder / "summary.json").read_text())["attack"]["pictures_at_s"]
    seconds = dict(zip([p for p, _ in STRIP[4:]], moments.values()))
    sheet = Image.new("RGB", (TILE[0] * len(STRIP), TILE[1] + 50), "white")
    draw = ImageDraw.Draw(sheet)
    draw.text((8, 4), spec["display_name"], fill="black", font=font(17))
    for i, (picture, caption) in enumerate(STRIP):
        x = i * TILE[0]
        if (folder / f"{picture}.png").exists():
            sheet.paste(Image.open(folder / f"{picture}.png").convert("RGB").crop(CROP).resize(TILE, Image.LANCZOS), (x, 26))
        else:
            caption += " (none)"
        if picture in seconds:
            caption += f", {seconds[picture]:.2f} s"
        draw.text((x + 8, TILE[1] + 28), caption, fill="black", font=font(15))
    save(sheet, out)


def lineup(out, timeout=1800):
    work = Path(tempfile.mkdtemp(prefix="character-lineup-"))
    try:
        project = work / "project"
        shutil.copytree(HERE / "godot_check", project)
        listed = []
        for i, (file, spec) in enumerate(CHARACTERS.items()):
            shutil.copy(ASSETS / file, project / f"{i}.glb")
            shutil.copy(sword_of(spec), project / f"s{i}.glb")
            listed.append({"glb": f"{i}.glb", "sword": f"s{i}.glb"})
        (project / "lineup.json").write_text(json.dumps({"characters": listed}))
        godot = shutil.which("godot") or "/usr/local/bin/godot"
        env = {**os.environ, "LP_NUM_THREADS": "2"}
        for command in ([godot, "--headless", "--path", project, "--import"],
                        ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24", godot, "--path", project, "--rendering-method", "forward_plus",
                         "--audio-driver", "Dummy", "--fixed-fps", "60", "--script", "res://lineup.gd"]):
            done = subprocess.run(list(map(str, command)), env=env, timeout=timeout, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            bad = [line for line in done.stdout.splitlines() if "ERROR" in line]
            if done.returncode or bad:
                raise SystemExit("\n".join(bad) or done.stdout)
        views = [Image.open(project / f"lineup_{v}.png").convert("RGB") for v in ("front", "back")]
        sheet = Image.new("RGB", (views[0].width, 2 * (views[0].height + 26)), "white")
        draw = ImageDraw.Draw(sheet)
        for k, view in enumerate(views):
            top = k * (view.height + 26)
            sheet.paste(view, (0, top))
            for i, spec in enumerate(CHARACTERS.values()):
                draw.text((view.width * (.5 + .1835 * (i - 2)), top + view.height + 4), spec["display_name"].split(" (")[0],
                          fill="black", font=font(16), anchor="ma")
        save(sheet, out)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("work", type=Path)
    parser.add_argument("--out", type=Path, default=HERE.parent / "previews/final")
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    for file, spec in CHARACTERS.items():
        folder = options.work / Path(file).stem
        check(file, spec, folder)
        strip(spec, folder, options.out / f"game_{Path(file).stem}.jpg")
    lineup(options.out / "lineup.jpg")
    for sheet in sorted((options.work / Path(DEFAULT).stem).glob("sheet_*.jpg")):
        save(Image.open(sheet), options.out / f"default_{sheet.name}")


if __name__ == "__main__":
    main()
