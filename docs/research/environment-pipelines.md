# How an AI agent team can build a game environment for two engines

Status: final for the forest of demos 02 and 03, 29 December 2026; revised the same evening after both games had
finished their work on the kit. The level has never been seen on a real graphics chip: every picture and every number
here comes from a Linux container without one.

A team of agents built one small forest level with a river and used it in two games made with different technology: a
sword game in the Godot engine ([demo 02](../../demos/02-action-rpg)) and a shooter in the browser with the library
Three.js ([demo 03](../../demos/03-forest-fps)). This document says how it was made, what it cost, where the two
engines disagreed about the same files, and what we would do differently.

**How to read the evidence.** The labels are those of [3d-asset-pipelines.md](3d-asset-pipelines.md).

| Label | Meaning |
|---|---|
| **T** | Tested or measured in this repository's container by an agent |
| **R** | Not tested. We read the source code, the licence or the README |
| **S** | Not tested. From a web search excerpt only |

Two more words matter. *Judged* means an agent looked at pictures and gave an opinion; someone else may see it
differently. *Calculated* means it follows from the files, not from a running game. Section 11 lists the main claims
with their sources.

**Terms used below**

- *Mesh*: the surface of a model, made of *triangles*. *Texture*: a picture laid over it.
- *Heightmap*: a grid of numbers, one ground height for each point.
- *Splat map*: a picture that nobody sees directly. Its red, green and blue values say how much dirt, rock and sand
  lies at each place; grass is what remains.
- *Alpha cut-out*: a leaf picture on a flat piece of mesh (a *card*), whose empty parts are not drawn.
- *LOD* (level of detail): a simpler version of a model that is shown far away.
- *Instancing*: drawing one model many times in one go. *Draw call*: one order from the program to the graphics chip;
  many small orders are slow.
- *Normal*: the direction a surface faces, which decides how light falls on it. A *normal map* stores small bumps this
  way. *Albedo* is the plain colour without light.
- *Collider*: an invisible simple shape that stops the player or a bullet.
- *GLB*: a file with models and textures that both engines read. A GLB can hold several named models (*nodes*).
- *Shader*: a small program that runs on the graphics chip and decides where corners go and what colour pixels get.
- *Software rendering*: the processor draws the picture instead of a graphics chip. The picture is right, the speed
  says nothing about a real computer.

## 1. Short answer

**Can agents build a forest level and feed two engines from one description? Yes (T).** One file, `map.json`, says
where everything is. Both games load it, walk on its ground, cross its bridge and draw its 11,827 plants, rocks and
props. The scripts make every file; there is no downloaded model, photo or AI-generated picture in it.

**What worked**

- **One description, checked by a program.** The map check refuses a level with floating trees, a trail nobody can
  walk, or a view past the end of the world.
- **A written contract before the first model.** Six agents worked at the same time and their parts fitted on the
  first assembly, apart from the points in section 3.
- **Small hand-written rules.** About 60 lines name the places; rules derive the rest. Moving a target means changing
  two numbers.
- **Looking at pictures and measuring.** Each found faults the other passed.

**What did not work**

- **The contract was wrong or silent in more than a dozen places.** Most were not mistakes in a number but words with
  two meanings: "exponential fog", "no change", "the ground between four points".
- **Shooting targets that a new player could not see.** Every target had passed a calculated line-of-sight test, but
  from a firing spot and not from the start point, and without leaves. In the game only two of seven were clear from
  the start.
- **Pines, seen from below, look like feathers** (judged). They are the weakest models.
- **Rocks hang in the air on the steep sides of one hill** (T, section 4.4). The fault was found after the kit had
  been frozen for the games, and it ships.

**What it cost.** The first level code was written at 01:18 UTC and the final kit was in both games at 06:44 UTC,
about five and a half hours, of which about two and a quarter were a pause because of a usage limit. The kit has 25
files and 10.75 MB. These are clock times on a busy shared machine, not benchmarks. Token cost was not recorded.

**What we would do differently.** Write formulas into the contract instead of names. Load a tiny sample map in both
engines before anyone makes a real one. Measure what a player sees from the first day. Check the whole footprint of a thing, not its centre. And run it on
the owner's Mac in the first hour, which has still not happened.

## 2. What was built

![Demo 03 at the start point](../../demos/03-forest-fps/docs/screenshots/forest.jpg)
*The finished level in demo 03 (Three.js, software drawing), seen from the start point. Two targets are easy to find,
one at the left and one right of the rifle's sight. The others in this direction look very small.*

![The finished level from above, with labels](../../tools/forest-kit/previews/level_overview.jpg)
*The finished level from above. The river runs from west to east. The start (south) and the north clearing are joined
by a bridge and a ford. T0 to T6 are the shooting targets.*

