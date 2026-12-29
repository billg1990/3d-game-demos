#!/opt/venvs/asset-pipeline/bin/python
"""Loads a character .glb in the real Godot 4.8: import, playback, blending, sword, pictures.

    tools/character-pipeline/qa/run_godot_check.py warrior.glb --sword sword.glb --out <dir>
    tools/character-pipeline/qa/run_godot_check.py Knight.glb --map idle=Idle,walk=Walking_A,run=Running_A --out <dir>

Copies godot_check/ and the models to a temp directory outside the repository, so no .godot/ or .import
files appear in the repo. Writes pictures, contact sheets, logs and summary.json to --out.
Exit code 1 when any stage fails. --no-render skips the pictures (then no display is needed).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

import glblib
from glblib import HERE, Glb, Report, names

LOOPS = ["idle", "walk", "run", "fall", "sprint", "sword_idle"]
BAD_LINE = re.compile(r"\b(ERROR|WARNING|SCRIPT ERROR|USER ERROR|Failed|failed|CHECK FAIL)\b")
# Lines that say nothing about the asset.
MOVED_MM = (20, 100)   # bone position in Godot against the file: warn, fail (README, "Godot changes the clips")
HARMLESS = [re.compile(p) for p in (
    r"WARNING: .*(lavapipe|llvmpipe|conformant)", r"Blender.*not (found|configured)", r"ALSA lib",
    r"vkCreateXcb|VK_KHR_present_wait")]
ENGINE_ROOT = "/usr/local/bin/godot"


def run(command, log, timeout, env=None):
    """Runs a command, saves its output and returns (exit code, output, seconds)."""
    began = time.time()
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, env=env)
        code, text = done.returncode, done.stdout.decode(errors="replace")
    except subprocess.TimeoutExpired as error:
        code, text = -1, (error.stdout or b"").decode(errors="replace") + f"\nERROR: timed out after {timeout} s"
    log.write_text(text)
    return code, text, time.time() - began


def suspicious(text):
    """(error lines, warning lines) of an engine log, without the known harmless ones."""
    lines = [l.strip() for l in text.splitlines() if BAD_LINE.search(l) and not any(p.search(l) for p in HARMLESS)]
    warnings = [l for l in lines if l.startswith("WARNING")]
    return [l for l in lines if l not in warnings], warnings


def report_log(report, stage, text):
    errors, warnings = suspicious(text)
    for line in errors[:12]:
        report.add("FAIL", stage, "engine log", line)
    for line in warnings[:12]:
        report.add("WARN", stage, "engine log", line)
    if not errors and not warnings:
        report.add("PASS", stage, "engine log", "no errors or warnings")


def prepare(options, project, report):
    """Copies the template and the models; clip renames are done in the copied file."""
    shutil.copytree(HERE / "godot_check", project, ignore=shutil.ignore_patterns(".godot", "*.import", "*.uid"))
    glb = Glb(options.glb)
    if options.map or not glb.is_binary:
        taken = [new for new, old in options.map.items() if new != old and new in glb.clips and new not in options.map.values()]
        if taken:
            raise SystemExit(f"--map: the file already has {names(taken)}; two clips of one name would show the old one")
        for new, old in options.map.items():
            found = [a for a in glb.doc["animations"] if a.get("name") == old]
            if not found:
                raise SystemExit(f"--map {new}={old}: no such clip; the file has {names(glb.clips, 100)}")
            found[0]["name"] = new
        glb.write(project / "character.glb")
    else:
        shutil.copy(options.glb, project / "character.glb")
    if options.sword:
        shutil.copy(options.sword, project / "sword.glb")
    settings = Path(options.import_settings or f"{options.glb}.import")
    if settings.is_file():
        # Only the settings: the rest of an .import file (uid, paths) belongs to the project it came from.
        params = settings.read_text().split("[params]", 1)[-1]
        (project / "character.glb.import").write_text(
            '[remap]\n\nimporter="scene"\nimporter_version=1\ntype="PackedScene"\n\n[deps]\n\n'
            'source_file="res://character.glb"\n\n[params]' + params)
        report.add("INFO", "import", "settings", f"taken from {settings}")
    return Glb(project / "character.glb")


def check_playback(glb, logic, report, options):
    """Compares Godot's bone positions with numpy and judges steps and blends."""
    report.add("INFO", "scene", "skeleton", f"{logic['skeleton_path']}, {len(logic['bones'])} bones; player at {logic['player_path']}")
    for m in logic["materials"]:
        if "metallic" not in m:
            report.add("WARN", "scene", "material", f"{m['mesh']}: {m['name']}")
    index = [glb.index.get(b) for b in logic["bones"]]
    if None in index:
        renamed = [b for b, i in zip(logic["bones"], index) if i is None]
        report.add("WARN", "playback", "bone names", f"Godot renamed {names(renamed)}")
    keep = [k for k, i in enumerate(index) if i is not None]
    for name, clip in logic["clips"].items():
        if "positions" not in clip:
            continue
        source = glb.clips[name]
        ours = source.world(clip["times"])[:, [index[k] for k in keep]][..., :3, 3]
        gap = 1000 * np.linalg.norm(np.array(clip["positions"])[:, keep] - ours, axis=2)
        i, k = np.unravel_index(int(gap.argmax()), gap.shape)
        step = clip["largest_step"]
        loop = {0: "no loop", 1: "loops", 2: "ping-pong"}[int(clip["imported_loop_mode"])]
        tracks = clip["tracks"]
        fps = source.frame_times()[1]
        why = f": keyed at {fps:.0f} fps, Godot resamples to 30 by default" if fps and abs(fps - 30) > 0.5 else ""
        report.add("PASS" if gap.max() < MOVED_MM[0] else "WARN" if gap.max() < MOVED_MM[1] else "FAIL", "playback", name,
                   f"{clip['length']:.3f} s, imported with '{loop}', tracks R {tracks['rotation']:.0f} T {tracks['position']:.0f} S {tracks['scale']:.0f}; "
                   f"differs from the file by at most {gap.max():.1f} mm ({logic['bones'][keep[k]]}){why if gap.max() >= MOVED_MM[0] else ''}; "
                   f"largest 1/60 s step {step['cm']:.1f} cm ({step['bone']} at {step['time']:.2f} s)")
        if abs(clip["length"] - source.length) > 0.002:
            report.add("WARN", "playback", f"{name} length", f"{source.length:.3f} s in the file, {clip['length']:.3f} s in Godot")
    for kind in ("cross_fades", "animation_tree"):
        area = kind.replace("_", " ")
        if kind not in logic:
            report.add("WARN", "blending", area, f"skipped: needs the clips {', '.join(options.chain)}")
            continue
        steps, jumpy = logic[kind], []
        for blend, step in steps.items():
            # A blend covers the distance between two poses in 0.15 s; more than 25 cm in 1/60 s beyond the clips' own
            # fastest step means that the pose jumps instead of blending.
            own = max(logic["clips"][c]["largest_step"]["cm"] for c in blend.split(" to "))
            if step["cm"] > own + 25:
                jumpy.append(blend)
        report.check(not jumpy, "blending", area, "largest 1/60 s step: " + ", ".join(
            f"{k} {v['cm']:.0f} cm ({v['bone']})" for k, v in steps.items()) + (f"; pose jumps in {names(jumpy)}" if jumpy else ""))


