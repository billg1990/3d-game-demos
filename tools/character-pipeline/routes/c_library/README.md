# Route C: off-the-shelf CC0 characters as baselines

Two ready-made characters converted by script into files that obey the demo 02 character contract (clip names, `weapon_r`, metres,
faces +Z, no compression), so the game can load either one instead of `warrior.glb`. They are the yardstick for the characters our
agents build themselves (routes A and B). **The models and the motion are not ours**; authors and licences are in [SOURCES.md](SOURCES.md).

| | KayKit Knight | Quaternius ranger |
|---|---|---|
| look | chibi, flat colours | semi-realistic proportions, painted PBR textures |
| output | `warrior_kaykit.glb` + `sword_kaykit.glb` | `warrior_quaternius.glb` (use any contract sword) |
| skeleton | KayKit's own, 21 of 41 bones kept + `weapon_r` | canonical rig, 53 bones + `weapon_r` |
| size | 0.39 MB, 4,712 triangles, 1 material, 1024 px atlas | 3.1 MB, 32,488 triangles, 5 materials, 2048 px and smaller |
| height | 1.50 m (option `--height`) | 1.87 m with the hood |

Same contract does not mean same tuning. Ground speeds at which the feet do not slide: KayKit walk 0.34 and run 2.1 m/s, ranger walk 1.0
and run 6.1 m/s. The KayKit file is also outside the contract's height and triangle range and has its own bone names (validator needs
`--lenient`). The ranger's `attack_2` starts in the end pose of `attack_1`: play it as a combo follow-up, or blend into it.

Pictures: [`../../previews/route_c/`](../../previews/route_c/README.md).

## Rebuild
```
./build_all.sh /some/dir/outside/the/repo      # downloads about 80 MB (pinned commits, sha256 checked), then builds; output in <dir>/out
./make_previews.sh <dir> <sword.glb>           # optional: renders the pictures again (slow, CPU only)
```
Needs the `asset-pipeline` Python (bpy 5.3.1, numpy); set `PY=` if it is not `/opt/venvs/asset-pipeline/bin/python`.
The outputs are not committed. The files in the game folder belong to the integration step.

## What the converters do (`cc0lib.py`, `build_kaykit.py`, `build_quaternius.py`)
Neither edits source curves. They play each source clip, read every bone at 30 fps and write a new action: rotation for every bone,
translation for the hips only, no scale. Bone removal, renaming, trimming and rescaling all become safe that way.

**KayKit.** Keeps body, helmet and cape; drops the second sword and four shields. Accessories that hung on bones become skinned geometry,
so the character is one mesh. IK and control bones go. `weapon_r` is derived from the sword that was in `handslot.r`, including that
bone's own motion. The squash-and-stretch slide of the shoulder and hip joints is dropped to satisfy the contract (up to 6 cm in `run`;
`--keep-stretch` restores it). `--recolour crimson` repaints swatches of the colour atlas.

**Quaternius.** Ranger outfit + the head, eyes, brows and beard of the base character (`--no-hood` swaps in short hair). The body under the
clothes is deleted, `*_leaf_*` end bones are folded into their parents, unused UV sets and vertex colours are removed. The green
cloth is dyed crimson and the grey hair texture is tinted (`--dye none` keeps the green). The right fist is closed in every clip.

### Do Quaternius outfits plug into our rig?
Yes, by script, but it is **more than a rename**:
- UAL animation files (Unreal-style names) and the canonical rig: identical rest pose, 0.00 mm and 0.00 degrees apart on all 53 bones. Pure rename.
- Outfits and base characters: same names and hierarchy, **different rest pose**: joints up to 7.7 cm away, bone axes up to 13 degrees off
  (chest 11, thumbs 13). Copying keys by name bends the chest and thumbs by that much.
- Fix (`--fit orient`, default): keep the mesh as modelled, move our joints to where the outfit has them, keep our axes, scale the hips
  track by leg length (1.07). No vertex moves; canonical clips play as they are.
- `--fit canonical` instead deforms the mesh so that the skeleton is exactly canonical. `--fit rename` keeps the outfit's own axes, for comparison only.

Traps found on the way: the base character has vertex colours and the beard has none, so joining them painted the beard black; the base
character's shoulders poke through the outfit unless the head is cut by skin weights rather than by height; a popular mirror had thrown
the normal and roughness maps away.