| | |
|---|---|
| World | 200 x 200 m; the player can use the inner 168 x 168 m |
| Ground | 401 x 401 heights, one every half metre, from -1.9 to 19.7 m |
| River | 5 to 12 m wide, at most 1.14 m deep, crossed by one bridge and one ford |
| Trails | 5, together about 385 m; three of them form a loop of about 280 m over both crossings |
| Placed things | 11,827: 856 trees, 290 rocks, 290 bushes, 20 props, 10,371 pieces of ground cover (grass, ferns, flowers, reeds) |
| Models | 20: three kinds of tree in five shapes, five rocks, two bushes, fern, two grass tufts, flower, reeds, log, stump, bridge. Plus the water surface |
| Textures | Four ground layers with normal maps, water ripples, a sky: 3.2 MB |
| Size | 25 files, 10.75 MB, against a limit of 15 MB |

![Oaks and birches with pines behind](../../tools/forest-kit/previews/tree_grove_eye.jpg)
*The tree models on a test ground at eye height, drawn with Blender.*

![Demo 03 at the bridge](../../demos/03-forest-fps/docs/screenshots/river.jpg)
*Demo 03 at the river: the bridge, the river bed under clear water, reeds, and a target on its frame at the right.*

The exact list, with checksums and one line for each model, is in the kit's
[MANIFEST.md](../../shared/forest-kit/MANIFEST.md). How to rebuild or change the kit is in
[tools/forest-kit/README.md](../../tools/forest-kit/README.md).

The kit also has pictures of its 12 named views, drawn with Blender from the same files that the games load:
`level_view_<name>.jpg` in [previews](../../tools/forest-kit/previews), listed in
[INDEX.md](../../tools/forest-kit/previews/INDEX.md). They show the final kit with its real models, and markers where
the targets go. They are a third renderer's opinion of the map, useful to compare with a game's screenshot from the
same view: in the start view every tree, flower group and shadow that was compared stands in the same place as in
demo 03 (T), while haze, brightness and the colour of shade differ.

![The start view drawn with Blender](../../tools/forest-kit/previews/level_view_spawn_eye.jpg)
*The start view again, this time drawn by Blender from `map.json` and the kit's models. The four round markers stand
where the range targets go (section 4.3).*

![The main trail coming down to the bridge](../../tools/forest-kit/previews/level_view_trail_to_bridge.jpg)
*The main trail coming down to the bridge, drawn by Blender.*

## 3. One level description for two engines

The two games share no code. What they share is a folder: `map.json`, a few picture and number files, and seven GLB
files. The form is written down in [map.schema.md](../../shared/forest-kit/map.schema.md), which we call the contract.

**What the contract settles**

| Topic | Decision | Reason |
|---|---|---|
| Axes and units | Metres, Y up, north is -Z, angles in radians | The convention of GLB files, which both engines use |
| Heights | A raw file of 16-bit numbers (`terrain_height.bin`) | A 16-bit PNG is read as 8-bit by Godot and by a browser's canvas. Over our 21.6 m of height, that is steps of 8 cm |
| Ground material | A splat map in red, green and blue; grass is the remainder | Transparency cannot carry data: both engines may change the colours of transparent pixels |
| Placed things | One flat list of numbers per model: x, y, z, angle, size | 11,827 separate objects would be slow to read and large |
| Height of things | Stored with each thing, not worked out again | Two engines, two ways of rounding: a tree would float in one of them |
| Models | Several named models in one file, sharing one texture | Fewer files, no texture twice |
| Wind | Two numbers for each corner, in the second set of texture coordinates | Both engines ignore that set unless asked. Vertex colour is not free: both multiply it into the picture |
| Colliders | Cylinders and boxes as numbers | No engine-specific format; a tree is one cylinder of 34 cm radius |
| Views | 12 named camera positions | Everybody photographs the same places |

The map also says where the player starts, where the targets and trails are, and gives the colours of sun, sky and
fog. Each game may ignore what it does not need. Demo 03, for example, lets the player wade anywhere although the map
suggests a limit of 0.4 m.

### 3.1 Where the engines disagreed, or the first draft was wrong

This is the most useful part of the document. Every row cost somebody time.

