# Preview pictures of the forest kit

Pictures for people; no game reads them. One line per file. **Final** means: shows the kit of 29 Dec 2026 as it is in
`shared/forest-kit/`. All paths of scripts are inside `tools/forest-kit/`.

The `level_view_*` pictures are renders by Blender, not screenshots of a game. They use the kit's own models, ground
textures, sky, fog and placement, so a screenshot from the same named camera should show every tree in the same place.
Brightness, water and leaf light are each renderer's own.

## Level: 3D pictures from the named cameras in `map.json`

Made by `forestgen/blender_scene.py --models` (Blender Cycles).
`build_level.py --views all` renders them again with the same settings. Without `--models` the tool draws stand-in
shapes and writes `level_standin_<name>.jpg`, so it cannot replace these.

| File | Shows | State |
|---|---|---|
| [`level_view_spawn_eye.jpg`](level_view_spawn_eye.jpg) | From the player's start at eye height, looking north; four round markers stand where the range targets go | final |
| [`level_view_bridge_eye.jpg`](level_view_bridge_eye.jpg) | Upstream from the bridge, over the rail | final |
| [`level_view_river_bank_low.jpg`](level_view_river_bank_low.jpg) | Along the north bank, looking downstream from near the bridge | final |
| [`level_view_forest_interior.jpg`](level_view_forest_interior.jpg) | Inside the northern pine wood | final |
| [`level_view_overview_oblique.jpg`](level_view_overview_oblique.jpg) | The whole level from the south, 122 m up | final |
| [`level_view_glade_targets.jpg`](level_view_glade_targets.jpg) | From the start clearing looking west towards target 2 | final |
| [`level_view_border_check.jpg`](level_view_border_check.jpg) | The west edge of the playable area, looking outwards: is the end of the world hidden? | final |
| [`level_view_trail_to_bridge.jpg`](level_view_trail_to_bridge.jpg) | The main trail as it comes down to the bridge | final |
| [`level_view_ford_eye.jpg`](level_view_ford_eye.jpg) | The ford (shallow crossing) with its stepping stones | final |
| [`level_view_spawn_third_person.jpg`](level_view_spawn_third_person.jpg) | The start from behind a 1.8 m stand-in for the player | final |
| [`level_view_outcrop_view.jpg`](level_view_outcrop_view.jpg) | From the rocky viewpoint back towards the river | final |
| [`level_view_overview_top.jpg`](level_view_overview_top.jpg) | The whole level from straight above, north up | final |

## Level: maps

Made by `build_level.py` (`forestgen/previews.py`), at the final build.

| File | Shows | State |
|---|---|---|
| [`level_overview.jpg`](level_overview.jpg) | Labelled map: trees by kind, trails, targets, landmarks, cameras | final |
| [`level_height.png`](level_height.png) | Ground height | final |
| [`level_splat.png`](level_splat.png) | Where the ground is grass, dirt, rock or sand | final |
| [`level_density.png`](level_density.png) | How densely trees and grass tufts stand | final |
| [`level_walkable.png`](level_walkable.png) | Where a player can walk from the start | final |
| [`level_river_sections.png`](level_river_sections.png) | Cuts through the river bed, the bridge and the ford | final |

## Ground, sky and water textures

Made by `build_textures.py --previews` (`_tile`, `_close`, sky, water) and `--eye-previews` (`_eye`, blend).

