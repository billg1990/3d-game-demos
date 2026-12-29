# Route A previews: the knight built 100% by code

All pictures show `knight_a.glb` from `tools/character-pipeline/routes/a_codegen/`. Poses come from the CC0 Quaternius
Universal Animation Library clips. The sword is a stand-in box.

| file | shows | renderer |
|---|---|---|
| `godot_idle.jpg` | front and back, idle pose, sun + procedural sky | Godot 4.8 Forward+ |
| `godot_bust.jpg` | helm, gorget, pauldrons from about 1.2 m | Godot 4.8 Forward+ |
| `godot_joint_stress.jpg` | hardest poses. Row 1: sword attack at 0.25 s, 0.50 s, 0.58 s (back), 0.58 s (neck). Row 2: jump start, sitting, jog (elbow), jog (knee). Row 3: crouch, roll, death, idle (hand and hip) | Godot 4.8 Forward+ |
| `godot_locomotion.jpg` | walk (back, front), sprint; then landing, jump, sword idle | Godot 4.8 Forward+ |
| `turnaround_idle.jpg` | front, three-quarter, side, back in the idle pose | Cycles |
| `turnaround_rest_tpose.jpg` | the same in the T-pose the file is stored in (pauldrons look stretched here on purpose) | Cycles |
| `game_camera.jpg` | camera 4 m behind and 1.5 m above: jog, and the sword-attack hit frame | Cycles |
| `texture_atlas.jpg` | the painted 2048 px atlas, shrunk: base colour, occlusion/roughness/metallic, normal | - |
| `first_version_idle.jpg` | the very first complete build, before any look-and-fix round | Cycles |
