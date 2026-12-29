# Demo 03: Forest FPS

A small first-person game that runs in a web browser: you walk through a forest with a river, holding a
rifle, and shoot at steel targets. It uses the same forest as [demo 02](../02-action-rpg/README.md), but is
written as a web page (TypeScript and the 3D library Three.js) and not with the Godot engine. AI agents made
all of it, without a graphical editor, to find out how the two ways of working compare.

![The forest from the starting point, with the rifle and the ammunition display](docs/screenshots/forest.jpg)

More pictures: [the start panel](docs/screenshots/start.jpg), [aiming](docs/screenshots/aim.jpg), [firing at
a gong](docs/screenshots/fire.jpg), [reloading](docs/screenshots/reload.jpg), [the river and the
bridge](docs/screenshots/river.jpg), [wading](docs/screenshots/wading.jpg), [the pause
panel](docs/screenshots/pause.jpg), [the debug numbers](docs/screenshots/debug.jpg),
[low](docs/screenshots/quality-low.jpg) and [high](docs/screenshots/quality-high.jpg) graphics, [all on one
sheet](docs/screenshots/sheet.jpg).

> **Not tried on a real computer yet.** Every picture was drawn on Linux by software, without a graphics
> chip. Nobody has played the game on a Mac, measured its speed there, or heard its sound.

## Run it

**On a Mac, the easy way:** [Try the three demos on your Mac](../../docs/run-on-mac.md) installs this game as an
app of its own ("Forest FPS"), or as a small one that opens it in your browser ("Forest FPS (Browser)"). Neither
has been started on a Mac yet.

