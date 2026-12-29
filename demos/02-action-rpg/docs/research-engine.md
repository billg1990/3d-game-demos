# Building a third-person action game with AI agents - findings from demo 02

Question: can a team of AI agents build a third-person action game with an animated warrior in a forest, when nobody
opens the engine's editor and nobody can see it move, and what does the engine side of that take?

State on 29 December 2026, after round 1 of the work and during round 2. Engine: Godot 4.8-stable on a Linux container
with 4 shared CPUs and no graphics card. This document covers the game around the character. It builds on the
[findings from demo 01](../../01-solar-system/docs/research-engine.md), which explain how to run, draw and test Godot
without its editor; that is not repeated here. Two others cover the rest: [how the warriors were
made](../../../docs/research/character-pipelines.md) and [how we get 3D models and
textures](../../../docs/research/3d-asset-pipelines.md).

> **Nothing described here has run on a Mac or on a graphics card.** The evidence is automated tests and still
> pictures from Linux, drawn by software.

**How to read the evidence.** Where it matters, statements carry one of these words: *measured* (a number from a run in
this project), *seen* (judged by an agent from still pictures), *read* (from the engine's source code or reference, not
tried), *judged* (our opinion), *not verified* (nobody has checked it; this includes everything about a Mac).

**Terms used below** (engine, scene, script, shader, import and headless are explained in [demo 01's
document](../../01-solar-system/docs/research-engine.md))

- *Skeleton*: the bones inside a character. The visible surface follows them.
- *Clip*: one named movement, such as `walk`. A *gait* is a clip for moving along: walk, run, sprint.
- *Foot slide*: a foot that should stand still drifts over the ground.
- *Frame* and *tick*: a frame is one drawn picture; a tick is one step of the physics, 60 per second here. The owner's
  screen may show 120 frames per second, so there can be two frames per tick.
- *Collider*: the simple invisible shape that makes a thing solid.
- *Mesh*: a surface made of triangles. *Texture*: a picture laid over it. *Mipmaps*: smaller copies of a texture for
  distant views.
- *Draw call*: one order to the graphics card, "draw this". Many small orders cost more than a few large ones.
- *Level of detail*: a simpler version of a model for the distance.
- *Shadow cascades*: the sun's shadows are drawn into two or four pictures, a sharp one near the camera and coarser
  ones farther away. Everything that casts a shadow is drawn again for each cascade it falls into.

## 1. Summary

1. **It works, as far as we can tell without a Mac.** Agents wrote the level, the controller, the animation logic, the
   camera and the display as text. 1,333 automated checks pass (measured).
2. **The complete animation logic can be written and tested as code, without a window.** Poses, blends and signals can
   be checked in seconds (measured). The editor's visual animation graph is not needed.
3. **Measure the clips; do not trust their labels.** The "jog" planned at 3 to 3.5 m/s covers 5.8 m/s (measured).
   About 235 lines of code measure any clip when it is loaded.
4. **Mixing walk and run by averaging makes feet slide.** Measuring the mixed step instead cut the typical slide from
   about 0.3 to 0.07 m/s (measured).
5. **Find bones by their place, not their name.** Characters from different sources then work without code changes.
   One name is agreed: the bone that holds the sword. (Measured on two skeletons, 54 and 15 bones; the other warriors
   had not arrived.)
6. **The engine quietly changes what you give it.** It resamples clips, drops keys, reads 16-bit height pictures as
   8-bit, recolours hidden pixels and splits the ground along its own diagonal (all measured).
7. **A physics body is not yet a character controller.** Steps, ledges, jump timing, narrow gaps and water edges all
   needed our own code, and random play found a fault that planned tests had missed (measured).
8. **A small team can work at the same time if each side gets a stand-in:** a capsule for the warrior, a test forest
   for the forest, a scripted double for the animation. Player and warrior fitted at the first try; the rule for the
   player's speed was corrected afterwards.
9. **Count draw calls from the first day.** Our straightforward forest needs about 970 per picture on Medium; the web
   demo draws the same forest with at most 91 (both measured, at different viewpoints and on nearly the same plant
   list).
10. **Look from the player's camera.** From the side the sword swing is a broad arc; from behind it is a thin line
    (seen). No test had noticed. And nobody has yet felt the controls: that needs a person at a Mac.

## 2. What was built and by whom

