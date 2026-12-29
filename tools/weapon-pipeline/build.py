#!/usr/bin/env python
"""Build the rifle: model -> clips -> rifle.glb + rifle.meta.json -> checks -> previews.

    PY=/opt/venvs/asset-pipeline/bin/python
    $PY tools/weapon-pipeline/build.py                    # blockout model, into the work directory
    $PY tools/weapon-pipeline/build.py --model detailed   # the textured model of rifle_model.py
    $PY tools/weapon-pipeline/build.py --ship             # the same, then copy the result into the demo
    $PY tools/weapon-pipeline/build.py --verify           # rebuild in a temp dir, compare with checksums.sha256

Exits with status 1 if any check fails; --ship then changes nothing in the demo.
"""
import argparse
import hashlib
import json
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
import rifle_spec as S                      # noqa: E402
from anim import checks, rifle_clips        # noqa: E402
from anim.clip import sample, write_clips   # noqa: E402
from anim.rig import make_rig               # noqa: E402
import validate                             # noqa: E402

DEMO = HERE.parents[1] / "demos" / "03-forest-fps" / "public" / "assets" / "weapons"
CHECKSUMS = HERE / "checksums.sha256"
PREVIEWS = HERE / "previews"
WORK = Path(os.environ.get("WEAPON_WORK_DIR", Path(tempfile.gettempdir()) / "weapon-pipeline"))
MAGAZINE_CAPACITY = 30
ROUNDS_PER_MINUTE = 600                     # one shot every 0.1 s; the fire clip is authored for this rate
EXTRAS = ("casing", "spareMagazine", "muzzleFlash")     # later assets; null in the metadata = not shipped yet
SHIPPED = ("rifle.glb", "rifle.meta.json")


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


def write_meta(path, glb, clips, model):
    """rifle.meta.json: what the game reads at load time. Durations come from the exported file, events from the clips."""
    doc, _ = validate.read_glb(glb)
    durations = validate.clip_durations(doc)
    entries = {}
    for clip in clips:
        entries[clip.name] = {"duration": durations[clip.name], "loop": clip.loop}
        if clip.events:
            entries[clip.name]["events"] = {name: round(t, 4) for name, t in clip.events.items()}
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
        "magazineCapacity": MAGAZINE_CAPACITY,
        "roundsPerMinute": ROUNDS_PER_MINUTE,
        "extras": dict.fromkeys(EXTRAS),
    }
    path.write_text(json.dumps(meta, indent=2) + "\n")


def build(args):
    """Build into args.work. Returns the list of problems."""
    args.work.mkdir(parents=True, exist_ok=True)
    glb, meta = (args.work / name for name in SHIPPED)
    nodes, export = build_model(args)
    rig = make_rig(nodes)
    clips = [make(rig) for make in rifle_clips.CLIPS]
    samples = {clip.name: sample(clip) for clip in clips}
    problems, facts = checks.check_clips(rig, clips, samples)
    print("clip checks:", json.dumps(facts))
    write_clips(nodes, samples)
    export(glb)
    write_meta(meta, glb, clips, args.model)
    problems += validate.check(glb, meta, detailed=args.model == "detailed")
    return problems


def run_node(script, *arguments):
    """Run a viewer script; returns True if it succeeded."""
    return subprocess.run(["node", str(HERE / "viewer" / script), *map(str, arguments)]).returncode == 0


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(args):
    """Rebuild the shipped model in a temporary directory and compare it with checksums.sha256."""
    if not CHECKSUMS.exists():
        return ["no checksums.sha256 yet: run --ship first"]
    wanted = {name: value for value, name in (line.split() for line in CHECKSUMS.read_text().splitlines())}
    args.model = "blockout" if json.loads((DEMO / "rifle.meta.json").read_text())["placeholder"] else "detailed"
    with tempfile.TemporaryDirectory() as temp:
        args.work = Path(temp)
        problems = build(args)
        for name in SHIPPED:
            for label, path in (("rebuilt", args.work / name), ("shipped", DEMO / name)):
                same = digest(path) == wanted[name]
                print(f"{label} {name}: {'matches' if same else 'DIFFERS FROM'} checksums.sha256")
                if not same:
                    problems.append(f"{label} {name} differs from checksums.sha256")
    return problems


def ship(args):
    """Copy the checked files into the demo and record their checksums."""
    DEMO.mkdir(parents=True, exist_ok=True)
    for name in SHIPPED:
        shutil.copyfile(args.work / name, DEMO / name)
    CHECKSUMS.write_text("".join(f"{digest(DEMO / name)}  {name}\n" for name in SHIPPED))
    print(f"shipped {', '.join(SHIPPED)} to {DEMO}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", choices=("blockout", "detailed"), default="blockout")
    parser.add_argument("--work", type=Path, default=WORK, help="output directory (default: $WEAPON_WORK_DIR or a temp dir)")
    parser.add_argument("--texture-size", type=int, default=2048, help="atlas size of the detailed model")
    parser.add_argument("--draft", action="store_true", help="quick, low-quality bake of the detailed model")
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
        glb, meta = (args.work / name for name in SHIPPED)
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