| Subject | What happened | How it was found | How it was settled |
|---|---|---|---|
| **16-bit PNG** | Godot reads it as 8-bit; so does a browser's canvas | Small tests by both teams before the contract was final | Raw number file. The PNG stays in the kit for people. (A browser *can* read it with the library `fast-png`) |
| **`.bin` files in Godot** | An exported game silently lacked the heights | Exported a test pack and looked for the file | `include_filter="*.bin"` in the export settings |
| **How a square of ground is cut** | Four points make two triangles, and there are two ways to cut them. The contract chose one; Godot's physics engine (Jolt) uses the other. Difference: up to 28 cm on steep ground | 6,000 test rays, drawn ground against solid ground | With the physics engine's cut the two agree within 0.03 mm. The contract no longer prescribes a cut: use the one your collision uses. The two games still differ from each other |
| **Fog** | "Exponential, density 0.0065" was read as two formulas. Three.js's `FogExp2` squares the value, Godot does not: 10 % or 28 % haze at 50 m, 34 % or 48 % at 100 m | Demo 03 looked clearer than the kit's preview pictures, then the formulas were compared | The contract names it: `1 - exp(-density * distance)`. Demo 03 changes two lines of Three.js's shader; demo 02 uses Godot's exponential fog with the same number. **The same formula still did not give the same picture:** with its other brightness curve and stronger sky light, demo 02 looked hazier, so it dims the fog's colour to 0.7, chosen by eye next to demo 03's picture |
| **Fog and sky** | Three.js mixes in fog after the brightness curve (*tone mapping*). A line showed between fog and sky | Picture | The sky skips tone mapping too |
| **Tint map** | "128 means no change" is true for the stored bytes, not after an engine converts them to light values | While building demo 03's ground shader | The rule is a formula on stored bytes |
| **Backs of leaves** | Our normals point out of the crown on both sides of a leaf. Both engines turn them round on the back. In Godot about half the grass was nearly black | Picture (below) | One line in each game's foliage shader turns them back |
| **Blender turns the V value upside down** | On export it writes `1 - v` for *every* set of texture coordinates, so a wind value stored there arrives inverted | Test files loaded in both engines | Write `1 - value`, or do not use Blender's exporter |
| **Half-transparent leaves** | Blender's exporter marked leaf material as blended, not cut out. Blended leaves must be sorted, which is slow and goes wrong | The same test files | Our own small file writer for trees and plants |
| **Meshes with two materials** | A tree has bark and leaves. Godot gives one object with two surfaces; Three.js gives a group with two objects, `name_1` and `name_2` | Both loaders, on the sample map | Written into the contract. Far trees now have one material, which also saves draw calls |
| **JPEG normal maps** | Compression changes the length of the normals by 2 to 3 % on average | Measured after decoding | Shaders must bring them back to length 1 |
| **Shared material in Godot** | Grass and fern share one material. A view distance set for one also applied to the other | While building demo 02's loader | Copy the material for each model |
| **Atlas edges** | A texture with many leaves (*atlas*) that repeats drew dotted lines at the edges of cards | Picture in Godot | No repeating, and 5 pixels of free edge |
| **Shine** | Grass with roughness 0.7 on ground with 0.95 went pale against the sun | Picture | Both 0.95 |
| **Planned numbers** | `map.json` first held planned triangle counts. Demo 02 tested them against the files: 26 of 219 checks failed, for example grass with 48 planned and 10 real triangles | Automatic test | The level builder now measures the finished files. A planned number is marked `"planned": true` |
| **Batches by map square** | The contract suggested one batch per model and 25 m square. That means many hundreds of draw calls | Counting in both games | Demo 03 uses one batch per model for the whole map; demo 02 merges all plants of a square into one mesh (section 8) |
| **Targets behind leaves** | Leaves have no colliders, so a line of sight that is free for a bullet can be closed for the eye | Drawing each target from the start (section 4.3) | Cleared lanes, and a tool that measures by drawing |
| **Half-copied files** | A Godot import that hit a half-written file stayed broken afterwards | Failed import | Files are written under another name and then renamed |

![Grass with and without the correction](../../tools/forest-kit/previews/plant_godot_backfaces.jpg)
*The same grass in Godot. Left: with the one-line correction for the backs of leaves. Right: the standard material.*

**What the table says.** Few of these are faults of an engine. Most are places where the contract used a word where it
needed a formula or an example. None of them stopped a program with an error message. They showed up as wrong
pictures, or not at all.

## 4. Level design by code

### 4.1 How the level is made

The hand-made part is one file, [design.py](../../tools/forest-kit/forestgen/design.py): 26 points for the river, the
bridge, the ford, the clearings, five trails, seven targets and the corridors that must stay open. The rest follows in
a fixed order.

1. **Ground.** Gentle random hills, flattened at the clearings, with a ridge around the edge that hides the end of the
   world. The river is a smooth curve through its points; distance to that curve gives valley, bank, bed and depth.
   Trails are carved so that they never exceed 12.5 degrees.
2. **Important things.** Bridge, targets with their lanes, the rocks of the hill.
3. **Trees**, by kind: pines in the north and on the ridge, birches near the river and at clearings, oaks in the
   south. They keep their distance from trails, water, steep slopes and each other.
4. **Ground material.** Steep means rock, river bed and banks mean sand, trails and the floor under trees mean dirt.
   Grass is the rest.
5. **Small plants**, which read the finished ground material: tufts where there is grass, ferns in the shade, reeds in
   clumps at the water's edge.

One random seed drives everything, and the same input gives the same bytes (T, two builds compared). Building takes
about 16 seconds on a quiet machine and up to 100 on a busy one.

![Where a player can walk](../../tools/forest-kit/previews/level_walkable.png)
*Made by the map check: green can be reached on foot. The river can be crossed only at the bridge and the ford.*

### 4.2 What numbers found and what pictures found

| Only the check found it | Only looking found it |
|---|---|
| The first map looked finished, but from the playable area 5,053 of 113,040 test rays saw past the end of the world | Trees stood too evenly, like an orchard |
| Two trunks stood too close to boulders | Trails disappeared in the fallen leaves |
| A trail had a step of 10 cm | A tree stood exactly in front of the bridge view |
| One piece of river was cut off behind a crag | Reeds stood in a single row |

The map check was green in every case of the right column. The level worker made seven rounds of looking and
correcting. A labelled picture from above gave the most insight for the time it took; views at eye height decided the
composition (both judged by the worker).

