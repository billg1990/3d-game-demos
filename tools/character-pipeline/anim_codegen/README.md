# anim_codegen: a warrior's animation set written as code

Every clip here is computed by a Python script: no animator, no motion capture, no animation library. It is the
from-scratch alternative to the converted CC0 library in `../clips_ual/`, on the same skeleton, so either set (or single
clips) can go on any mesh of this pipeline.

Third-party input: the **skeleton** (joint positions, names) and the grey **preview mannequin** come from the CC0
Quaternius Universal Animation Library. Its animations are deleted right after import and never read by the build. They were
looked at as reference and are sampled by the comparison tools only.

## Run

```sh
PY=/opt/venvs/asset-pipeline/bin/python        # Python 3.13 with bpy 5.3.1, numpy, scipy, Pillow
$PY build_clips_codegen.py --out <dir>         # clips_codegen.glb, clips_codegen_rig_only.glb, clips_codegen.json
$PY measure.py <dir>                           # table: our exported clips next to the library's
$PY clearance.py                               # does the blade cut the body or the ground? (nothing listed = clear)
$PY preview.py compare walk --out walk.png     # contact sheet, ours above, library below (Cycles)
$PY preview.py pose idle 0 --views front,side,back --out idle.png
$PY video.py --out <dir> [clip ...]            # side-by-side MP4s (needs ffmpeg)
```

`UAL_GLTF` points at the library's `AnimationLibrary_Godot_Standard.gltf`, `ANIM_CODEGEN_WORK` at a cache directory. The
build is deterministic (two runs gave byte-identical files) and takes about 6 s of CPU time.

## How it works

1. `motion.py` describes each clip as about 60 named channels over time (pelvis offset and turn, chest and head aim, foot
   position and roll, arm swing, hand position, sword direction...).
   - Loops (`idle`, `walk`, `run`, `fall`) are functions of phase, so the last frame equals the first by construction.
     In stance the foot moves back at exactly the stated ground speed; the swing is a spline that leaves and meets the
     ground at that same velocity.
   - One-shots are key lists per channel with monotone cubic easing. Hips, chest, arm and sword have keys at different
     times, which is what creates lead, drag and follow-through.
2. `rigpose.py` turns channels into joint rotations: analytic two-bone IK for the legs (with heel, ball and toe-tip roll)
   and the sword arm, plain angles for the free arm, a fixed fist for the right hand. It works in "rotation away from the
   T-pose, in world axes", so bone roll never matters until the last step.
3. `build_clips_codegen.py` bakes 30 samples/s into Blender actions, exports one glTF clip per action, and strips every
   track except bone rotations and the `DEF-hips` translation.

To change a move, edit the numbers in `motion.py`, look at a contact sheet, run `clearance.py` and `measure.py`.

## Conventions

Character faces glTF +Z (Blender -Y), T-pose rest, `root` never moves, 30 fps, keys start at 0 s. The sword grip axes match
the pipeline's `weapon_r` bone. Clip lengths, loop flags, ground speeds and attack markers are in `clips_codegen.json`.
`attack_2` starts in the pose `attack_1` has at its `chain_to_attack_2` marker. Every other one-shot ends in the first pose
of `idle`, except `jump_start`, which ends in the first pose of `fall`.
