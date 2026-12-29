# Code-keyed animation clips next to the library clips

**Round 1 pictures.** They show the first version of the code-keyed clips. The current ones are in `../clip_sets/`.

Grey mannequin with the character's **right side orange, left side blue** and a stand-in sword, so limbs are easy to tell
apart. The mannequin and the library clips are Quaternius Universal Animation Library (CC0); every motion labelled
"ours" was written as code (`../../anim_codegen/`).

| File | Shows |
|---|---|
| `compare_<clip>.jpg` | Rows 1 and 2: ours, from the side and from the front right. Rows 3 and 4: the library clip from the same views. Frames are evenly spaced over each clip's own length, so the same column is not the same second. In loops the last picture repeats the first. |
| `sheet_attack_1_strike.jpg` | `attack_1`, frames 6 to 18 one by one (0.20 to 0.60 s): wind-up, strike, follow-through. From the front right and from behind. |
| `sheet_attack_2.jpg` | `attack_2`, the backhand that chains from `attack_1`; no library counterpart was compared. From the front left and from behind. |
| `videos/<clip>.mp4` | Ours left, library right, at real speed. Side view above, view from behind below. The floor tiles move at the stated ground speed, so a sliding foot would show. |

The library clips are shown untrimmed and without the grip correction of `../../clips_ual/`, so the sword in them is only
an indication: those clips were not made for a sword (except the attack).

The scripts that drew them were replaced; `preview.py` and `video.py` in `../../anim_codegen/` now draw any character without Blender.
