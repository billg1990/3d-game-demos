# Building a first-person game for the browser with AI agents - findings from demo 03

Question: what is it like for a team of AI agents to build a 3D game with a web engine that consists of code
only, compared with Godot, and what should we do next time?

State on 29 December 2026, 17:00 UTC, after the third round of work and a final pass, with the final forest and
the final rifle.

Engine: Three.js 0.188.0 (its makers count "r188") in headless Chromium, on a Linux container with 4 shared
CPUs and no graphics card. The document has the same order as the [findings from demo
01](../../01-solar-system/docs/research-engine.md) and does not repeat them. [Demo
02](../../02-action-rpg/docs/research-engine.md) draws the same forest in Godot at the same time; section 8
compares the two. Two others cover the art: [how the rifle was
made](../../../docs/research/weapon-pipelines.md) and [how we get models and
textures](../../../docs/research/3d-asset-pipelines.md).

> **Nothing here has run on a Mac or on a real graphics chip, and nobody has heard the sound.** The evidence
> is automated tests, still pictures drawn by software, and measurements of sound files. Every frame time
> below is from software drawing. It can rank costs roughly; it says nothing about the speed on a Mac.

**How to read the evidence.** _Measured_ and _counted_: done for this document or by the manager, on the
finished code of the day. _Reported_: measured by the worker who built the part, not measured again. _Seen_:
judged by an agent from still pictures. _Read_: from source code, not tried. _Judged_: our opinion. _Not
verified_: nobody has checked it.

**Terms** (engine, shader, import, headless, HUD: see demo 01; draw call, level of detail, mipmaps: see demo 02)

- _Library_: code that a program calls. Three.js draws; everything else about a game is left to the program.
- _WebGL 2_: the browser's interface to the graphics chip. _WebGPU_ is its successor.
- _Type_: the declared shape of a piece of data. TypeScript is JavaScript with types, checked before it
  runs.
- _Instancing_: drawing one model many times with one draw call.
- _Environment map_: a small blurred picture of the surroundings that metal reflects.
- _Anisotropic filtering_: extra texture samples that keep the ground sharp at a flat viewing angle.
- _Merge fault_: every worker's part is right by itself, and the whole is not.

## 1. Summary

1. **It works, as far as we can tell without a Mac.** Seven workers built the forest, the rules of the game,
   rifle, displays and sound in two rounds. After a third round and a final pass all 434 unit tests and
   all 51 browser tests pass (measured). The game has two runtime dependencies.
2. **The working loop is the strength of the web.** There is no import step and no engine to install. The
   build takes about one second (measured), and the tests drive the real game inside a real browser.
3. **The amount of code is the price.** Three.js draws triangles; batching plants, levels of detail, shadow
   set-up, the main loop, collisions, input, sound and menus were all written here. Reading and drawing the
   shared forest took about 3,300 lines, against about 2,800 in Godot (counted, section 8).
4. **Grouping decides the draw calls, not the engine.** The same plant list cost about 97 draw calls per
   picture here and 1,064 in demo 02, both on Medium (measured in each project, not under equal conditions).
   Ours is one batch per model for the whole map; theirs was one per model and 25 m cell, and shadows were
   drawn four times. After regrouping, demo 02 needs 303.
5. **Tests did not notice what a player would.** A sight dot that was "centred" but nearly invisible, a
   reload bar that was missing, water that glowed: only opened pictures showed them. In turn, tests found
   faults no picture shows.
6. **A shared file of types let up to four agents write at the same time** with one merge fault in round 2.
   It fixes names and shapes. It does not fix meaning: "fog density" meant two formulas.

**Recommendation** (judged; speed on a Mac is unknown for both)

- **Choose the web stack** when people should be able to open the game through a link, when the game is
  mostly rules, menus and moderate 3D, or when fast automated checks matter most.
- **Choose Godot** when the game needs animated characters that blend movements, objects that push each
  other, many lights, or an app that starts with a double click. Those parts exist there and would have to
  be built or added here.

## 2. What was built and by whom

A small forest with a river, a rifle with a full reload, seven moving steel targets, displays, settings, and
synthesized sound. The [README](../README.md) describes it for players. A manager first tried out the risky
parts of the browser in a throwaway project, then wrote the shared rules, the type file and one brief per
worker.