**Constraints fight each other.** "No trees on steep ground", "a ridge of 10 to 16 m", "playable to 86 m" and "never
see past the ridge" cannot all be true. The ridge became 14.4 to 18.3 m high and the playable area ended at 84 m.

**One geometric trap.** If the river's width and depth are read from the nearest point of its curve, they jump where
two bends are equally near, and leave a crease in the land. Smoothing those values, not the heights, removes it.

### 4.3 The story of the targets

It took three attempts to place seven shooting targets.

1. *Far away.* The first map put them 41 to 102 m from the start. Demo 03 had asked for 15 to 60 m.
2. *Near, and calculated as visible.* They moved to 20 to 57 m. The map check drew a straight line to each from a
   firing spot in the clearing or on a trail, and tested it against ground, trunks and boulders. All passed. The start
   point itself was not tested.
3. *Actually visible.* Demo 03 then drew its game from the start point and counted the visible pixels of each target.
   **Only two of seven were clear.** One was hidden by the ground, in a dip. One was behind pine branches and turned
   137 degrees away; branches have no colliders, so the calculation could not know. The other three had a free line
   but were small, stood in deep shade, or lay outside the first picture.

Four targets then became "range" targets: each has a lane without trunks, pines, bushes and tall grass, a gap towards
the sun, and faces the player. Drawn again on the final map, 99, 91, 99 and 100 % of their plates are uncovered (T).
The map check now knows the sizes of pines, bushes and reeds as well, and it agrees on all four. It still cannot see
the crowns of oaks and birches.

One problem was left to the games. At 38 and 57 m the plates covered only 44 and 18 pixels in a window of 1280 x 720,
below the tool's limit of 60. That is the size of the plate, not of the level. Demo 03 now enlarges far plates, up to
1.8 times.

### 4.4 The rocks that hang in the air

The last fault was found after the kit was frozen, and it is still in it. On the steep sides of the rocky hill in the
north-east, rocks stick out of the slope like shelves: one sees a flat dark underside.

- **The numbers (T).** Of the 72 larger rocks, 28 leave more than 5 cm open under their downhill side, and 11 of them
  more than half a metre. The worst gap is 1.17 m. Ten of the 11 stand on that one hill.
- **The cause.** The level builder gives every thing the ground height under its *centre*. The rock models reach only
  20 to 28 cm below that. On flat ground that is plenty; on a slope of 35 degrees the ground 1.4 m downhill
  of the centre, where the edge of the largest rock is, lies a metre lower.
- **Why nothing caught it.** The map check tested "no thing floats" at the centre too, so it passed, and it passed
  honestly for trees, whose trunks are thin. The 12 reference views do not look at the foot of that hill. The worker
  who drew the final pictures also tested every placed thing by numbers, with 30 lines that compare each rock's
  lowest rim with the ground, and then confirmed the result with a close-up.
- **Why it ships.** Both games were in their final pass on the frozen files. The fault is cosmetic, and a player sees
  it only when walking around the foot of that hill. The map check now prints a warning for it, and the kit's
  [README](../../tools/forest-kit/README.md) describes the repair: refuse a rock place where the ground drops more
  than the rock's depth inside its radius.

This is the target story again in a smaller form: a rule that was tested at a point, and a fault that lives at the
edge.

## 5. Models made by code

All models are programs. Their authors changed them after looking at pictures, between two and seven rounds each. Each
family was judged by the agent that made it, so read the praise with care.

| Family | How | Rounds | First failure | Triangles, near / far | Time |
|---|---|---|---|---|---|
| **Trees** (2 oaks, 1 birch, 2 pines) | 20 to 28 lumps of crown are placed first; branches grow towards them; leaf cards sit on the lumps | Oak 5, birch 4, pine 6 | Crowns like balloons, bark like liquid, pines of thin discs | 2,952 to 4,612 / 434 to 516 | About 80 min, plus previews |
| **Rocks** (5) | A ball cut by 9 to 18 planes, with bites and one crack, then simplified | 2 to 5 | A rock balancing on a point; a potato | 270 to 860 | About 90 min for rocks and props together |
| **Props** (log, stump, bridge) | Exact measures as code; planks, posts and bark share one texture | 2 to 3 | Parts turned inside out | 500, 478, 2,308 | see above |
| **Plants** (2 bushes, fern, 2 grass, flower, reeds) | Painted cards from one shared texture | 2 to 7 | Grass like wheat; a bush like a ball on a stalk | 10 (grass) to 302 (bush) | About 2 h |

### 5.1 Trees

Blender has a well-known tree add-on, Sapling. It is not part of the Blender package for Python that we use (T), so
the branching is our own code. The trees are also written into GLB files by our own writer; writer and checker
together have about 210 lines. That was less work than correcting an exporter afterwards (judged).

What decided the look was not the botany. Number and size of the crown lumps, the share of leaf cards that stand out,
and the droop of the branches mattered; exact angles hardly did (judged). The normals of all leaves point away from
the crown's centre, so the crown is lit like one soft body.

The far version is a mesh of 434 to 516 triangles, not a flat picture. At the switch distance of 30 to 34 m its
brightness is within 5 % and its covered area within 9 % of the near version (T). That comparison caught a pine that
was 11 % too bright and had passed by eye.