def attack_moments(logic, options):
    """{wind_up, hit, follow_through} in seconds, from the speed of the blade tip (or the given --hit-time)."""
    length = logic["clips"].get(options.attack, {}).get("length", 1.0)
    path = np.array(logic["sword"].get("tip_path", []))
    if len(path) < 10:
        hit = options.hit_time or length * 0.4
        return {"wind_up": hit * 0.5, "hit": hit, "follow_through": min(hit * 1.5, length)}, None
    middle = (path[1:, 0] + path[:-1, 0]) / 2
    speed = np.linalg.norm(np.diff(path[:, 1:], axis=0), axis=1) / np.diff(path[:, 0])
    peak = int(speed.argmax())
    hit = options.hit_time if options.hit_time is not None else float(middle[peak])
    fast = speed > 0.25 * speed[peak]
    start = peak
    while start > 0 and fast[start - 1]:
        start -= 1
    end = peak
    while end < len(fast) - 1 and fast[end + 1]:
        end += 1
    at = path[int(np.abs(path[:, 0] - hit).argmin())]
    facts = {"tip_peak_speed_m_s": float(speed[peak]), "tip_fast_from_s": float(middle[start]), "tip_fast_to_s": float(middle[end]),
             "hit_time_s": hit, "tip_at_hit": [float(v) for v in at[1:]]}
    return {"wind_up": max(0.0, float(middle[start]) - 0.02), "hit": hit,
            "follow_through": min(length, float(middle[end]) + 0.03)}, facts