| Round | Worker         | Result                                                                   | Unit tests, reported                           |
| ----- | -------------- | ------------------------------------------------------------------------ | ---------------------------------------------- |
| 1     | Shell          | Start-up, main loop, input, settings, test hook, picture tool            | 41, and 10 browser tests                       |
| 1     | World          | Map reader, stand-in forest, ground, plants, water, sky, shadows         | 47                                             |
| 1     | Simulation     | Walking, collisions, rifle rules, targets, without any drawing           | 129                                            |
| 2     | Player and HUD | Camera movement, panels, crosshair, ammunition                           | 65 in the folders touched                      |
| 2     | Rifle          | Aiming, clips, flash, casings, bullet marks, targets                     | 175 with the simulation, and 6 browser tests   |
| 2     | Sound          | 36 one-shot sounds, wind, river, birds                                   | 28, and 5 browser tests                        |
| 2     | World tune-up  | A cheap Low level, clearer water, recovery after a lost graphics context | 74 in the folders touched, and 6 browser tests |
| 3     | Four at once   | Benchmark, real rifle, fog and tools, these documents                    | 411 in all, and 49 browser tests               |
| 3     | Final pass     | Larger far targets, a notice before slow changes, sound start, one check | 434 in all, and 51 browser tests               |

| Size of the project, counted on 29 December, 17:00 UTC | Lines  |
| ------------------------------------------------------ | ------ |
| Game code, shader text and styles included             | 20,500 |
| Unit tests and their helpers                           | 6,000  |
| Browser tests                                          | 1,900  |
| Tools in `scripts/`                                    | 3,900  |

On that tree all 434 unit tests and all 51 browser tests passed, in the project folder and in a fresh copy
after `npm ci` (measured). The instructions took about 11,400 words before round 1 and 8,200 more for round 2 (counted).

**What it is made of.** All versions are fixed.

| Package          | Version         | Why                                                                                    |
| ---------------- | --------------- | -------------------------------------------------------------------------------------- |
| `three`          | 0.188.0         | Draws, and loads models. In the game                                                   |
| `fast-png`       | 8.0.0           | Reads the exact bytes of a PNG; the browser's own way may change them. In the game     |
| TypeScript       | 6.0.3           | Types. The newest was 7.1.2, but the checker's plugin accepted only versions below 6.1 |
| Vite             | 8.4.6           | Development server and build                                                           |
| Vitest           | 5.1.2           | Unit tests without a browser                                                           |
| Playwright       | 1.63.0          | Drives Chromium. It must match the installed browser exactly                           |
| ESLint, Prettier | 10.17.0, 3.10.3 | Find mistakes; format                                                                  |

**Deliberately not used**

- _A physics library._ The map's obstacles are only cylinders, boxes and a height grid. Hand-written code
  gives the same result every time and runs in tests without a browser. Its worker's verdict: still right
  for this game, but it tips as soon as there are moving platforms, pushable objects or free-form shapes.
  Headroom and corners were already the most delicate part ([`player.ts`](../src/sim/player.ts), about 730
  lines).
- _A user interface framework._ The panels are plain HTML and CSS, about 800 lines of code.
- _WebGPU._ Headless Chromium offered no WebGPU device here (measured), so it could not have been tested.

## 3. How several agents worked on one code base

| Means               | What it does                                                                                                              | Where                                                       |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| Type file           | Every type the parts share, with units and directions in comments. No running code                                        | [`contracts.ts`](../src/core/contracts.ts), about 930 lines |
| Event bus           | Parts report what happened ("shot", "footstep"). Sound and HUD only listen                                                | [`events.ts`](../src/core/events.ts)                        |
| One folder per part | Each worker owns folders. World, player, rifle, sound and HUD do not import each other; they share the rules in `src/sim` | `src/*`                                                     |
| Stand-ins           | Box rifle, generated forest, silent sound: the game ran before the parts existed                                          | -                                                           |
| Test hook           | With `?test=1` a script can press keys, step time, place the player and read the state                                    | [`testHook.ts`](../src/app/testHook.ts)                     |

