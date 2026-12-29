# Warrior character files

**PLACEHOLDER: Quaternius UAL mannequin (CC0), to be replaced; skeleton, clip names, `weapon_r` and scale are final.**

| file | size | content |
|---|---|---|
| `warrior.glb` | 0.67 MB | one skinned mesh (`Mannequin`, 13,743 triangles, 2 flat-colour materials), 54 bones, 8 clips. 1.83 m tall, feet at the origin, faces +Z, T-pose rest |
| `sword.glb` | 0.19 MB | one-handed sword, 0.95 m, 1,724 triangles, one material with a 512x1024 atlas (base colour, occlusion-roughness-metallic, normal). Grip at the origin, blade along +Y, edges face +X and -X, flats +Z and -Z |

glTF 2.0 binary, +Y up, metres, no Draco, no meshopt, no quantization. Rebuild (seconds, offline, byte-identical):
`/opt/venvs/asset-pipeline/bin/python tools/character-pipeline/build_all.py` (`--verify` compares).

## Who made what

| part | made by |
|---|---|
| mannequin mesh, 53-bone skeleton, underlying motion of all clips | **third party**: Quaternius, *Universal Animation Library* standard, CC0 1.0, through the mirror github.com/J-Ponzo/gltf-universal-animation-library, commit `e24c23cf`. Details and checksums: `tools/character-pipeline/data/README.md` |
| sword (geometry, UVs, textures), `weapon_r` bone, sword-carry pose offsets, clip trims, retiming, blends, timing markers, all tools | AI agents, as code in `tools/character-pipeline/` |

## Skeleton

Godot path from the scene root: `Rig/Skeleton3D`; player: `AnimationPlayer`. Bones: `root`, `DEF-hips`, `DEF-spine.001/.002/.003`,
`DEF-neck`, `DEF-head`, and per side (`.L` = the character's left, `.R`): `DEF-shoulder`, `DEF-upper_arm`, `DEF-forearm`, `DEF-hand`,
`DEF-f_index|f_middle|f_ring|f_pinky|thumb.01/.02/.03`, `DEF-thigh`, `DEF-shin`, `DEF-foot`, `DEF-toe`; plus **`weapon_r`**
(child of `DEF-hand.R`): +Y along the blade, +X the leading edge, +Z the flat on the back-of-hand side. `sword.glb` attaches with an
identity transform (`BoneAttachment3D`, `bone_name = "weapon_r"`).

## Clips (30 fps, in-place, `root` never moves)

Rotation tracks on all bones, translation only on `DEF-hips` (and a constant one on `root`), no scale. The right hand is a fist around the grip
in every clip. Godot does not loop these names by itself: set `loop_mode` in code.

| clip | source clip | length s | loop | natural ground speed | notes |
|---|---|---|---|---|---|
| `idle` | Idle_Loop | 2.500 | yes | - | |
| `walk` | Walk_Loop | 1.333 | yes | 1.1 m/s | starts at left-foot contact |
| `run` | Jog_Fwd_Loop | 0.933 | yes | 5.9 m/s | starts just before left-foot contact |
| `jump_start` | Jump_Start, 0.07 to 0.42 s | 0.300 | no | - | no crouch; last key = first key of `fall` |
| `fall` | Jump_Loop | 2.500 | yes | - | hips raised 12 cm so the lower foot stays near the origin |
| `land` | Jump_Land, 0 to 0.90 s | 0.500 | no | - | first key = `fall`, last key = `idle`; crouch reduced to about half |
| `attack_1` | Sword_Attack, 0.04 to 1.33 s | 1.000 | no | - | diagonal cut from high right to low left; see below |
| `sword_idle` | Sword_Idle | 1.667 | yes | - | optional; `attack_1` starts and ends in this stance |

At any other game speed, scale the playback rate by (game speed / natural speed), otherwise the feet slide.

`attack_1` markers in seconds: wind-up ends 0.233, **hit window 0.267 to 0.367** (blade tip above 15 m/s, edge first; fastest at 0.30),
follow-through held until 0.50, may be cancelled from 0.55, ends 1.000. The same numbers for programs: `tools/character-pipeline/clips_ual/clips_ual.json`.

Recommended cross-fades (s): idle/walk/run 0.15 to 0.2 (synchronised), to `jump_start` 0.05, `jump_start` to `fall` 0 to 0.05, `fall` to `land` 0.05,
`land` to `idle` 0.1 (to `run` 0.15, allowed from 0.2 on), to `attack_1` 0.08 to 0.1, `attack_1` to `idle`/`run` 0.2.
