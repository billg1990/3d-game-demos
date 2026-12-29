# Forest kit

The scripts that make `shared/forest-kit/`: one small forest level with a river, described once and loaded by two
games that use different engines, [`demos/02-action-rpg`](../../demos/02-action-rpg) (Godot 4.8) and
[`demos/03-forest-fps`](../../demos/03-forest-fps) (Three.js). Everything is made from code with fixed seeds: no
downloaded models, no photos, no hand-edited files.

- What is in the kit, with sizes, checksums and triangle counts:
  [`shared/forest-kit/MANIFEST.md`](../../shared/forest-kit/MANIFEST.md)
- The contract for programs that read the kit:
  [`shared/forest-kit/map.schema.md`](../../shared/forest-kit/map.schema.md)
- How it was made, what went wrong and what to do next time:
  [`docs/research/environment-pipelines.md`](../../docs/research/environment-pipelines.md)

**Words used here.** *GLB*: a 3D model file that both engines read. *Heightmap*: a grid of numbers, one ground height
per point. *Splat map*: a picture whose colours say where the ground is dirt, rock or sand. *Instance*: one placed
copy of a model. *LOD* (level of detail): a simpler version of a model for use far away. *Collider*: an invisible
simple shape that stops the player.

## What makes what

| Command | Code | Makes in `shared/forest-kit/` | Needs Blender |
|---|---|---|---|
| `build_textures.py` | `texgen/` | `textures/`: four ground layers, water ripples, sky | no |
| `build_trees.py` | `treegen/` | `models/tree_oak.glb`, `tree_birch.glb`, `tree_pine.glb` | no |
| `build_props.py` | `propgen/` | `models/rocks.glb`, `models/props.glb` (log, stump, bridge) | **yes** |
| `build_plants.py` | `plantgen/` | `models/plants.glb` (bushes, fern, grass, flower, reeds) | no |
| `build_level.py` | `forestgen/` | `map.json`, the height, splat and tint files, `models/water_surface.glb` | no |
| `make_manifest.py` | | `MANIFEST.md`, and `checksums.sha256` in this folder | no |
| `sync_kit.py` | | copies the kit into both demos | no |

Other files here:

```
catalogue.json     every model: file, node names, planned size, triangle budget, colliders, view distances
requirements.txt   exact versions of the Python packages
checksums.sha256   checksums of the finished kit
sample/            makes the tiny test map in shared/forest-kit/sample/
previews/          pictures for people; no game reads them. INDEX.md says what each shows and whether it shows the final kit
alternatives/      free model packs and a tree generator that were compared with ours (none of it ships)
```

All preview pictures need Blender. It runs as a Python package (`bpy`), so no Blender window or installation is
involved. Blender is not only for pictures: the builder of `rocks.glb` and `props.glb` shapes them with `bpy` and
writes them with Blender's own exporter.

## Set-up

Python 3.13 exactly, because of `bpy` (its download is about 430 MB). Keep the environment outside the repository:

```
python3.13 -m venv /opt/venvs/asset-pipeline
/opt/venvs/asset-pipeline/bin/pip install -r tools/forest-kit/requirements.txt
```

These are the same four packages as in
[`tools/asset-pipeline/requirements-blender.txt`](../asset-pipeline/requirements-blender.txt), so one environment
serves both. Without `bpy` everything except `build_props.py` and the previews works.

## Rebuild

Run from the top folder of the repository. The commands write straight into `shared/forest-kit/`.

```
PY=/opt/venvs/asset-pipeline/bin/python
$PY tools/forest-kit/build_textures.py
$PY tools/forest-kit/build_trees.py
$PY tools/forest-kit/build_props.py
$PY tools/forest-kit/build_plants.py
$PY tools/forest-kit/build_level.py        # after the models: it measures them
$PY tools/forest-kit/make_manifest.py      # after everything else in the kit
$PY tools/forest-kit/sync_kit.py           # last: copies the finished kit into both demos
```