| File | Shows | State |
|---|---|---|
| [`tex_grass_tile.jpg`](tex_grass_tile.jpg) | Grass: 3 x 3 repeats, colour and lit, to look for seams | final |
| [`tex_dirt_tile.jpg`](tex_dirt_tile.jpg) | Dirt: 3 x 3 repeats, colour and lit, to look for seams | final |
| [`tex_rock_tile.jpg`](tex_rock_tile.jpg) | Rock: 3 x 3 repeats, colour and lit, to look for seams | final |
| [`tex_sand_tile.jpg`](tex_sand_tile.jpg) | Sand: 3 x 3 repeats, colour and lit, to look for seams | final |
| [`tex_grass_close.jpg`](tex_grass_close.jpg) | Grass: 1.5 m of ground enlarged; colour, lit, normal map | final |
| [`tex_dirt_close.jpg`](tex_dirt_close.jpg) | Dirt: 1.5 m of ground enlarged; colour, lit, normal map | final |
| [`tex_rock_close.jpg`](tex_rock_close.jpg) | Rock: 1.5 m of ground enlarged; colour, lit, normal map | final |
| [`tex_sand_close.jpg`](tex_sand_close.jpg) | Sand: 1.5 m of ground enlarged; colour, lit, normal map | final |
| [`tex_grass_eye.jpg`](tex_grass_eye.jpg) | Grass ground seen from 1.7 m | final |
| [`tex_dirt_eye.jpg`](tex_dirt_eye.jpg) | Dirt ground seen from 1.7 m | final |
| [`tex_rock_eye.jpg`](tex_rock_eye.jpg) | Rock ground seen from 1.7 m | final |
| [`tex_sand_eye.jpg`](tex_sand_eye.jpg) | Sand ground seen from 1.7 m | final |
| [`tex_grass_eye_second.jpg`](tex_grass_eye_second.jpg) | Grass ground from 1.7 m, with a second, larger repeat mixed in with distance | final |
| [`tex_dirt_eye_second.jpg`](tex_dirt_eye_second.jpg) | Dirt ground from 1.7 m, with a second, larger repeat mixed in with distance | final |
| [`tex_rock_eye_second.jpg`](tex_rock_eye_second.jpg) | Rock ground from 1.7 m, with a second, larger repeat mixed in with distance | final |
| [`tex_sand_eye_second.jpg`](tex_sand_eye_second.jpg) | Sand ground from 1.7 m, with a second, larger repeat mixed in with distance | final |
| [`tex_ground_blend_eye.jpg`](tex_ground_blend_eye.jpg) | All four ground layers mixed, from 1.7 m | final |
| [`tex_sky_views.jpg`](tex_sky_views.jpg) | The sky panorama in six directions and flat | final |
| [`tex_water_normal.jpg`](tex_water_normal.jpg) | Water ripples, 3 x 3 repeats and lit | final |

## Trees

Made by `build_trees.py --previews` (`treegen/previews.py`); `tree_godot_check.png`: `treegen/godot_check.py`.

| File | Shows | State |
|---|---|---|
| [`tree_sheet.jpg`](tree_sheet.jpg) | All ten tree models (near and far versions) with triangle counts | final ¹ |
| [`tree_grove_eye.jpg`](tree_grove_eye.jpg) | A test grove from 1.7 m | final ¹ |
| [`tree_grove_far.jpg`](tree_grove_far.jpg) | The same from far away, far versions only | final ¹ |
| [`tree_lod_compare.jpg`](tree_lod_compare.jpg) | Near and far versions side by side at 30 m and more | final ¹ |
| [`tree_wind_strip.jpg`](tree_wind_strip.jpg) | Wind movement, four times exaggerated | final ¹ |
| [`tree_oak_a_full.jpg`](tree_oak_a_full.jpg) | Large oak: whole tree with a 1.8 m figure | final ¹ |
| [`tree_oak_a_eye.jpg`](tree_oak_a_eye.jpg) | Large oak: trunk at eye height | final ¹ |
| [`tree_oak_a_below.jpg`](tree_oak_a_below.jpg) | Large oak: crown from below | final ¹ |
| [`tree_oak_b_full.jpg`](tree_oak_b_full.jpg) | Small oak: whole tree with a 1.8 m figure | final ¹ |
| [`tree_oak_b_eye.jpg`](tree_oak_b_eye.jpg) | Small oak: trunk at eye height | final ¹ |
| [`tree_oak_b_below.jpg`](tree_oak_b_below.jpg) | Small oak: crown from below | final ¹ |
| [`tree_birch_a_full.jpg`](tree_birch_a_full.jpg) | Birch: whole tree with a 1.8 m figure | final ¹ |
| [`tree_birch_a_eye.jpg`](tree_birch_a_eye.jpg) | Birch: trunk at eye height | final ¹ |
| [`tree_birch_a_below.jpg`](tree_birch_a_below.jpg) | Birch: crown from below | final ¹ |
| [`tree_pine_a_full.jpg`](tree_pine_a_full.jpg) | Tall pine: whole tree with a 1.8 m figure | final ¹ |
| [`tree_pine_a_eye.jpg`](tree_pine_a_eye.jpg) | Tall pine: trunk at eye height | final ¹ |
| [`tree_pine_a_below.jpg`](tree_pine_a_below.jpg) | Tall pine: crown from below | final ¹ |
| [`tree_pine_b_full.jpg`](tree_pine_b_full.jpg) | Small pine: whole tree with a 1.8 m figure | final ¹ |
| [`tree_pine_b_eye.jpg`](tree_pine_b_eye.jpg) | Small pine: trunk at eye height | final ¹ |
| [`tree_pine_b_below.jpg`](tree_pine_b_below.jpg) | Small pine: crown from below | final ¹ |
| [`tree_atlas_oak.png`](tree_atlas_oak.png) | Oak leaf pictures on grey and magenta | final |
| [`tree_atlas_birch.png`](tree_atlas_birch.png) | Birch leaf pictures on grey and magenta | final |
| [`tree_atlas_pine.png`](tree_atlas_pine.png) | Pine leaf pictures on grey and magenta | final |
| [`tree_bark_oak_tile.jpg`](tree_bark_oak_tile.jpg) | Oak bark, 2 x 2 repeats | final |
| [`tree_bark_birch_tile.jpg`](tree_bark_birch_tile.jpg) | Birch bark, 2 x 2 repeats | final |
| [`tree_bark_pine_tile.jpg`](tree_bark_pine_tile.jpg) | Pine bark, 2 x 2 repeats | final |
| [`tree_godot_check.png`](tree_godot_check.png) | The trees drawn by Godot 4.8 with its stock materials | final |

