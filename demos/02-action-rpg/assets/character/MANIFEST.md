# Warrior characters of demo 02

**The default is `warrior.glb`: a knight in crimson whose mesh, skin weights and textures were written as code by AI agents.** His skeleton
and six of his ten clips come from a free library (Quaternius, CC0). Four alternates show other ways to get a character; key C in the game
switches. All five together: [front and back](../../../../tools/character-pipeline/previews/final/lineup.jpg).

**Agent-made or reused?** "Agents" means written as code by AI agents, without an artist.

| file | mesh | skeleton | skin weights | textures | clips |
|---|---|---|---|---|---|
| `warrior.glb` (default) | agents | Quaternius | agents | agents | `walk run attack_1 attack_2`: agents. `idle sprint jump_start fall land sword_idle`: Quaternius, edited |
| `alternates/warrior_agentmade.glb` | agents | agents (own joint table) | agents | agents | all nine: agents |
| `alternates/warrior_manatarms.glb` | armour, clothes, beard: agents (about 85 % of the triangles). Head, hands, eyes: MakeHuman | Quaternius | hard parts: agents. Soft parts: from MakeHuman | armour, clothes: agents. Skin, eyes: MakeHuman | same as the default |
| `alternates/warrior_ranger.glb` | Quaternius | Quaternius | Quaternius | Quaternius, outfit dyed by agents | all nine: Quaternius, edited |
| `alternates/warrior_kaykit.glb` | KayKit | KayKit | KayKit | KayKit | all eight: KayKit, trimmed |
| `sword.glb` | agents | - | - | agents | - |
| `alternates/sword_kaykit.glb` | KayKit | - | - | KayKit | - |

Everything reused is **CC0 1.0** (public domain dedication); the author credits are kept in each file's `asset.copyright`. In every file the
`weapon_r` bone was added by agents.

**What "100 % agent-made" means for `warrior_agentmade.glb`.** The build reads our own scripts and `rigs/agent_rig.json` and no other file;
`build_all.py` checks this on every run, and a system-call trace of the build confirmed it once. Three things it does not mean:
- The shape tables were first tuned in round 1 around the joints and the body thickness of the Quaternius mannequin, then moved to our own
  joints. No mesh data was copied.
- The bone names and the parent-child structure follow the library's convention. The body proportions of the joint table were written from the
  agent's memory of published figures and were not checked against a source.
- The team had measured library clips, and one motion-capture jog, while the coded jog was being written. Its pace (3.5 m/s) and cadence had been
  set before those captures were measured, and no captured or library key is in it.

In the default set the two coded attacks start and end in the pose of the library `idle`.

## Files

| file | MB | triangles | height | bones | textures |
|---|---|---|---|---|---|
| `warrior.glb` | 4.91 | 29,688 | 1.95 m with plume | 54 | one set, 2048 px |
| `sword.glb` | 0.20 | 1,724 | 0.95 m long | - | one set, 512 x 1024 px |
| `alternates/warrior_agentmade.glb` | 2.76 | 29,688 | 1.97 m with plume | 54 | one set, 1024 px |
| `alternates/warrior_manatarms.glb` | 5.00 | 39,428 | 1.92 m with crest | 54 | armour 2048 px, skin 1024 px, eyes 256 px |
| `alternates/warrior_ranger.glb` | 2.95 | 32,488 | 1.87 m | 54 | five materials, 256 to 2048 px |
| `alternates/warrior_kaykit.glb` | 0.39 | 4,712 | 1.50 m | 22 | colour only, 1024 px |
| `alternates/sword_kaykit.glb` | 0.03 | 300 | 1.08 m long | - | the same picture |
| `characters.json` | 0.01 | | | | |

Together 16.3 MB. A texture set is base colour, normal, and occlusion-roughness-metallic, stored as JPEG. sha256 of every file:
[checksums.sha256](../../../../tools/character-pipeline/checksums.sha256). glTF 2.0 binary, +Y up, metres, feet at the origin, facing +Z,
T-pose at rest. No Draco, meshopt or quantization.