**What it bought.** The first real picture came about 7 minutes after the shell worker's first file
(reported), because level and simulation already existed as stubs with final names. The three parts of round
1 fitted with no change to their interfaces. The detailed rifle replaced the grey box without a change in
the code.

**Where it leaked**

- **The type check of one's own files is not enough.** A test imported a type from the shared file that
  really lives in another worker's folder. Each worker saw his own files pass; the whole project failed.
  Somebody has to check the whole after every round.
- **Half-written files break the neighbours.** Workers waited and tried again, or built their own files over
  a copy of the others'.
- **Everyone built into the same output folder** and overwrote each other's game. Now each worker has a
  folder and a port with his number.
- **Who may change the contract?** The rule that worked: anyone may add, marked with the brief's number;
  only the manager may rename or remove. By round 3 it had 24 such marks (counted).
- **Types do not carry meaning.** `fog.density` was a number in both programs. Three.js squares it and Godot
  does not, so the same forest had 10 % haze at 50 m in one and 28 % in the other (calculated). The map now
  means the plain formula, and the game replaces two lines of Three.js's shader text
  ([`fog.ts`](../src/world/fog.ts)).
- **A test hook must refuse what it does not know.** It silently accepted the key name `aim`, although the
  action is called `ads`. Pictures simply showed nothing happening, twice. It now answers with the list of
  valid names.

## 4. Authoring a game as a web page

Everything is text, and there is no second form of it: no scene file, no import cache, no generated ids. The
browser reads the same `.glb` model and `.jpg` files that the art teams wrote.

**What Three.js does not do, and we wrote**

| Need                                             | In Godot                                                                              | Here                                                                                                           |
| ------------------------------------------------ | ------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Many plants                                      | Batches that the engine skips when out of view (demo 02 still wrote its own grouping) | Own culling, own levels of detail, one batch per model                                                         |
| Order of drawing                                 | The engine decides                                                                    | It sorts by material first, so the ground was painted and then covered by plants. One number fixed it          |
| Shadows                                          | Cascades and softness as settings                                                     | One shadow map; following the player, fading at its edge and casters out of view are our code                  |
| Fog                                              | A setting                                                                             | A setting, but another formula, mixed in after tone mapping, so the sky must skip tone mapping or a line shows |
| Metal                                            | Reflects the scene's sky                                                              | Build an environment map from the sky, and again after a lost graphics context                                 |
| Main loop, pause, input, quality levels, loading | Ready, or partly                                                                      | All written here                                                                                               |
| Walking and collisions                           | A body that slides along walls                                                        | All written here; demo 02 also had to add steps, jump timing and water                                         |

**What is easier than in Godot**

- **No import step.** Demo 02 has a table of six ways in which the import changes or drops parts of a clip.
  Here the file is what you get.
- **Raw numbers stay raw.** The height file is 401 x 401 numbers of 16 bits, read in a few lines.
- **HTML for displays.** Text is sharp at any screen scale, sliders and buttons exist, and a test can ask
  whether two boxes overlap.
- **One bundle to hand over.** The built game is a folder of static files: 939 kB of code (270 kB
  compressed), 10.7 MB of forest and 4.8 MB of rifle (measured). Source maps would add 4.6 MB; they are left out
  unless asked for.

**Names in the model file are the contract with the art team.** The game looks for `muzzle`, `eject`, `aim`
and `magazine` in the rifle, and for clips called `fire` or `reload`. Times such as "the magazine clicks in"
stand in a small text file beside the model. When the team shortened the reload from 2.4 to 2.2 seconds, the
picture tour, which reads the same file, still caught the magazine on its way in, without a change
(measured).

**The clock of the game drives the clips,** not the other way round: `AnimationAction.time` is set from the
simulated time. A sound or a bullet can then never drift away from the picture. Each reload event came 0 to
1 step (17 ms) after the clip reached it, never before (reported).

**One shape, two surfaces.** The drawn ground consists of triangles; the rules use a smooth surface through
the same points. Where people can walk the two differ by up to 15 cm on the steepest squares, and by more
than 2 cm in about 1 % of the squares (calculated from the map for this document). Nobody has seen a foot or
a bullet mark float because of it. Demo 02 avoids the question by letting both use the same triangles.

