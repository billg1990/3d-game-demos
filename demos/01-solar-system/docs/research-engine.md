# Building a Godot game with AI agents and no editor GUI - findings from demo 01

Question: can a team of AI agents build a 3D game when nobody ever opens the game engine's editor, and
what does it take?

State on 2026-12-28. Engine: Godot 4.8-stable, on a Linux container with 4 shared CPUs and no graphics
card. This document covers the engine and the way of working. Two others cover the rest: the
[Mac build](research-macos-build.md), and the
[3D models and textures](../../../docs/research/3d-asset-pipelines.md).

> **Nothing described here has run on a Mac.** The evidence is automated tests and pictures from Linux,
> drawn by software instead of a graphics card.

**Terms used below**

- *Engine*: the program that runs the game and provides drawing, input, sound and so on.
- *Scene*: a tree of objects ("nodes") that Godot loads and runs. Scenes are stored as text files.
- *Script*: game code. Ours is in GDScript, Godot's own language.
- *Shader*: a small program that runs on the graphics card and decides the colour of each pixel.
- *Import*: Godot converts pictures and models into its own format before a game can use them.
- *Headless*: running without a window and without drawing anything.
- *HUD*: the panels and labels drawn on top of the 3D picture.

## 1. Summary

1. **It works.** Agents wrote the whole game as text: settings, scene, code, shaders, data. The first
   import and the first picture of the project were clean, and nobody needed the editor.
2. **Rendering without a graphics card is the key tool.** Software drivers run the same renderer as the
   real game. Agents can take pictures, look at them and correct their work. It is slow (0.07 to 0.35
   seconds per frame) but sufficient.
3. **Success messages cannot be trusted.** Godot reports success after failed imports and script errors.
   Every check must search the output for errors and also load each file.
4. **Tests and pictures catch different mistakes.** Logic tests missed labels drawn in the wrong place;
   pictures missed a camera path that whipped around. Use both.
5. **Agree on names and file ownership before writing code.** Two workers then built the camera and the
   HUD at the same time without a merge conflict.
6. **Do not rely on the model's memory of the engine.** Godot 4.8 is newer than its training data. The
   engine can print its own reference, and its source code is on GitHub. Both settled questions in minutes.
7. **Settle orientation with test textures.** Maps with letters and a grid answered every "is it mirrored
   or upside down?" question in one picture. The star background was at first not tested that way.
   It was reported as correct and turned out to be mirrored.
8. **Repeat runs, and read the engine's source.** One run in five never exited. Running the same command
   14 times showed the rate, a stack dump showed where it waited, and the engine source showed why: a race
   in Godot's shutdown. A four-line workaround followed, and 45 further runs exited cleanly (section 5).
