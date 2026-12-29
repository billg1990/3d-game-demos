# Route C previews: two ready-made CC0 characters on our contract

Models and motion by Kay Lousberg (KayKit) and Quaternius, CC0 1.0; conversion by script
([`routes/c_library/`](../../routes/c_library/README.md)). Blender Cycles renders unless stated. Ground squares are 0.5 m.

| file | shows |
|---|---|
| `godot_both_with_sword.jpg` | **Godot 4.8** (Forward+): both files as the game would load them, sword on a `BoneAttachment3D` at `weapon_r`; idle and attack |
| `godot_both_with_box_sword.jpg` | the same with a plain box sword (blade +Y, identity transform): proves the `weapon_r` convention on both rigs |
| `scale_vs_1.8m_box.jpg` | KayKit at 1.50 m, a 1.8 m box, the ranger at 1.87 m, a small 6 m tree |
| `kaykit_turnaround_idle.jpg`, `quaternius_turnaround_idle.jpg` | front, three-quarter, side, back in `idle` |
| `kaykit_turnaround_rest.jpg`, `quaternius_turnaround_rest.jpg` | the same in the T-pose |
| `kaykit_game_camera.jpg`, `quaternius_game_camera.jpg` | from 4 m behind, slightly above, while running |
| `kaykit_joints.jpg`, `quaternius_joints.jpg` | joint close-ups in poses from the attack, run and landing |
| `*_clips_loops.jpg` | `idle`, `walk`, `run`, `fall`; the last picture repeats frame 0 so that a loop pop would show |
| `*_clips_oneshots.jpg` | `jump_start`, `land`, `attack_1`, `attack_2` |
| `kaykit_recolour_before_after.jpg` | re-dress by script: four leather swatches of the colour atlas repainted crimson |
| `quaternius_fit_orient_vs_canonical.jpg` | top: our joints moved to the outfit (default); bottom: the outfit deformed onto the canonical joints |

The sword held by the ranger is the one built by code in this pipeline (`sword/`), not a Quaternius model.