## Rocks, log, stump, bridge

Made by `build_props.py --previews` (`propgen/previews.py`).

| File | Shows | State |
|---|---|---|
| [`prop_sheet.jpg`](prop_sheet.jpg) | All eight models with triangle counts, and their textures | final |
| [`prop_rock_a.jpg`](prop_rock_a.jpg) | Rock a, two sides | final |
| [`prop_rock_b.jpg`](prop_rock_b.jpg) | Rock b, two sides | final |
| [`prop_rock_c.jpg`](prop_rock_c.jpg) | Rock c, two sides | final |
| [`prop_rock_d.jpg`](prop_rock_d.jpg) | Rock d, two sides | final |
| [`prop_rock_e.jpg`](prop_rock_e.jpg) | Rock e, two sides | final |
| [`prop_rocks_group.jpg`](prop_rocks_group.jpg) | The five rocks together | final |
| [`prop_log.jpg`](prop_log.jpg) | Fallen log | final |
| [`prop_stump.jpg`](prop_stump.jpg) | Tree stump | final |
| [`prop_bridge_eye.jpg`](prop_bridge_eye.jpg) | On the bridge, along the deck | final |
| [`prop_bridge_side.jpg`](prop_bridge_side.jpg) | The bridge from the side | final |
| [`prop_bridge_under.jpg`](prop_bridge_under.jpg) | Under the bridge | final |
| [`prop_godot_check.png`](prop_godot_check.png) | The props drawn by Godot 4.8 with its stock materials | final models (worker's report) |
| [`prop_rock_tile_vs_baked.jpg`](prop_rock_tile_vs_baked.jpg) | Experiment (`propgen/bake_experiment.py`): repeating rock texture against one baked for the rock | earlier state: before the last moss change |

## Small plants

Made by `build_plants.py --previews` (`plantgen/previews.py`).

| File | Shows | State |
|---|---|---|
| [`plant_sheet.jpg`](plant_sheet.jpg) | All seven models with triangle counts | final ¹ |
| [`plant_atlas.png`](plant_atlas.png) | The shared leaf picture, also at reduced sizes | final |
| [`plant_bush_a.jpg`](plant_bush_a.jpg) | Large bush, two views | final model, picture taken minutes before the last rebuild of `plants.glb` ¹ |
| [`plant_bush_b.jpg`](plant_bush_b.jpg) | Small bush with berries, two views | final model, picture taken minutes before the last rebuild of `plants.glb` ¹ |
| [`plant_fern_a.jpg`](plant_fern_a.jpg) | Fern, two views | final model, picture taken minutes before the last rebuild of `plants.glb` ¹ |
| [`plant_flower_a.jpg`](plant_flower_a.jpg) | Flowers, two views | final model, picture taken minutes before the last rebuild of `plants.glb` ¹ |
| [`plant_grass_tuft_a.jpg`](plant_grass_tuft_a.jpg) | Green grass tuft, two views | final model, picture taken minutes before the last rebuild of `plants.glb` ¹ |
| [`plant_grass_tuft_b.jpg`](plant_grass_tuft_b.jpg) | Tall dry grass tuft, two views | final ¹ |
| [`plant_reed_a.jpg`](plant_reed_a.jpg) | Reeds, two views | final model, picture taken minutes before the last rebuild of `plants.glb` ¹ |
| [`plant_meadow_eye.jpg`](plant_meadow_eye.jpg) | 600 tufts on the kit's grass, from 1.7 m | final ¹ |
| [`plant_meadow_third.jpg`](plant_meadow_third.jpg) | The same from behind the player | final ¹ |
| [`plant_meadow_flat.jpg`](plant_meadow_flat.jpg) | The same on one flat colour | final ¹ |
| [`plant_forest_floor.jpg`](plant_forest_floor.jpg) | Ferns and bushes on forest floor | final ¹ |
| [`plant_reeds_water.jpg`](plant_reeds_water.jpg) | Reeds in shallow water | final ¹ |
| [`plant_grass_compare.jpg`](plant_grass_compare.jpg) | Experiment: four ways to build a grass tuft at 1, 4 and 15 m | experiment |
| [`plant_godot_check.png`](plant_godot_check.png) | 2,000 tufts in Godot 4.8 with corrected light on leaf backs | final |
| [`plant_godot_backfaces.jpg`](plant_godot_backfaces.jpg) | Left with that correction, right Godot's stock material: half of the grass goes black | experiment |

## Alternatives we did not use

Made by `alternatives/render_sheet.py` ([notes](../alternatives/NOTES.md)).

| File | Shows | State |
|---|---|---|
| [`alt_cc0_quaternius_megakit_sheet.jpg`](alt_cc0_quaternius_megakit_sheet.jpg) | Quaternius Stylized Nature MegaKit (free, CC0): contact sheet | not in the kit |
| [`alt_cc0_quaternius_megakit_grove_eye.jpg`](alt_cc0_quaternius_megakit_grove_eye.jpg) | Quaternius Stylized Nature MegaKit (free, CC0): grove from 1.7 m | not in the kit |
| [`alt_cc0_quaternius_megakit_ground_eye.jpg`](alt_cc0_quaternius_megakit_ground_eye.jpg) | Quaternius Stylized Nature MegaKit (free, CC0): close up | not in the kit |
| [`alt_cc0_quaternius_ultimate_sheet.jpg`](alt_cc0_quaternius_ultimate_sheet.jpg) | Quaternius Ultimate Stylized Nature (free, CC0): contact sheet | not in the kit |
| [`alt_cc0_quaternius_ultimate_grove_eye.jpg`](alt_cc0_quaternius_ultimate_grove_eye.jpg) | Quaternius Ultimate Stylized Nature (free, CC0): grove from 1.7 m | not in the kit |
| [`alt_cc0_kenney_nature_sheet.jpg`](alt_cc0_kenney_nature_sheet.jpg) | Kenney Nature Kit (free, CC0): contact sheet | not in the kit |
| [`alt_cc0_kenney_nature_grove_eye.jpg`](alt_cc0_kenney_nature_grove_eye.jpg) | Kenney Nature Kit (free, CC0): grove from 1.7 m | not in the kit |
| [`alt_gen_eztree_sheet.jpg`](alt_gen_eztree_sheet.jpg) | Trees from the EZ-Tree generator | not in the kit |
| [`alt_gen_eztree_grove_eye.jpg`](alt_gen_eztree_grove_eye.jpg) | EZ-Tree grove from 1.7 m | not in the kit |
| [`final_compare_megakit.jpg`](final_compare_megakit.jpg) | Our rocks, fern and bushes above, the MegaKit's below; same light, ground, camera and height. Made by a one-off script (worker 08), not in the repository | top row final kit, bottom row not in the kit |

¹ Right shapes, colours a little too dark in the creases: the preview scripts multiply the baked shading (`COLOR_0`) into the
colour although Blender 5.3's importer has already done it, so it counts twice. The models are not affected.