## 5. Pitfalls

**Three.js r188**

| Symptom                                                        | Cause                                                                                                                | Fix                                                                                              |
| -------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Hitch at the first shot: 5 new shader programs, on Medium only | `renderer.compile()` was given an object that was already in the scene and holds a light, so the light counted twice | Compile first, then add. Compare `renderer.info.programs.length` before and after the first shot |
| Draw-call count too low with two passes                        | `renderer.info` starts again with every `render()`                                                                   | `info.autoReset = false`, reset by hand                                                          |
| Dots in soft shadow edges                                      | `PCFSoftShadowMap` is gone; its replacement turns its samples by noise                                               | Fix the angle in the shader text                                                                 |
| A shader patch does nothing                                    | The published package has comments and blank lines removed, so a copied multi-line text is not found                 | Search for single lines and throw an error when one is missing                                   |
| Metal is 15 % darker after the graphics context was lost       | Three.js restores models and textures, not a generated environment map                                               | Rebuild it on `webglcontextrestored`, with a test that measures brightness                       |
| Leaves dark on one side                                        | The normal is turned round on back faces                                                                             | Skip that line for leaves. The same trap as in Godot                                             |
| An effect is not drawn, without any error                      | A flat shape written in shader code faces away                                                                       | Look at every effect in a picture, or draw both sides                                            |
| Lit sprites lose their soft edge                               | `AdditiveBlending` multiplies by transparency again                                                                  | Put the shape into colour or transparency, not both                                              |
| Ground as slow on Low as on High                               | Shorter distances do not make the ground's shader cheaper                                                            | Low needs other materials, not only smaller numbers                                              |

**Browser and tests**

| Symptom                                                     | Cause                                                                                                                                                                                                     | Fix                                     |
| ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| Turning the view cannot be tested with the mouse            | With a captured pointer, Playwright's mouse sends jumps of +650 and -650                                                                                                                                  | Send artificial `mousemove` events      |
| Esc does not pause in a test                                | Releasing the pointer belongs to the browser, not the page                                                                                                                                                | Call `document.exitPointerLock()`       |
| "The picture is not empty" passes over a black world        | A screenshot of the canvas includes the HTML on top                                                                                                                                                       | Hide the panels first                   |
| Tests time out while the game runs                          | Each frame takes seconds, and every question waits for a frame                                                                                                                                            | Stop the loop and step the game in code |
| Large flat polygons at round coordinates                    | A corner lies exactly in the camera's plane; likely a fault of the software renderer, not confirmed                                                                                                       | Move the camera by 1 cm                 |
| Dragging a slider and letting go beside it resumes the game | The browser reports a click on the common background                                                                                                                                                      | Remember where the press began          |
| `dist/index.html` stays empty when double-clicked           | Browsers block modules and `fetch` from plain files                                                                                                                                                       | Serve the folder                        |
| The flash is missing in some test pictures                  | `(n - 1) x 1/60 + 1/60` can be a hair larger than `n x 1/60`, so the flash "has not begun". About 1 shot in 15 (calculated, and seen). In play, pictures fall between two steps, so it should hardly show | Compare times with a small tolerance    |

**Packages and shared machines**

| Symptom                                  | Cause                                              | Fix                                   |
| ---------------------------------------- | -------------------------------------------------- | ------------------------------------- |
| The newest TypeScript breaks the checks  | Its plugins lag behind                             | Fix versions; do not install "latest" |
| Playwright finds no browser              | Its version and the installed browser do not match | Use the matching version, here 1.63.0 |
| The same frame takes 4.98 s, then 4.08 s | Other agents use the processor                     | Compare only runs made back to back   |
| A waiting command never ends             | `pgrep -f name` finds the command itself           | Wait for a file or a process number   |

## 6. Testing without eyes, hands or ears

**The loop.** Rules are tested as plain functions, without a browser. Browser tests start the built game in
Chromium, which draws in software. A script steps the game ("60 steps forward, hold fire, 6 steps") and
draws only the frames somebody will look at. The same tool takes pictures at named places, and an agent
opens them.

**Who caught what**