A manager agent first tried out the risky parts of the engine in small throwaway projects. Then it wrote one shared
document and three task descriptions (briefs) whose files did not overlap. Three workers ran at the same time.

| Round 1 | Worker | Result | Checks | Time |
|---|---|---|---|---|
| World | 1 | Forest from its map file: ground, plants, water, sky, light, quality levels | 111 | about 5 h, an interruption included |
| Warrior | 2 | Animation logic, sword, swing trail, switching between warriors, test stand | 611 | 47 min |
| Player | 3 | Movement, jumping, water, hits, camera, display, wiring | 611 | about 65 min |

That is about 5,500 lines of game code, 500 lines of shaders and 4,100 lines of tests and test tools. The manager ran
the whole suite again, so the total of 1,333 does not rest on the workers' reports alone. Round 2 runs four workers
side by side: drawing cost, warrior integration, player and camera, and these documents.
<!-- FINAL: a round-2 table like the one above (result, checks, time) from the reports 04 to 08 -->

**What the contract fixed.** The names and meaning of every function between the parts, the meaning of an angle, the
physics layers, the full table of controls, and who owns which file. It also came with something that runs: each part
existed as a stand-in from the start, so the game started before any worker had finished.

| Stand-in | Replaces | Why it was worth it |
|---|---|---|
| A capsule, later a wooden figure | The warrior | The figure's true ground speeds are known, because a script computes its steps. It tests the measuring code |
| A 100 m test forest with known slopes, ford and bridge | The forest | Tests can state exact places. Most of its models are missing on purpose, to test that too |
| An arena of plain ramps, stairs, walls and a trench | The level, for player tests | Each shape answers one question |
| A scripted double for the warrior | The animation, for player tests | Player tests stay stable while clips change |

**What it bought.** The two parts that talk most, player and warrior, fitted together with no change on either side.
The forest and the real warrior could arrive late without stopping anyone.

**What it cost.**

- About 11,600 words of instructions before round 1, and about 8,800 more for round 2.
- **A fixed rule can be wrong.** The contract said that the player moves at the natural speed of each clip, so that
  feet never slide. With the first real clips that meant a walk of 1.1 and a "jog" of 5.8 m/s. The other announced
  warriors run from 2.1 to 6 m/s: five warriors would have been five different games. Now the paces are targets (walk
  1.4, jog 3.5, sprint 5.9 m/s) and each warrior's legs adapt, within limits (section 3.2).
- **A contract can also contradict the engine.** The forest's file format named the diagonal along which each square
  of ground is split. The physics engine uses the other one (section 3.4).

## 3. What is different from demo 01

Demo 01 was planets on computed paths. Here a body moves over uneven ground, and most of the work went into making
separate things agree: feet and ground, animation and physics, camera and trees.

### 3.1 Skeletal animation from a model file

The warriors arrive as `.glb` files: surface, skeleton and clips in one. Godot turns such a file into a small scene
with a `Skeleton3D` (the bones) and an `AnimationPlayer` (the clips).

**What the import does to clips** (measured, unless stated)

| What happens | Effect | What we do |
|---|---|---|
| Clips do not repeat, unless their name ends in something like `loop` | The walk plays once and stops | Set `Animation.loop_mode = Animation.LOOP_LINEAR` in code, by clip name |
| Every clip is resampled at 30 poses per second (`animation/fps` in the `.import` file) | A clip made at 24 was up to 69 mm off in the fastest moment of a sword attack | Make clips at 30 |
| An optimiser then drops keys it finds unnecessary | Up to 26 mm off, even at the right rate. With both corrected: 0.00 mm | Leave it on for play; know it when you compare numbers. It can be switched off per file (`optimizer/enabled`) |
| Tracks that never leave the rest pose are dropped | 53 tracks in the file, 51 in the engine | Nothing; blending still works |
| Textures inside the file have no mipmaps | Distant surfaces would sparkle | Make them when the model is loaded |
| A clip keyed from frame 1 to 61 | 2.033 s and not 2.0 s: a hitch in each loop | Key from frame 0, and check the length after import |

**Find parts by type and by place.** The skeleton and the player sit at different paths in different files, so the
code searches for the node type (`find_children("*", "Skeleton3D", ...)`). Bones have different names in every
library. [`rig_shape.gd`](../scripts/player/visual/rig_shape.gd) therefore knows only one name, `weapon_r`, and works
out the rest from the neutral pose:

