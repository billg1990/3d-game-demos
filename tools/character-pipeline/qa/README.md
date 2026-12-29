# QA tools for characters

Three instruments that judge every candidate the same way. All of them print a PASS / WARN / FAIL table, write JSON
and return a non-zero exit code on FAIL. None of them writes into the repository unless you point `--out` there.

| tool | question | needs | time here |
|---|---|---|---|
| `validate_character.py` | does the file follow the contract? | Python + numpy | 0.3 s |
| `anim_metrics.py` | do the clips loop, plant their feet and move without pops? | Python + numpy | 0.5 s |
| `run_godot_check.py` | does the real engine load, play, blend and draw it? | Godot 4.8, Pillow; `xvfb-run` for pictures | 6 to 20 s without pictures, about 2.5 minutes with (busy 4-core machine) |

```bash
cd tools/character-pipeline/qa
C=../../../demos/02-action-rpg/assets/character
python3 validate_character.py $C/warrior.glb --sword $C/sword.glb
python3 anim_metrics.py $C/warrior.glb --speeds walk=1.4,run=3.49 --json /tmp/metrics.json
/opt/venvs/asset-pipeline/bin/python run_godot_check.py $C/warrior.glb --sword $C/sword.glb --out /tmp/check
```

Characters with other names or another rig: `--map idle=Idle,walk=Walking_A` tells all three tools which clip plays which
role (a new name that the file already uses is refused); `--lenient` (validator only) turns contract differences into warnings, while damage still fails.
`--clips-only` (validator) is for clip libraries without a mesh. `.gltf` files work as input everywhere.

## What each tool checks

**validate_character.py** reads the GLB itself.
- container: glTF 2.0, self-contained, no Draco / meshopt / quantization, embedded PNG/JPEG, 10 MB for warrior + sword
- skeleton: one joint list, the 53 canonical bones with canonical parents and rest orientations (`canonical_rig.json`,
  written by `make_canonical_rig.py`), `weapon_r` under `DEF-hand.R`, joints further than 1 cm from canonical (warning),
  node rest pose equal to the bind pose, toes towards +Z, left side at +X
- skinning: at most 4 influences, weights sum to 1, no weightless vertices, no major bone without vertices
- geometry in the rest pose: height, feet on y = 0, 10k to 40k triangles, normals, UVs where textures are used
- each clip: rotation tracks on all bones, translation only on `root` / `DEF-hips`, no scale, `root` stays put, no NaN,
  length and key rate
- sword: blade along +Y, origin in the grip, 0.8 to 1.1 m

**anim_metrics.py** computes all bone positions from the file (forward kinematics) and measures motion. See below.

**run_godot_check.py** copies `godot_check/` and the models to a temp directory and there
1. imports headless and scans the log (Godot returns 0 even when an import fails, so the exit code proves nothing);
2. loads the scene, lists nodes, bones, materials and clips, plays every clip, compares bone positions with the numpy
   result, hangs the sword on `weapon_r`, records the blade tip, and blends idle, run, attack_1, idle twice: with
   `AnimationPlayer.play(name, 0.15)` and with an `AnimationTree` state machine;
3. draws the pictures: rest pose, idle, two phases of walk, run and sprint, fall, and the attack at wind-up, hit and
   follow-through, from the front, the back, three-quarter and the game camera (4 m behind, 2.5 m up, looking slightly
   down), plus one contact sheet per clip. The hit is the moment of the fastest blade tip, unless `--hit-time` is given.

`--out` receives the pictures, `sheet_<clip>.jpg`, `logic.json` (all positions), the logs and `summary.json`.
A `.import` file next to the `.glb` is honoured (only its settings are copied), so the check sees what the game sees.
Other options: `--renderer mobile|both`, `--no-render`, `--no-sheets`, `--zoom 1.3` for large characters, `--keep`.

**final_previews.py** makes the pictures in `../previews/final/` from these pictures and draws all shipped characters side by side.

## How to read the numbers

- **loop wrap**: how far the pose jumps from the last frame back to the first, for the joint that jumps furthest beyond its
  own usual frame step. 0 cm means the last frame repeats the first, which is what the engine wants. A ratio near 1 means
  the end frame is missing (a small hitch); above 1.5 and 2 cm it is a visible pop (FAIL).
- **loop hitch**: the last two frames are equal, so the motion stops for one frame. Typical of an export that is one frame too long.
- **natural speed**: the ground speed at which the planted foot stands still. Move the character at this speed, or scale the
  playback rate by (game speed / natural speed). It is the most common backward speed of the lowest sole point.
- **foot slide**: how far a planted foot drifts during one stance at the stated speed (`--speeds`), or at the natural speed.
  Under 3 cm is hard to see from 4 m; above 8 cm fails. Positive means the foot moves forward with the body.
  A failure here usually means that the stated speed does not fit the clip.
- **ground contact**: lowest sole point below or above y = 0. The sole is taken from the mesh (or guessed from the ankle and toe
  joints in clip libraries without a mesh). `jump_start` and `fall` are reported but not judged.
- **no single-frame pops**: a joint that turns more than 20 degrees in one frame and at least 3 times as far as in the frames
  before and after. Body joints fail above 60 degrees, the rest is a warning: look at the contact sheet. Knees that snap
  straight are common even in professional clips.
- **blends**: distance between the end pose of one clip and the start of the next. Big values need a longer cross-fade.
- **differs from the file by at most N mm** (Godot check): see the next section.

## Godot changes the clips

Godot 4.8 resamples imported glTF animations at 30 fps and then removes keys it considers redundant. With the 24 fps
Quaternius clips, Godot's pose is up to 69 mm away from the file in the fastest frame of the sword attack and 36 mm in the run.
Clips keyed at 30 fps avoid the first part. Both can be switched off in the `.import` file next to the model:

```
animation/fps=24
_subresources={"nodes": {"PATH:AnimationPlayer": {"optimizer/enabled": false}}}
```

With these two settings the largest difference in all clips is 0.0 mm.

## Tests

```bash
python3 tests/test_tools.py <AnimationLibrary_Godot_Standard.gltf>                                  # every check fires
/opt/venvs/asset-pipeline/bin/python tests/compare_fk_blender.py <file.glb> ...                     # numpy = Blender, within 1 mm
```

`make_test_files.py` builds one good file and 19 broken ones from the CC0 Quaternius library (not stored here;
github.com/J-Ponzo/gltf-universal-animation-library). The kinematics agree with Blender to 0.1 mm over 27,000 bone positions
and with Godot to 0.0 mm when its resampling is off.

## Limits

- The default renderer is Forward+, like the demo. With `--renderer mobile` the character's materials get no diffuse sunlight on
  this software driver (see `previews/qa/`); cause unknown, so do not judge colours there.
- Pictures come from a software renderer (Mesa llvmpipe, Vulkan). Shapes, materials and skinning can be judged; speed cannot,
  and Metal on a Mac may differ slightly in shading. Nothing here has run on a real Mac.
- The tools do not see bad skinning (pinched elbows, candy-wrapper wrists), a sword cutting through the leg or an ugly pose.
  Open the pictures.
- The stance detection assumes that the character walks along +Z on flat ground.
- The stage has its own sun, sky and fill light. The forest in the demo will look different.
