# Building a third-person action game with AI agents - findings from demo 02

Question: can a team of AI agents build a third-person action game with an animated warrior in a forest, when nobody
opens the engine's editor and nobody can see it move, and what does the engine side of that take?

State on 29 December 2026, after two rounds of work and a final pass. Engine: Godot 4.8-stable on a Linux container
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
   camera and the display as text. 3,418 automated checks pass (measured).
2. **The complete animation logic can be written and tested as code, without a window.** Poses, blends and signals can
   be checked in seconds (measured). The editor's visual animation graph is not needed.
3. **Measure the clips; do not trust their labels.** The "jog" planned at 3 to 3.5 m/s covers 5.8 m/s (measured).
   About 320 lines of code measure any clip when it is loaded.
4. **Mixing walk and run by averaging makes feet slide.** Measuring the mixed step instead cut the typical slide from
   about 0.3 to 0.07 m/s (measured).
5. **Find bones by their place, not their name.** Six figures with skeletons of 15, 22 and 54 bones, from four
   sources, run through the same code without a change (measured). One name is agreed: the bone that holds the sword.
6. **The engine quietly changes what you give it.** It resamples clips, drops keys, reads 16-bit height pictures as
   8-bit, recolours hidden pixels and splits the ground along its own diagonal (all measured).
7. **A physics body is not yet a character controller.** Steps, ledges, jump timing, narrow gaps and water edges all
   needed our own code, and random play found a fault that planned tests had missed (measured).
8. **A small team can work at the same time if each side gets a stand-in:** a capsule for the warrior, a test forest
   for the forest, a scripted double for the animation. Player and warrior fitted at the first try; the rule for the
   player's speed was corrected afterwards.
9. **Count what you draw from the first day, check the counter, and count where the player starts.** Our
   straightforward forest needed 1,064 draw calls in its worst view on Medium. Merging plants per piece of map brought
   it to 303 (measured). The engine's triangle count, on which our first goals rested, was too low by a factor of more
   than two. And ten training posts, never counted because they are not forest, cost more draw calls than the forest
   until the last day.
10. **Look from the player's camera, and run the drawn game.** From the side the first sword swing was a broad arc; from
    behind it was a thin line (seen). A freeze of the whole game showed only when it was drawn; every test without a
    window had passed. And nobody has yet felt the controls: that needs a person at a Mac.

## 2. What was built and by whom

A manager agent first tried out the risky parts of the engine in small throwaway projects. Then it wrote one shared
document and three task descriptions (briefs) whose files did not overlap. Three workers ran at the same time.

| Round 1 | Worker | Result | Checks | Time |
|---|---|---|---|---|
| World | 1 | Forest from its map file: ground, plants, water, sky, light, quality levels | 111 | about 5 h, an interruption included |
| Warrior | 2 | Animation logic, sword, swing trail, switching between warriors, test stand | 611 | 47 min |
| Player | 3 | Movement, jumping, water, hits, camera, display, wiring | 611 | about 65 min |

Round 2 had four workers side by side, and one more afterwards for the final pass. The number of checks is that of the
part's tests at the end of the round.

| Round 2 | Worker | Result | Checks | Time |
|---|---|---|---|---|
| Drawing cost | 4 | Forest rebuilt into merged pieces: draw calls down to about a third, same look, final forest read without faults | 819 | about 5 h, half of it waiting for pictures |
| Warriors | 5 | Any skeleton, changing warriors without a stall, a sweep of the sword that shows from behind | 1,600 | about 2 h 10 min |
| Player and camera | 6 | Three paces for all, river rule, second swing, shoulder view, light for the warrior, more posts | 996 | about 2.5 h |
| Documents | 7 | README and this document | - | not timed as a whole; writing 7 min |
| Final pass | 8 | All tests and pictures on the final files, four small repairs, these numbers | 3,418 in all | about 1.5 h, half of it waiting for pictures |
| Final review | manager | The training posts joined into two meshes each (section 7), documents read through | 3,418 in all | about 1 h |

The result is about 7,500 lines of game code, 700 lines of shaders and 6,400 lines of tests and tools. The manager
ran the whole suite again after each round, so the totals do not rest on the workers' reports alone.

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

