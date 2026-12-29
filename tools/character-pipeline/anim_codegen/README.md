# anim_codegen: a warrior's animation set written as code

Every clip here is computed by a Python script: no animator, no motion capture, no animation library. The only input is a
rig table (`../rigs/*.json`: names, parents, joint positions). Pure numpy/scipy, no Blender, no network, same bytes every time.
The shipped files are built by `../clip_sets/build_clip_sets.py`, which calls the functions here.

## Run

```sh
PY=/opt/venvs/asset-pipeline/bin/python
$PY build_clips_codegen.py --out DIR [--rig ../rigs/agent_rig.json]      # clips_codegen.glb + .json, 2 s
$PY preview.py KNIGHT.glb idle,walk+run --clips SET.glb --views gamezoom,side --out x.jpg     # contact sheet; a+b mixes two gaits
$PY clearance.py KNIGHT.glb --clips SET.glb          # sword to legs, torso, ground on the real mesh; wrist angles; blade visibility
$PY measure.py SET.glb --plot tip_path.jpg           # attacks: tip speed, sweep, planted feet, path from above
$PY video.py KNIGHT.glb idle:1.5,walk:2,run:2,attack_1:0.6,attack_2 --clips SET.glb --out x.mp4      # needs ffmpeg
```

Loop, slide and pop tests: `../qa/anim_metrics.py`.

## How it works

1. `motion.py` describes each clip as about 60 named channels over time (pelvis offset and turn, chest and head aim, foot
   position and roll, free arm, hand position, sword direction...).
   - Loops are functions of phase, so the last frame equals the first by construction. In stance the foot moves back at exactly
     the stated ground speed; the swing is a spline that leaves and meets the ground at that same velocity. Stances last whole frames.
   - One-shots are key lists per channel with monotone cubic easing. Hips, chest, arm and sword have keys at different
     times, which creates lead, drag and follow-through. The right foot turns on its ball (`pivot_right`).
2. `rigpose.py` turns channels into joint rotations: analytic two-bone IK for the legs (with heel, ball and toe-tip roll)
   and the sword arm, plain angles for the free arm, a fixed fist. It works in "rotation away from the T-pose, in world
   axes", so bone roll does not matter. Lengths come from the rig table: longer legs take proportionally longer steps.
3. `rig_cache.py` reads the rig table and writes the skeleton file; `build_clips_codegen.py` samples 30 keys per second.
   With `idle=<another clip>` the one-shots start and end in that clip's first pose (`Rig.channels`, `ease_to`).

The sword arm of both attacks (`arm(...)` in `motion.py`) was drafted by hand and then refined once by an optimizer that weighed
wrist angles, forearm twist and roll speed, leading edge, distance to the body and closeness to the draft. The build does not run it;
the refined numbers are the source now.

## Conventions

Character faces glTF +Z (Blender -Y), T-pose rest, `root` never moves, keys start at 0 s. The sword grip axes match the
pipeline's `weapon_r` bone. `attack_2` starts in the pose `attack_1` has at `chain`. Every other one-shot ends in the first
pose of `idle`, except `jump_start`, which ends in the first pose of `fall`.