| Caught by tests or numbers, not by pictures            | Caught by pictures, passed by all tests                                                                     |
| ------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| The player hung motionless on a 60 degree slope        | The red dot: centred within a pixel, but 4 soft pixels wide and nearly invisible (now 8, with a clean edge) |
| The gong swung past 108 degrees under automatic fire   | The reload bar missing after a long jump in time; tests had only taken small steps                          |
| Five shader programs built at the first shot           | Fir branches flat as cardboard; stair-stepped grass; glowing water; black leaves in shade                   |
| Broken numbers in a generated model (a format checker) | The hit marker and the crosshair merged into a star                                                         |
| 15 % darker metal after a lost graphics context        | Controls cut off in a small window                                                                          |
|                                                        | Water ring and bullet streak not drawn at all                                                               |
|                                                        | Bullet streaks too faint, seen from behind the rifle                                                        |

Two more came from neither. Comparing with real life showed 5.7 footfalls per second, about twice a
runner's; 130 unit tests had accepted it. And switching parts off one by one showed that the ground took
about 90 % of a frame.

**Practices worth keeping**

- **A scripted walker.** It follows all five trails of any new map, the bridge included, and tests level and
  rules together. It took a few minutes to write (reported).
- **Curves instead of motion.** The camera's movement over walking, sprinting, jumping and landing, drawn as
  lines, shows jerks and wrong signs. It does not show whether it feels good.
- **A picture tour as recipes.** [`tour.mjs`](../scripts/tour.mjs) remakes every picture in these documents.
  A recipe says "stand 5 m in front of a gong, fire twice", not coordinates, and fails when that does not
  happen. The first version of the wading recipe photographed dry land on another map without complaint.
- **Measure visibility by drawing.** A free line to a target says nothing about leaves and grass, which are
  not solid. A tool now counts the pixels of each target that survive in the picture. It showed that only 2
  of 7 targets were clear from the start, so the map team opened lanes. Then 4 were uncovered, but the gongs
  at 38 and 57 m were only 44 and 19 pixels in size. The game now hangs larger steel farther out, with slightly
  self-lit paint: 62 pixels or more each, and 5 of 7 clear (measured).
- **Rebuild what you doubt, and see the test fail.** The world worker removed the environment map's repair
  in a scratch copy, and the test failed as it should (reported).

**Sound without ears.** Agents cannot record or hear, so all sound is computed: noise and tones, shaped by
code.

1. The game's own sound code runs faster than real time into a file (`OfflineAudioContext`), without a game
   or a click.
2. A table gives each sound's loudness as an ear weighs it (the BS.1770 standard, in windows of 50 ms), its
   peak, length and brightness.
3. A picture of frequencies over time (a spectrogram) shows the kind of sound: a click, a ring, a hiss.

_What this decides_ (reported): balance and faults. Automatic fire stays within 1.8 dB from shot 6 to 30;
the loudest peak stays 5 dB below the limit; footsteps are 12 to 19 dB quieter than a shot; no clicks at the
end of a sound. _What it cannot decide:_ whether a shot sounds like a rifle or a drum. The sound worker
expects the steel targets, clicks and casings to convince, and wind, birds, cloth and steps on wood or rock
not to.

_Test the instrument first._ `ffmpeg`'s spectrogram draws wrong frequencies when its zoom option `stop=` is
used: a pure 100 Hz tone appeared near 250 and 450 Hz. One round of tuning was wasted on wrong pictures.
Also, Chrome's compressor makes quiet sounds 2.0 to 4.6 dB louder by itself and does not stop peaks.

**What none of this can tell:** speed, feel of the mouse, flicker in motion, pleasantness of the sound,
Safari.

### First check on the Mac

The list for the owner is [first-run-on-a-mac.md](first-run-on-a-mac.md): one screen, with the benchmark first. It
merges the questions that the workers for rifle, sound and shell had left open.

What the answers would change:

- Turning speed: `sensitivity` in [`settings.ts`](../src/app/settings.ts). Camera movement: the table at the top of
  [`feel.ts`](../src/player/feel.ts).
- Rifle movement: [`rig.ts`](../src/weapon/rig.ts). Recoil: [`weapon.ts`](../src/sim/weapon.ts).
- Size of far targets: `TARGET_SIZE` in [`targets.ts`](../src/sim/targets.ts). Their glow: `PAINT_GLOW` in
  [`range.ts`](../src/weapon/targets/range.ts).