- the *feet* are the lowest bone on the left and the lowest on the right;
- the *hips* are the last bone that both feet and the weapon hang from;
- the *upper body* is the branch above the hips that carries the weapon.

What cannot be found switches its feature off with one printed line. Known weakness: helper bones near the floor could
be mistaken for feet. So far this has met only the mannequin and our own wooden figure.
<!-- FINAL: result on the shipped warriors, the 22-bone KayKit skeleton included, from 05-character-integration.notes.md -->

**The sword** hangs on a `BoneAttachment3D`, a node that follows a bone. The blade's direction is the direction in
which that bone was drawn. The attachment moves late in the frame: asked during `_process`, it gives the pose of the
previous frame. Effects that must stay on the blade calculate the place themselves:
`skeleton.get_global_transform_interpolated() * skeleton.get_bone_global_pose(bone)`.

### 3.2 The animation graph, written in code

An `AnimationTree` decides which clips are mixed at each moment. In the editor one draws it as boxes and arrows. We
build it with about 210 lines of code ([`animation_graph.gd`](../scripts/player/visual/animation_graph.gd)):

```
picture <- attack slot B <- attack slot A <- state machine: moving | push-off | falling | landing
                                                               |
                                              pace control <- blend space: idle - walk - run - sprint
```

- A **state machine** shows one state and fades into the next.
- A **blend space** places clips on a scale, here the speed over the ground, and mixes the two neighbours. At 2 m/s
  the warrior is partly walking and partly running.
- A **one-shot** plays a clip once over everything else. With a list of bones as a *filter* it covers only the upper
  body, so the legs keep running under a swing.

For comparison we saved the finished graph as Godot's own text file: 149 lines with generated numbers, 42 bone paths
written twice, and all 13 transitions in a single line. An agent could write that by hand, but should not (judged). It
would also fit only one skeleton.

**Keeping the feet in step.** Two problems have to be solved, and the engine solves neither by itself.

1. *Both gaits must put the same foot down at the same time.* Each gait is stretched to one common length
   (`use_custom_timeline`, `stretch_time_scale`) and shifted (`start_offset`) so that the left foot leads in both.
   Godot 4.8 has a new cyclic sync mode for blend spaces. We did not use it: it has no shift, and it accepts only
   plain clips (read).
2. *The playback rate must fit the ground speed.* The obvious formula averages the step lengths of walk and run, and
   it is wrong. We measure how far the mixed step really carries, at five points between two gaits.

| Speed, on the mannequin (measured) | Typical foot slide, step length averaged | Typical foot slide, step length measured |
|---|---|---|
| 1.10 m/s (pure walk) | 0.05 m/s | 0.05 m/s |
| 2.66 m/s | 0.28 m/s | 0.07 m/s |
| 4.27 m/s | 0.33 m/s | 0.07 m/s |
| 5.82 m/s (pure run) | 0.21 m/s | 0.21 m/s |

"Typical" is the middle value. Feet that are just landing or leaving slide more, up to 0.8 m/s in the library walk. On
the wooden figure, whose gaits are built alike, the measured step brought nothing.

**Measuring a clip nobody has seen before.** [`clip_metrics.gd`](../scripts/player/visual/clip_metrics.gd) calculates
where the bones are at 60 moments of a clip. From that it gets:

- the *ground speed*: how fast a planted foot moves backward. Not the average of all moments, which was 3 to 5 % off
  on the wooden figure, but the most common speed, which was within 1.5 %;
- the *moment of the cut*: the time in which the tip of the blade moves at more than half its top speed. On the
  mannequin 0.25 to 0.37 s of a 1.0 s swing, which matches the clip author's own 0.27 to 0.37 s.

A separate tool, written by another team, gave 1.10 and 5.87 m/s for the walk and run we measured at 1.10 and 5.82. A
file beside the models, `characters.json`, may override any of these values.

**Any pace, within limits.** A clip may play between 0.7 and 1.35 times its natural rate. A warrior's possible speeds
run from his slowest gait times 0.7 to his fastest times 1.35, and the player's paces are kept inside that range.
<!-- FINAL: table per shipped warrior: natural speeds, limits, the three paces he ends up with, foot slide -->