def shot_list(logic, options, moments):
    """The single pictures and the contact-sheet frames."""
    clips = [c for c in options.clips if c in logic["clips"]]
    length = {c: logic["clips"][c]["length"] for c in clips}
    shots = []

    def add(file, clip, at, camera, size=(640, 800), **extra):
        shots.append({"file": file + ".png", "clip": clip, "time": at, "camera": camera, "width": size[0], "height": size[1], **extra})

    wide = (1024, 640)
    add("empty_front", "", 0, "front", empty=True)
    for camera in ("front", "back", "three_quarter"):
        add(f"rest_{camera}", "", 0, camera, (800, 800), post=camera == "front")
    add("rest_game", "", 0, "game", wide)
    if "idle" in length:
        for camera in ("front", "back", "three_quarter", "face"):
            add(f"idle_{camera}", "idle", 0, camera)
        add("idle_game", "idle", 0, "game", wide, post=True)
    for clip in ("walk", "run", "sprint"):
        if clip in length:
            for k, part in enumerate((0.0, 0.25)):
                add(f"{clip}_{k + 1}_three_quarter", clip, length[clip] * part, "three_quarter")
                add(f"{clip}_{k + 1}_game", clip, length[clip] * part, "game", wide)
    if "fall" in length:
        add("fall_three_quarter", "fall", length["fall"] / 2, "three_quarter")
        add("fall_game", "fall", length["fall"] / 2, "game", wide)
    if options.attack in length:
        for k, (moment, at) in enumerate(moments.items()):
            add(f"attack_{k + 1}_{moment}", options.attack, at, "wide_front", (800, 800))
            add(f"attack_{k + 1}_{moment}_game", options.attack, at, "game", wide)
    if options.sheets:
        for clip in clips:
            camera = "side" if clip in ("walk", "run", "sprint", "jump_start", "land") else (
                "wide_front" if clip.startswith("attack") else "three_quarter")
            for i in range(options.frames):
                add(f"sheet_{clip}_{i:02d}", clip, length[clip] * i / (options.frames - 1), camera, (360, 450))
    return shots


def contact_sheets(project, out, shots):
    """One picture per clip with all its frames in order and the time under each."""
    from PIL import Image, ImageDraw
    written = []
    for clip in dict.fromkeys(s["clip"] for s in shots if s["file"].startswith("sheet_")):
        frames = [s for s in shots if s["file"].startswith("sheet_") and s["clip"] == clip]
        width, height = frames[0]["width"], frames[0]["height"]
        columns = (len(frames) + 1) // 2
        sheet = Image.new("RGB", (columns * width, 2 * (height + 18)), "white")
        draw = ImageDraw.Draw(sheet)
        for i, shot in enumerate(frames):
            x, y = i % columns * width, i // columns * (height + 18)
            sheet.paste(Image.open(project / shot["file"]).convert("RGB"), (x, y))
            draw.text((x + 6, y + height + 3), f"{clip}  {shot['time']:.2f} s", fill="black")
        path = out / f"sheet_{clip}.jpg"
        sheet.save(path, quality=85)
        written.append(path.name)
    return written


