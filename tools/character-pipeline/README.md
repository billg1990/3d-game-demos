# Character pipeline

Builds the five warriors of `demos/02-action-rpg` without an artist and without a GUI: mesh, skeleton, textures, clips, sword, assembly
and checks are scripts. What ships, who made which part and the licences: [MANIFEST.md](../../demos/02-action-rpg/assets/character/MANIFEST.md).
What we learned: [character-pipelines.md](../../docs/research/character-pipelines.md).

```
build_all.py           rebuild everything that ships, or --verify it
characters.py          table of the five characters; measures them and writes characters.json
assemble_character.py  mesh + clip set -> one contract .glb
checksums.sha256       every shipped file and the three clip sets
rigs/                  skeletons as tables: canonical_ual.json (Quaternius, CC0), agent_rig.json (our own)
routes/a_codegen/      the knight: mesh, weights and textures by code
routes/b_mpfb/         the man-at-arms: MakeHuman body in coded armour (rebuild needs a 430 MB download)
routes/c_library/      ranger and KayKit knight: conversion of CC0 characters (80 MB download), SOURCES.md
routes/d_mocap/        motion-capture test; nothing from it ships
anim_codegen/          clips written as code
clip_sets/             the three clip sets: default, library, codegen
sword/                 the sword, modelled and textured by code
charlib/               shared Python package (below)
data/                  vendored CC0 rig and source clips (Quaternius), provenance, fetch_sources.py
qa/                    validator, motion metrics, Godot check, final pictures
previews/              pictures to look at; previews/final/ shows what ships
clips_ual/             UNUSED: round-1 clips, replaced by clip_sets/. Nothing reads this folder
```

## Setup

`/opt/venvs/asset-pipeline` as described in [../asset-pipeline/README.md](../asset-pipeline/README.md) (`requirements.txt` here points to
the same list). The knights need Blender as a Python module (`bpy`); everything else needs only numpy, scipy and Pillow.

## Build

```bash
PY=/opt/venvs/asset-pipeline/bin/python; cd tools/character-pipeline
$PY build_all.py                  # about a minute, no network; writes the game folder and checksums.sha256
$PY build_all.py --verify         # the same in a temp folder, compared byte by byte with checksums.sha256 and the files on disk
$PY build_all.py --reattach       # also put the current clip sets on the committed ranger and man-at-arms
$PY selftest.py                   # the shared code on distorted skeletons, 1 s
```

| part | normal build |
|---|---|
| `sword.glb`, clip sets, `warrior.glb`, `alternates/warrior_agentmade.glb`, `characters.json` | rebuilt from repo files |
| `alternates/warrior_manatarms.glb`, `warrior_ranger.glb`, `warrior_kaykit.glb`, `sword_kaykit.glb` | finished files are committed; the build stops if their checksum is wrong |

`build_all.py` records every file that Python opens while it builds the agent-made knight and its sword, and stops if there is anything
besides our own scripts and `rigs/agent_rig.json`.

"Byte by byte" holds for this environment (Linux, bpy 5.3.1, the pinned numpy and Pillow). Another version of the JPEG encoder or of Blender
may give files that look the same and have other checksums.

**Optional full rebuilds of the committed alternates**

```bash
$PY routes/b_mpfb/setup_mpfb.py --dir DIR && $PY build_all.py --with-mpfb DIR       # man-at-arms; about 1 minute after the download
$PY build_all.py --with-library-sources DIR                                         # ranger and KayKit; downloads 80 MB into DIR
```

## Change something