**The order matters.** `build_level.py` opens the finished models and writes their real triangle counts and sizes into
`map.json`. A model that does not exist yet gets the planned numbers and the mark `"planned": true`.

**To try something without touching the kit**, write into another folder:

```
$PY tools/forest-kit/build_trees.py --only pine --out /tmp/try/models
$PY tools/forest-kit/build_level.py --out /tmp/try --kit shared/forest-kit --previews /tmp/try/pictures
```

`--kit` tells the level builder where the finished models are. Without `--previews DIR` or `--no-previews` it replaces
pictures in `previews/`, even when `--out` points elsewhere.

**How long it takes.** Measured once on a very busy machine: 4 shared processor cores, about 25 programs competing for
them, two threads for each step, no graphics chip.

| Step | Time |
|---|---|
| Textures | 169 s (rock 55 s, grass 44 s, dirt 28 s, sky 27 s, sand 14 s) |
| Trees | 73 s (27 s of processor time, reported) |
| Rocks and props | 53 s |
| Plants | 48 s |
| Level, with its check | 32 s (about 16 s on a quiet machine, reported) |
| Preview pictures | 1 to 5 minutes for each Blender picture (reported) |

**Same input, same bytes.** On 29 December 2026 all builders were run into another folder. All 23 files they made were
identical to the kit, byte for byte. `build_level.py --determinism` builds the level twice and compares the two
results. Other computers were not tried.

### What each builder can do

| Builder | Useful options |
|---|---|
| `build_textures.py` | `--only grass,sky` (also `dirt`, `rock`, `sand`, `water`), `--out`, `--previews`, `--eye-previews`, `--previews-dir` |
| `build_trees.py` | `--only oak` (or `birch`, `pine`), `--out`, `--previews` |
| `build_props.py` | `--only rocks` (or `props`), `--out`, `--previews` |
| `build_plants.py` | `--out`, `--grass quads` (also `cards`, `blades`, `hybrid`; the kit uses the default), `--previews`, `--preview-dir` |
| `build_level.py` | `--out`, `--kit`, `--seed`, `--no-previews`, `--previews DIR`, `--no-validate`, `--force` |

Each has `--help`. For trees, rocks and props, `--previews` writes into `previews/` even if `--out` is given.

The views of the finished map are rendered separately, with the real models:

```
$PY tools/forest-kit/forestgen/blender_scene.py --map shared/forest-kit --out /tmp/try/pictures --models --samples 12 spawn_eye
```

The 12 reference pictures `previews/level_view_<name>.jpg` were made this way (1600x900, 16 samples, 3 to 9 minutes
each on the busy machine). `build_level.py --views all` (or `--views spawn_eye bridge_eye`) renders them again with
the same settings **into `previews/`, replacing the present ones** (it needs the whole kit, models and textures,
in the `--out` folder). Without `--models` the tool draws stand-in shapes
and names its pictures `level_standin_<name>.jpg`, so a quick look can never replace a reference picture.

## Check

```
$PY tools/forest-kit/forestgen/validate.py shared/forest-kit     # is the map correct and playable? (about 5 s)
$PY tools/forest-kit/make_manifest.py --check                    # do the kit's files match the checksums?
$PY tools/forest-kit/sync_kit.py --check                         # do both demos hold the same files?
```

On 29 December 2026 all three passed on the finished kit. The last line of the map check was:

```
RESULT: all checks passed; 2 warning(s): larger rocks sit on the ground all round; small rocks sit on the ground all round
```

A line starting with `WARN` names a weakness that does not make the map invalid. The two warnings are the rocks
described under "Known limits".

**What the map check refuses.** A map is not accepted if, among other things,

- a field is missing, has the wrong form, or a file has the wrong length;
- an object's stored height differs from the ground under its centre by more than 2 mm (the centre only: see the
  rocks under "Known limits"), or a tree stands on ground steeper than 30 degrees, near water, on
  a trail, or closer than 2.4 m to another trunk;