def look_at_front(project, report, out):
    """Rough exposure check: how bright are the pixels that the character covers in the front view?"""
    from PIL import Image
    if not (project / "idle_front.png").exists():
        return
    seen = np.asarray(Image.open(project / "idle_front.png").convert("RGB"), float)
    empty = np.asarray(Image.open(project / "empty_front.png").convert("RGB"), float)
    mask = np.abs(seen - empty).max(2) > 10
    mask[int(len(mask) * 0.88):] = False    # leave out the ground, where only the shadow differs
    light = seen[mask] @ [0.2126, 0.7152, 0.0722]
    if len(light) < 2000:
        report.add("FAIL", "pictures", "character visible", f"only {len(light)} pixels differ from the empty scene")
        return
    dark, bright = float((light < 20).mean()), float((light > 245).mean())
    out["exposure"] = {"pixels": int(len(light)), "mean": float(light.mean()), "near_black": dark, "near_white": bright}
    report.check(dark < 0.25 and bright < 0.1, "pictures", "exposure",
                 f"character pixels: mean {light.mean():.0f}/255, {dark:.0%} near black, {bright:.0%} near white", "WARN")


def render(project, out, renderer, shots, report, summary, options):
    env = {**os.environ, "LP_NUM_THREADS": str(options.threads)}
    code, text, seconds = run(["xvfb-run", "-a", "-s", "-screen 0 1280x800x24", options.godot, "--path", str(project),
                               "--rendering-method", renderer, "--audio-driver", "Dummy", "--fixed-fps", "60",
                               "--script", "res://render_check.gd"], out / f"render_{renderer}.log", options.timeout, env)
    missing = [s["file"] for s in shots if not (project / s["file"]).exists()]
    used = re.search(r"renderer: (.*)", text)
    good = code == 0 and not missing
    summary["render"][renderer] = {"ok": good, "seconds": round(seconds, 1), "pictures": len(shots) - len(missing),
                                   "device": used.group(1) if used else None}
    report.check(good, "pictures", renderer, f"{len(shots) - len(missing)} of {len(shots)} pictures in {seconds:.0f} s, "
                 f"{used.group(1) if used else 'renderer did not start'}")
    report_log(report, "pictures", text)
    return good


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("glb")
    parser.add_argument("--sword")
    parser.add_argument("--out", required=True, type=Path, help="directory for pictures, logs and summary.json")
    parser.add_argument("--map", type=glblib.parse_pairs, default={}, metavar="NEW=OLD,...")
    parser.add_argument("--clips", type=lambda t: t.split(","), help="clips to play and draw (default: all contract clips present)")
    parser.add_argument("--attack", default="attack_1", help="clip used for the sword path")
    parser.add_argument("--hit-time", type=float, help="seconds; default: when the blade tip is fastest")
    parser.add_argument("--renderer", choices=["forward_plus", "mobile", "both"], default="forward_plus")
    parser.add_argument("--import-settings", metavar="FILE.import",
                        help="use the settings of this Godot .import file (default: the one next to the .glb, if any)")
    parser.add_argument("--no-render", dest="render", action="store_false")
    parser.add_argument("--no-sheets", dest="sheets", action="store_false")
    parser.add_argument("--frames", type=int, default=8, help="frames per contact sheet")
    parser.add_argument("--zoom", type=float, default=1.0, help="move the cameras out (2) or in (0.5) for unusual sizes")
    parser.add_argument("--threads", type=int, default=2, help="software renderer threads")
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--keep", action="store_true", help="keep the temp project")
    parser.add_argument("--godot", default=shutil.which("godot") or ENGINE_ROOT)
    options = parser.parse_args()
    out = options.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="character-check-"))
    project = work / "project"
    report, summary = Report(), {"file": str(options.glb), "render": {}}
    began = time.time()
    try:
        check(options, project, out, report, summary)
    finally:
        if options.keep:
            print("project kept at", project)
        else:
            shutil.rmtree(work, ignore_errors=True)
    summary.update({"ok": not report.count("FAIL"), "seconds": round(time.time() - began, 1), "checks": report.rows})
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(options.glb)
    print(report.table())
    print("RESULT:", "FAIL" if report.count("FAIL") else "PASS", "-", report.summary(), f"- {summary['seconds']} s, output in {out}")
    return 1 if report.count("FAIL") else 0


