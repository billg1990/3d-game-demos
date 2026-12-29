# Previews: QA tools

Output of `tools/character-pipeline/qa/` on the placeholder warrior (Quaternius mannequin, CC0, with the clips and sword
of worker 01 as of 2026-12-29, warrior.glb sha256 `a6c7cc1a...`). All pictures were drawn by Godot 4.8 itself
(Forward+, software Vulkan).

| file | shows |
|---|---|
| `godot_views.jpg` | rest pose front and back (the post is 1.8 m, a mark every 0.3 m), idle front, back, three-quarter, fall |
| `godot_game_camera.jpg` | camera 4 m behind and 2.5 m up: idle, walk, run, fall, attack wind-up, attack at the fastest blade speed |
| `sheet_attack_1.jpg`, `sheet_walk.jpg` | contact sheets as the tool writes them, one per clip; ground lines are 1 m apart |
| `godot_materials_and_renderers.jpg` | test materials: steel and red cloth in Forward+, the same in Mobile, mannequin in Forward+, the same in Mobile (too dark: no diffuse sun), striped vertex colours with alpha-blended joints, KayKit Knight (CC0) loaded with `--map` |
| `validator_placeholder.txt`, `metrics_placeholder.txt`, `godot_check_placeholder.txt` | the printed reports for the same file |