The tree worker's own marks, from 1 to 10 (judged):

| | At 2 m | At 3 to 8 m | At 60 m |
|---|---|---|---|
| Large oak | 7 | 8 | 8 |
| Small oak | 7 | 8 | 8 |
| Birch | 8 | 8 | 7 |
| Large pine | 6 | 7 | 8 |
| Small pine | 5 | 7 | 8 |

![A pine from below](../../tools/forest-kit/previews/tree_pine_b_below.jpg)
*The weakest view of the kit: a small pine from below. The boughs read as large dark feathers.*

### 5.2 Rocks and props

- **One repeating texture for five rocks beats one painted texture for each.** The repeating one has 403 pixels per
  metre and needs 0.50 MB for all five; a texture made for one rock alone has 178 pixels per metre, 0.35 MB, and takes
  51 seconds more (T, one rock, [picture](../../tools/forest-kit/previews/prop_rock_tile_vs_baked.jpg)).
- **Creases make a rock.** Ledges, a crack, flat planes with worn light edges. More noise did not help (judged).
- **Exact things are easy.** The bridge has 48 planks and was checked mostly by numbers: deck flat within a
  centimetre, gaps 2.9 % of the area.
- **An inside-out part passed the check twice** (T), because the test compared two things that turn together. A direct
  test for each part now stops the build.
- Weak points: moss is only a green tint, the log's branch stubs are plain, and one rock kept a hairline crack.

### 5.3 Plants

- **Ten triangles were better than forty-two.** Four kinds of grass were drawn at 1, 4 and 15 m. Tufts of flat painted
  cards looked fuller than tufts of real blades with four times the triangles (judged,
  [picture](../../tools/forest-kit/previews/plant_grass_compare.jpg)). Software drawing gave no usable ranking of
  their speed.
- **Grass belongs to the ground when four things match:** the average colour, the normals (upwards), the roughness,
  and a ragged foot instead of a straight line. The average colour of a tuft is `#597c33`, that of the ground texture
  `#597d33` (T).
- **Never judge a tuft alone.** Only a field of 600 answered the questions.
- Weak points: seen steeply from above, a single tuft shows its cards; bushes are still round.

![A meadow of 600 tufts](../../tools/forest-kit/previews/plant_meadow_eye.jpg)
*600 tufts and 40 flowers on the kit's grass texture, drawn with Blender.*

## 6. Ground, water and sky

Ground textures must repeat without a visible edge. Each covers a few metres and shows no edge in a 3 x 3 test.

| Texture | How | Rounds | What was wrong first |
|---|---|---|---|
| Grass, dirt, sand | Thousands of small blades, leaves or pebbles are stamped on top of each other, each with shape, colour and height | 4, 5, 4 | Plants in pots on dark soil; soil like camouflage; a grid of bare patches |
| Rock | Tilted planes in irregular cells, with cracks | 4 | One ring-shaped plate that came back every 4 m |
| Water ripples | Waves of random noise that repeat | 3 | Crumpled cloth |
| Sky | A cloud layer calculated along each line of sight, about 50 s | 3 | One huge cloud overhead |

- **Noise alone looks like camouflage or cloth.** Many small things with a shape look like ground. Noise is good for
  changing density and colour from place to place (judged).
- **A number passed what the eye refused.** A test for uneven brightness has a limit of 2.5. The rock with the obvious
  repeating plate scored 0.72. Numbers catch grids; eyes catch landmarks.
- **Bumps are heavier than colour.** One normal map took 1,044 KB at high quality; slight smoothing and stronger
  compression brought it to 441 KB.
- **A second, larger layer of the same texture**, mixed in from 5 to 22 m away, hides the repetition in the distance.
- **Depth of the water comes from the height data** in both games, not from what is drawn behind the surface. The
  first water in demo 02 looked like a swimming pool until the *river bed* was coloured instead of the surface.
- Weak points: the grass is a strong green next to dirt and rock, clouds are soft on a large screen, and rock ledges
  repeat.

![The four ground layers](../../tools/forest-kit/previews/tex_ground_blend_eye.jpg)
*All four ground layers at eye height. The grass is the most vivid.*

## 7. Free libraries and generators against our own kit

One worker tested what can be had for free. The full survey, with addresses, versions and licences, is in
[alternatives/NOTES.md](../../tools/forest-kit/alternatives/NOTES.md). All packs named here are *CC0*: the author
gives up all rights. They were fetched from copies on GitHub, since the authors' own pages cannot be opened from here.
Nobody has compared those copies with the originals.

| Source | What it is | Result |
|---|---|---|
| **Quaternius Stylized Nature MegaKit** (free part) | 68 models, painted, one style | **T.** Best free match for our look. Leaves arrive as blended, one-sided and slightly metallic, with no error message; three values per file repair it. 89.2 MB as delivered, 19.2 MB once textures are shared |
| Quaternius Ultimate Stylized Nature | 63 models in the older FBX format | **T.** Fuller crowns, white birches. Many trees arrive lying on their backs; textures must be matched by name |
| Kenney Nature Kit | 329 simple toy-like models | **T.** Clean and small, but a different kind of game. Colours need correction |
| KayKit Medieval Hexagon | Board-game miniatures | **T**, imported only. Wrong scale and style for us |
| **EZ-Tree** (free generator, MIT licence) | Trees from settings and a seed | **T.** 0.4 to 1.2 s per tree without a browser. The most natural branches of all, but semi-photographic. Its far versions (1,480 and 976 triangles) miss our limit of 700 |