- Loudness of wind, leaves and river: `WIND_DB`, `LEAVES_DB`, `RIVER_DB` in
  [`ambience.ts`](../src/audio/ambience.ts).
- Speed: `maxPixels` and the other numbers per level in [`quality.ts`](../src/app/quality.ts).

## 7. Renderer and performance

**What a level means and costs.** Counts per picture at 1280x720 with the rifle, shadows included (measured
with `scripts/shot.mjs`; they do not depend on the machine).

|                                     | Low          | Medium (default) | High           |
| ----------------------------------- | ------------ | ---------------- | -------------- |
| Start point: draw calls / triangles | 77 / 567,000 | 97 / 856,000     | 97 / 1,005,000 |
| Dense forest                        | 38 / 245,000 | 53 / 408,000     | 55 / 467,000   |
| River                               | 64 / 387,000 | 83 / 602,000     | 83 / 731,000   |
| Shadows                             | none         | up to 40 m       | up to 55 m     |
| Grass: share, distance              | 45 %, 25 m   | 90 %, 45 m       | all, 55 m      |
| Ground, water, bark                 | simple       | full             | full           |
| Anisotropic filtering               | off          | 4x               | 8x             |
| At most so many pixels              | 1.3 million  | 2.5 million      | 5 million      |

The budget was set before any drawing: 350 draw calls and 1.2 million triangles on Medium. The counts keep
it. Whether the budget itself is right for a MacBook is not verified.

**Where the time went** (software drawing; only the order of size means anything)

- **The ground's shader took about 90 % of a frame.** With all plants hidden a frame took 3.1 s and not 3.6
  s; without the ground, 0.25 s (measured by the manager). Neither draw calls nor triangles hint at this.
- **Anisotropic filtering was the largest single item.** Ground and sky took 4.3 s with 8x and 1.6 s without
  (reported). That was more than the bump textures and the second texture layer together. A graphics chip
  has special circuits for it and may rank it quite differently.
- **A cheap level needs different materials.** Low first only drew less and was about as slow as Medium.
  With simpler ground, water and bark it became 4.4 to 5.5 times faster at three places, measured back to
  back (reported).
- **The first frame is slow:** 19 s against about 6 s for later ones in our last run on Medium, 12 s against
  about 2 s on Low (measured). The browser then builds all shader programs. The length on a Mac is not
  verified.
- **What did not help:** building the programs in the background (`compileAsync`) did not shorten the first
  frame (reported).
- **A new graphics level is as slow as the first frame,** because it builds 16 or 17 shader programs. The game
  cannot avoid that, so it says so: a notice is painted first, and the level changes two frames later. A browser
  test writes down every painted picture and proves the order.
- **Starting the sound cost a frame.** On Low the first frame after the click took 1.9 times as long as a normal
  one. The cause was not our code: the browser reads its tables for sounds from a direction (HRTF) when the first
  such sound source is made. Two unused sources, made while the game loads, bring the ratio to 1.05, against 0.99
  without any sound (medians of 5 and 7 starts, measured). Loading takes about half a second longer here.

Earlier times of 4 to 27 s per frame, from an overloaded machine, should not be compared with any of these.

**Results from a real Mac.** Empty until somebody runs `?bench=1`. The first machine will be the owner's 2025
MacBook Pro with an Apple chip. The time of the graphics chip, `gpuMs` in the result, is experimental: its code is
tested only with an imitation, because no machine here offers the timer.

| Computer, browser, window size | Low: average / slowest 1 % (frames per second) | Medium | High | Advice given |
| ------------------------------ | ---------------------------------------------- | ------ | ---- | ------------ |
| _not measured yet_             |                                                |        |      |              |

The benchmark walks along the map's trails and fires, through the same inputs a player uses. It calls a
level smooth when even the slowest 1 % of frames average 50 per second, or 85 % of what the display can show
(read in [`result.ts`](../src/bench/result.ts)).

**Unknown until then:** the frame rate; whether pixels, triangles or draw calls are the limit; the length of
the first frame; whether anything stutters while memory is cleaned up; heat and battery.