def check(options, project, out, report, summary):
    try:
        glb = prepare(options, project, report)
    except glblib.GlbError as error:
        report.add("FAIL", "import", "read the file", error)
        return
    known = glblib.REQUIRED_CLIPS + glblib.OPTIONAL_CLIPS + glblib.LOOPING_CLIPS
    options.clips = options.clips or [c for c in dict.fromkeys(known) if c in glb.clips] or list(glb.clips)[:8]
    options.chain = ["idle", "run", options.attack, "idle"]
    absent = [c for c in glblib.REQUIRED_CLIPS if c not in glb.clips]
    if absent:
        report.add("WARN", "import", "contract clips", f"missing {names(absent)} (validate_character.py fails on this)")
    played = list(dict.fromkeys(options.clips + [c for c in options.chain if c in glb.clips]))
    config = {"clips": played, "loops": LOOPS, "attack": options.attack, "chain": options.chain, "shots": [], "zoom": options.zoom}
    (project / "config.json").write_text(json.dumps(config))

    code, text, seconds = run([options.godot, "--headless", "--path", str(project), "--import"], out / "import.log", options.timeout)
    summary["import_seconds"] = round(seconds, 1)
    # The exit code is 0 even when a file fails to import, so the log and the loaded scene decide.
    report.check(code == 0, "import", "godot --import", f"exit code {code}, {seconds:.0f} s")
    report_log(report, "import", text)

    code, text, seconds = run([options.godot, "--headless", "--path", str(project), "--script", "res://logic_check.gd"],
                              out / "logic.log", options.timeout)
    summary["logic_seconds"] = round(seconds, 1)
    if not (project / "logic.json").exists():
        report.add("FAIL", "scene", "load and instantiate", f"the check script did not finish (exit code {code}); see logic.log")
        report_log(report, "scene", text)
        return
    logic = json.loads((project / "logic.json").read_text())
    shutil.copy(project / "logic.json", out / "logic.json")
    report_log(report, "scene", text)
    if "skeleton_path" not in logic:
        return
    summary["scene"] = {k: logic[k] for k in ("tree", "skeleton_path", "player_path", "bones", "materials")}
    check_playback(glb, logic, report, options)
    moments, facts = attack_moments(logic, options)
    if not logic["sword"]["attached"]:
        report.add("WARN", "sword", "attached to weapon_r", "the skeleton has no weapon_r bone: pictures are without a sword")
    else:
        what = "stand-in blade" if logic["sword"]["stand_in"] else options.sword
        report.add("PASS", "sword", "attached to weapon_r", f"{what}, tip {logic['sword']['blade_top_m']:.2f} m from the grip")
        if facts:
            summary["attack"] = {**facts, "pictures_at_s": moments}
            x, y, z = facts["tip_at_hit"]
            report.add("INFO", "sword", options.attack, f"tip fastest at {facts['hit_time_s']:.2f} s ({facts['tip_peak_speed_m_s']:.0f} m/s), "
                       f"fast from {facts['tip_fast_from_s']:.2f} to {facts['tip_fast_to_s']:.2f} s; tip at the hit: "
                       f"{abs(z):.2f} m {'ahead' if z > 0 else 'behind'}, {abs(x):.2f} m to the character's {'left' if x > 0 else 'right'}, {y:.2f} m high")
    if not options.render:
        return
    shots = shot_list(logic, options, moments)
    config["shots"] = shots
    (project / "config.json").write_text(json.dumps(config))
    renderers = ["forward_plus", "mobile"] if options.renderer == "both" else [options.renderer]
    for renderer in renderers:
        for shot in shots:
            (project / shot["file"]).unlink(missing_ok=True)
        target = out if len(renderers) == 1 else out / renderer
        target.mkdir(exist_ok=True)
        if render(project, out, renderer, shots, report, summary, options):
            for shot in shots:
                if not shot["file"].startswith(("sheet_", "empty")):
                    shutil.copy(project / shot["file"], target / shot["file"])
            look_at_front(project, report, summary["render"][renderer])
            if options.sheets:
                sheets = contact_sheets(project, target, shots)
                report.add("INFO", "pictures", "contact sheets", names(sheets, 12))


if __name__ == "__main__":
    sys.exit(main())
