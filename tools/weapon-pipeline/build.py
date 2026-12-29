#!/usr/bin/env python
"""Build the rifle: model -> clips -> rifle.glb + rifle.meta.json -> checks -> previews.

    PY=/opt/venvs/asset-pipeline/bin/python
    $PY tools/weapon-pipeline/build.py                    # blockout model, into the work directory
    $PY tools/weapon-pipeline/build.py --model detailed   # the textured model of rifle_model.py and the extras of extras.py
    $PY tools/weapon-pipeline/build.py --model detailed --ship    # the same, then copy the result into the demo
    $PY tools/weapon-pipeline/build.py --verify           # rebuild what was shipped in a temp dir, compare with checksums.sha256

Exits with status 1 if any check fails; --ship then changes nothing in the demo.
WEAPON_MODEL_PATH=<directory> takes rifle_spec.py, rifle_model.py and model/ from another copy.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if os.environ.get("WEAPON_MODEL_PATH"):       # another copy of rifle_spec.py, rifle_model.py and model/ (e.g. a frozen snapshot)
    sys.path.insert(0, os.environ["WEAPON_MODEL_PATH"])
import rifle_spec as S                      # noqa: E402
from anim import checks, rifle_clips        # noqa: E402
from anim.clip import sample, write_clips   # noqa: E402
from anim.rig import make_rig               # noqa: E402
import validate                             # noqa: E402

DEMO = HERE.parents[1] / "demos" / "03-forest-fps" / "public" / "assets" / "weapons"
CHECKSUMS = HERE / "checksums.sha256"
PREVIEWS = HERE / "previews"
WORK = Path(os.environ.get("WEAPON_WORK_DIR", Path(tempfile.gettempdir()) / "weapon-pipeline"))
EXTRAS = ("casing", "spareMagazine", "muzzleFlash")     # separate files; null in the metadata = not shipped
RIFLE = ("rifle.glb", "rifle.meta.json")


def export_animated(path):
    """Export the scene with its NLA tracks as glTF animations; no compression of any kind."""
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", export_yup=True, export_apply=True,
        export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
        export_optimize_animation_size=False, export_tangents=False, export_cameras=False, export_lights=False,
        export_draco_mesh_compression_enable=False, export_extras=False)


def build_model(args):
    """Fill an empty scene with the chosen model. Returns ({node name: object}, export function)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = S.FPS
    scene.render.threads_mode, scene.render.threads = "FIXED", 2
    if args.model == "blockout":
        import blockout
        return blockout.build(), export_animated
    import rifle_model
    nodes = rifle_model.build(args.work / "model", texture_size=args.texture_size, quality="draft" if args.draft else "final")
    scene.render.fps = S.FPS                # the model may have loaded settings of its own
    own_export = getattr(rifle_model, "export_glb", None)
    return nodes, (lambda path: own_export(path, animations=True)) if own_export else export_animated


def build_extras(args, nodes):
    """Casing, spare magazine and muzzle flash, made from the scene that was just exported. {key: entry or None}"""
    entries = dict.fromkeys(EXTRAS)
    if args.model == "detailed" and args.extras and (HERE / "extras.py").exists():
        import extras
        entries.update(extras.build(nodes, args.work, args.work))
    return entries


def round_down(t):
    """Never later than the key it stands for: rounded up, an event would come one step late in a 60 Hz game."""
    return math.floor(t * 1e5 + 1e-4) / 1e5


def write_meta(path, glb, clips, model, extras):
    """rifle.meta.json: what the game reads at load time. Durations come from the exported file, events from the clips."""
    doc, _ = validate.read_glb(glb)
    durations = validate.clip_durations(doc)
    entries = {}
    for clip in clips:
        entries[clip.name] = {"duration": durations[clip.name], "loop": clip.loop}
        if clip.events:
            entries[clip.name]["events"] = {name: round_down(t) for name, t in clip.events.items()}
    right, forward, up = S.EJECT_DIR
    meta = {
        "schemaVersion": 1,
        "placeholder": model == "blockout",
        "name": S.NAME,
        "generator": f"tools/weapon-pipeline/build.py --model {model}",
        "axes": {"forward": "-Z", "up": "+Y", "right": "+X", "units": "metres",
                 "origin": "top of the pistol grip, centre plane"},
        "nodes": {"root": S.ROOT, "animated": list(S.ANIMATED_NODES), "empties": list(S.EMPTIES)},
        "fps": S.FPS,
        "clips": entries,
        "viewModel": {"position": list(S.VIEW_POSITION_GLTF), "rotationEulerXYZDeg": list(S.VIEW_ROTATION_DEG_GLTF),
                      "fovDeg": S.VIEW_FOV_DEG, "near": S.VIEW_NEAR},
        "ejectDirection": [right, up, -forward],
        "hands": False,
        "magazineCapacity": S.MAGAZINE_CAPACITY,
        "roundsPerMinute": S.ROUNDS_PER_MINUTE,
        "extras": extras,
    }
    path.write_text(json.dumps(meta, indent=2) + "\n")


