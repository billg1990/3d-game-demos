# clip_sets: the three animation sets of the third-person game

Skeleton + clips, no mesh, contract names, 30 fps, one `.json` per set (length, loop, origin, ground speed, attack markers in
seconds, blend times, blade heights).

| file | what | source |
|---|---|---|
| `clips_default.glb` | the set to ship | per clip the better of the two below |
| `clips_library.glb` | everything from Quaternius' animation library (CC0) | `library_clips.py` cuts `../data/ual30_subset.glb` |
| `clips_codegen.glb` | everything written as code, no third-party motion | `../anim_codegen/motion.py` |

```sh
PY=/opt/venvs/asset-pipeline/bin/python
$PY build_clip_sets.py                                   # all three, about 6 s, offline, no Blender, same bytes every time
$PY build_clip_sets.py --rig ../rigs/agent_rig.json --out DIR        # for another skeleton table
$PY ../assemble_character.py --mesh X.glb --clips clips_default.glb --out Y.glb
```

**To change where a clip comes from, edit one line of `SETS` at the top of `build_clip_sets.py`.** Code-keyed one-shots start and
end in the first pose of whatever `idle` the set uses, so nothing else needs to change.

## The sword arm

All locomotion clips hold the sword in a low trailing guard: arm beside the hip, blade pointing right, down and back. From a
camera behind the character the whole blade is outside the body and shows its flat. In the library clips this is a constant
extra turn of upper arm, forearm and hand (`CARRY` in `library_clips.py`); library `jump_start` and `land` replace the arm motion by
a straight move between the `idle` and `fall` arm poses.

The numbers came from a least-squares fit, run once: blade direction and place of the fist like the code-keyed clips, wrist
within 30 degrees back and 35 sideways, forearm twist within 88 degrees, and a minimum distance to thighs and hips.
To change the look, turn `DEF-hand.R` in `CARRY` a few degrees and run `../anim_codegen/clearance.py CHARACTER.glb --clips SET.glb`.

## Repair of the library gaits

`Jog_Fwd_Loop` and `Sprint_Loop` contain frames in which a dead straight leg bends (or straightens) by 53 to 80 degrees within one
frame. It is in the original keys, both in the 24 and the 30 fps copies, not a resampling fault. `calm_knees` limits the
knee to 24 degrees per frame by bending it slightly earlier, which lifts the foot a few centimetres for a frame or two.

## For the game

- Gaits: blend by speed with one shared phase; in every gait of every set the left foot lands at phase 0 and the right near 0.5.
- `chain_s` in `attack_1`: start `attack_2` there (its first pose is `attack_1`'s pose at that moment). `recover_s`: movement may take over.
- Attacks keep the feet in place; the forward lunge belongs to the game.
- `blend_in_s`: cross-fade into the clip.