## 8. Web against Godot, for agents

The same plant list, two teams, the same days. The games differ: demo 02 is seen from behind an animated
warrior and has no sound; demo 03 shows a rifle and has sound, settings and a benchmark. So total lines
compare badly (about 8,200 of game code and shaders there, 20,500 here). The forest compares best, and even
there the features are not identical.

|                                | Web: Three.js, TypeScript, Vite                                                                                                                                                                                                                                                                            | Godot 4.8                                                                                                      | Better for agents (judged) |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | -------------------------- |
| **Authoring**                  | Only text. A strict type check of the whole project before running                                                                                                                                                                                                                                         | Text works too, but classes need an import run, and settings files are edited beside code                      | Web                        |
| **Code for the shared forest** | About 3,300 lines, plus 1,470 for a generated stand-in forest                                                                                                                                                                                                                                              | About 2,240 lines and 560 of shaders, with a simpler stand-in; 1,570 and 410 before its draw calls were cut    | Godot                      |
| **Testing**                    | 434 unit tests in 25 s without a browser, then the real game in Chromium                                                                                                                                                                                                                                   | 3,418 checks in 15 headless scripts, the running game included                                                 | Equal                      |
| **Look out of the box**        | Bare: shadows, fog, reflections and tone mapping need work. The result is close to demo 02's (seen)                                                                                                                                                                                                        | Soft corner shadows, cascades and sky light are settings                                                       | Godot                      |
| **Asset pipeline**             | Files are used as they are; names are found at run time, and a missing file is a clear 404                                                                                                                                                                                                                 | Import adds mipmaps and settings, but resamples clips, recolours hidden pixels, and reports success on failure | Web                        |
| **Character animation**        | Clips and simple mixing exist; the state logic would be ours. Not tried here                                                                                                                                                                                                                               | Blend spaces, state machines and bone filters, all usable from code                                            | Godot                      |
| **Performance headroom**       | No compute shaders in WebGL 2; WebGPU not tried. Nothing measured                                                                                                                                                                                                                                          | Direct use of Metal on a Mac. Nothing measured at play speed                                                   | Godot, not verified        |
| **Handing it to a Mac user**   | A link would do, if hosted (not tried; the owner does not want it published). As files it needs a small server or a wrapper. Ours is the official Electron app with 14 MB of game laid over it: 135 MB to download, 288 MB installed, played by a test program on Linux, never started on a Mac (reported) | Demo 01: an app built on Linux in about 40 s, 86 to 91 MB zipped. macOS warns on first start                   | Web by link, Godot by file |
| **Reaching phones**            | The page would open. Controls would have to be new, and iPhones may not allow a captured pointer (general knowledge)                                                                                                                                                                                       | App builds for both stores; iPhone builds need a Mac (general knowledge). Not tried                            | Open                       |
| **Debugging**                  | Error text with file and line; source of Three.js on disk; parts switched off from a script                                                                                                                                                                                                                | Errors only in the output, some once only. Engine source has to be fetched                                     | Web                        |
| **Written by hand**            | Loop, collisions, culling, input, sound, menus                                                                                                                                                                                                                                                             | Steps, jump timing, water, camera, animation speed                                                             | Godot                      |

**Sources.** Demo 02's numbers are from its [research document](../../02-action-rpg/docs/research-engine.md)
and its source files (lines counted on 29 December); the Godot Mac app's are from demo 01's [build
notes](../../01-solar-system/docs/research-macos-build.md); the Electron app's are reported by the build team in
the [note on Mac distribution](../../../docs/research/mac-distribution.md).

**The draw calls again.** Godot is not slower by nature. Demo 02 made a batch for each model in each cell of
the map, up to 1,124 of them, and drew shadows for up to four distances. We draw one shadow map. Demo 02 has
since merged all plants of a cell into one mesh. Its forest alone now needs 303 draw calls and 861,000 triangles
on Medium, before 1,064 and 2,338,000 (its own measurement, shadows included, at the most expensive of six
viewpoints); the whole game makes 295 draw calls at its start point. That took about 700 more lines, the same
kind of code we wrote. The lesson for either engine: decide the grouping before writing the loader.

**Where demo 02's notes and ours disagree**