**Animation runs per drawn picture, physics per tick.** Godot can smooth the movement of a body between two ticks, but
not its bones. If the animation ran with the physics, legs would move at 60 steps per second on a body that glides at
120. So the tree is set to `ANIMATION_CALLBACK_MODE_PROCESS_MANUAL` and advanced by hand in every frame. The clock of
the attack stays with the physics, so that a hit always comes at the same tick.

**Three traps in the graph** (read in the source, then avoided)

- A second change of state during a running fade drops the oldest pose at once. Harmless changes wait; a jump or
  landing cuts in anyway.
- A one-shot fired again while it fades out starts from nothing. We use two slots in turn.
- Switching models means building all this again: 150 to 210 ms, which is a visible stall (measured in round 1; 83 ms
  of it is measuring gaits). <!-- FINAL: switch times after round 2, from 05-character-integration.notes.md -->
  Round 2 is to prepare the other warriors in the background.

**The swing trail** is a ribbon through the last places of the blade, rebuilt for every picture and curved between
them. From the side it is a broad arc. From behind, where the player's camera is, the blade moves almost in the line
of sight, and the ribbon is seen edge-on (seen).
<!-- FINAL: what round 2 did about it, and a picture, from 05-character-integration.notes.md -->

### 3.3 The body: physics and control

The physics engine is Jolt, set with `physics/3d/physics_engine="Jolt Physics"`. The player is a `CharacterBody3D`: a
capsule that is told where to go and slides along what it touches. The rest is ours
([`player.gd`](../scripts/player/player.gd)):

| Need | Why the engine's part is not enough | What we built (measured in the arena) |
|---|---|---|
| Steps | Our capsule (0.6 m wide) stops at a step of 15 cm as at a wall, and leaves the ground when going down one of 30 cm | Our own step up and step down, up to 33 cm. On both test stairs the body never counted as airborne |
| Smooth steps | A step happens within one tick, and the picture jumps | The drawn body catches up. Largest visible move 12 cm in a tick |
| Slopes | - | The engine's own limit, 42 degrees. 20 degrees up and down without losing the ground; 50 is refused |
| Jump timing | Players press a little too late or too early | 0.12 s of grace after leaving a ledge ("coyote time") and before landing |
| Jump height | - | Held 1.20 m, tapped 0.63 m |
| Narrow places | A body wedged between two steep things is "in the air" for ever: no walking, no jump | After 0.2 s without movement it counts as standing |
| Water | There is no such thing for the engine | Slower with depth. The edge of the deep acts as a wall one slides along; anyone already in the deep can always leave |

<!-- FINAL: the river rule for jumps, slipping round trunks and the test numbers, from 06-player-camera-polish.notes.md -->
In round 1 one could still jump from the bank into deep water and wade across. Round 2 is to close that.

**Movement between ticks.** With `physics/common/physics_interpolation=true` the engine draws bodies between their
last two positions. The rules are short, and breaking any of them gives a stutter that no still picture shows:

- move bodies only in `_physics_process`;
- ask `get_global_transform_interpolated()` for the drawn position, not `global_transform`;
- after a teleport call `reset_physics_interpolation()`.

This can be tested without a screen: with two frames per tick the drawn body and the camera advance by 0.0567 m in
every frame; the raw body by 0, then 0.1133 (measured).

**A hit that feels like a hit** is a question of taste that we could only prepare. When the blade meets a post, body
and animation stop for three ticks (50 ms) while chips, post and camera go on. We stop only the player's part of the
scene and not the game clock (`Engine.time_scale`), which would stop the chips too.

### 3.4 Ground from a height file

The land is a grid of 401 x 401 heights, half a metre apart.

- **Do not use a 16-bit picture for heights.** Godot 4.8 reads it as 8-bit (measured). Over 30 m of height that means
  steps of 12 cm. We ship plain numbers in a `.bin` file. Such a file is not a "resource" for Godot, so an exported
  game contains it only if the export settings say `include_filter="*.bin"` (measured with an exported pack).
- **Do not store weights in the transparency channel.** The picture that says where grass, dirt, rock and sand lie has
  three colour channels, and grass is what remains. In a fourth, transparent channel Godot's import would change the
  colours of hidden pixels (`process/fix_alpha_border`, measured).
- **Solid ground** is one `HeightMapShape3D`. It is centred on its node and has one metre between samples, so its node
  is scaled to 0.5. The data runs row by row, from north to south.