def build(args):
    """Build into args.work. Returns the list of problems."""
    args.work.mkdir(parents=True, exist_ok=True)
    detailed = args.model == "detailed"
    glb, meta = (args.work / name for name in RIFLE)
    nodes, export = build_model(args)
    rig = make_rig(nodes)
    clips = [make(rig) for make in rifle_clips.CLIPS]
    samples = {clip.name: sample(clip) for clip in clips}
    problems, facts = checks.check_clips(rig, clips, samples)
    if detailed:
        problems += checks.check_clearances(nodes, samples)
    print("clip checks:", json.dumps(facts))
    write_clips(nodes, samples)
    export(glb)
    extras = build_extras(args, nodes)          # may take the scene apart: the rifle is already on disk
    write_meta(meta, glb, clips, args.model, extras)
    problems += validate.check(glb, meta, detailed) + validate.check_extras(args.work, extras)
    size = sum((args.work / name).stat().st_size for name in kit_files(args.work) if (args.work / name).is_file())
    print(f"kit: {', '.join(kit_files(args.work))}: {size / 1024:.0f} KB")
    if size > validate.MAX_FOLDER_BYTES:
        problems.append(f"the kit has {size} bytes, more than {validate.MAX_FOLDER_BYTES}")
    return problems


def kit_files(folder):
    """Names of all files that belong to the kit in `folder`: the rifle, its metadata, and what the metadata names."""
    extras = json.loads((folder / RIFLE[1]).read_text())["extras"]
    return [*RIFLE, *(entry["file"] for entry in extras.values() if entry)]


def run_node(script, *arguments):
    """Run a viewer script; returns True if it succeeded."""
    return subprocess.run(["node", str(HERE / "viewer" / script), *map(str, arguments)]).returncode == 0


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(args):
    """Rebuild what was shipped (model kind, with or without extras) in a temporary directory and compare every file
    with checksums.sha256: the rebuilt one and the one in the demo."""
    if not CHECKSUMS.exists():
        return ["no checksums.sha256 yet: run --ship first"]
    wanted = {name: value for value, name in (line.split() for line in CHECKSUMS.read_text().splitlines())}
    shipped = json.loads((DEMO / RIFLE[1]).read_text())
    args.model, args.extras = "blockout" if shipped["placeholder"] else "detailed", any(shipped["extras"].values())
    with tempfile.TemporaryDirectory() as temp:
        args.work = Path(temp)
        problems = build(args)
        for name in sorted({*wanted, *kit_files(args.work), *kit_files(DEMO)}):
            for label, path in (("rebuilt", args.work / name), ("shipped", DEMO / name)):
                same = path.is_file() and digest(path) == wanted.get(name)
                print(f"{label} {name}: {'matches' if same else 'DIFFERS FROM'} checksums.sha256")
                if not same:
                    problems.append(f"{label} {name} differs from checksums.sha256")
    return problems


def ship(args):
    """Copy the checked files into the demo and record their checksums."""
    DEMO.mkdir(parents=True, exist_ok=True)
    names = kit_files(args.work)
    for name in names:
        shutil.copyfile(args.work / name, DEMO / name)
    CHECKSUMS.write_text("".join(f"{digest(DEMO / name)}  {name}\n" for name in names))
    print(f"shipped {', '.join(names)} to {DEMO}")
    left = sorted({p.name for p in DEMO.iterdir()} - {*names, "MANIFEST.md"})
    if left:
        print(f"note: not part of this kit, please check: {', '.join(left)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", choices=("blockout", "detailed"), default="blockout")
    parser.add_argument("--work", type=Path, default=WORK, help="output directory (default: $WEAPON_WORK_DIR or a temp dir)")
    parser.add_argument("--texture-size", type=int, default=2048, help="atlas size of the detailed model")
    parser.add_argument("--draft", action="store_true", help="quick, low-quality bake of the detailed model")
    parser.add_argument("--no-extras", dest="extras", action="store_false", help="only the rifle; the metadata then lists no extras")
    parser.add_argument("--skip-previews", action="store_true", help="no contact sheets and videos")
    parser.add_argument("--ship", action="store_true", help="copy the result into the demo if every check passed")
    parser.add_argument("--verify", action="store_true", help="only rebuild and compare with checksums.sha256")
    args = parser.parse_args()
    args.work = args.work.resolve()
    if args.ship and args.draft:
        parser.error("--ship needs a final-quality build, not --draft")

    started = time.time()
    if args.verify:
        problems = verify(args)
    else:
        problems = build(args)
        glb, meta = (args.work / name for name in RIFLE)
        if not run_node("verify.js", glb, meta):
            problems.append("viewer/verify.js failed")
        if not args.skip_previews and not run_node("preview.js", glb, meta, PREVIEWS):
            problems.append("viewer/preview.js failed")
        if args.ship and not problems:
            ship(args)
    print(f"{'FAILED' if problems else 'OK'} in {time.time() - started:.0f} s")
    for problem in problems:
        print("  -", problem)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
