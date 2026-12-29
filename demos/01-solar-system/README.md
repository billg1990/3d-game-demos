# Demo 01: Solar System

A small 3D simulation game: the planets orbit the Sun and spin on their own, and you fly a camera
through them. It was made entirely by AI agents, without a graphical editor, to find out how an agent
team can build a 3D game for a Mac.

![The Solar System from above, with orbit lines, planet names and the control panels](docs/screenshots/overview.jpg)

More pictures: [Earth](docs/screenshots/earth.jpg), [Saturn](docs/screenshots/saturn.jpg),
[the Sun](docs/screenshots/sun.jpg), [Jupiter](docs/screenshots/jupiter.jpg),
[the Moon](docs/screenshots/moon.jpg), [the asteroid belt](docs/screenshots/asteroid_belt.jpg),
[the space probe](docs/screenshots/probe.jpg), [free flight](docs/screenshots/free_flight.jpg),
[the help panel](docs/screenshots/help.jpg).
All pictures were rendered on Linux. The owner's own Mac has not run the game yet; see
[Known limits](#known-limits).

## Run on a Mac

To install the app, follow [Try the three demos on your Mac](../../docs/run-on-mac.md). To run it from
source instead, see [Run on a Mac](docs/run-on-mac.md).
How it is built and what has been checked: [research notes](docs/research-macos-build.md).

Two things to know if you run it from source with Godot, the free game engine it is made with:

- Prepare the files once, in this folder, before the first start: `godot --headless --path . --import`.
  Without this step the game starts with script errors, yet still reports success (exit code 0).
  Opening the project in the Godot editor does the same preparation by itself.
- The Play shortcut in the macOS editor is Command+B, not F5 as most instructions say.

## Controls

The game shows this list when it starts. Press H to see it again.

**Time**

| Input | Action |
|---|---|
| Space | Pause or resume |
| `.` or `=` | Faster |
| `,` or `-` | Slower |
| R | Back to today's date and the normal speed |

The buttons in the clock panel (top right) also pause and change the speed.

**Camera - focus** (the camera follows one body; this is how the game starts)

| Input | Action |
|---|---|
| 1 to 8 | Go to Mercury ... Neptune |
| 9 | Go to the Moon |
| 0 | Go to the Sun, close up |
| V | Overview: the Sun and the inner planets from far away |
| Tab, Shift+Tab | Next, previous body |
| Click a body, its name, or its button in the bottom bar | Go there |
| Drag, or arrow keys | Look at the body from another side |
| Two-finger scroll, pinch, or mouse wheel | Zoom |

**Camera - free flight**

| Input | Action |
|---|---|
| F | Start free flight, or return to the last body |
| W A S D | Fly forward, left, back, right (also starts free flight) |
| E, Q | Up, down |
| Trackpad or mouse, or arrow keys | Look around |
| Shift | Fly faster while held |
| Two-finger scroll, or mouse wheel | Change the flying speed |
| Esc | Give the pointer back. Click empty space to steer again |

**View**

| Input | Action |
|---|---|
| H | Help. Also brings back panels hidden with U |
| L | Names of the bodies on or off |
| O | Orbit lines on or off |
| U | Hide or show all panels |
| Option+Enter | Full screen on or off (the green window button should work too) |
| Cmd+Q | Quit |

## What is simulated

**Real.** Orbits use the approximate orbital elements that JPL publishes for the year 2000 (the numbers
that describe an orbit's size, shape, tilt and starting point). The planets are therefore roughly where
they really are on the date shown. How long each orbit takes, how fast each body turns, and how far its
axis is tilted are real too. The Moon always shows Earth the same face.

**Artistic.**

- Sizes and distances are compressed so that everything fits. The real Sun is 109 times as wide as
  Earth; here it is 5 times. Neptune is really 30 times as far from the Sun as Earth; here 4.5 times.
- Sunlight does not get weaker with distance. Otherwise the outer planets would be nearly black.
- At high speeds the spin is capped at one turn in about 12 seconds, or the planets would flicker.
- The Moon's real orbit slowly swings around over the years. Ours does not, so the Moon's place in the
  sky is only approximate.
- While you follow a planet, the camera turns with it so that you keep seeing the sunlit side, and the
  stars drift slowly instead. The turn is limited to 30 degrees per second; at very high speeds the
  camera falls behind and you see the planet's phase change.

The asteroid belt (900 rocks between Mars and Jupiter) and the small space probe circling Earth are
extras, made from 3D models that agents generated with code. They are set up under `extras` in the data
file. The probe is far too large and too slow for a real spacecraft, so that it can be seen.

## Project layout

```
project.godot       engine settings
data/               solar_system.json: all bodies and the look of the game
scenes/             main.tscn: a small skeleton; the rest is built by the scripts
scripts/            game code: simulation, camera (camera/), panels and labels (ui/)
shaders/            small graphics programs: planets, Sun, rings, orbit lines, stars
assets/             textures, star background and 3D models
tests/              automated tests and the picture tour
tools/              run_checks.sh (all checks), make_screenshots.sh (the pictures on this page),
                    export_macos.sh (builds the Mac app)
docs/               guides, research notes, screenshots
export_presets.cfg  settings for the Mac app
```

[`data/solar_system.json`](data/solar_system.json) is the one place to change sizes, distances, orbit
times, the starting speed, colours and brightness without touching code. Its `_doc` part explains every
field.

The textures and models come from [`tools/asset-pipeline`](../../tools/asset-pipeline/README.md) in the
repository root. The background is in
[How an AI agent team can obtain 3D game assets](../../docs/research/3d-asset-pipelines.md).

## Develop and test without the editor

The project uses Godot `4.8-stable` (`4.8.stable.official.6b1d9928d`). The Linux program is
[this zip](https://github.com/godotengine/godot/releases/download/4.8-stable/Godot_v4.8-stable_linux.x86_64.zip),
sha256 `df6cc1aa1dab73ae61bfe9607a4cbcd8e9d8312f1c2792bc7234c2c3bb3b8893`. Here it was unzipped to
`/opt/godot/` and symlinked as `/usr/local/bin/godot`. Never commit it. The automatic builds, now switched
off, installed it with [`install_godot_linux.sh`](docs/ci-disabled/scripts/install_godot_linux.sh), which also
verifies the download.

To make pictures on a Linux machine without a graphics card, install a virtual screen and a software
graphics driver ("lavapipe"): `apt-get install xvfb mesa-vulkan-drivers`.

Run these in this folder:

```
tools/run_checks.sh                  # prepare files, run all tests without a window
tools/run_checks.sh --shots <dir>    # the same, then save a tour of pictures to <dir>

# one test script
godot --headless --path . -- --run-script=res://tests/test_camera.gd

# selected pictures
xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --audio-driver Dummy --fixed-fps 60 \
  --resolution 1280x720 -- --run-script=res://tests/shots_core.gd --sim-date=2026-12-28 \
  --out=/some/dir --only=overview,earth
```

Run `run_checks.sh --shots` after changing anything visible: runs without a window report syntax errors in
shaders, but no later shader errors, and they draw nothing. `tools/make_screenshots.sh` renders the ten pictures in
`docs/screenshots/` again (it needs ImageMagick).

## Renderer

Godot has three ways to draw a scene, called renderers. This demo uses Forward+, the most capable one,
for the best glow and image quality; a MacBook Pro should have the power for it. On a Mac, Forward+ uses
Metal, Apple's graphics system. That is Godot's default and the project does not change it. Edges are
smoothed with 4x MSAA, which takes four samples per pixel.

In our tests on Linux, the Mobile renderer looked almost the same at about a third of the drawing time.
The Compatibility renderer, meant for older devices, drew orbit lines, faint stars and glows much weaker
and would need its own tuning. These times come from software rendering on a processor; nothing has been
measured on a Mac yet. The numbers are in the
[engine research](docs/research-engine.md#7-renderer-and-performance).

## Known limits

- **Not yet run on the owner's Mac.** An earlier build was launch-tested by a program on a
  GitHub-hosted Apple Silicon Mac (28 December 2026) and drew 150 of 150 frames with Metal. The automatic
  builds were then switched off at the owner's request, so today's build has never been on any Mac. Speed
  on a real graphics chip, full screen, trackpad and keyboard shortcuts are unproven. How to try it:
  [Try the three demos on your Mac](../../docs/run-on-mac.md).
- **Trackpad feel is a guess.** Scroll, pinch and drag strengths were derived from the engine's source
  code. They can be tuned at the top of `scripts/camera_rig.gd`. A
  [10-step test](docs/research-engine.md#manual-test-on-the-mac) says what to try.
- **Text size on Retina displays is unproven.** The start window is meant to fill about 80 % of the
  screen, so that text does not come out tiny.
- **Motion was judged from still pictures and numbers,** so flicker or jerks may have been missed.
- **Closing the game.** In tests on Linux the engine sometimes never exited (3 of 14 runs). A workaround
  is in place and 45 further runs exited, but watch whether the app closes promptly on the Mac. The
  cause is described in the [engine research](docs/research-engine.md#5-pitfalls).
- At 100 days per second or faster the Moon circles Earth several times a second, so following it is
  dizzying.
- A drag that starts exactly on a planet's name counts as a click on that name, not as a drag.
- The space probe's thin booms are narrower than a pixel from a distance and may shimmer in motion.
- Neighbouring planets look too large in the sky, because distances are compressed.
- Focus mode has no zoom key; zooming needs a trackpad or a mouse.
- The facts in the info panel, such as the number of moons, are from general knowledge and were not
  checked against a source.

What the agents learned about working with Godot is in
[docs/research-engine.md](docs/research-engine.md).

## Credits and licence

The code and the agent-made assets are under the repository's [MIT licence](../../LICENSE). Where each
asset comes from is listed in [assets/MANIFEST.md](assets/MANIFEST.md).