- **The drawn and the solid ground must be cut the same way.** Every square of the grid is two triangles, and there
  are two ways to cut it. On the steepest squares the two differ by up to 28 cm. The physics engine has a fixed
  choice, so the drawn ground follows it. In 6,000 test rays the two then agreed within 0.03 mm (measured).
- **The ground shader** mixes four tiling textures. Bright spots of a texture win at the borders, so sand fills the
  gaps between grass and does not fade over it. Steep faces are textured from the side. A second, larger tiling hides
  the repetition in the distance.

### 3.5 Eleven thousand plants

The map places 11,648 things: 863 trees, 291 rocks, 290 bushes, 20 other objects, and 10,184 tufts of grass, ferns,
flowers and reeds.

**How they are drawn.** A `MultiMesh` draws one model many times with one draw call. We make one for each model, each
level of detail and each cell of 25 m (12.5 m for ground cover). Cells outside the picture or beyond a distance are
skipped. Details that cost us time:

- The distance is measured to the *centre of the cell's box*. All levels of detail of one cell must share the same box
  (`custom_aabb`), or two levels show at once, or none (read, then tested).
- Switching needs a margin (`visibility_range_end_margin`), or a cell flickers when the player stands at the limit.
- Godot's own automatic level of detail has to be switched off for leaf cards.
- One material shared by several models in a file is one object after import. A distance set for the fern then also
  applies to the grass. Copy the material per model.
- The smaller copies of a leaf texture lose thin leaves. They are rebuilt so that the visible share stays the same
  (`Image.generate_mipmaps` with its alpha options).

**Leaves lit from both sides.** The models' normals (the directions that decide the light) point out of the tree crown
on both sides of each leaf card. Godot turns them round on the back side, and the pine becomes nearly black (seen).
One line in the shader undoes it: `NORMAL = FRONT_FACING ? NORMAL : -NORMAL;`

**Wind, the player and the sword** move plants in the vertex shader, which places each corner of a model. Global
shader parameters (`[shader_globals]` in `project.godot`) tell all plants the time, the wind, the place of the
player's feet and the last two swings. Nothing is computed per plant on the processor. The clock is our own and not
the shader's `TIME`, because `TIME` stands still when nothing is drawn, and pictures would not repeat.

**The draw-call problem.** The level has 1,124 batches, and every batch that casts a shadow is drawn again for each
shadow cascade. At the start point, shadows included (measured in round 1 with an almost final forest of 11,739
things; "Low", "Medium" and "High" are the quality levels of key G):

| Quality | Draw calls | Triangles |
|---|---|---|
| Low | 621 | 559,000 |
| Medium | 967 | 939,000 |
| High | 1,241 | 1,231,000 |

The triangle count is moderate; the number of draw calls is high for what it shows (judged). Demo 03 draws the same
forest in the browser with one batch per model for the whole map, refilled when the visible plants change: at most 91
draw calls and 867,000 triangles on its medium level, at the viewpoints measured there. Cells looked like the obvious
choice because Godot can skip them by itself. They multiply: 20 models, their levels of detail, 64 or 256 cells, and
up to four cascades.
<!-- FINAL: before/after table from 04-world-budget.notes.md, with one line per measure and what was rejected -->
Round 2 is working on this. The ideas under test: simple trees for shadows, far trees and rocks merged into larger
pieces, and ground cover merged per cell.

### 3.6 Water, sky and light

- **Water depth comes from the height data,** stored in a small texture, not from what is drawn behind the surface.
  Colour, foam at the shore and calm shallows all follow from it.
- **Tint the river bed, not the surface.** Our first water looked like a swimming pool (seen). Now the *ground* shader
  darkens what lies under water, red first, and the surface stays nearly clear in the shallows.
- **The sky does most of the lighting.** It lights the shadows and is what metal reflects (`ambient_light_source` and
  `reflected_light_source` set to the sky).
- **Steel shows its surroundings.** Under a strongly blue sky it turns blue; without anything to reflect it turns
  black (seen). The cure is in the sky and the lights, never in the steel's texture. In addition the camera carries a
  weak light that reaches only the warrior: his meshes are on their own render layer, so ground and trees do not
  change.
  <!-- FINAL: strength of the fill light and the test with metal balls, from the notes 04 and 06 -->
