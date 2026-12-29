# Weapon pipeline

Builds the first-person rifle of `demos/03-forest-fps` from code: scripted Blender for the model, clips written as
Python functions, checks and previews in Three.js (the game's engine). No GUI, no GPU, no hand-edited files.

```
rifle_spec.py        design contract: dimensions, pivots, travels, node and clip names, view-model transform
rifle_model.py       the detailed, textured rifle; its steps are in model/ (see model/README.md)
blockout.py          grey-box stand-in with the same nodes: builds in seconds, good for working on motion
anim/                the animation system and the choreography (start with anim/rifle_clips.py)
extras.py            spent casing, spare magazine, muzzle flash (see its docstring)
build.py             the one command: model -> clips -> .glb + .meta.json -> extras -> checks -> previews [-> demo]
validate.py          checks on the exported files (own GLB parser, Khronos validator, re-import into Blender)
viewer/              Three.js page and scripts: verify.js (does it play?), preview.js (sheets and videos)
build_model.py, render_model.py, build_extras.py     the model or the extras alone, with their own checks and pictures
previews/            anim_* clips, model_* model, extras_* extras, baseline_* free assets we compared with
checksums.sha256     sha256 of the shipped files
```

## State

Shipped on 2026-12-29, 17:06 UTC, with `build.py --model detailed --ship`: `rifle.glb` (39,915 triangles, 4,162,860 bytes),
`rifle.meta.json`, `casing.glb`, `magazine.glb`, `muzzle_flash.png`, 4,780,386 bytes together. `build.py --verify` then
rebuilt all five from nothing and they matched `checksums.sha256` ("OK in 555 s"). Times of that day on a shared machine
with two threads: 424 s for a build from nothing without previews, 599 s with previews and cached bakes.
Not checked anywhere: a real graphics card, a Mac, a person watching the clips at full speed.
How the method was found and how good the result is: [docs/research/weapon-pipelines.md](../../docs/research/weapon-pipelines.md).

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

`ffmpeg` is needed for the videos.

## Build, verify, ship

```
PY=/opt/venvs/asset-pipeline/bin/python
$PY tools/weapon-pipeline/build.py                              # blockout model into the work directory, checks, previews
$PY tools/weapon-pipeline/build.py --model detailed             # the textured model and the extras
$PY tools/weapon-pipeline/build.py --model detailed --ship      # the same, then copy the kit into the demo
$PY tools/weapon-pipeline/build.py --verify                     # rebuild what was shipped, compare with checksums.sha256
```

| option or variable | meaning |
|---|---|
| `--work DIR`, `WEAPON_WORK_DIR` | output and bake cache; default `<system temp>/weapon-pipeline` |
| `--skip-previews` | no sheets and videos: saves most of the time. Previews go to `previews/`, also without `--ship` |
| `--no-extras` | only the rifle; the metadata then lists no extras |
| `--draft`, `--texture-size N` | quick bake of the detailed model; cannot be shipped (`--draft`) |
| `WEAPON_MODEL_PATH` | another directory with `rifle_spec.py`, `rifle_model.py` and `model/`, for example a frozen copy while the model is being changed. Clips and extras then use that copy's numbers too |
| `WEAPON_NODE_MODULES` | see Setup |

Any failed check gives exit status 1, and then `--ship` leaves the demo as it was. The first detailed build bakes for
5 to 12 minutes; the bake is kept in the work directory until the mesh changes. `--verify` works in a new
temporary directory, so it always bakes again. It compares bytes: it passes only with the model code, package versions
and kind of machine that made the shipped files.

The two `ERROR ... Draco / MeshOptimizer is not available` lines from Blender are harmless: compression stays off.

What is checked:

- clips (`anim/checks.py`): lengths, rest poses, order of events, magazine on its guide and off screen while it is
  exchanged, no part leaves its slide, and for the detailed model **no moving part cuts into another on any frame**;
- files (`validate.py`): node tree, one material per mesh, no external files or compression, Khronos validator,
  re-import, extras named in the metadata exist and are valid, at most 5 MB for `rifle.glb` and 6 MB in total;
- in Three.js (`viewer/verify.js`): every clip plays, moves the right nodes and returns to rest, the mechanism is where
  the events say, the action is on screen, and **no frame lets the player look into the hollow model**.

Single steps on an existing file:

```
$PY tools/weapon-pipeline/validate.py rifle.glb rifle.meta.json --detailed
node tools/weapon-pipeline/viewer/verify.js  rifle.glb rifle.meta.json
node tools/weapon-pipeline/viewer/preview.js rifle.glb rifle.meta.json out/ reload_sheet,fire.mp4
```

## Previews of the clips

`previews/anim_showcase.mp4` shows everything in 10 seconds: draw, idle, one shot, five shots, reload, inspect. Then there
are a sheet (`anim_<clip>_sheet.jpg`) and a real-time video per clip, `anim_reload_side_sheet.jpg` for the mechanism, and
`anim_reload_before_after.jpg` (made once by hand from two builds; `build.py` does not renew it). The game adds its own
recoil, sway, muzzle flash and red dot, none of which is in these pictures.

`previews/extras_*.jpg` and `previews/doc_*.jpg` are not renewed by `build.py` either. The extras pictures were composed
once by hand and show the first version of the rifle next to the extras; the `doc_*` figures belong to the research
document and show the shipped kit (`doc_in_game.jpg`: in a build of demo 03).

## Conventions

- Pipeline code uses Blender axes: +X shooter's right, +Y muzzle, +Z up, metres. In the `.glb` the barrel points
  along -Z. A positive rotation about +X lifts the muzzle and swings hanging parts forward.
- Clips animate `body` and its children. The root node `rifle` belongs to the game.
- One-shot clips end in the rest pose; events lie on whole frames (60 fps).
- `rifle.meta.json` is generated: durations are read back from the `.glb`, events come from the clip definitions, the
  view-model transform from `rifle_spec.py`, `extras` from `extras.build()`. What it means for the game is in the kit's
  [MANIFEST.md](../../demos/03-forest-fps/public/assets/weapons/MANIFEST.md).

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
- The fresh magazine follows one curve whose sideways offset and tilt shrink with the distance still to go, and its
  speed never reaches zero. The weapon dips and cants towards it before the contact. Without a hand on
  screen, that answer of the weapon is what makes the magazine look inserted instead of floating.

To change a clip: edit the times and targets in `anim/rifle_clips.py`, run `build.py`, and **look at the
first-person sheet** `previews/anim_reload_sheet.jpg`. The side view shows whether the mechanism is right; only the
first-person view shows whether the player can see it.

### Events

Named moments in a clip, in seconds, for sound and game logic. They are written next to the motion in
`anim/rifle_clips.py`, from the same variables, so they cannot drift apart. A name means the same thing in every
clip, with one exception kept for compatibility: `charge` is the release of the handle in `reload` and the bolt closing in
`inspect`; new code should use `bolt_home`. The full list with meanings is in the kit's manifest. In the metadata the times are
rounded down to 5 decimals: a time rounded up would make a 60 Hz game react one step late.

## Model

See [model/README.md](model/README.md). `rifle_model.build(work_dir, texture_size, quality)` returns the same nodes as
`blockout.build()`, so clips and checks work on either.

## Extras

`casing.glb`, `magazine.glb` and `muzzle_flash.png` come from [extras.py](extras.py); its docstring says how each is
made. `build.py --model detailed` calls it after the rifle has been exported.