- less than 85 % of the playable area can be reached on foot, a trail, target or landmark cannot be reached, or the
  north bank can be reached without the bridge or the ford;
- there is a step of more than 3 cm onto the bridge, or the water is not between 0.8 and 1.4 m deep at its deepest;
- a target has no free line of sight from where it should be seen, or fewer than four targets are visible from the
  start;
- the view from the playable area reaches past the edge of the world.

**What it cannot see.** It checks lines of sight against ground, trunks, rocks, bushes, pines, tall grass and reeds,
but not against the crowns of oaks and birches. Whether a player really sees a target is measured by drawing the game,
with a tool of demo 03. It needs that demo's packages (`npm ci`) and a Chromium for Playwright:

```
cd demos/03-forest-fps
npx vite build --outDir out/sight-build
node scripts/target-sight.mjs --dist out/sight-build --kit ../../shared/forest-kit --out out/sight
```

It writes numbers and a picture of every target (about 2 minutes, or 7 on a busy machine; reported by the level
worker). Run it after every change of targets or trees.

`build_level.py` runs the map check itself and installs nothing if the map fails. The two model validators for trees
and plants run at the end of their builders, and so does the one for rocks and props.

## Change the level

**The numbers set by hand are all in [`forestgen/design.py`](forestgen/design.py)**, about 60 lines: the points the
river runs through, the bridge and the ford, the start, the clearings, the trails, the targets, the rocky hill and the
corridors that stay free of trees. Everything else follows from these numbers by rules. Change one, build into a
scratch folder, look at the pictures, then build into the kit.

- **River**: `RIVER` is a list of points from west to east. The bridge sits where the river crosses `BRIDGE_X`.
- **Trails**: `TRAILS`. `"B-"` and `"B+"` stand for the north and south end of the bridge, `"F-"`, `"F"` and `"F+"`
  for the ford.
- **Targets**: `TARGETS`. The third value is either `"spawn"` (visible from the start, with a cleared lane) or the
  distance from which the target should be shot.
- **Sun, fog, sky and wind colours** are in [`forestgen/level.py`](forestgen/level.py).

**How the ground and river are made.** The terrain starts as gentle random hills. Clearings are levelled, a ridge is
raised around the edge to hide the end of the world, and the river is cut in with its own valley, banks and bed.
Trails are carved so that they never get steeper than 12.5 degrees. The ground picture follows: steep places become
rock, banks and river bed sand, trails and the floor under trees dirt, and the rest is grass
([`forestgen/terrain.py`](forestgen/terrain.py), [`forestgen/splat.py`](forestgen/splat.py)).

**How things are placed.** Trees come first: not on slopes above 29.4 degrees, not in or beside the water, not on
trails, not close to the start, bridge or targets, and never crown in crown. Pines prefer the north and the ridge,
birches the river and the edges of clearings, oaks the south. Then bushes stand at the edges of the woods, ferns in
the shade, grass where the ground picture shows grass, and reeds in clumps at the water's edge
([`forestgen/placement.py`](forestgen/placement.py)). One random seed drives all of it, so a changed number can move
many plants, not only the nearest ones.

## Add or replace a model

1. **Describe it in [`catalogue.json`](catalogue.json)**: category, file, node names from near to far, distances at
   which the versions change, planned size, triangle budget, colliders, wind type, shadow, and size range.
2. **Write the GLB** by the rules in sections 1 and 6 of the [schema](../../shared/forest-kit/map.schema.md):
   - metres, Y up, the origin on the ground at the middle of the base; each version is its own named node, without
     moving, turning or scaling it in the file;
   - leaves are *cut out* (`alphaMode: MASK`, cutoff 0.5, double-sided), never half transparent;
   - vertex colour only for shading and tint, because both engines multiply it into the surface colour;
   - wind weights in the second set of texture coordinates (`TEXCOORD_1`): `x` how far the plant bends, `y` how much a
     leaf flutters. If you export with Blender, write `1 - y`, because its exporter turns that value upside down;
   - no Draco, meshopt or quantization.