- **Another source for a clip**: edit one line of `SETS` in `clip_sets/build_clip_sets.py`, then `build_all.py --reattach`.
- **A new or changed coded clip**: `anim_codegen/motion.py` (see its README), then `build_all.py`.
- **Another livery or armour shape**: `PALETTES` in `routes/a_codegen/paint.py`, `knight_design.py`.
- **A new character**:
  1. Skin a mesh to the bones of a table in `rigs/` (to start from the library skeleton in Blender, import `data/ual_subset.glb` and
     replace the mannequin). At most 4 influences per vertex. `weapon_r` may be missing; clips in the file are ignored.
  2. `assemble_character.py --mesh X.glb --clips clip_sets/clips_default.glb --out Y.glb`. The log says how far the rest pose is from
     the clips' skeleton. Other joint positions: rotations are copied and the hips travel is scaled by the leg length. Other bone
     axes: the motion is transferred as global rotations. Better for a very different skeleton: build the clips for its own table with
     `clip_sets/build_clip_sets.py --rig TABLE.json --out DIR`.
  3. Run the QA tools and look at the pictures.
  4. Add an entry to `characters.py`. The game lists what is in `characters.json`; key C switches.

## Conventions

- glTF 2.0, +Y up, metres, character faces +Z, feet at the origin, T-pose rest. (In Blender: +Z up, faces -Y.) The armature object is called `Rig`.
- **Skeleton**: 53 bones with the names of the Quaternius library (`DEF-hips`, `DEF-upper_arm.R`, ...; `.L` is the character's left) plus
  **`weapon_r`**. Drawing: `previews/rig/canonical_rig.png`. The KayKit knight keeps its own 21 bones plus `weapon_r`.
- **`weapon_r`**: child of the right hand, in the centre of the closed fist. +Y = along the blade (thumb side), +X = leading cutting edge
  (knuckle side), +Z = flat of the blade (back of the hand). A sword with its grip at the origin and its blade along +Y attaches with an
  identity transform. Defined in `charlib/rigdef.py`; its distance from the wrist follows the length of the hand (9.8 cm on the library
  hand, 7.8 cm on ours).
- **Clips**: `idle walk run jump_start fall land attack_1`, optional `attack_2 sprint sword_idle`. `walk`, `run`, `sprint` are gaits ordered
  by speed. Keyed at 30 fps because Godot resamples to 30 on import. Rotation tracks on every bone (a missing track would make blends fall
  back to the rest pose), translation only on `root` and `DEF-hips`, no scale; `root` never moves. The last key of a loop repeats the
  first. In every gait of the three sets the left foot lands at phase 0.
- **Speeds belong to a file, not to a clip.** Leg length and the shape of the sole change them, so `characters.py` measures each shipped file.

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

```bash
$PY -m charlib.render turnaround X.glb out.jpg [--clip run --frame 10] [--sword sword.glb]
$PY -m charlib.render sheet X.glb run out.jpg [--sword sword.glb]
$PY -m charlib.measure X.glb
$PY -m charlib.draw_rig X.glb rig.png
```

In contact sheets of loops the first tile is the LAST frame, next to frame 0: the two must look the same.

Why the clips are edited in the GLB and not in Blender: Blender's exporter re-samples, adds tracks to every bone and shifts lengths.
Writing the arrays directly gives exact lengths, a minimal track set and byte-identical rebuilds.

## QA tools

`qa/` judges every character with the same instruments (details and how to read the numbers: [qa/README.md](qa/README.md)):

| tool | question | time |
|---|---|---|
| `qa/validate_character.py warrior.glb --sword sword.glb` | does the file follow the asset contract? | under 1 s |
| `qa/anim_metrics.py warrior.glb` | do the clips loop, plant their feet, move without pops? | under 1 s |
| `qa/run_godot_check.py warrior.glb --sword sword.glb --out <dir>` | does Godot 4.8 load, play, blend and draw it? | 6 to 20 s, 1 to 4 min with pictures |
| `anim_codegen/clearance.py warrior.glb` | does the sword stay clear of the body, can it be seen from behind? | 1 min |
| `routes/a_codegen/part_clearance.py warrior.glb` | do the knight's armour parts run into each other? | 10 s |
| `qa/final_previews.py <dir>` | the pictures in `previews/final/` | 10 to 20 min |

The first three print PASS / WARN / FAIL and return a non-zero exit code on FAIL. The first two need only Python and numpy; the third
needs Godot, Pillow and `xvfb-run`. Other rigs: `--map idle=Idle,...` and, for the validator, `--lenient`; clip libraries: `--clips-only`.
A green table does not mean that it looks good: open the pictures.
