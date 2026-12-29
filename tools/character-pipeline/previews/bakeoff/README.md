# Bake-off pictures (round 1 candidates, drawn by Godot 4.8 Forward+)

Made by the Characters manager with `qa/run_godot_check.py --no-sheets` on the round-1 outputs: same scene, light,
cameras and sword for every candidate (software rendering, lavapipe). Left column or first row is always route A
(knight built 100% by code), the other is route B (MakeHuman body in agent-coded armour) unless stated.

| file | shows |
|---|---|
| `bake_game.jpg` | game camera (4 m behind, 1.5 m up): idle, run, attack hit frame. Left A, right B, both with the library (UAL) clips |
| `bake_front.jpg` | three-quarter idle, bust close-up, attack hit frame from the front. Left A, right B |
| `bake_attacks.jpg` | route A from the game camera, wind-up / fastest-tip frame / follow-through. Row 1 library `Sword_Attack`, row 2 code-keyed `attack_1`, row 3 library 2 `Sword_Regular_A` |
| `bake_loco.jpg` | route A from the game camera: idle, walk, run, fall. Left library clips, right code-keyed clips |

Verdict recorded in `briefs/characters/_common2.md` and in `docs/research/character-pipelines.md`: route A is the default
hero; in every set the sword is hard to see from behind in idle/walk/run, which round 2 addresses.