- _Were about 970 draw calls a problem?_ Its worker first called it a light load for an Apple chip; its
  research document called it high; our budget was 350. Nobody has measured. The first Mac run should settle
  it.
- _Can a 16-bit PNG carry heights?_ Demo 02 says no, because Godot reads it as 8-bit. In the browser it can,
  with `fast-png` (measured in our first tests). Both games use the raw file anyway.
- _Which way is a square of ground cut?_ Demo 02 follows its physics engine, we follow the map's
  description. So the same map has slightly different ground in the two games.
- _How far do the two cuts differ?_ Demo 02 found up to 28 cm with 6,000 test rays. Over all squares of the
  current map it is 29 cm where one can walk and 1.36 m on the cliffs at the edge (calculated for this
  document).
- _Do headless runs check shaders?_ Demo 01 first said never; demo 02 found that syntax errors are
  reported. Here every browser test compiles the shaders with the real browser code, because nothing is
  headless in that sense.

## 9. Next time

**Keep**

- The type file, the event bus and the test hook, written before the first worker starts.
- Rules without drawing. They are the best-tested part and could move to another engine.
- Stand-ins that are complete enough to play. The art arrived hours later and fitted.
- Pictures opened by the worker who made them, and a second look by someone else.

**Do differently**, in order of expected gain (judged)

1. **Run it on the owner's Mac in the first hour.** This is the third demo built without that. For a web
   game it takes one folder and one command. Quality levels, sensitivity and sound were all tuned blind.
2. **Write the benchmark first, not in round 3.** It would have told us which costs are real before a worker
   spent a round on costs of the software renderer.
3. **Check the merged tree after every round,** with one command, by the manager. Workers cannot see merge
   faults.
4. **Write formulas into shared files.** Fog, the cut of a square and the grey value that means "no change"
   were all ambiguous.
5. **Give each worker his own copy of the project.** Agreed folders did not stop half-written files from
   breaking other people's builds.
6. **Test what the player perceives, not where a thing is.** "At least 7 pixels wide and different from the
   background" would have caught the dot; "centred within a pixel" did not.
7. **Look for a ready part before writing one.** We wrote culling, batching and character movement by hand,
   which was interesting but slow. Three.js add-ons and physics packages were not compared.

**Answers to demo 01's questions for choosing an engine**

| Question                                                         | Web stack                                                                                                                                                                                                 |
| ---------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Can the project be created, run and built from the command line? | Yes, entirely                                                                                                                                                                                             |
| Are scenes and settings text?                                    | Yes, there is nothing else                                                                                                                                                                                |
| Does it draw on Linux without a graphics card?                   | Yes: 0.6 s per frame in the first tests, several seconds with the finished forest on Medium                                                                                                               |
| Can a test drive the game from inside?                           | Yes, better than in Godot (judged): a script can reach every object                                                                                                                                       |
| Can the exact version be read offline?                           | Yes: source and types lie in `node_modules`                                                                                                                                                               |
| Can it be built for the target from Linux?                       | Yes for a web page. The Mac app is the official Electron with our files laid over it by an installer; the same shell was played by a test program on Linux and has never been started on a Mac (reported) |

## 10. Open questions

For the owner:

- _Answered on 29 December:_ an app on the MacBook is preferred to a link, and nothing will be published. So
  demo 03 is handed over as an app (see [Try the three demos on your Mac](../../../docs/run-on-mac.md)), and the
  link, the web's main advantage in the table above, stays untried.
- _Answered on 29 December:_ free asset sites may be used. Is invented sound good enough once you have heard
  it, or should the next demo use free recordings?
- Should a later version run on phones? Touch controls change the design, not only the input.

For the next agents:

- How many frames per second does each level reach, and what is the limit?
- Do Safari and Firefox behave like Chromium with the captured pointer, sound and full screen?
- Would WebGPU, or a ready batching add-on, make a difference on a real chip?
- Does the picture stay smooth when the display shows 120 frames per second and the rules run at 60?
- Do the two forests look alike side by side on the same screen? Since 29 December both use the same fog
  formula and density (read in demo 02's `sky_builder.gd`), but demo 02 finds its distant trees paler and dims
  the fog's colour by eye.