9. **Feel cannot be tested here.** Trackpad, real frame rate, Metal (Apple's graphics system) and Retina
   sizes need someone at a Mac. This is the largest open risk.
10. **For a mobile demo, start with Godot's Mobile renderer.** It looked almost the same as the desktop one
   at about a third of the software drawing time.

## 2. What was built and by whom

A manager agent first decided the engine, the scale of the scene, the structure and a **contract**: the
names of classes and functions, a fixed table of controls, and which worker owns which file. Only then did
workers start. "Time" is wall-clock time.

| Step | Worker | Result | Time |
|---|---|---|---|
| 1, alone | Core | Simulation, all drawing, test tools, and simple stand-ins for camera and HUD | about 20 min |
| 2, in parallel | Camera | Focus flights, orbiting, free flight, keeping out of planets | about 34 min |
| 2, in parallel | HUD | Panels, clock, name labels, help | about 22 min |
| 3 | Integration | Fixes, checks asked for by the art team, 3D models in the scene, final pictures | about 33 min |
| 3, in parallel | Documentation | README and this document, corrected by the manager at the end | - |

A different team made the textures and models at the same time, and a third prepared the Mac build.

After step 2 there were about 4,800 lines of GDScript, shader code and tests, roughly a third from each
worker. 1,509 automated checks passed (275 on the core, 254 on the camera, 980 on the HUD), and a tour of
22 pictures ran without errors. After step 3 the numbers are 1,936 checks (685, 271 and 980) and 42
pictures. The manager ran the full set again after steps 2 and 3 and looked at the pictures, so
these numbers do not rest on the workers' reports alone.

**What the contract bought**

- The camera and HUD were built in the time of the slower one, 34 minutes instead of 56, and fitted
  together with no merge conflict. The HUD worker saw the project broken for about one minute, while the
  camera file was half edited. Waiting was enough.
- The game did not have to wait for the art. The contract fixed file names and picture formats, and the
  game draws a simple pattern when a file is missing. The core was finished when only the Moon's textures
  and the models existed.

**What it cost**

- About 7,000 words of instructions before the first line of code: one shared document and three briefs.
- The core worker wrote stand-ins for the camera and HUD that were replaced within the hour.
- **A contract fixes names, not meaning.** "Focus on the Sun" first meant the far overview; the camera
  worker changed it to a close-up and added a separate overview. That was within the contract, but two
  pictures of the tour quietly showed something else, and no test failed.
- **Parallel workers do not hear each other.** Camera and HUD worker each discovered, separately, that
  Godot delivers trackpad gestures twice.

## 3. Tooling that worked

Commands run in the demo folder unless stated otherwise.

**Find the newest engine release.** The GitHub API was blocked; plain git was not. The release is the
highest number that ends in `-stable`:

```
git ls-remote --tags https://github.com/godotengine/godot
```

**Install the engine.** The Linux version of Godot is one file in a zip, with no installer. The
[README](../README.md#develop-and-test-without-the-editor) has the address and checksum;
[`install_godot_linux.sh`](ci-disabled/scripts/install_godot_linux.sh) does it in one step.

**Prepare the project.** Needed once, and again after adding pictures, models or named classes. Several
agents used the project at the same time, so they took turns through a lock file:

```
godot --headless --path . --import
```

**Print the engine's reference.** The model's knowledge probably ends before 4.8 and the documentation
site could not be reached. This writes one XML file per class, more than 1,000 in all:

```
godot --headless --doctool <dir>
```

Searching these files shows whether a property or setting exists in this exact version. Most are in
`doc/classes/`; some, such as those for glTF models, are under `modules/`. When the reference does not
explain a behaviour, read the engine source at the tag `4.8-stable`.

**Draw without a graphics card.** `xvfb-run` provides a virtual screen. Mesa provides software versions of
the two graphics interfaces: lavapipe for Vulkan and llvmpipe for OpenGL. All three of Godot's renderers
ran this way:

```
xvfb-run -a -s "-screen 0 1280x720x24" godot --path <project> --rendering-method forward_plus \
  --rendering-driver vulkan --audio-driver Dummy --resolution 1280x720
```

| Renderer | Options |
|---|---|
| Forward+ | `--rendering-method forward_plus --rendering-driver vulkan` |
| Mobile | `--rendering-method mobile --rendering-driver vulkan` |
| Compatibility | `--rendering-method gl_compatibility --rendering-driver opengl3` |

**Take pictures from inside the game.** Wait for the signal `RenderingServer.frame_post_draw`, then save
`get_viewport().get_texture().get_image()` as a PNG. This gives exact frames at exact moments.

**Script the game from the command line.** Everything after a lone `--` goes to the game, not the engine.
A small always-loaded script, [`dev_tools.gd`](../scripts/dev_tools.gd), reads it. It can run a test inside
the real game, fix the date, pause, hide the HUD, or load art from another folder. In normal play it does
nothing.

```
godot --headless --path . -- --run-script=res://tests/test_camera.gd
```

**Make runs repeatable.** `--fixed-fps 60` tells the game that every frame lasts 1/60 second, however long
drawing takes. Together with `--sim-date` and a paused clock, equal commands give equal pictures. Without
drawing it also runs as fast as the processor allows, so frame-rate tests are cheap.

**Test textures.** [`make_fixtures.py`](../tests/fixtures/make_fixtures.py) draws small maps with letters,
a grid, coloured poles and a marked prime meridian. One picture showed that maps were not mirrored, north
was up, the Moon faced Earth, and the ring colours ran from inside to outside.

**Contact sheets.** Putting many pictures on one sheet with ImageMagick's `montage` lets an agent compare
22 views at a glance. Details still need the full-size picture.

**One command for everything.** [`run_checks.sh`](../tools/run_checks.sh) imports, runs all tests, searches
the output for errors, and with `--shots <dir>` also makes the picture tour.

## 4. Authoring Godot as text

| File | How it went |
|---|---|
| `project.godot` | Easy to write by hand once the setting names were looked up in the reference. |
| `scenes/main.tscn` | Kept to five nodes, four of them with a script. |
| `scripts/*.gd` | The bulk of the work. |
| `shaders/*.gdshader` | Worked well, but errors show only when something is drawn. |
| `data/solar_system.json` | Godot loads JSON directly. |

**Build in code, not in the scene file.** Meshes, materials and lighting can be stored in a `.tscn` file,
but the manager expected agents to get its internal references wrong, so we did not try. Code is checked by
the engine and can be tested. The price is that the scene looks almost empty in the editor, which would not
suit a team with a human designer.

**Keep numbers in a data file.** JSON can be read and changed by someone who does not program, and by other
tools. It has no comments, so a `_doc` part explains each field.

**Two settings in `project.godot` worth copying**

- `[importer_defaults]` sets how pictures are imported before any file exists. The game team could choose
  lossless textures for files that another team delivered later.
- `gdscript/warnings/untyped_declaration=2` turns a missing type into an error, so many mistakes show up
  when the code is loaded and not in the middle of a game.

**No `[input]` section.** The editor stores key bindings there in a long format that is easy to break by
hand. Our scripts read the keys directly. Letters are matched by position and symbols by what is printed on
the key, so that other keyboard layouts should work; no real layout was tested.

**What Godot generates.** Commit the `*.import` and `*.uid` files that appear beside pictures, scripts and
shaders: they hold import settings and stable ids. Do not commit `.godot/`, which is a cache.

## 5. Pitfalls

**Checks that lie**

| Pitfall | How it showed | What to do |
|---|---|---|
| Import reports success when files fail | Exit code 0 with corrupt files | Search the output for `ERROR` and `WARNING` |
| Import mentions an error only once | A second import of the same broken file was silent | Load every picture and model in a test |
| A game that was never imported still "succeeds" | Script errors, no game, exit code 0 | Import first, always |
| Class names are unknown before an import | `Identifier "AssetLibrary" not declared` | Import after adding a script with `class_name` |
| Headless runs find only some shader errors | A broken shader passed all tests. Demo 02 later found that Godot 4.8 does report a *syntax* error headless, as soon as a material uses the shader; errors of later stages stay hidden | Let a test use every material, search the output for `SHADER ERROR`, and also run with drawing |
| A run with shader errors can print `TEST OK` | The test itself had not failed | Search the output there too |
| Waiting for a picture in a headless run never ends | The script hangs | Check for headless first, and wrap runs in `timeout` |
| Setting a shader value under a wrong name is silent | A setting without effect, found only by reading the code | Compare the names used in code and shader |
| Headless runs do not keep the positions of instanced meshes | A test of the asteroid belt read back nothing | Compute positions in a plain function and test that |
| The game sometimes never exits (Godot 4.8) | 3 of 14 identical picture runs wrote their picture, printed `TEST OK` and then hung; all threads idle | See below |

**The shutdown hang.** At exit, `WorkerThreadPool::exit_languages_threads()` waits until every worker
thread has reported itself idle. A thread reports only if both task queues are empty at the moment it
looks. If background ("low priority") tasks are still queued at that moment (here, shader pipelines being
compiled), the thread goes back to sleep and nothing wakes it again when the queue empties, so the engine
waits for ever. It shows mostly when a run quits right after drawing something new, which is exactly what a
picture test does. The workaround is in `scripts/main.gd`: when the scene is taken down, on any way out,
the game queues one empty low-priority task and waits for it, so the queue is empty before the engine
looks. With it, 45 of 45 runs of the same command exited. This reading of the cause comes from the 4.8
source and the stack dump; it was not confirmed with a debug build of the engine, and it has not been
reported to the Godot project yet. Any wrapper that starts the game should still use a time limit.

**Drawing**

| Pitfall | How it showed | What to do |
|---|---|---|
| Godot's built-in sky lookup (`SKY_COORDS`) mirrors our star map | The assets team saw it with a gradient test picture | Calculate the position from the view direction; a test sky with readable axis names now proves it |
| Metal surfaces look black | The probe model was dark: a scene without reflections gives metal nothing to reflect | Cap `metallic` (here at 0.35) or add reflections |
| Textures inside a `.glb` model come without mipmaps (smaller copies for distant views) | Distant rocks would sparkle | Generate them when the model is loaded |
| The level of detail of instanced meshes (`MultiMesh`) ignores the size of each instance | Tiny rocks were drawn at full detail | Split the belt into sectors and adjust the LOD bias |
| Tone mapping changes everything | ACES made the night sides almost black; ambient light had to go from 0.035 to 0.16 | Choose it first, tune the light after. Tone mapping turns the brightness range of the scene into what a screen can show |
| Test pictures with a reduced palette | Bands of colour that looked like a game fault; ImageMagick's `montage` had saved a palette file | Write `PNG24:` before the output name |
| Perspective stretches things near the screen edge | Names ran into Saturn's rings | Include the stretch when placing labels |

**Input**

| Pitfall | How it showed | What to do |
|---|---|---|
| Trackpad gestures arrive twice in 4.8 | Two workers saw it with artificial events | Count each as half. The macOS code uses the same function, so real gestures should double too; not seen on a Mac |
| macOS scroll distances are raw points in 4.8 | A factor of 0.03 remembered from older versions would have made zoom about 30 times too fast | Read the source of the version you use |
| Mouse movements within one frame are merged | A test sent 30 and the game saw one | Send one per frame |

**Files, layout and display**

| Pitfall | How it showed | What to do |
|---|---|---|
| Importing a `.glb` model writes its textures beside it | About 450 kB of extra `.jpg` files | Set `gltf/embedded_image_handling` to 3 ("embed") under `[importer_defaults]` for the `scene` importer; it works there for models as it does for pictures |
| `set_anchors_preset` keeps the old size of an element | No labels at all: the area was 0 x 0 | Use `set_anchors_and_offsets_preset` |
| A skipped redraw | Label positions were right in the data, wrong on screen; the tests passed | Look at pictures; test the drawn position |
| Window sizes on a Retina Mac may count physical pixels | Suspected, not seen: 1600x900 would open at half that size with tiny text | The game now sizes its start window to 80 % of the usable screen (`scripts/start_window.gd`); unverified on a Mac |
| Engine options are removed from the argument list | `OS.get_cmdline_args()` no longer contains `--resolution` or `--write-movie` | Detect their effect (window size, movie path, window mode) instead |
| `--write-movie` into a missing folder crashes the engine | Seen once in 4.8 | Create the folder first |
| F11 is taken by macOS ("Show Desktop") | General knowledge, not tested | The help shows Option+Enter only; the F11 key still works where the system lets it through |
| Opening the project in the editor rewrites files | `project.godot` lost its comments | See the [Mac build notes](research-macos-build.md#5-what-failed-or-surprised-us) |

## 6. Testing without eyes and hands

Agents had no Mac, no trackpad, and saw no moving picture. This is how they compensated.

- **Artificial input.** Tests send keys, clicks, drags, scrolls and pinches into the running game and check
  the result. This proves that the logic is right, not that it feels right.
- **All cases instead of one.** The camera test flies between all pairs of bodies on two dates, 180
  flights, and records the closest distance to the Sun and the fastest turn. A straight path had looked
  fine in single pictures; this test showed the view whipping around at 486 degrees per second. The final
  path peaks at 313 with the clock stopped, and at 431 when time runs at 100 days per second.
- **Extreme settings.** With time at 100 days per second, an early version of the flight turned the view at
  1,447 degrees per second. The test also flies into every body at full speed, to prove that the camera
  stops at the surface.
- **Reading the engine source.** The camera worker called this "the best substitute for a Mac". Scroll
  units and doubled gestures came from there.
- **Looking at pictures.** Agents opened their own pictures and judged them. This caught what no check
  covered: night sides too dark, a Sun that turned pink with another tone mapper, misplaced names.
- **Breaking things on purpose.** A corrupt picture, a corrupt model, a broken shader and a missing type
  were planted to see whether the checks notice. They did.

**The limit.** Feel, real frame rate, Metal, Retina sizes and trackpad behaviour remain unknown until
someone plays the game on the MacBook. Flicker in motion was not checked either.

### Manual test on the Mac

From the camera worker's report. For each step, note "too fast", "too slow" or "fine".

1. Start the game. Press 3. Does the flight to Earth feel smooth, with Earth lit and centred?
2. Click and drag on the trackpad. Does the globe follow the finger, at a pleasant speed?
3. Scroll with two fingers, slowly and then with a flick. Fingers moving down should zoom in (with natural
   scrolling on). Does the flick stay under control?
4. Pinch out and in. Does it zoom in and out, about as fast as in Maps?
5. Press 6, then Tab three times quickly. Is there any jerk or sudden flip?
6. Press V, then click on Jupiter. Does the camera go there?
7. Press W. The pointer should vanish and the view should not jump. Look around with the trackpad.
8. Hold W, then add Shift. Scroll to change the speed. Fly straight at a planet: you should stop at its
   surface.
9. Press Esc (the pointer returns), click empty space (it is captured again), then Cmd+Tab away and back
   (the pointer must be free).
10. Press F. The camera should fly back to the last planet. Repeat steps 2 and 7 in full screen.

An agent can turn the notes into new values at the top of [`camera_rig.gd`](../scripts/camera_rig.gd). The
likeliest to change are `pan_zoom_strength`, `look_sensitivity` and `pinch_zoom_strength`.

## 7. Renderer and performance

Milliseconds per frame at 1280x720, lower is better. One run of 20 frames each, drawn by a shared
processor, before the textures existed. MSAA smooths edges by taking several samples per pixel.

| | Overview | Earth | Saturn |
|---|---|---|---|
| Forward+, MSAA 4x (used) | 352 | 278 | 231 |
| Forward+, no MSAA | 221 | 253 | 136 |
| Mobile, MSAA 4x | 111 | 79 | 70 |
| Compatibility, MSAA 4x | 139 | 168 | 117 |

Read these as rough proportions between renderers. They say nothing about the frame rate on a Mac: a
graphics card works very differently, and even the proportions may change.

The finished game, same conditions, Forward+ with MSAA 4x, with and without the extras (900 asteroids and
the probe):

| | Overview | Earth | In the belt |
|---|---|---|---|
| With extras | 226-268 | 194-201 | 184-197 |
| Without | 157-174 | 147-156 | 118-129 |

The extras cost 25 to 65 % more time in software, yet they add only about 16,000 triangles and 40 draw
calls to a scene of about 275,000 triangles and 67 draw calls in the overview. That is a light load for
any current graphics card, so the count of 900 rocks stays. If the Mac disagrees, lower
`extras.asteroid_belt.count` in the data file first.

- **Forward+** is the desktop renderer and gives the best glow and image quality. It is what the game uses.
- **Mobile** looked almost the same, with a slightly stronger glow around the Sun.
- **Compatibility** ran without shader errors, but orbit lines, faint stars and glows were much weaker. The
  likely cause is that it blends colours differently; this was not investigated.

**For a mobile demo,** start with the Mobile renderer and take its pictures from the first day. Avoid
Compatibility unless very old devices matter, because the look would have to be tuned a second time. The
controls need a new design as well: free flight here depends on a keyboard.

## 8. Next time

**Keep, with any engine**

| Practice | Here | With another engine |
|---|---|---|
| Contract first | Names, controls table, file owners | The same |
| Numbers in a data file | JSON | JSON works everywhere |
| One command that checks everything | `run_checks.sh` | Rebuild it on day one, and plant faults to test it |
| Pictures from the real renderer | Software Vulkan | Find out first whether it draws without a graphics card |
| Test textures with letters and a grid | `tests/fixtures/` | Reuse the same files; conventions differ between engines |
| The exact version's reference | `--doctool`, source code | Type definitions, header files or source |
| Stand-ins for missing art | Patterns in shaders | The same |

**Do differently**

- **Put a trivial build on the real device first.** A spinning ball, sent to the MacBook in the first hour,
  would have tested the download, Metal, the window size and the trackpad before anything depended on them.
- **Share findings while working.** One common notes file would have saved the second discovery of the
  doubled gestures.
- **Write down meaning, not only names.** State what each function should show, and compare the picture tour
  before and after each worker, so that a changed picture is noticed.
- **Check motion.** Render short runs of consecutive frames for everything that moves, and measure sudden
  jumps in brightness or position.
- **Test every orientation, the background included.** The sky had no test texture at first, and that is
  where the mistake was.

**Questions to answer before choosing the next engine.** Each decided how well this demo went.

1. Can it create, prepare, run and build a project from the command line?
2. Are its scenes and settings text that an agent can write?
3. Does it draw, and save pictures, on Linux without a graphics card?
4. Can a test drive the game from inside?
5. Can the exact version's reference or source be read offline?
6. Can it build for the target device from Linux, or does it need a Mac?

An engine that fails question 2 or 3 would need a different way of working.

## 9. Open questions

Only a real Mac can answer these. Signing, download and first start are listed in the
[Mac build notes](research-macos-build.md#6-still-unverified).

- How many frames per second does Forward+ with MSAA 4x reach at Retina resolution?
- Does the game look the same with Metal as in the Linux pictures?
- Do real trackpad gestures arrive twice, as the source code suggests? If not, zoom is half as strong as
  intended.
- Are the scroll, pinch and look speeds comfortable?
- Is the start window a sensible size (it should fill about 80 % of the screen), and is the text sharp and
  large enough?
- Do full screen (Option+Enter), Cmd+Q and switching away with Cmd+Tab behave properly?
- Does the game always close promptly, also when quit within the first seconds?
- Does the first line of the log name Metal as the driver?
- Does keeping the followed planet sunlit feel natural while the stars drift?
- Does anything flicker or shimmer in motion: orbit lines, stars, ring edges, distant asteroids?
- Do the fast camera turns feel hectic?
