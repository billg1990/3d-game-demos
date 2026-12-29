# How the rifle model is built

Everything here is code: no modelling program is opened and no picture is drawn by hand. `rifle_model.build()` runs four steps:

| step | file | in -> out |
|---|---|---|
| parts | `parts.py` (shapes), `kit.py` (tools) | 2D outlines -> closed, bevelled solids, each tagged with a glTF node and a surface |
| atlas | `atlas.py`, `layout.py` | all parts -> one mesh without buried faces -> one UV atlas |
| masks | `atlas.py` | Cycles bakes **facts about the geometry**: normal, occlusion, position, facing, part numbers; plus the distance to the nearest convex edge |
| paint | `paint.py` | masks -> base colour, normal and occlusion/roughness/metallic images, in numpy |

Dimensions, pivots and node names that the animation or the game depend on come from `../rifle_spec.py`. The rest are local decisions in `parts.py`.

## Working on it

`PY=/opt/venvs/asset-pipeline/bin/python`, `W` = a scratch directory, `H` = a directory with the `shot.js` / `validate.js` viewer (or leave out `--harness` and add `--skip-web`).

    $PY build_model.py W --quality clay --skip-web                         # shapes only, seconds
    $PY build_model.py W --quality draft --texture-size 1024 --skip-web    # first look at the paint
    $PY build_model.py W --harness H                                       # full quality and all checks

    $PY render_model.py W/rifle_static.glb OUT --three H --textures W --animated RIFLE.glb --before OLDER.glb   # the pictures in ../previews

`W/bake/` caches the UV layout (keyed by the geometry and `layout.py`) and the bakes (keyed by the mesh, size and quality).
So **a change in `paint.py` costs one to two minutes, a change in `parts.py` costs a new layout and new bakes** (5 to 15 minutes at full quality, depending on what else runs).
Settle the shapes in clay first, in the camera positions the game uses, then paint. Clay does not show paint, so also check that no new part covers a marking.
The cache files are large (about 250 MB each at 2048); delete old ones from your scratch directory.

## Adding a part

    outline = fillet([(y, z), ...], 0.002)                        # side view, corners rounded
    plate = extrude("name", outline, "x", -W - 0.001, -W + 0.002) # thickness, from outside to inside the wall
    plate = cut(plate, extrude(...))                              # holes and pockets
    b.add(plate, "metal_black", round_by=0.0005)                  # surface name, bevel; node=S.MAGAZINE for a moving part

- Every part must be a closed solid. Parts may overlap; `atlas.cull()` removes triangles that lie inside another solid of the same node.
- Let a part start a little inside its neighbour. Two faces in the same plane flicker (this happened on the magazine's feed lips).
- Texture resolution is not set by hand. `layout.py` works out, for each triangle, how sharp it must be for the closest camera position that sees it (`VIEWPOINTS`). Pass `boost=1.4` for parts with small print. If the clips move the rifle to very different places, update `VIEWPOINTS`.
- Keep every strip between two bevelled edges wider than both bevels together. Otherwise the bevels cross and the strip folds over: the mesh is still closed, but part of it faces inwards, and the
  player sees a bright slit. Blender's "clamp overlap" does not prevent it. `build_model.py` reports it as "folds back on itself"; make the strip wider or the bevel smaller.
- Budget: 40,000 triangles, and 39,915 are used. Something has to go before something new comes in. A small screw costs about 100, a bevelled slot 50 to 100. Rounded edges of small or distant things can come from the normal map (leave out `round_by`).

## Adding a marking or a surface

- Markings: append a `Marking(draw, centre, size, along, normal)` in `paint.markings()`. It is projected onto the surface within 0.8 mm of `centre`. The build prints `marking hits no surface` when the centre is wrong. Letters below 3 mm are not readable in the game.
- Surfaces: a row in `SURFACES`. Wear is `wear` times a mask from edge distance, noise and the list `RUBBED` (boxes where hands, the handle, the magazine or cases rub). To give a place a history, add a box there.

## Conventions and traps

- Blender axes in all code: +X right, +Y muzzle, +Z up, metres. The exporter converts.
- One opaque material for all mesh nodes, one blended material for `optic_glass`. A second material on a mesh would split the node in Three.js.
- Deleting faces bends the custom normals of their neighbours in Blender. `keep_normals()` / `restore_normals()` work around it.
- Emission bakes cannot store negative numbers, so positions are baked with an offset.
- Baked "inside" occlusion is a poor edge mask: thin walls and overlapping solids count as edges, and pocket floors were painted as bare metal. The distance to real mesh edges replaced it.
- A wear line thinner than a texel turns into dots. Line widths are limited by the local texel size.
- Soft light/dark blotches on brown polymer read as **wood**. Keep polymer variation weak and fine.
- Fully metallic dark surfaces go black where there is little to reflect; coated metals use 0.5 to 0.6.
- Iterating over sets of bmesh elements and `bmesh.ops.bevel` are not repeatable between runs. Use modifiers, lists and index order.
- `cull()` decides from sample points. If a part shows a hole where three parts meet, a face was removed whose open strip lies between the samples.
- The hole test in `../viewer/verify.js` asks for a full cross of 5 pixels at 640x360, so it does not see slits thinner than about 3 pixels.
- Judge in Three.js with the game's camera, not in a beauty render.
