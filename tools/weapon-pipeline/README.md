# Weapon pipeline

Builds the first-person rifle of `demos/03-forest-fps` from code: scripted Blender for the model, clips written as
Python functions, checks and previews in Three.js (the game's engine). No GUI, no GPU, no hand-edited files.

```
rifle_spec.py        design contract: dimensions, pivots, travels, node and clip names, view-model transform
blockout.py          grey-box stand-in model with the final node hierarchy
anim/                the animation system and the choreography (start with anim/rifle_clips.py)
build.py             the one command: model -> clips -> .glb + .meta.json -> checks -> previews [-> demo]
validate.py          checks on the exported file (own GLB parser, Khronos validator, re-import into Blender)
viewer/              Three.js page and scripts: verify.js (does it play?), preview.js (sheets and videos)
previews/anim_*      contact sheets and real-time videos of the clips
checksums.sha256     sha256 of the shipped files
```

## Setup

Python 3.13 with Blender as a module, outside the repo:

```
python3.13 -m venv /opt/venvs/asset-pipeline
/opt/venvs/asset-pipeline/bin/pip install -r tools/weapon-pipeline/requirements.txt
```

Node modules for the viewer, one of:

- `cd tools/weapon-pipeline/viewer && npm ci && npx playwright install chromium` (git-ignored `node_modules/`);
- or keep them elsewhere and set `WEAPON_NODE_MODULES=/path/to/node_modules`. Modules missing there are looked up
  globally, so a machine-wide Playwright is enough.

`ffmpeg` is needed for the videos. ImageMagick's `convert` is optional (smaller sheets).

## Build, verify, preview

```
PY=/opt/venvs/asset-pipeline/bin/python
$PY tools/weapon-pipeline/build.py                    # blockout model into the work directory, checks, previews
$PY tools/weapon-pipeline/build.py --model detailed   # the textured model (rifle_model.py)
$PY tools/weapon-pipeline/build.py --ship             # the same, then copy the result into the demo
$PY tools/weapon-pipeline/build.py --verify           # rebuild in a temp dir and compare with checksums.sha256
```

The work directory is `--work DIR`, else `$WEAPON_WORK_DIR`, else `<system temp>/weapon-pipeline`. `--skip-previews`
saves most of the time. Any failed check gives exit status 1, and then `--ship` leaves the demo as it was. The two
`ERROR ... Draco / MeshOptimizer is not available` lines from Blender are harmless: compression stays off.

Single steps on an existing file:

```
$PY tools/weapon-pipeline/validate.py rifle.glb rifle.meta.json
node tools/weapon-pipeline/viewer/verify.js  rifle.glb rifle.meta.json
node tools/weapon-pipeline/viewer/preview.js rifle.glb rifle.meta.json out/ reload_sheet,fire.mp4
```

## Conventions

- Pipeline code uses Blender axes: +X shooter's right, +Y muzzle, +Z up, metres. In the `.glb` the barrel points
  along -Z. A positive rotation about +X lifts the muzzle and swings hanging parts forward.
- Clips animate `body` and its children. The root node `rifle` belongs to the game.
- One-shot clips end in the rest pose; events lie on whole frames (60 fps).
- `rifle.meta.json` is generated: durations are read back from the `.glb`, events come from the clip definitions.

## Animation

A clip is a function `pose(t) -> {node: (translation offset, rotation offset)}` relative to the rest pose, plus a
duration and named events. `anim/clip.py` samples it at 60 fps, `anim/checks.py` tests the samples, and
`write_clips` keys them on NLA tracks, which the exporter merges into one glTF animation per clip name.

What makes the motion look mechanical instead of keyframed (`anim/curves.py`):

- `follow`: the weapon is a mass on a spring that chases a few target poses. Lag, overshoot and settling come for
  free, and every impact (magazine seated, bolt home) is just a velocity change at that moment.
- `kick`: the closed-form answer of a damped spring to a blow, for recoil.
- `track` with `fast_in` for parts driven into a hard stop and `heave` for parts pulled against a spring.
- The dropped magazine slides on its guide until it clears the well, then falls under real gravity in the
  shooter's space, starting with the velocity it had.

To change a clip: edit the times and targets in `anim/rifle_clips.py`, run `build.py`, and **look at the
first-person sheet** `previews/anim_reload_sheet.png`. The side view shows whether the mechanism is right; only the
first-person view shows whether the player can see it.

## Model

To be written with the detailed model (round 2). Its module `rifle_model.py` provides
`build(work_dir, texture_size, quality)` with the same node contract as `blockout.build()`.