3. **Colliders are numbers, not meshes**: a cylinder or box in `catalogue.json`. Leaves have none. That is why a
   target can be hidden from the eye and still be hit.
4. **Place it** with a rule in `forestgen/placement.py`, then run `build_level.py`, the checks and `make_manifest.py`.

A replacement with the same id, nodes and size needs no placement work, but the level must still be rebuilt so that
`map.json` has the new triangle count.

**A change to the form of `map.json` or to the model rules needs both game teams.** Both games read these files with
code of their own. Adding an optional field is safe; renaming, removing or giving a field a new meaning is not. Write
formulas, not names: "exponential fog" already meant two different things in the two engines.

## After a change

1. `make_manifest.py`, then `sync_kit.py`. The whole kit must stay below 15 MB (now 10.75 MB).
2. In Godot, open the project or run an import once. `sync_kit.py` never touches Godot's `*.import` files. If an
   import failed on a half-written file, delete that file's `.import` and import again.
3. Run both games' tests and look at pictures from both.

## Where everything comes from

All files of the kit are made by the scripts in this folder and are covered by the repository's [MIT
licence](../../LICENSE). No downloaded or AI-generated picture, model or texture is in it.

**Reused from the solar-system pipeline** ([`tools/asset-pipeline`](../asset-pipeline/README.md)):

- *From its texture library `planetgen`: no code.* No script here imports it. That library works on a sphere, while
  ground textures must repeat on a flat square. What was taken over are ways of working: build textures from layers of
  noise, derive the bumps from a height picture, and render, look and correct.
- *From its Blender folder: one function.* `fbm` in [`propgen/meshkit.py`](propgen/meshkit.py) (layered noise for the
  rocks) comes from [`blender/asteroids.py`](../asset-pipeline/blender/asteroids.py).

Inside this folder, `plantgen/glb.py` began as a copy of `treegen/glb.py`. The two were not merged.

## Known limits

- Nobody has seen the kit on a real graphics chip. All pictures come from software renderers, and there is no frame
  rate.
- **Some rocks on steep ground hang in the air on their downhill side.** The level builder gives a rock the ground
  height under its centre, and a rock reaches only 0.2 to 0.3 m below that. Measured from the meshes, 28 of the 72
  larger rocks (`rock_a`, `rock_b`, `rock_c`) leave more than 5 cm open under one side, and 11 of them more than
  50 cm; the worst is 1.17 m at x 43.0, z -51.6. Ten of the 11 stand on the sides of the outcrop, where a player
  walking around its foot sees a flat dark underside. It was found when both games were already in their final pass
  on this kit, so the kit was left as it is. The map check prints a warning for it (`check_rocks` in
  [`forestgen/validate.py`](forestgen/validate.py)). **How to fix it at the next build:** in `big_rock` and the
  small-rock loop of [`forestgen/placement.py`](forestgen/placement.py), sample the ground on a ring at about 0.7 of
  the rock's radius and refuse the place if it drops more than the rock's depth below the centre (the depth is
  `-bounds.min_y_m` times the scale; `forestgen/measure.py` reads it from the file). Or set the rock lower by the
  drop and note in `map.schema.md` section 7.1 that rocks, like the bridge, are not at ground height. Then turn the
  warning into a failure. This changes `map.json` only, but both games must get the new file.
- Pines are the weakest models close up: from below, the boughs look like large feathers. There is only one birch.
- From high above, the ridge at the edge is visibly square. From inside, trees hide it.
- Stepping stones, small stones, the log's branch stubs and the stump's root tips have no colliders.
- The far targets look small (measured: 44 and 18 pixels at 38 and 57 m on Medium in demo 03).
- Grass is a strong green next to dirt and rock. To tone it down, change ground and plants together.
- Rock ledges and clouds are soft or repeat when one looks for it; moss on rocks is only a tint.
- `MANIFEST.md` has the full list for users of the kit.