- **Fog needs its formula written down.** The same density gives 10 % haze at 50 m with one common formula and 28 %
  with another (calculated in demo 03). The map file said only "exponential".
  <!-- FINAL: which formula both demos use now, from 04-world-budget.notes.md -->
- **Shadow settings are per quality level.** The coarse shadows of Low drew faint stripes on open ground (seen) until
  Low got its own offset (`shadow_bias`, `shadow_normal_bias`).

### 3.7 The camera behind the player

The camera hangs on an invisible arm behind the warrior ([`follow_camera.gd`](../scripts/camera/follow_camera.gd)).
The arm gets shorter when something is in the way. That sentence hides most of the work:

- **Thick and thin things differ.** A wall must pull the camera in at once. If a tree trunk does the same, the camera
  jumps in and out all the way through a forest. Trunks up to about 0.7 m are ignored for 0.45 s, then passed
  smoothly. Seven parallel test lines tell thin from thick. A first version with two lines failed at every trunk.
- **A shape cast ignores what it already touches** (`cast_motion`). A camera that starts inside a ceiling is told that
  the way is free. Check `intersect_shape` first.
- **The camera follows the drawn body,** not the physics body, and follows height slowly in the air, so that a jump
  moves the warrior and not the picture.
- **After 1.5 s without input it turns behind a running player,** at no more than 38 degrees per second. Its speed
  changes by at most 2.4 degrees per second from one frame to the next (measured), so there is no jerk in the data.
- **The first click only captures the pointer** and must not swing the sword. Godot asks the last node of the scene
  first about a click, so the camera stands after the player in the scene.
- **On a Mac, Ctrl+click is a right click** (read in the engine source). Ctrl means "walk" here, so the game accepts
  it.

In 9,120 test frames at 19 places the camera was never inside anything (measured).
<!-- FINAL: the shoulder view (V) and the fading near walls, from 06-player-camera-polish.notes.md -->

## 4. Authoring Godot as text, part two