![A grove of MegaKit models](../../tools/forest-kit/previews/alt_cc0_quaternius_megakit_grove_eye.jpg)
*The MegaKit in the same light and from the same place as our own grove in section 2. Trunks and rocks are strong; the
crowns are nearly black in the shade.*

**Is a library better?** The worker who tested the packs called the MegaKit's rocks, fern and bushes "clearly better
than scripts are likely to reach". That was a guess about our kit, which was not finished then. At the end both sets
were drawn in one picture: the same ground, light and camera, the MegaKit's models scaled to the heights of ours
(their stored sizes are unusable: the fern is 9 m wide), their materials repaired as described above.

![Our rocks, fern and bushes above, the MegaKit's below](../../tools/forest-kit/previews/final_compare_megakit.jpg)
*Above: the kit's rocks, fern and bushes, made by scripts. Below: the free part of the Quaternius MegaKit at the same
heights. The grey capsule stands in for a person.*

What the environment manager sees in it (judged, one still picture, by an agent of the team that made the upper row):

- *Rocks:* **ours hold up, and at close range they are the better fit for this level.** They have ledges, cracks and
  a mossy tint, and they are lit like the ground they stand on. The MegaKit's rocks have a stronger, simpler shape
  with fewer triangles (244 to 522 against 460 to 860), but their surface is nearly plain. In first person at 2 m
  that looks unfinished next to our ground; in a game with a flatter look it would be the better choice.
- *Fern:* **the MegaKit's is better.** It is fuller and reads as a fern at once; ours is a thin rosette. It also
  costs more (288 against 160 triangles, and we place 590 of them).
- *Bushes:* **no clear winner.** Ours are tidy round balls with good leaf detail at about 250 and 300 triangles. The
  MegaKit's have livelier outlines at 900 to 1,400 triangles, but the plain one is bright red and the other carries
  blue flowers; neither is the ordinary green bush a forest needs most.
- *Trees* (from the two grove pictures, not from this one): the MegaKit has better bark. Our crowns are fuller, and
  only our set has a birch.

So the worker's guess was right for the fern and not for rocks and bushes. The pack does save the modelling: here
rocks and props together took about 90 minutes of agent time and all plants about two hours. The test in a running
game was not made. If this level were developed further, the fern would be the first model to replace or rework.

**What no library gave us:** a map, ground textures, a river, a bridge that fits it, a sky that fits, far versions,
wind data, colliders. None of the four packs has far versions or wind (T). A pack saves the modelling and leaves the
rest of the work.

**Not tested, and why**

- *Sapling for Blender 5.2, tree-gen and a Ghibli-style tree script:* not run. They are downloaded code that would run
  inside our Blender module, and the owner decided to skip them. Their licences and sources were read (R); whether
  they work with Blender 5.3 is not known.
- *proctree.js:* left alone as a precaution. *Modular Tree:* needs a compiled part. *SeedThree:* needs a newer browser
  interface (WebGPU). *Infinigen:* far too heavy for this machine. (All R.)
- *AI image and AI 3D services:* not used. They are paid services, and the owner decided against paid services for
  now. They remain an option to test later.
- *Packs on itch.io*, such as KayKit's "Forest Nature Pack": the site could not be reached from this container when
  the survey was made (S).
- *Paid packs:* the larger edition of the MegaKit lies on GitHub in somebody's project. We did not download it.

**Decision.** The shipped kit is made by agents only. That was the question of this project, and nothing from a
library ships. For a game that only needs to look good soon, start with a pack. Check its licence page each time:
since August 2026 some new packs by Quaternius have a licence that forbids passing the files on (R).

## 8. Performance

**Nothing was measured on a real graphics chip.** We do not know a single frame rate. What can be counted without one
is how much work a frame contains.

**In the kit** (calculated): 3.57 million triangles if everything were shown in its near version. With the view
distances from the map, 0.84 million remain around the start point, in all directions, before leaving out what is
behind the player and without shadows.

**In the games** (T, on the final kit, the worst of the views each team measured, shadows included):

| | Low | Medium | High |
|---|---|---|---|
| Demo 02, Godot: draw calls / triangles | 231 / 579,000 | 303 / 861,000 | 460 / 1,516,000 |
| Demo 03, Three.js: draw calls / triangles | 71 / 544,000 | 90 / 832,000 | 91 / 982,000 |

The conditions differ: each team chose its own views and its own meaning of Low, Medium and High, and demo 03's row is
without its rifle (with it, 77 / 97 / 97 draw calls at the start point). The numbers come from the two teams' last
reports; each demo's own document is the place to look for later ones.

**Grouping decides the draw calls, not the engine.** Demo 02's first loader made one batch for each model, each level
of detail and each square of 25 m, because Godot can skip such batches when they are out of view. That gave 1,124
batches and 621 / 967 / 1,241 draw calls on the three levels, ten times demo 03's, with shadows drawn up to four
times. Demo 03 made one batch per model for the whole map and refills it as the player moves. In its second round
demo 02 merged all plants of a square into one mesh, with wind and distance changes still worked out per plant in
the shader, and came down to the numbers in the table.

**A counter can be wrong.** Godot 4.8 counts the triangles of such a batch too low when the model has automatic
detail levels: one copy is counted, not all of them. Demo 02's first triangle numbers were 2.2 to 2.4 times too low
(T, found by its team in the engine's source), and the goals derived from them had to be set again. The row above
uses true counts, which is also why its High column is larger than the first report's.

**In software drawing, the ground was the expensive part.** In demo 03 its shader took about 90 % of a frame (T).
Sharper textures at flat angles (*anisotropic filtering*, 8x) made ground and sky 2.7 times slower. A graphics chip
has special circuits for that, so the order may change completely on a Mac.

**Amount of code.** Reading and drawing the shared forest took about 3,300 lines in Three.js and about 2,000 in Godot
(counted in demo 03's [document](../../demos/03-forest-fps/docs/research-engine.md)). Demo 02's side is described in
its [own document](../../demos/02-action-rpg/docs/research-engine.md).

## 9. How the agent team worked

A manager agent wrote the contract, the model catalogue and one brief for each worker. Six workers then started at the
same time:

| Worker | Clock time as reported | Rounds of looking |
|---|---|---|
| Level and terrain | From 01:18 UTC to about 05:55, with the pause | 7 for the map |
| Ground and sky textures | About 85 min | 3 to 5 per texture |
| Trees | About 80 min, plus 30 to 45 min for a full set of pictures | 4 to 6 per kind |
| Rocks and props | About 90 min | 2 to 5 per model |
| Plants | About 2 h | 2 to 7 per plant |
| Free alternatives | About 100 min | 2 per set |

All times include waiting on a machine with far more work than its processors could do. A usage limit stopped
everybody from about 02:57 to 05:10 UTC.

**What helped**

- **The catalogue came first.** Name, size, triangle limit and collider of every model were fixed before anyone built
  one. The level worker could place 11,000 things that did not exist yet.
- **A rough valid map after 12 minutes.** Both game teams loaded it and sent their wishes while changes were cheap.
- **A small sample map** let loaders be written and tested before the real one existed.
- **One shared list of findings.** Agents only added to it. Most of the table in section 3.1 comes from there.
- **Fast pictures for shaping, slow ones at the end.** Godot drew three or four pictures in about a minute, while one
  picture in Blender took one to five minutes under load.

**What hurt**

- **Everybody judged his own work.** The hidden targets and the planned numbers were found by the *other* teams.
- **Two scripts stopped without a message** (one worker each). In one case another worker had stopped it by mistake;
  in the other the cause is unknown, and a stop by name is possible because several scripts were called `final.sh`.
  Since then scripts carry the worker's number and nobody stops a program by name.
- **Pictures got old.** The first set of level pictures showed stand-in shapes and an earlier placement when the kit
  was already final. They were drawn again later the same day; the tool that draws stand-ins now writes under another
  file name, so it cannot replace them.
- **A preview tool can mislead.** The first pictures with the real models showed nearly black grass, a fault of the
  tool's lighting and not of the kit. Repairing the tool took seven rounds of pictures.
- **Documents drifted from the code.** The kit's manifest said that Blender was needed only for previews. Rocks and
  props are in fact built and exported with it. The worker who wrote the instructions found it by reading the file
  headers; the manifest is corrected.
- **The freeze came before the last look.** The hanging rocks (section 4.4) were found when a fix would have
  disturbed two teams.

**The review round.** After the six reports the manager had the model numbers measured, the targets placed again, the
contract corrected and the kit copied into both games with checksums. Then the kit was frozen.

**The second round.** Two more workers followed, without touching the frozen files: one wrote the instructions and
this document and rebuilt the whole kit in another folder to prove that the result is the same, byte for byte; one
drew the 12 reference pictures and the comparison with the MegaKit, in about an hour of rendering. The only file of
the kit that changed afterwards is its manifest, a text.

## 10. Recommendations and open questions

**For the next environment**

1. **Write formulas, not names.** Fog, tint and every "no change" value need one line of arithmetic and one example
   number.
2. **Send a tiny sample through both engines first.** One tree, one rock, ground of 9 x 9 points, one of each data
   type. Most of section 3.1 would have appeared in the first hour.
3. **Keep data out of formats made for pictures.** Raw numbers for heights, no meaning in transparency.
4. **Let one program own the truth.** Measure triangle counts and sizes from the finished files; never type them
   twice.
5. **Write the map check before the map** and let it read only the finished files.
6. **Check what a player perceives.** Draw each target, sign or door and count its pixels. A line between two points
   is not enough.
7. **Check footprints, not centres.** Test the ground under the whole outline of a rock, a log or a building, and
   let the builder refuse a place that fails.
8. **Freeze after the last look, not before.** Let an agent who made none of it draw and measure the finished level
   before other teams build on it.
9. **Use numbers and eyes, and expect each to miss half.**
10. **Decide the grouping of plants before writing a loader.** One batch per model for the whole map was enough in
    Three.js; demo 02 in Godot ended with one merged mesh per map square.
11. **Fix names, sizes and limits in a catalogue** before several agents model at once.
12. **Judge at eye height and in crowds:** from 1.7 m, in the game's light, with hundreds of copies.
13. **Shape in the real-time engine**, and use the slow renderer only for final pictures.
14. **Let somebody else judge.** Give each finished part to an agent who did not make it.
15. **Mix in a free pack when the look matters more than the origin.** Undergrowth first: in our comparison the
    pack's fern won, its rocks and bushes did not. Repair materials and share textures.
16. **A shared number does not give a shared look.** The same fog value looked different in the two engines; compare
    pictures side by side and expect a correction on one side.
17. **Run it on the target computer in the first hour.**

**Open questions**

- How fast is it on a Mac, and what is the limit: pixels, triangles or draw calls? The overlap of many cut-out leaves
  is the cost we would watch first (judged).
- Do the two games look alike side by side? Only the haze was compared and matched by eye; colours and brightness of
  the same view still differ between Godot, Three.js and Blender.
- Would Sapling or the other tree scripts for Blender make better trees than ours? They were not run.
- Would better pines need more triangles? About 2,000 per tree are still free.
- Do other computers build the same bytes? Only one was tried.

## 11. Evidence

| Claim | Label | Source |
|---|---|---|
| Numbers of things, sizes, triangles, distances | **T** | `map.json`, [MANIFEST.md](../../shared/forest-kit/MANIFEST.md); read again for this document |
| The final map passes its check; both games hold the same files | **T** | `validate.py`, `make_manifest.py --check` and `sync_kit.py --check`, run again for this document |
| Same input gives the same bytes | **T** | Built again into another folder for this document, on the same machine: all 23 files that the builders make are identical to the kit |
| 16-bit PNG, `.bin` export, cut of the ground squares, backs of leaves in Godot | **T** | Demo 02's tests and [document](../../demos/02-action-rpg/docs/research-engine.md) |
| Fog difference | **T** and calculated | Demo 03's [document](../../demos/03-forest-fps/docs/research-engine.md); recalculated here |
| Visibility of the targets | **T** | Demo 03's [target-sight.mjs](../../demos/03-forest-fps/scripts/target-sight.mjs), run on the final map by the environment manager; not repeated here |
| Rocks hanging in the air | **T** | Measured from the meshes by the picture worker and again by the map check (`check_rocks` in `forestgen/validate.py`): the same 28 of 72 and 11; one close-up picture |
| Reference pictures agree with demo 03 | **T**, judged | One view (the start), compared side by side by the picture worker |
| Draw calls and triangles in the games | **T** | The two teams' last reports (demo 02: review of its second round; demo 03: its world worker's final table); not repeated here |
| Comparison with the MegaKit | judged | One picture, [final_compare_megakit.jpg](../../tools/forest-kit/previews/final_compare_megakit.jpg), same ground, light and camera |
| Free packs and EZ-Tree | **T**, licences **R** | [alternatives/NOTES.md](../../tools/forest-kit/alternatives/NOTES.md) |
| Generators that were not run; Quaternius' new licence | **R** | The same |
| Quality marks, "looks better", what mattered most | judged | The workers' reports and the pictures linked here |
| Working times and rounds | reported | The workers' reports. Clock time on a shared, busy machine |
| Frame rate, heat, memory on any real computer | none | Not measured |

**Where sources disagree**

- *Number of things.* Demo 02's texts say 11,648 or 11,739, because they describe earlier maps. The final map has
  11,827.
- *Triangles.* An early report gives 5.8 million for everything in its near version. That used the planned limits.
  Measured from the files it is 3.57 million.
- *Difference between the two cuts of the ground.* Demo 02 found up to 28 cm with 6,000 rays. Demo 03 calculated 29 cm
  for all squares where one can walk, and 1.36 m on the cliffs at the edge.
- *Demo 03's draw calls.* Its own document gives 77 / 97 / 97 at the start point with the rifle; its last report
  gives at most 71 / 90 / 91 over five views without it. Section 8 uses the second.
- *Demo 02's numbers.* Texts written after its first round give 621 / 967 / 1,241 draw calls and lower triangle
  counts. Both changed in its second round: fewer draw calls through merging, more triangles because the first
  count was too low (section 8).
- *Was 967 draw calls a problem?* Its worker first called it light; later documents called it high. Without a real
  graphics chip nobody knows, and the question has lost weight since the number fell to 303.
- *Blender.* The first manifest said previews only; the code says rocks and props as well. We checked the files: both
  name Blender's exporter as their author. The manifest is corrected.
- *How many rocks hang in the air.* The picture worker's first note said 13 with more than half a metre; its
  corrected count, which the map check reproduces, is 11.

This document covers the environment. The companion documents describe [characters](character-pipelines.md),
[weapons](weapon-pipelines.md) and [3D assets in general](3d-asset-pipelines.md).
