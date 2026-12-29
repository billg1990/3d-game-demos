# UAL clip previews (route D)

Rendered with Blender Cycles on the UAL mannequin, floor tiles 0.5 m. In loops the first tile is the last frame.

- `idle walk run fall sword_idle sprint .jpg`: loops. `jump_start land attack_1 roll .jpg`: one-shots.
- `blends_into_attack.jpg`: a 0.1 s cross-fade into `attack_1` from idle and from two phases of the run.
- `ual2_attack_1.jpg`, `ual2_attack_2.jpg`, `ual2_blends_into_attack.jpg`: alternative attacks from UAL 2 (`clips_ual2.glb`), shown in place;
  in a game the character travels forward (`travel_m` in the `.json`).
- `run.mp4`, `attack_1.mp4`: the clips in motion.
- `roll` and `sprint` are in the clip library only: the sword cuts the ground in `roll`, the legs jump between single frames in `sprint`.