These points add to [section 4 of demo 01's
document](../../01-solar-system/docs/research-engine.md#4-authoring-godot-as-text).

- **Tiny scene files are enough, also for a larger game.** The main scene has five nodes and no settings. Ground,
  1,124 plant batches, materials, colliders, the animation graph and the display are built when the game starts. In
  round 1 this took about 1.1 s for the forest under good conditions and up to 32 s on the overloaded machine
  (measured).
- **Named classes need an import run.** After adding a script with `class_name`, run `--import`, or other scripts
  report it as "not declared". Several workers in one project take turns with it through a lock file.
- **A file whose import failed once stays broken,** even after the file is repaired, until its `.import` file is
  deleted. A half-copied model that another agent's import happens to see is enough. Copy under a temporary name, then
  rename.
- **File names decide what runs.** `run_checks.sh` starts every `tests/test_*.gd`. Helpers must be named differently.
- **One test project can borrow another.** To test with the real forest before it was delivered, we made a folder with
  links to the live code and its own copy of the forest. Godot follows the links.
- **The printed class reference has no explanations.** `godot --doctool` writes names, types and defaults. In our copy
  all 13,110 description fields are empty (measured). The full text is in the engine's repository under
  `doc/classes/`, at the tag `4.8-stable`. It would have told us at once what `cast_motion` ignores.
- **Two traps in the language.** A constant declared as `const A: Array[PackedStringArray]` gives rows of garbage in a
  loop, without an error; the same as a `var` works. And only the most derived `_ready()` runs, so a test double that
  overrides it skips the original's set-up.

## 5. Pitfalls

Those in [demo 01's tables](../../01-solar-system/docs/research-engine.md#5-pitfalls) and those explained in sections
3.1, 3.2, 3.4 and 3.5 above (clips that stop, sliding feet, stepped hills, missing ground file, black leaves) are not
repeated.

| Symptom | Cause | Fix | Found by |
|---|---|---|---|
| The arms jump when attacking twice quickly | A fading one-shot restarts from nothing | Two one-shots in turn | Engine source |
| The trail floats behind the blade | The bone attachment is one frame late | Ask the skeleton for the pose | Test at high speed |
| Walk and run are mixed out of step although `sync` is on | The blend space's `sync` only keeps clips running | Common length plus shift | Measuring |
| Steel looks black or blue | Nothing to reflect, or a very blue sky | Sky as ambient and reflection source | Pictures |
| No other warriors found in the exported game | `DirAccess` sees only `x.glb.import` there | `ResourceLoader.list_directory()` | Export trial |
| The player stops at a kerb | A capsule cannot climb steps | Own step code | Test |
| That step code fails when sliding along stairs | It lifted along the motion | Lift against the step's face | Test with several angles |
| `test_move()` finds "no wall" | Its first contact is the floor | Ask for 4 contacts | Test |
| After a teleport the player is in the air for ever | No floor contact in the tick before | `apply_floor_snap()` | Test |
| Stuck at one spot on the river bank | Our barrier refused steps that were a hair deeper | Turn the path slightly to the bank | Random play |
| The camera sees through a ceiling | A cast ignores what it starts in | `intersect_shape()` first | Test, engine source |
| A test sees the old value | `await process_frame` returns before the nodes' `_process` | Wait two frames | Test |
| A plant ignores its own distance | Shared material | One copy per model | Test |
| A repaired model still does not load | An invalid `.import` file | Delete it, import again | Planted fault |
| A moving body is missing from the first picture after a pause in drawing | Smoothing still starts at the old place | Throw one frame away | Pictures |
| Strips of "every second frame" show every frame | A mistake in our own capture code | Check the camera before judging the animation | Pictures |
| A test fails now and then with a Jolt warning about its job system | Not known; seen under load, and the results are the same | Ignore exactly that line | Repeated runs |

One correction to demo 01: headless runs *do* report a syntax error in a shader in 4.8, as soon as a material uses it.
Faults in later stages still need a drawn run.

## 6. Testing without eyes and hands

**What worked**

- **Scripted wishes instead of keys.** The player reads a small object: direction, walk, sprint, jump, attack. Tests
  fill it in. A few tests use real key events, to prove the last step.
- **An arena in which every answer is known.** The 20 degree ramp must be climbed and the 50 degree one refused.
- **Whole curves, not end states.** For anything that moves, tests record the peak, the largest change between two
  frames and the number of changes of direction. A camera that arrives correctly may have shaken on the way.
- **Random play.** For four minutes of game time a script runs, turns, jumps and swings at random, always in the same
  way. It counts what must never happen: falling through the ground, a camera inside something, standing still for
  long. It covered 822 m in the test forest and 964 m in the arena without one of these (measured, after the repair
  below).
- **Strips and contact sheets.** Several moments side by side show pose, trail and framing at a glance. The
  warrior's tour makes 466 pictures and 45 sheets.
- **Not drawing while waiting.** `RenderingServer.render_loop_enabled = false` lets the game run on without pictures.
  This was the largest saving of time in two of the three reports.
- **Planted faults.** Broken files, missing bones, a shader error, a camera on the wrong position, no water barrier:
  each was noticed by at least one check.

**Tests and pictures again caught different things**

| Caught by numbers, invisible in pictures | Caught by pictures, passed by all tests |
|---|---|
| A river spot with only 1 way out in 8. All planned water tests had passed; random play found it | The swing trail is a thin line from behind |
| The "jog" that runs at 5.8 m/s | The debug panel covered the controls list, because the test level reported fewer facts than the forest |
| Drawn and solid ground up to 28 cm apart | Water like a swimming pool; stripes in the shadows |
| Feet sliding between two gaits | Black back sides of leaves |

The debug panel holds a general lesson: **friendly test data hides faults.** The arena now reports more lines than the
forest.

**What it costs.** Under load a picture takes up to a minute or more, and the player's tour of the forest took about
15 minutes. All three workers named waiting for pictures as a main use of their time.

**What only a Mac can answer:** speed, smoothness, Metal, Retina text, the trackpad, and whether any of it is fun.

### Manual test on the Mac

<!-- FINAL: replace with the updated list from 06-player-camera-polish.notes.md -->
From the player worker's report, round 1. Note "too fast", "too slow" or "fine", or yes or no.

1. Start the game. Is the text readable? Does the first click hide the pointer without swinging the sword?
2. Move one finger on the trackpad, or the mouse. Is the turning speed right? Try `[` and `]`: which number feels
   right?
3. Hold W. Does the warrior start and stop briskly, without sliding feet?
4. Add Shift, then Ctrl instead. Are sprint and walk the right speed?
5. While running, change from W to S. Is the turn natural or sluggish?
6. Tap Space, then hold it. Are the two heights clearly different? Does the fall feel heavy enough?
7. Walk up to a post and click. Does the hit feel like a hit? Too much, too little?
8. Click quickly several times. Do the swings follow as you expect? Press T and repeat: which style do you prefer?
9. Hold Ctrl and click. Does the warrior swing?
10. Run through the trees for a minute without touching the trackpad. Is the camera's own turning pleasant? Does it
    ever jump?
11. Scroll with two fingers, and pinch. Is zooming too fast, too slow or fine?
12. Walk into the river, along the deep edge, and jump off the bridge. Did you ever get stuck?
13. Press Esc, click again, then Cmd+Tab away and back. Is the pointer free when it should be? Press I and send a
    screenshot.

The values that will most likely change are at the top of [`player.gd`](../scripts/player/player.gd) and
[`follow_camera.gd`](../scripts/camera/follow_camera.gd), each with its unit.

## 7. Renderer and performance

The target is Forward+, Godot's desktop renderer, which uses Metal on a Mac. On Linux the same renderer runs in
software. All decisions are made on Forward+ pictures; in the Mobile renderer the warriors lost their direct sunlight
here (seen; cause unknown, perhaps this machine's driver).

**We have counts and no frame rates.** A software renderer spends its time differently from a graphics card, so its
times say nothing about a Mac, and on a shared machine even their proportions are rough. In demo 03 the ground alone
took about 90 % of the software time, a cost that no count of triangles shows. Counts are still useful: they are
exact, they repeat, and they show which change helped. Godot reports them per picture and separately for the shadows
(`RenderingServer.viewport_get_render_info()`).

**What the quality levels change:** the reach and sharpness of shadows and their number of cascades, soft darkening in
corners (off on Low), edge smoothing (2 or 4 samples per pixel), the largest number of pixels the scene is computed
in, the share and reach of ground cover, and the distance at which trees become simpler. The values are one table in
[`render_quality.gd`](../scripts/world/render_quality.gd).
<!-- FINAL: check this list against render_quality.gd after round 2 -->

## 8. Next time

In order of expected gain.

1. **Send an early version to the Mac.** This was also the first lesson of demo 01, and we again worked without it.
   Feel and frame rate are the largest open risks, and both would have steered the work.
2. **Set a budget for draw calls before writing the level loader.** The loader was correct and tested before anyone
   asked how many orders it sends. Now one worker's second round goes into rebuilding it.
3. **Measure the first real asset before fixing rules about it.** The first clips existed when the contract was handed
   out. Measuring them would have shown that the "jog" is a run, before the player's speed was tied to it.
4. **Take the first pictures from the player's camera.** The side view flattered the swing.
5. **Keep the stand-ins with known truth.** The wooden figure showed that our first way of measuring speed was
   3 to 5 % off.
6. **Give every level a random run** as part of the normal checks, not as a script one has to remember.
7. **Let one shared file name formulas, not adjectives:** which fog, which diagonal, which point of the
   sword (two of our documents said "grip" and "guard" for the same one).
8. **Agree on names for scripts and processes when agents share a machine.** A worker stopped other teams' jobs by a
   common script name. Now jobs are stopped by number only.

**For the engine choice:** what [demo 01's questions](../../01-solar-system/docs/research-engine.md#8-next-time) ask
for also held for a character game (building for the Mac is not yet tried here). The animation system can be used
entirely from code. The price: several surprising behaviours are explained only in the engine's source.

## 9. Open questions

- How many frames per second do the three quality levels reach on the MacBook, at Retina resolution?
- Are the draw calls or the pixels the limit there? The answer decides what to simplify next.
- Is there a stall at the first swing, the first splash or the first warrior change, when Metal prepares shaders? The
  trail is drawn once invisibly to avoid this; not verified.
- Do legs, sword and trail look smooth at 120 pictures per second?
- Do leaves, grass and the distant level-of-detail changes flicker in motion?
- Are 1.4, 3.5 and 5.9 m/s good paces for this map, and does the warrior turn and stop as a player expects?
- Is the centred camera right, or should the shoulder view be the default?
- Does Ctrl for "walk" collide with macOS shortcuts (Ctrl+arrow, Ctrl+Space)?
- Would placing the feet on slopes by calculation (inverse kinematics) be worth it? Godot has tools for it; we did not
  try them.