- About 11,600 words of instructions before round 1, about 8,800 more for round 2 and 2,300 for the final pass.
- **A fixed rule can be wrong.** The contract said that the player moves at the natural speed of each clip, so that
  feet never slide. With the first real clips that meant a walk of 1.1 and a "jog" of 5.8 m/s. The five
  final warriors run at 2.1 to 6 m/s: that would have been five different games. Now the paces are targets (walk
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

- the *feet* are the lowest bone on the left and the lowest on the right that hang from a bone well above the ground;
- the *hips* are the last bone that both feet and the weapon hang from;
- the *upper body* is the branch above the hips that carries the weapon.

What cannot be found switches its feature off with one printed line. The rule about the feet rules out helper bones that
some skeletons keep on the floor. On the shipped warriors everything was found: four figures with 54 bones, the KayKit
knight with 22 and other names, and our wooden figure with 15 (measured).

**The sword** hangs on a `BoneAttachment3D`, a node that follows a bone. The blade's direction is the direction in
which that bone was drawn. The attachment moves late in the frame: asked during `_process`, it gives the pose of the
previous frame. Effects that must stay on the blade calculate the place themselves:
`skeleton.get_global_transform_interpolated() * skeleton.get_bone_global_pose(bone)`.

### 3.2 The animation graph, written in code

An `AnimationTree` decides which clips are mixed at each moment. In the editor one draws it as boxes and arrows. We
build it with about 220 lines of code ([`animation_graph.gd`](../scripts/player/visual/animation_graph.gd)):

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

| Speed, on the library mannequin that stood in for the warrior in round 1 (measured) | Typical foot slide, step length averaged | Typical foot slide, step length measured |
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
run from his slowest gait times 0.7 to his fastest times 1.35, and the player's paces are kept inside that range. Below
the slowest gait the walk is first played slower, and only then mixed with standing: a slow step keeps the foot planted,
half a step drags it.

| Warrior | Clips made for, walk / run / sprint | Possible | Paces in the game | Foot slide per step at these paces |
|---|---|---|---|---|
| Knight (default) | 1.40 / 3.49 / 5.80 m/s | 0.98 to 7.83 | 1.40 / 3.50 / 5.90 | 0.1 / 0.8 / 1.1 cm |
| Knight, 100% agent-made | 1.45 / 3.56 / 5.71 | 1.01 to 7.71 | 1.40 / 3.50 / 5.90 | 0.1 / 0.4 / 0.0 cm |
| Man-at-arms | 1.40 / 3.48 / 5.79 | 0.98 to 7.82 | 1.40 / 3.50 / 5.90 | 0.3 / 1.0 / 1.5 cm |
| Ranger | 1.03 / 5.97 / 9.16 | 0.72 to 12.37 | 1.40 / 3.50 / 5.90 | 7.0 / 1.4 / 2.3 cm |
| KayKit knight | 0.34 / 2.08 / none | 0.24 to 2.81 | 0.91 / 2.02 / 2.81 | 1.1 / 0.2 / 0.5 cm |
| Wooden figure | 1.20 / 3.00 / 5.00 | 0.84 to 6.75 | 1.40 / 3.50 / 5.90 | 2.0 / 2.1 / 2.0 cm |

(All measured.) The ranger's walk comes from a library, and its feet wander on the ground; no playback rate can repair
that. The KayKit knight has short legs and no sprint, so he stays slow; the three paces are then moved apart by rule
(jog at most 72 % of sprint, walk at most 45 % of jog).

**Animation runs per drawn picture, physics per tick.** Godot can smooth the movement of a body between two ticks, but
not its bones. If the animation ran with the physics, legs would move at 60 steps per second on a body that glides at
120. So the tree is set to `ANIMATION_CALLBACK_MODE_PROCESS_MANUAL` and advanced by hand in every frame. The clock of
the attack stays with the physics, so that a hit always comes at the same tick.

**Three traps in the graph** (read in the source, then avoided)

- A second change of state during a running fade drops the oldest pose at once. Harmless changes wait; a jump or
  landing cuts in anyway.
- A one-shot fired again while it fades out starts from nothing. We use two slots in turn.
- Switching models means building all this again. In round 1 that stopped the game for 150 to 210 ms.

**Changing the warrior without a stall.** The others are now prepared from one second after the start. Engine threads
read the files, the main thread fetches vertices and pictures in small portions, and a worker thread builds and
measures. A prepared change takes 0.5 ms (middle value) and at worst 0.8 ms on a quiet machine; unprepared it took 211
to 279 ms, at worst 774 (all measured without drawing). The price is memory: about 230 MB of textures if all five stay
loaded (calculated). While it prepares, single frames of 20 to 33 ms occurred here; whether a Mac shows them is not
verified.

Two traps on the way, both invisible to tests without a window:

- **The drawn game froze for good.** The worker thread asked the rendering server for the vertices of a mesh
  (`Mesh.surface_get_arrays()`). The main thread must answer that, and it was itself waiting for a worker to compile a
  shader. Now only the main thread asks, and our code reports an error when a worker tries, so tests without a
  window catch it.
- **Every `load()` on a worker thread left an object behind.** `ResourceLoader.load_threaded_request()` did not.

**The swing trail** is a ribbon through the last places of the blade, rebuilt for every picture and curved between
them. From the side it is a broad arc. From behind, where the player's camera is, the blade moves almost in the line
of sight, and the ribbon is seen edge-on, as a thin line (seen). So the trail got a second part: a band along the path
of the blade's tip that the shader turns towards the camera. Its core is brighter than a dark forest and its rim darker
than a bright sky, so that one of the two always stands out. At the start of a cut the tip moves almost towards the
camera, and the band stood on the blade like a small flag (seen). Now pieces that point at the camera stay narrow until
the tip has travelled 0.9 m. Narrowing them during the whole cut looked cleaner still, but it hid the KayKit knight's
second swing, which our tests forbid. The picture shows
[six moments of a swing](screenshots/attack.jpg), also [over the shoulder](screenshots/attack_shoulder.jpg). What the
trail cannot do is shine through a body: the KayKit knight hides his own swing.

### 3.3 The body: physics and control

The physics engine is Jolt, set with `physics/3d/physics_engine="Jolt Physics"`. The player is a `CharacterBody3D`: a
capsule that is told where to go and slides along what it touches. The rest is ours
([`player.gd`](../scripts/player/player.gd)):

| Need | Why the engine's part is not enough | What we built (measured in the arena) |
|---|---|---|
| Steps | Our capsule (0.6 m wide) stops at a step of 15 cm as at a wall, and leaves the ground when going down one of 30 cm | Our own step up and step down, up to 33 cm. On both test stairs the body never counted as airborne |
| Smooth steps | A step happens within one tick, and the picture jumps | The drawn body catches up. Largest visible move 13 cm in a tick |
| Slopes | - | The engine's own limit, 42 degrees. 20 degrees up and down without losing the ground; 50 is refused |
| Jump timing | Players press a little too late or too early | 0.12 s of grace after leaving a ledge ("coyote time") and before landing |
| Jump height | - | Held 1.20 m, tapped 0.63 m |
| Narrow places | A body wedged between two steep things is "in the air" for ever: no walking, no jump | After 0.2 s without movement it counts as standing |
| Water | There is no such thing for the engine | Slower with depth. The edge of the deep (0.40 m) acts as a wall one slides along; anyone already in the deep can always leave |
| Tree trunks | Sliding along a round trunk ends at 0 m/s when one hits it head-on | The player looks 0.1 s ahead and steers to the nearer side. Wide walls still stop him |

**The river rule.** In round 1 one could jump from the bank into deep water and wade across. An invisible wall over the
river would stop a jump in mid-air. Instead a jump towards deep water is braked evenly over its whole length, so that it
looks like a short jump and lands on the near side. Solid things above the water, such as the bridge and boulders, are
free. In 108 tries at 12 places (running, one jump, hopping) nobody got across, and the ground under the body was never
deeper than 0.40 m. Ford and bridge work both ways: the bridge is 15.5 m in 4.2 s with dry feet, the ford 17.5 m in 5.0
s through 0.22 m of water (measured). In the worst corners the braking is hard and could feel abrupt (not verified).

**Movement between ticks.** With `physics/common/physics_interpolation=true` the engine draws bodies between their
last two positions. The rules are short, and breaking any of them gives a stutter that no still picture shows:

- move bodies only in `_physics_process`;
- ask `get_global_transform_interpolated()` for the drawn position, not `global_transform`;
- after a teleport call `reset_physics_interpolation()`.

This can be tested without a screen: with two frames per tick the drawn body and the camera advance by 0.0583 m in
every frame at a jog; the raw body by 0, then 0.1167 (measured).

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
  gaps between grass and does not fade over it. A second, larger tiling hides the repetition in the distance.
- **Steep faces are textured from the side,** or the picture smears down the slope. A hard change at 52 degrees left
  smears on the rock behind the ford. Now the two directions are mixed between 38 and 52 degrees, and the smears are
  gone (seen). Some ripples remain at the foot of that rock. They are in the height file itself: a wall of almost
  80 degrees that runs diagonally over a half-metre grid comes out as steps (measured).
- **Two levels of the ground need the same switching distance, without a margin.** Each piece of ground has a fine and a
  coarse mesh. A margin of 2 m on both (`visibility_range_begin_margin`, `visibility_range_end_margin`) was meant to
  stop flicker. But a piece that is first seen inside the margin counts as "not yet visible" for both meshes. So there
  were holes in the ground until the camera left that zone, with trees standing over nothing. All tests passed; one saw
  it at the edge of the picture of a jogging knight. A test now checks the settings.

### 3.5 Eleven thousand plants

The map places 11,827 things: 856 trees, 290 rocks, 290 bushes, 20 other objects, and 10,371 tufts of grass, ferns,
flowers and reeds.

**The first way** was the one the engine offers. A `MultiMesh` draws one model many times with one draw call. We made
one for each model, each level of detail and each cell of 25 m (12.5 m for ground cover), because Godot skips cells
that are out of sight. It worked and was tested, but the batches multiply: 20 models, their levels of detail, 64 or 256
cells, and every batch that casts a shadow again for each shadow cascade. That made 1,124 batches.

**The second way** merges. All plants, rocks and objects of one cell become one mesh with one material, whatever their
kind. Every corner of the mesh carries its plant's root, kind and random number (`CUSTOM0`), so the vertex shader can
still sway, bend, thin out and exchange each plant by itself. That makes 437 batches. The table is for the most
expensive of six viewpoints, picture and shadows together, forest only, without warrior and posts (measured on the final
forest):

| Quality | Draw calls before | After | Triangles before | After |
|---|---|---|---|---|
| Low | 705 | 231 | 1,317,000 | 579,000 |
| Medium (default) | 1,064 | 303 | 2,338,000 | 861,000 |
| High | 1,346 | 460 | 3,338,000 | 1,516,000 |

What each measure does, on Medium:

| Measure | Effect |
|---|---|
| Far trees are part of the merged piece they stand in | One draw call for oaks, pines and birches together |
| Detailed trees are one list per model, refilled with those that are near and in view | 10 draw calls for all of them |
| Only the simple version of a tree casts a shadow (about 450 triangles, not 3,000 to 4,600) | Tree shadows: 130,000 triangles, before 704,000 |
| A third, rougher version of each tree beyond 75 m, made when the game loads | About 100,000 triangles less in open views |
| Two shadow cascades over 65 m, not four over 80 m | Everything is drawn into fewer shadow pictures |
| Ground cover never casts shadows; presets thin it out in the shader | 33 draw calls, before 170 |
| Ground at half resolution beyond 50 m; a piece casts a shadow only if a side faces away from the sun | Ground shadow draws from 60 to 7 |

Tried and rejected: cells of 12.5 m for trees (100 more draw calls for 5 % fewer triangles), and smoother leaf edges
through `ALPHA_ANTIALIASING_EDGE` (draws every leaf twice and came no closer to a picture with four times the pixels).

**The engine's triangle count was wrong.** For a `MultiMesh` whose mesh has the detail levels that Godot makes at
import, Godot 4.8 adds the triangles of one copy and not of all (read, then measured). Our round-1 numbers were 2.2 to
2.4 times too low, and so were the goals we derived from them: 350,000, 650,000 and 1,000,000 triangles. All goals for
draw calls are met by the forest alone; those for triangles are not, and were dropped. Getting there would need simple
trees closer than 25 m, which one would see. The frame rate on the Mac decides whether more is needed. For a true count,
build the mesh again without such levels (`ArrayMesh.add_surface_from_arrays`).

For comparison: demo 03 draws the same forest in the browser with one batch per model for the whole map, refilled when
the visible plants change, and one shadow picture. It stays below 100 draw calls on every quality level, with about
one million triangles on its highest (its own measurement at its start point; the viewpoint differs, and [its
document](../../03-forest-fps/docs/research-engine.md) has the current numbers). So the engine does not decide the
number of draw calls; the grouping does. Ours is three times theirs mainly because we draw two to four shadow pictures
and keep the map in cells so that hidden parts are skipped.

**Details that cost us time**

- The distance limit of a batch is measured to the *centre of its box*. All levels of detail of one cell must share the
  same box (`custom_aabb`), or two levels show at once, or none (read, then tested).
- Godot's own automatic level of detail has to be switched off for leaf cards.
- One material shared by several models in a file is one object after import. A setting made for the fern then also
  applies to the grass.
- The smaller copies of a leaf texture lose thin leaves. They are rebuilt so that the visible share stays the same
  (`Image.generate_mipmaps` with its alpha options).
- Plants make room in the direction from the player to the plant's *root*. Computed for each corner by itself, a
  flower beside the player was stretched to several times its size (seen).
- Leaves closer than 1.2 m to the camera dissolve in a pattern of dots, so that a camera inside a tree crown sees out.

**Leaves lit from both sides.** The models' normals (the directions that decide the light) point out of the tree crown
on both sides of each leaf card. Godot turns them round on the back side, and the pine becomes nearly black (seen).
One line in the shader undoes it: `NORMAL = FRONT_FACING ? NORMAL : -NORMAL;`

**Wind, the player and the sword** move plants in the vertex shader, which places each corner of a model. Global
shader parameters (`[shader_globals]` in `project.godot`) tell all plants the time, the wind, the place of the
player's feet and the last two swings. Nothing is computed per plant on the processor. The clock is our own and not
the shader's `TIME`, because `TIME` stands still when nothing is drawn, and pictures would not repeat.

### 3.6 Water, sky and light

- **Water depth comes from the height data,** stored in a small texture, not from what is drawn behind the surface.
  Colour, foam at the shore and calm shallows all follow from it.
- **Tint the river bed, not the surface.** Our first water looked like a swimming pool (seen). Now the *ground* shader
  darkens what lies under water, red first, and the surface stays nearly clear in the shallows.
- **The sky does most of the lighting.** It lights the shadows and is what metal reflects (`ambient_light_source` and
  `reflected_light_source` set to the sky).
- **Steel shows its surroundings.** Under a strongly blue sky it turns blue; without anything to reflect it turns
  black (seen). The cure is in the sky and the lights, never in the steel's texture. Test balls of polished and rough
  steel showed sky and sun correctly from the first picture on, in the open and in shade, so the sky was not at fault.
- **A light for the warrior only.** The camera carries a weak, warm light without shadows (0.4 against the sun's 1.9).
  It reaches only render layer 2, where the warrior's meshes are. Compared pixel by pixel, nothing outside his outline
  changes (measured). Of 0, 0.3, 0.5 and 0.8, the middle two looked natural and 0.8 flat (seen).
- **Fog needs its formula written down.** The same density gives 10 % haze at 50 m with one common formula and 28 %
  with another (calculated in demo 03). The map file said only "exponential". Now both demos use
  `1 - e^(-0.0065 x metres)`: 23 % at 40 m, 48 % at 100 m (`FOG_MODE_EXPONENTIAL` in Godot).
- **The same formula is not the same look.** With equal fog our distant trees still looked more washed out than those of
  demo 03, because tone map and sky light differ. We left the shared density alone and dimmed the fog's colour
  (`fog_light_energy` 0.6). At the same viewpoint distant trees are still greyer than in demo 03 (seen): the darkest
  parts of the far forest have brightness 77 of 255 here and 46 there. Dimming from 0.7 to 0.6 gained only 5 of them.
  The rest probably comes from the tone map (not verified).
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
  changes by at most 2 degrees per second from one frame to the next (measured), so there is no jerk in the data.
- **The first click only captures the pointer** and must not swing the sword. Godot asks the last node of the scene
  first about a click, so the camera stands after the player in the scene.
- **On a Mac, Ctrl+click is a right click** (read in the engine source). The game accepts it as a swing.
- **A second view over the shoulder** (key V) puts the warrior 0.35 m to the left of the middle, so that the sword and
  the thing he fights are both in view. Near a wall the shift shrinks by itself.
- **With a wall right behind,** the camera rises, looks down a little, and the warrior becomes 65 % see-through. Godot's
  `transparency` property is no use here: legs and visor shine through skirt and helmet, because the parts of one
  model are not sorted. A pattern of dots keeps the depth right (`distance_fade_mode` set to pixel dither, driven by
  script).

In 9,120 test frames for each view, at 19 places, the camera was never inside anything (measured).

## 4. Authoring Godot as text, part two

These points add to [section 4 of demo 01's
document](../../01-solar-system/docs/research-engine.md#4-authoring-godot-as-text).

- **Tiny scene files are enough, also for a larger game.** The main scene has five nodes and no settings. Ground,
  plants, materials, colliders, the animation graph and the display are built when the game starts. For the forest that
  takes 3 to 4 s on our busy machine without drawing (measured).
- **Named classes need an import run.** After adding a script with `class_name`, run `--import`, or other scripts
  report it as "not declared". Several workers in one project take turns with it through a lock file.
- **A file whose import failed once stays broken,** even after the file is repaired, until its `.import` file is
  deleted. A half-copied model that another agent's import happens to see is enough. Copy under a temporary name, then
  rename.
- **File names decide what runs.** `run_checks.sh` starts every `tests/test_*.gd`. Helpers must be named differently.
- **One test project can borrow another.** To test with the real forest before it was delivered, we made a folder with
  links to the live code and its own copy of the forest. Godot follows the links. Two limits: its import also rewrites
  `.import` files behind the links, and a long picture run breaks when somebody edits the code meanwhile. For those,
  copy the project.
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
| The game freezes for good, only when it is drawn | A worker thread asks the rendering server, which waits for the main thread | Fetch such data on the main thread | Drawn run |
| A white blot with a black dot in the sword's trail | `pow()` of a number just below 0 is not a number, and glow spreads that one pixel | Clamp before `pow`, `sqrt`, `log` | Pictures |
| Legs show through the skirt when the warrior fades | `transparency` does not sort the parts of a model | Dither pattern | Pictures |
| "Undrawn" waiting is as slow as drawing | A mesh uploaded while the render loop is off costs a whole frame's time (404 instead of 5 ms) | Skip the trail, or keep the wait short | Timing |
| A camera placed by a test shows the old view | Physics interpolation moves it there slowly | `reset_physics_interpolation()` | Pictures |
| Physics times that never change | `Performance.TIME_PHYSICS_PROCESS` is refreshed once per second | Read the clock around the call | Measuring |
| A text box 3,559 pixels high | An `autowrap` label before its first layout | Break the lines in code | Test |
| A sword in the list of warriors | It lies in the same folder | Skip models without clips | Test |
| More than half of the draw calls come from ten props | Each prop is 20 small meshes, drawn again for depth and shadows | Join the parts; let equal props share one mesh | Counting at the start point |
| A comparison picture shows the next setting, not the one named in its file | Our `capture()` waits for the next drawn frame; called without `await`, the script had already changed the setting | `await` every capture | A picture with posts that had just been hidden |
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
  long. In the final forest it covered 848 m (measured, after
  the river spot in the table below was repaired).
- **Strips and contact sheets.** Several moments side by side show pose, trail and framing at a glance. The
  tour of the six figures makes 1,026 pictures.
- **Not drawing while waiting.** `RenderingServer.render_loop_enabled = false` lets the game run on without pictures.
  This was the largest saving of time in two of the three reports of round 1.
- **Planted faults.** Broken files, missing bones, a shader error, a camera on the wrong position, no water barrier:
  each was noticed by at least one check.

**Tests and pictures again caught different things**

| Caught by numbers, invisible in pictures | Caught by pictures, passed by all tests |
|---|---|
| A river spot with only 1 way out in 8. All planned water tests had passed; random play found it | The swing trail is a thin line from behind |
| The "jog" that runs at 5.8 m/s | The freeze described in section 3.2, and the white blot of the trail |
| A triangle count that is too low | The debug panel covered the controls list, because the test level reported fewer facts than the forest |
| Drawn and solid ground up to 28 cm apart | Smears on steep rock; a hole in the distant ground |
| A label of 3,559 pixels | Water like a swimming pool; stripes in the shadows |
| Feet sliding between two gaits | Black back sides of leaves |

The debug panel holds a general lesson: **friendly test data hides faults.** The arena now reports more lines than the
forest.

**What it costs.** Under load a picture takes up to a minute or more. The final run of all four picture tours took under
16 minutes on a quiet machine, all tests included, and well over half an hour on a busy one. Every worker named waiting
for pictures as a main use of time.

**What only a Mac can answer:** speed, smoothness, Metal, Retina text, the trackpad, and whether any of it is fun.

### Manual test on the Mac

Note "too fast", "too slow" or "fine", or yes or no.

1. Start the game. Is the text readable, and does a click hide the pointer without swinging the sword?
2. Move one finger on the trackpad, or the mouse. Is the turning speed right? Try `[` and `]`; which number feels right?
3. Hold W. Does the warrior start and stop briskly, without sliding feet?
4. Hold W, add Shift, let go of it, then press X. Are sprint (5.9), jog (3.5) and walk (1.4 m/s) the right speeds? Is X
   easy to reach?
5. While running, switch from W to S. Is the turn-around natural or sluggish?
6. Tap Space, then hold it. Are the two heights clearly different, and does the fall feel heavy enough?
7. Press V twice. Which view do you prefer for walking, and which for fighting?
8. Walk up to a post and click. Does the hit feel like a hit (short stop, small shake)? Too much, too little?
9. Click twice quickly. Does the second cut follow smoothly from the first? Press T and repeat: which style do you
   prefer?
10. Run through the trees for a minute without touching the trackpad. Is the camera's own turning pleasant? Do you slip
    past trunks, or stick to them?
11. Stand with your back to a big rock or trunk and turn round. Is it clear where you are while the warrior is drawn
    see-through?
12. Two-finger scroll and pinch. Is zooming too fast, too slow or fine?
13. Run into the deep river, jump at it, wade through the ford in the east, cross the bridge and jump off it. Did you
    ever get stuck?
14. Press C through all warriors. Can you read who made each one before the text goes? Does each run without sliding
    feet?
15. Press Esc, click again, then Cmd+Tab away and back. Is the pointer free when it should be? Press I and send a
    screenshot.

For the frame rate: start point, full screen, wait ten seconds, note "FPS" and "slowest" under I. Repeat with Low and
High (key G). Does the first minute stutter, and does it still at the second start?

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
Check the counter itself on a scene you can count by hand: ours was wrong for copied meshes (section 3.5).

At the start point on Medium the whole game makes 295 draw calls with 1,003,000 triangles (measured; key I shows the
same numbers): the forest 275, the warrior 6, the ten training posts 14.

**Count where the player starts.** Until the last day that number was 661, and **the ten posts needed 380 of it**. Each
post was 20 small meshes (post, cross arm, twelve coils of rope, five wedges), and each was drawn again for the
shadows. All earlier counts were of the forest alone, or taken looking away from the posts, so the most
expensive thing in the first picture was a prop that nobody had thought of as a cost. The repair was small: the parts
of a post are joined into two meshes with one material (what rocks, and the wedges in the ground), every corner keeps
its place inside its old part for the wood grain (`CUSTOM0`), and all posts share these two meshes, so the engine
draws equal posts in one call. The picture did not change (seen, old and new side by side). The triangles did not
change either: the posts are 93,000 of the million, mostly rope.

**What the quality levels change.** The values are one table in
[`render_quality.gd`](../scripts/world/render_quality.gd).

| | Low | Medium | High |
|---|---|---|---|
| Shadows reach, in cascades | 40 m, 2 | 65 m, 2 | 100 m, 4 |
| Width of the shadow picture | 2,048 | 4,096 | 8,192 |
| Soft darkening in corners (SSAO) | off | on | on |
| Edge smoothing, samples per pixel | 2 | 4 | 4 |
| Largest size the scene is computed in | 1.3 megapixels | 2.6 | 6.0 |
| Share of the ground cover, factor on its distance | 45 %, 0.7 | 80 %, 1.0 | 100 %, 1.3 |
| Factor on the distance of detailed trees | 0.75 | 1.0 | 1.4 |
| Roughest trees from | 45 m | 75 m | 110 m |
| Ground at half resolution from | 35 m | 50 m | 75 m |
| Small rocks cast shadows | no | yes | yes |

The picture is never computed in less than half of the window's width and height. [All three side by
side](screenshots/quality_presets.jpg).

## 8. Next time

In order of expected gain.

1. **Send an early version to the Mac.** This was also the first lesson of demo 01, and we again worked without it.
   Feel and frame rate are the largest open risks, and both would have steered the work.
2. **Set a budget for draw calls before writing the level loader,** and count by hand once. The loader was correct and
   tested before anyone asked how many orders it sends, and one worker's second round went into rebuilding it. Its
   goals then came from a counter that was wrong.
3. **Measure the first real asset before fixing rules about it.** The first clips existed when the contract was handed
   out. Measuring them would have shown that the "jog" is a run, before the player's speed was tied to it.
4. **Take the first pictures from the player's camera,** and run every change that uses threads once with a window. The
   side view flattered the swing, and headless tests passed a game that froze.
5. **Keep the stand-ins with known truth.** The wooden figure showed that our first way of measuring speed was
   3 to 5 % off.
6. **Give every level a random run** as part of the normal checks. Ours are still scripts one has to remember, although
   each takes less than a minute.
7. **Let one shared file name formulas, not adjectives:** which fog, which diagonal, which point of the
   sword (two of our documents said "grip" and "guard" for the same one). And make paces, sizes and colours targets that
   each side fits its material to, not values read from whatever file arrives.
8. **Agree on names for scripts and processes when agents share a machine.** A worker stopped other teams' jobs by a
   common script name. Now jobs are stopped by number only.

### Godot for an agent team: what was easy, what was hard

Demo 03 built a first-person game in the same forest with Three.js in the browser, so the two can be compared;
[its document](../../03-forest-fps/docs/research-engine.md#8-web-against-godot-for-agents) has a table from its side. From ours (judged,
from the reports of eight workers):

**Easy, or given by the engine**

- The whole animation system (state machine, blend spaces, bone filters) can be used from code and tested without a
  window. In the browser that logic would have been ours to write.
- Physics, shadow cascades, sky light, fog, tone map, edge smoothing and soft corner shadows are settings.
- One program runs the game, the tests and the export. A Mac app is built from Linux (by another team; see
  [Try the three demos on your Mac](../../../docs/run-on-mac.md)).

**Hard**

- **The engine changes files on import and does not say so**: clips resampled and thinned, 16-bit heights read as
  8-bit, hidden pixels recoloured (sections 3.1 and 3.4). Every one was found by measuring, none by an error message.
- **Project state outside the text files.** A new named class needs an import run before other scripts can see it; a
  failed import stays failed until a hidden file is deleted; several agents in one project need a lock around the
  import.
- **Behaviour that is explained only in the engine's source**: what a shape cast ignores, how a one-shot restarts, when a
  bone attachment moves, to which point a visibility range is measured. The reference on disk has no descriptions.
- **Two engine facilities were wrong or dangerous in our use**: the triangle counter (section 3.5), and reading
  mesh data from a worker thread, which froze the drawn game while all tests passed (section 3.2).
- **A character controller is not included.** Steps, ledges, jump timing, water and trunks took about as much code as
  the level loader.
- **Without a graphics card every picture costs minutes**, and pictures were what found the faults that tests missed.
  This is true for any engine here, but Godot's software path was slow enough that workers named waiting as half
  of their time.

The same forest costs us about 300 draw calls and demo 03 fewer than 100; that is a difference of grouping and
shadows, not of engines (section 3.5). The tests are not comparable by count: our 3,418 are single checks in 15
scripts, most of them inside the running game without a window; demo 03 has 434 unit tests and 51 tests in a real
browser. Neither game has run on a Mac, so neither engine has shown its speed.

**For the engine choice:** what [demo 01's questions](../../01-solar-system/docs/research-engine.md#8-next-time) ask for
also held for a character game. The animation system can be used entirely from code. The price: several surprising
behaviours are explained only in the engine's source.

## 9. Open questions

- How many frames per second do the three quality levels reach on the MacBook, at Retina resolution?
- Are the draw calls or the pixels the limit there? The answer decides what to simplify next.
- Is there a stall at the first swing, the first splash or the first warrior change, when Metal prepares shaders? The
  trail is drawn once invisibly to avoid this; not verified. Do the first seconds stutter while the other warriors are
  prepared?
- Do legs, sword and trail look smooth at 120 pictures per second?
- Do leaves, grass and the distant level-of-detail changes flicker in motion?
- Are 1.4, 3.5 and 5.9 m/s good paces for this map, and does the warrior turn and stop as a player expects?
- Is the centred camera right, or should the shoulder view be the default?
- Is X a good key for walking? We left Ctrl because macOS uses it with the arrows and Space (general knowledge).
- Is about 230 MB of warrior textures acceptable, or should they be imported compressed?
- Would placing the feet on slopes by calculation (inverse kinematics) be worth it? Godot has tools for it; we did not
  try them.