**From the source files** you need Node 22 or newer, the program that runs JavaScript outside a browser. On a
Mac, use the installer from [nodejs.org](https://nodejs.org) or, if you have Homebrew, `brew install node`.

In Terminal, in the folder `demos/03-forest-fps`:

```
npm ci
npm run dev
```

Then open the address it prints, normally `http://127.0.0.1:5173/`. Ctrl+C in Terminal stops it.

To run the finished build and not the development version:

```
npm run build
node scripts/static-server.mjs --root dist
```

This prints its own address, normally `http://127.0.0.1:8030/`.

Double-clicking `dist/index.html` does not work: browsers refuse to load a game's code and models from plain
files, so a small web server has to hand them out.

**Browsers:** written for current Chrome and Safari on a Mac. Tested only in Chromium without a window, on
Linux. Safari and Firefox have never been tried.

## Controls

Click the button on the start panel. The browser then hides the pointer, and the mouse turns your view.

| Input                              | Action                                                          |
| ---------------------------------- | --------------------------------------------------------------- |
| Mouse or trackpad                  | Look                                                            |
| W A S D, or arrow keys             | Move                                                            |
| Shift (hold)                       | Sprint                                                          |
| Space                              | Jump                                                            |
| Left button                        | Fire                                                            |
| Right button, or E (hold)          | Aim through the sight                                           |
| R                                  | Reload                                                          |
| B                                  | Automatic fire or single shots                                  |
| F                                  | Look at the rifle from all sides                                |
| M                                  | Sound on or off                                                 |
| G                                  | Graphics: one level lower with each press; after Low comes High |
| F3, or the key left of 1 (`` ` ``) | Debug numbers, such as frames per second                        |
| Esc                                | Pause. The browser gives the pointer back                       |

**On a trackpad,** aim with a two-finger click, or hold E and click with the other hand. E exists because a
trackpad cannot hold its right button and click the left one. On a Mac, Ctrl+click aims as well. On many
keyboards F3 needs the fn key.

Keys go by their place on the keyboard, so on a French keyboard W A S D are the keys marked Z Q S D.

If a click right after Esc does nothing, click again: browsers block the pointer for about a second.

The pause panel (Esc) has sliders for mouse sensitivity, field of view and volume, and switches for mute,
inverted mouse and head bob (the up and down of walking). Both panels have the graphics level and a
Fullscreen button.

## If it runs slowly

1. Press **G**, or choose Low under Graphics on the pause panel. The first change to a level takes a moment;
   "Changing graphics..." stands at the top of the picture until it is done. Low is a different, simpler way
   of drawing, not only a shorter view. Antialiasing (smooth edges) changes only after the page is loaded again.
2. Make the browser window smaller.
3. Run the **benchmark**: the link on the start panel, or `?bench=1` at the end of the address. It walks
   through the forest by itself on each graphics level, for about a minute in all, and then says which level
   suits the computer. "Copy results" puts the numbers on the clipboard. Please send them to us: they would
   be the first from a real computer.

A first visit starts on Medium, or on Low if the browser draws without a graphics chip. The game never
changes the level by itself. If it runs below 30 frames per second for five seconds, it tells you once.

## What is in it

**The forest** is 200 m across, with trails, a river, a wooden bridge and a ford. It has 856 trees and about
10,000 tufts of grass, ferns, flowers and reeds. You can wade through the river anywhere; deep water slows
you down. There are no enemies.

**Seven steel targets** of three kinds stand in the forest:

- _Gong_ (four): a hanging disc. It rings and swings.
- _Plate_ (two): falls over with a thud and stands up again after about four seconds.
- _Spinner_ (one): a paddle that turns round its axle, faster the farther from the axle you hit it.

Four of them are in view as soon as you start, a fifth when you turn left, and a small one far off when you
turn right. The last is hidden by a rise near the river; follow the trails. As on a real range, the steel is
larger the farther it hangs from the starting point, up to 1.8 times.

**The rifle** is an invented model, the FR-27 Kestrel. It fires automatically or in single shots, 30 rounds
per magazine, with unlimited magazines, and reloads by itself shortly after the last round. Shots leave
marks and debris that depend on what they hit: wood, rock, soil, leaves, water or metal.

**All sound is calculated by code** while the game runs: shots, steel, footsteps, wind, river and birds.
Agents cannot record sound or listen to it. They judged it by measured loudness and pictures of the sound,
so some of it may sound artificial.

## Addresses for the curious

Add these to the end of the address; join several with `&`, as in `?quality=low&debug=1`.

| Add                                | Effect                                                                                        |
| ---------------------------------- | --------------------------------------------------------------------------------------------- |
| `?quality=low`, `medium` or `high` | Starts on this graphics level                                                                 |
| `?debug=1`                         | Shows the debug numbers                                                                       |
| `?noassets=1`                      | Pretends that all art is missing: a generated forest and a plain box as the rifle             |
| `?bench=1`                         | Runs the benchmark. `&benchSeconds=5` makes it shorter, `&benchQuality=low,high` picks levels |

## For developers

```
npm run check                                 # everything below, in order; stops at the first failure
npm test                                      # unit tests: logic, sound numbers, level reading
npm run e2e                                   # browser tests of the built game (after npm run build)
node scripts/shot.mjs --pose spawn --out a.png    # one picture of the built game; --help for more
node scripts/tour.mjs                             # remakes docs/screenshots from dist/
npm run build:maps                                # a build with source maps, for a browser's developer tools
```

`npm run check` runs ESLint, Prettier, the type check, the unit tests, the build, a check for absolute
addresses, an audit of the art files, and the browser tests. With software drawing this takes five to ten
minutes (`-- --skip-e2e` leaves out the slow part). On another computer, `npx playwright install chromium`
fetches the browser that tests and pictures need.

```
index.html, src/main.ts   the page and the start of the program
src/core/                 contracts.ts: every type the parts agree on; the event bus
src/app/, src/input/      start-up, main loop, settings, quality levels, test hook; keys and mouse
src/sim/                  rules without drawing: walking, collisions, rifle, targets (see its README)
src/level/, src/world/    reads the map; draws ground, plants, water, sky, light
src/player/, src/ui/      camera movement; panels and displays (HTML and CSS)
src/weapon/, src/audio/   rifle, effects, targets; sound
src/bench/                the benchmark
scripts/, tests/e2e/      tools; browser tests. Unit tests lie next to the code (*.test.ts)
public/assets/, docs/     art; research notes and pictures
```

**Where the art comes from.** The forest is the shared kit in
[`shared/forest-kit`](../../shared/forest-kit/MANIFEST.md), made by scripts in `tools/forest-kit/` and
copied to `public/assets/forest/`. The rifle and its movements come from
[`tools/weapon-pipeline`](../../tools/weapon-pipeline/README.md); its files are described in
[`public/assets/weapons/MANIFEST.md`](public/assets/weapons/MANIFEST.md). Muzzle flash, casing and dropped
magazine are among them. Dust, bullet marks and the targets are made by the game's own code.

**Licences.** The code and the art made by agents are under the repository's [MIT licence](../../LICENSE).
The game contains two libraries, both MIT: [Three.js](https://threejs.org) and
[fast-png](https://github.com/image-js/fast-png). The latter brings two small ones, also MIT.

## Known limits

- **Never run on a real Mac or a real graphics chip.** Speed, trackpad feel, full screen and Safari are
  unproven. [Five minutes on a Mac](docs/first-run-on-a-mac.md) would settle most of it.
- **The sound has never been heard by anyone.**
- Desktop only: it needs a keyboard and a mouse or trackpad. There are no touch controls.
- No enemies, no score, no saving of progress. Only the settings are kept.
- The rifle has no hands. During a reload the magazine moves by itself.
- Motion was judged from still pictures and numbers, so flicker or jerks may have been missed.

What the agents learned, and how this compares with Godot, is in
[docs/research-engine.md](docs/research-engine.md).
