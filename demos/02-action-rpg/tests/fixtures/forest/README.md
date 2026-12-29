# Test forest

A 100 m map in exactly the format of the real forest kit
([`map.schema.md`](../../../../../shared/forest-kit/map.schema.md)), used by `tests/test_forest_map.gd`,
`tests/test_world.gd` and by the game when `assets/forest/` is missing. Written by
[`make_forest_fixture.py`](../make_forest_fixture.py); do not edit the files by hand. Two runs of the script gave
byte-identical files, the `.glb` included.

North is -Z, east is +X, metres. Known places:

| What | Where |
|---|---|
| World, playable area | x and z from -50 to 50; walkable from -40 to 40; 201 x 201 heights, 0.5 m apart |
| Spawn | (0, 1.0, 20), facing north (yaw pi); flat for 8 m around |
| River | flows west to east along z = -10, water level -0.6; bed is flat for 2.5 m on each side of the centreline |
| Deep stretch | 1.2 m deep, for example at (0, -10) and (-20, -10) |
| Ford | (25, -10): 0.2 m deep for x from 21 to 29 |
| Bridge | centre (0, 0.4, -10): the deck's top is at y = 0.4, 2.4 m wide, from z = -16 to z = -4; rails 1 m high at x = -1.1 and 1.1; ground at both ends is 2 cm lower |
| 20 degree slope | rises towards the west from x = -20 to x = -36, full height for z from 4 to 36 (test at z = 15) |
| 50 degree bank | rises towards the east from x = 30 to x = 32.5 for z from 8 to 32 (test at z = 15) |
| Trunks | `tree_fixture` at (12, 14) with scale 1.0 and at (-12, 14) with scale 1.25; `tree_oak_x` at (14, 26) with scale 1.0 |
| Rock, log | `rock_x` at (-8, 26); `log_x` at (16, 4), turned by 90 degrees, so it lies along x |
| Targets | (-15, -25) facing south (yaw 0), at the height of the ground; (6, 27) with yaw 2.5, **3 m above the ground** on purpose |
| Meadow | dense grass from (-6, 24) to (-1, 27.2) |
| Orientation marks | dirt arrow from (0, 18) to (0, 4) pointing north, and an upright letter N to the east of it |

`models/tree_fixture.glb` is the only model file (two levels of detail, bark and leaves, vertex colours, wind weights in
the second UV set). All other models are missing on purpose, so that the stand-ins are tested too.