`characters.json` holds per file: `display_name`, `route`, `made_by`, `height_m`, `ground_speed_mps`, `attacks`, `blade` and optional
`sword_file` (read by the game), and `clip_origins`, `clip_lengths_s`, `blend_in_s`, `triangles`, `bones` (for people).

## Skeleton and sword

Scene root `Rig`, then `Skeleton3D`, and `AnimationPlayer` under the scene root. Bones of the first four files: `root`, `DEF-hips`,
`DEF-spine.001/.002/.003`, `DEF-neck`, `DEF-head`, and per side (`.L` = the character's left) `DEF-shoulder`, `DEF-upper_arm`, `DEF-forearm`,
`DEF-hand`, `DEF-f_index|f_middle|f_ring|f_pinky|thumb.01/.02/.03`, `DEF-thigh`, `DEF-shin`, `DEF-foot`, `DEF-toe`. The KayKit knight has its own
names (`hips`, `upperleg.l`, ...).

**`weapon_r`**, child of the right hand in all five files: +Y along the blade, +X the leading edge, +Z the flat on the side of the back of the
hand. A sword attaches with an identity transform (`BoneAttachment3D`, `bone_name = "weapon_r"`). Blade of `sword.glb`: guard at 0.07 m, tip at
0.83 m along +Y. The KayKit knight has his own sword (guard 0.19 m, tip 0.88 m), named in `sword_file`.

**The same clip cannot be moved from the agent-made knight to the others by name**: his bone axes are turned by up to 180 degrees.

## Clips

30 fps, in place: `root` never moves. Rotation on all bones, translation only on the hips. The game's `run` is a jog; `sprint` is the fast run.
In every gait of the first four files the left foot lands at phase 0, so gaits can be mixed at equal phase.

**Loops:** `idle walk run sprint fall sword_idle`. Godot imports every clip with "no loop": **set `loop_mode` in code.**

| clip | default set: `warrior`, `warrior_manatarms` | code set: `warrior_agentmade` | library set: `warrior_ranger` | KayKit |
|---|---|---|---|---|
| `idle` | 2.500 s, `Idle_Loop` | 3.600 s | 2.500 s, `Idle_Loop` | 1.067 s, `Idle` |
| `walk` | 1.000 s, code | 1.000 s | 1.333 s, `Walk_Loop` | 1.067 s, `Walking_B` |
| `run` | 0.733 s, code | 0.733 s | 0.933 s, `Jog_Fwd_Loop` | 0.800 s, `Running_A` |
| `sprint` | 0.933 s, `Jog_Fwd_Loop` | 0.667 s | 0.667 s, `Sprint_Loop` | - |
| `jump_start` | 0.300 s, `Jump_Start` | 0.300 s | 0.300 s, `Jump_Start` | 0.200 s, `Jump_Start` |
| `fall` | 2.500 s, `Jump_Loop` | 1.000 s | 2.500 s, `Jump_Loop` | 1.067 s, `Jump_Idle` |
| `land` | 0.500 s, `Jump_Land` | 0.467 s | 0.500 s, `Jump_Land` | 0.467 s, `Jump_Land` |
| `attack_1` | 1.000 s, code | 1.000 s | 1.000 s, `Sword_Attack` | 1.000 s, `1H_Melee_Attack_Slice_Diagonal` |
| `attack_2` | 1.000 s, code | 1.000 s | - | 1.067 s, `1H_Melee_Attack_Chop` |
| `sword_idle` | 1.667 s, `Sword_Idle` | - | 1.667 s, `Sword_Idle` | - |

**Ground speeds in m/s**, measured on each file: at these speeds the feet do not slide. For another speed, scale the playback rate.

| file | walk | run | sprint |
|---|---|---|---|
| `warrior.glb` | 1.40 | 3.49 | 5.80 |
| `warrior_agentmade.glb` | 1.45 | 3.56 | 5.71 |
| `warrior_manatarms.glb` | 1.40 | 3.48 | 5.79 |
| `warrior_ranger.glb` | 1.03 | 5.97 | 9.16 |
| `warrior_kaykit.glb` | 0.34 | 2.08 | - |

**Attack markers in seconds.** From `chain_s` the next attack may start, from `recover_s` the player may move.

| | hit starts | hit ends | chain | recover |
|---|---|---|---|---|
| default and code set, `attack_1` | 0.300 | 0.467 | 0.600 | 0.667 |
| default and code set, `attack_2` | 0.233 | 0.400 | - | 0.567 |
| ranger, `attack_1` | 0.300 | 0.367 | - | 0.600 |
| KayKit, `attack_1` | 0.350 | 0.450 | 0.550 | 0.667 |
| KayKit, `attack_2` | 0.517 | 0.617 | - | 0.800 |

KayKit's hit windows are measured from the speed of the blade tip; its `chain` and `recover` were chosen by judgement.

**Recommended blend into a clip, in seconds** (not for KayKit; not tuned in the game): `idle walk run sprint` 0.20, `jump_start` 0.06, `fall` 0.10,
`land` 0.05, `attack_1` 0.08, `attack_2` 0.05, `sword_idle` 0.25.

## Import into Godot 4.8

The defaults work, no special `.import` setting is needed. Godot resamples to 30 fps, which is what the clips use, and drops keys it finds redundant. With the
defaults, bones are at most 7 mm from their place in the file, in the agent-made knight at most 16 mm. To switch the key removal off, add to the `.import` file: `_subresources={"nodes": {"PATH:AnimationPlayer": {"optimizer/enabled": false}}}`.
`godot --import` returns 0 even when a file fails, so read its log.

## Known defects

**Default and agent-made knight**
- Skirt panels lift as stiff flaps when a knee comes up, and the plume is rigid: there is no cloth simulation.
- The shoulder plates are open towards the neck. From the front a dark hollow shows.
- Default, `sprint`: the helmet passes up to 2.9 cm through the left shoulder plate; `attack_1` 0.5 cm through the right one. The agent-made knight:
  0.9 cm in `attack_2`. Not noticeable in the pictures we looked at.
- Default: `sprint` (library) leans and bounces more than the coded jog, so the change of style may be felt.
- Agent-made: the dark steel may look black in shade; 12 % of his pixels are near black in our test scene, 5 % for the default.
- For about two frames in the middle of an attack the blade points away from the camera and nearly disappears.
- The coded movements are regular and calm; the idle is quiet.

**Man-at-arms:** the tabard folds sharply between the legs. No moving face. Highest triangle count.

**Ranger:** the library walk slides by up to 4.7 cm per step, and he only walks slowly (1.03 m/s) or runs fast (5.97 m/s), so a normal pace is a mix of the two. In `attack_1`
the blade tip passes 3 cm above the ground, and the feet slide. Not a knight.

**KayKit:** knees snap by up to 67 degrees in one frame in `walk` and `attack_2`, which is a FAIL in our motion check. The original clips have it too, and we did not
repair it. Very small steps. The sword is hidden behind his body from the game camera in `idle` and `walk`, and both attacks happen in front of his wide body, so most of the swing is hidden too. Toy proportions beside a realistic forest.

**All jump clips:** in the first frames of `land` the hanging foot is up to 4 cm below the origin (default knight), because that is the last pose of `fall`.

**Not verified:** a real Mac or graphics card, frame rates, colours in the finished forest. Agents judged stills and measurements; nobody has watched the clips at
real speed. There are no simplified versions for the distance.

## Checks

| file | file rules | movement | in Godot 4.8 |
|---|---|---|---|
| `warrior.glb` | 57 pass, 1 warning | 31 pass, 1 warning | 19 pass |
| `warrior_agentmade.glb` | 53 pass, 3 warnings (lenient) | 29 pass | 18 pass |
| `warrior_manatarms.glb` | 58 pass | 31 pass, 1 warning | 19 pass |
| `warrior_ranger.glb` | 56 pass, 1 warning | 27 pass, 2 warnings | 18 pass |
| `warrior_kaykit.glb` | 39 pass, 12 warnings (lenient) | 20 pass, 3 warnings, **2 fail** (knee snaps) | 17 pass |

"Lenient" turns differences from the shared skeleton into warnings. The agent-made knight fails the strict check on bone axes, KayKit on skeleton and height; both by design.

## Sources and licences

| material | taken from, version | sha256 (start) | licence statement |
|---|---|---|---|
| Quaternius, Universal Animation Library: skeleton | `J-Ponzo/gltf-universal-animation-library`, `e24c23cf` | `0ff075c7` (.gltf), `6e65377d` (.bin) | CC0 text in the repository's `LICENSE` |
| The same library at 30 fps: clips | `Dallolz/moorfall-assets`, `1e83864f` | `69591853` (`UAL1.glb`) | "CC0 1.0 Universal" in the pack's `License.txt`, found next to the byte-identical file in `IBimsHedebe/The-last-World` (`40ff2658`) |
| Quaternius, Modular Character Outfits - Fantasy: ranger outfit | `Mesh2Motion/mesh2motion-assets`, `5f5b2342` | `e1033a21` (.gltf), `5bbb0d42` (.bin) | "This is the standard FREE version ... License: CC0 1.0 Universal" in the pack's `License_Standard.txt` |
| Quaternius, Universal Base Characters: ranger's head, hair, beard | `BoQsc/gpu-marching-cubes`, `54368c08` | `459003f9`, `bf2f46ef` | the same wording in the pack's `License_Standard.txt` |
| KayKit Adventurers 1.0, Kay Lousberg: knight, sword, clips | `KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0`, `672074b7` | `60428e3a` (`Knight.glb`) | "License: (Creative Commons Zero, CC0) ... free to use in personal, educational and commercial projects" in the author's `LICENSE.txt` |
| MakeHuman system assets: skin, eyes | `Makehuman-2/MH2_Asset_Repository_CCO`, release `CC0` | `344e7cae` (.zip) | "All of these assets are CC0." in the pack's `README` |
| MakeHuman body mesh and weights, through MPFB2 2.0.18 | `makehumancommunity/mpfb2`, `30c159e4` | - | assets "released under CC0 1.0 Universal"; "there is no limitation on what you can do with this combined output" in `LICENSE.md` |

Repositories are on github.com. Full fingerprints and the reasoning: [SOURCES.md](../../../../tools/character-pipeline/routes/c_library/SOURCES.md),
[data/README.md](../../../../tools/character-pipeline/data/README.md), [route B](../../../../tools/character-pipeline/routes/b_mpfb/README.md).

- **The Quaternius files come from mirrors.** His own sites were blocked here. His website's source says CC0 for all these packs, and independent mirrors agree with each other.
- Since August 2026 his site also has a "Quaternius Asset License" that forbids passing files on. In the version we read it covers two other packs, none of the ones used here.
- **MPFB2 is GPLv3.** It is a build tool; none of its code is shipped.
- No motion capture ships.

## Rebuild

```bash
/opt/venvs/asset-pipeline/bin/python tools/character-pipeline/build_all.py            # about a minute, offline
/opt/venvs/asset-pipeline/bin/python tools/character-pipeline/build_all.py --verify   # compare byte by byte, change nothing
```

This rebuilds `warrior.glb`, `warrior_agentmade.glb`, `sword.glb` and `characters.json`. The other three characters are committed as finished files because their sources are
80 and 430 MB of downloads; two options rebuild them as well, byte-identical when tested: [pipeline README](../../../../tools/character-pipeline/README.md).
