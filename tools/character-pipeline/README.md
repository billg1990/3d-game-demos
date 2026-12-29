# Character pipeline

Builds the warrior of `demos/02-action-rpg` without an artist and without a GUI: skeleton, clips, sword and assembly are
scripts. Several routes for the character mesh are tried side by side (`routes/`); they all use one skeleton, so any
mesh can be combined with any clip library.

```
data/                  vendored CC0 rig + source clips (Quaternius UAL), provenance, fetch_sources.py
charlib/               shared Python package (below)
clips_ual/             route D: game clips cut from UAL -> clips_ual.glb, clips_ual2.glb + .json sidecars
sword/                 the sword, modelled and textured by code
assemble_character.py  mesh + clip libraries -> one contract .glb
build_all.py           rebuild everything that ships, or --verify it
routes/, anim_codegen/ mesh routes A, B, C and code-keyed clips (each has its own README)
qa/                    validators and the Godot check
previews/              pictures to look at
```

## Setup

`/opt/venvs/asset-pipeline` as described in [../asset-pipeline/README.md](../asset-pipeline/README.md)
(`requirements.txt` here points to the same list). The builds need only numpy, scipy and Pillow; Blender (`bpy`) is
needed for the preview pictures.

## Commands

```bash
PY=/opt/venvs/asset-pipeline/bin/python
$PY build_all.py                       # sword, clip libraries, warrior.glb; a few seconds, no network
$PY build_all.py --verify              # rebuild in a temp folder, compare byte by byte
$PY build_all.py --mesh X.glb          # the same with another mesh
$PY assemble_character.py --mesh X.glb --clips clips_ual/clips_ual.glb [--clips more.glb] \
    [--rename Walk=walk] [--only idle,walk] [--report] --out warrior.glb
$PY clips_ual/render_previews.py       # contact sheets (minutes); --ual2 for the alternative attacks
$PY sword/render_previews.py
```

From this folder, for any character file:

```bash
$PY -m charlib.render turnaround X.glb out.jpg [--clip run --frame 10] [--sword sword.glb]
$PY -m charlib.render sheet X.glb out.jpg --clip run --loop -n 8 --views threequarter,back
$PY -m charlib.render movie X.glb out.mp4 --clip attack_1        # or .gif
$PY -m charlib.measure X.glb [clip ...] [--json]
$PY -m charlib.draw_rig X.glb rig.png
```

In contact sheets of loops the first tile is the LAST frame, next to frame 0: the two must look the same.

## Conventions

- glTF 2.0, +Y up, metres, character faces +Z, feet at the origin, T-pose rest. (In Blender: +Z up, faces -Y.)
- **Skeleton**: the 53 bones of UAL with their names (`DEF-hips`, `DEF-upper_arm.R`, ...; `.L` is the character's left)
  and rest axes, plus **`weapon_r`**. Drawing: `previews/rig/canonical_rig.png`. Fit meshes to it; do not rename or turn bones.
- **`weapon_r`**: child of `DEF-hand.R`, in the centre of the closed fist. +Y = along the blade (thumb side), +X = leading
  cutting edge (knuckle side), +Z = flat of the blade (back of the hand). A sword with its grip at the origin and its
  blade along +Y attaches with an identity transform. Definition: `charlib/rigdef.py`.
- **Clips**: `idle walk run jump_start fall land attack_1`, optional `attack_2`; keyed at 30 fps because Godot
  resamples to 30 on import. Rotation tracks on every bone in every clip (a missing track would make blends fall
  back to the rest pose), translation only on `root` and `DEF-hips`, no scale; `root` never moves. The last key of a
  loop repeats the first. The right hand is a closed fist in every clip.
- Sidecar `clips_*.json`: length, loop flag, ground speed, attack markers (seconds) and, for clips that need the
  game to move the character, `travel_m` (metres forward per key).

## charlib

| module | what | Blender |
|---|---|---|
| `gltf_io` | read/write GLB, skeletons (`Rig`), clips (`Clip`) as arrays, quaternion helpers | no |
| `rigdef` | `weapon_r`, grip point, finger list, paths | no |
| `motion` | resample, close loops, retime, blend, two-bone leg IK, constant offsets | no |
| `transfer` | clips from one rig to another with the same bone names | no |
| `measure` | loop error, ground speed, slide, sword clearance, blade speed (CLI) | no |
| `draw_rig` | labelled skeleton drawing (CLI) | no |
| `render` | turnaround, contact sheet, MP4/GIF (CLI) | yes |

Why the clips are edited in the GLB and not in Blender: Blender's exporter re-samples, adds tracks to every bone and
shifts lengths. Writing the arrays directly gives exact lengths, a minimal track set and byte-identical rebuilds.

## How a mesh route plugs in

1. Skin the mesh to the canonical skeleton (import `data/ual_subset.glb` in Blender, replace the mannequin), at most
   4 influences per vertex, export a GLB. Clips in the file are ignored; `weapon_r` may be missing.
2. `assemble_character.py --mesh yours.glb --clips clips_ual/clips_ual.glb --out warrior.glb`.
   The log states how far the rest pose is from the clips' rig. Other joint positions: rotations are copied and
   the hips travel is scaled by the leg-length ratio. Other rest axes: the motion is transferred as global rotations.
3. Run the QA tools and look at the pictures.

Clip libraries can be stacked; a later `--clips` replaces clips of the same name.

## QA tools

Maintained in `qa/`; see [qa/README.md](qa/README.md): `validate_character.py` (contract), `anim_metrics.py` (loops, foot
slide, pops) and `run_godot_check.py` (import, playback, blending and pictures in the real engine).
