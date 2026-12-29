# Route D previews: real motion capture next to the other two sources

The code-built knight of route A (round 1 version), Blender Cycles. One row per source; times are seconds into each clip, and
each clip has its own length, so columns do not match in time. In the run sheets the first picture is the last frame of the loop.
**None of the motion-capture clips ships.** Capture data: CMU Graphics Lab Motion Capture Database, takes 35_26 and 02_08.

| file | shows |
|---|---|
| `run_mocap_library_code.jpg` | run from the side. Row 1 captured jog (3.5 m/s), row 2 library `Jog_Fwd_Loop` (5.9 m/s), row 3 the code-keyed run of round 1 (4.6 m/s) |
| `run_from_behind.jpg` | row 1 captured jog with limb directions matched to the actor, row 2 the same without that step, row 3 code-keyed |
| `sword_mocap_library_code.jpg` | row 1 a captured practice sword cut, row 2 library `Sword_Attack`, row 3 code-keyed `attack_1` of round 1 |
| `doc_candidates.jpg` | the four character candidates of round 1 side by side, cut from `../bakeoff/bake_front.jpg` (Godot) and the `../route_c/*_turnaround_idle.jpg` sheets (Blender); lighting and scale differ. Used by the research document |

Made with `../../routes/d_mocap/preview_mocap.py`.
