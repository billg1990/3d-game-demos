# Demo 02: Forest Warrior

A small slice of a third-person action game: a warrior with a sword in a forest with a river, seen from
behind. You run, jump, wade and swing the sword at training posts; there are no enemies. It was made by AI
agents without an artist and without a graphical editor, and its main question is the **character**: can
agents make a warrior that moves well, and what does the game around him need?

> **State on 29 December 2026: finished as an experiment, but never run on a Mac or on a graphics card.** What we
> know comes from automated tests and from pictures drawn slowly by software on Linux. Your first run is the first
> real test.

![The start of the game: the warrior from behind, training posts, the forest](docs/screenshots/start.jpg)

More pictures: [running](docs/screenshots/jog.jpg), [sprinting](docs/screenshots/sprint.jpg),
[a jump](docs/screenshots/jump.jpg), [a sword swing](docs/screenshots/attack.jpg),
[the same swing over the shoulder](docs/screenshots/attack_shoulder.jpg),
[a second swing right after the first](docs/screenshots/chain.jpg), [hitting a post](docs/screenshots/hit.jpg),
[wading through the ford](docs/screenshots/wade.jpg), [the bridge](docs/screenshots/bridge.jpg),
[the river bank](docs/screenshots/riverbank.jpg), [among the trees](docs/screenshots/forest.jpg),
[the six figures](docs/screenshots/characters.jpg), [changing the warrior](docs/screenshots/banner.jpg),
[the debug numbers](docs/screenshots/overlay.jpg),
[the movements, picture by picture](docs/screenshots/anim_contact_sheet.jpg),
[the forest from above](docs/screenshots/level_overview.jpg), [the river](docs/screenshots/river.jpg),
[the three quality levels](docs/screenshots/quality_presets.jpg).

## First run on your Mac

1. Install and open the game. [Try the three demos on your Mac](../../docs/run-on-mac.md) has the steps: one line
   pasted into Terminal (or `bash builds/mac/install.sh 02` in a copy of this repository) puts the app
   **Forest Warrior** into the folder `3D Game Demos` in your home folder. It was built on Linux and has never
   been started on a Mac. If it does not start, the game also runs from its source files, as described
   [below](#run-it-from-source).
2. Wait for the first picture. You should see a knight from behind on a sunny meadow, wooden posts in front of
   him, and a list of keys in the lower left corner. How long this takes on a Mac is not known; please note it.
3. Click once. The pointer disappears, and the mouse or one finger on the trackpad turns the view.
4. **Move:** W A S D runs, Shift sprints, X switches to walking and back, Space jumps.
5. **Fight:** walk up to a post and click; then click twice quickly. Press V to look over his shoulder, and repeat.
6. **River:** run into it, jump at it, then cross at the bridge and at the ford.
7. **Warriors:** press C several times. The name and the maker appear for a moment.
8. **Forest:** run among the trees for a minute without touching the trackpad. Watch the camera.
9. **Graphics:** press I for the numbers, stand still for ten seconds and take a screenshot (Shift+Command+3).
   Press G for the next quality level and repeat, until you have Low, Medium and High.
10. **Send back** the three screenshots, how long the start took, and for steps 4 to 8 "fine", "too fast", "too slow" or
    what went wrong. The [long list](docs/research-engine.md#manual-test-on-the-mac) has exact questions.
11. Esc gives the pointer back. Command+Q ends the game.

## Run it from source

You need Godot **4.8**, the free game engine it is made with. The
[guide of demo 01](../01-solar-system/docs/run-on-mac.md#option-b-run-it-from-source) shows how to get it and
this repository. Then, in Terminal, in the folder `3d-game-demos`:

```
/Applications/Godot.app/Contents/MacOS/Godot --headless --path demos/02-action-rpg --import
/Applications/Godot.app/Contents/MacOS/Godot --path demos/02-action-rpg
```

The first line prepares the pictures and models. Do it once, and again after every update. Without it the
game starts with script errors.

With the Godot editor instead: import `demos/02-action-rpg/project.godot`, wait until the progress box is
gone, then press the Play button or Command+B (not F5, as most instructions say).

## Controls

The game shows a short version of this list when it starts. Click once to begin: the pointer disappears and
the mouse turns the camera.

**Warrior**

| Input | Action |
|---|---|
| W A S D | Move at a jog, relative to the camera |
| Shift (hold) | Sprint |
| X | Switch between walking and jogging. Shift sprints from both |
| Space | Jump. Hold it for a higher jump |
| Left mouse button, or F | Swing the sword. Click again during a swing to follow up with another |
| C | Next warrior. His name and who made him appear for a moment |
| T | Attack style: the whole body commits to the swing, or the legs keep running under it |
| R | Back to the start point |

**Camera**

| Input | Action |
|---|---|
| Mouse, or one finger on the trackpad | Look around |
| Arrow keys | Look around without a mouse |
| Mouse wheel, two-finger scroll, or pinch | Closer, farther away |
| V | View over the right shoulder, or centred (remembered) |
| `[` and `]` | Turn slower or faster (remembered) |
| Esc | Give the pointer back. The next click only takes it again and does not swing |

**Game**

| Input | Action |
|---|---|
| G | Graphics quality: Low, Medium, High (remembered) |
| H | Show or hide the list of controls |
| I | Show or hide the debug numbers |
| Option+Enter | Full screen on or off (F11 too, where macOS lets it through) |
| Cmd+Q, or Ctrl+Q | Quit |

## What to look at

1. **Swing at the training posts** in front of you. The post rocks, chips fly, and the blade stops for an
   instant when it meets the wood.
2. **Click twice** in a row, so that a second swing follows the first.
3. **Run into the river** away from the crossings. Water slows you down. Where it gets deeper than 40 cm you slide
   along the edge instead of going in, and a jump at the deep water falls short.
4. **Cross at the ford and over the bridge,** the only two ways to the other side. Jump off the bridge: from the
   deep part you can always wade out.
5. **Watch the feet** while you walk, run and sprint. They should not slide over the ground.
6. **Press C** to go through the warriors, and read who made each one:

   | Name in the game | Who made him |
   |---|---|
   | Knight (built by code), the default | Body, armour, textures, walk, jog and attacks by agents; skeleton and other movements from a free library |
   | Knight, 100% agent-made | Everything by agents, skeleton and all movements included |
   | Man-at-arms | Armour, clothes and beard by agents, on a free human model; he moves like the default knight |
   | Ranger | A free library's model and movements |
   | KayKit knight | A toy-like figure from another free library, with its own small skeleton |
   | Wooden stand-in | The game's own test figure, used when a model is missing |
7. **Press T** and swing while running: which attack style do you prefer?
8. **Press V** and swing again. Is the sword easier to see from over the shoulder?
9. **Stand with your back to a rock or trunk** and turn round. The camera comes close, and the warrior is drawn as a
   fine pattern of dots so that you can see past him.
10. **Press G** for the quality levels, and look at grass, shadows and distant trees. **Press I** for the numbers.

The research notes have a longer [test list](docs/research-engine.md#manual-test-on-the-mac).

## What is in the box

```
project.godot       engine settings
scenes/             a few small scenes; almost everything is built by the scripts
scripts/            game code
  main.gd             connects the parts, places the posts, handles the general keys
  world/              builds the forest from its map: start with forest_level.gd
  player/             player.gd moves the body; character_visual.gd shows the warrior
  player/visual/      animation graph, measuring of clips, swing trail
  camera/             follow_camera.gd, and camera_collider.gd, which keeps it out of walls
  combat/             the training posts
  ui/                 controls list, messages, debug numbers
  lab/                a test stand for looking at one warrior
shaders/            small graphics programs: ground, plants, water, sky, swing trail
assets/             warriors, sword, forest
tests/              automated tests, test level, picture tours
tools/              run_checks.sh (all checks), make_contact_sheets.sh, make_stickman.py
docs/               research notes, screenshots
```

**Where the art comes from.** The forest is made entirely by our own scripts: shape of the land, trees, rocks,
plants, textures and sky. One [map file](../../shared/forest-kit/map.schema.md) describes it, and demo 03 uses the
same forest in another engine. The warriors differ, and that is the point of the comparison. The default knight's
body, armour, textures and sword are made by agents, as are his walk, jog and attacks. His skeleton and his other
movements come from a free library (Quaternius, CC0, which means free of conditions). Other warriors use free models
as a whole. The [character manifest](assets/character/MANIFEST.md) says for each file who made what and holds the
sources. How the warriors were made, and which method works best, is in [How an AI agent team can make a game
character](../../docs/research/character-pipelines.md).

## Develop and test without the editor

The setup is that of [demo 01](../01-solar-system/README.md#develop-and-test-without-the-editor): Godot
4.8-stable, and on Linux a virtual screen and a software graphics driver for the pictures. Run these in this
folder:

```
tools/run_checks.sh                            # prepare files, run all tests without a window
tools/run_checks.sh --shots <dir>              # the same, then save four picture tours to <dir>
tools/run_checks.sh --only camera              # only the scripts whose name contains "camera"

# one warrior on a treadmill, to look at; the second line prints his measured speeds
godot --path . res://scenes/character_lab.tscn
godot --headless --path . res://scenes/character_lab.tscn -- --metrics
```

There are 3,418 checks in 15 test scripts, and four picture tours. All passed on 29 December 2026, on Linux.

| Tests cover | For example |
|---|---|
| Forest | The map is read correctly, the drawn ground is the solid ground, broken files are refused with a reason |
| Warrior | Every movement on every model found, feet that stay put, the moment in which the blade cuts |
| Body | Paces, jumps, slopes, steps, the river, slipping past trunks, falling out of the world |
| Sword | Reach, chained swings, both attack styles, the posts |
| Camera | Never inside anything, passing trees, turning by itself, trackpad gestures |
| Display | Texts, keys, settings, and even movement when two pictures are drawn per physics step, as on a 120 Hz screen |

Four longer checks run on request, each in under a minute: random play, ways out of the river, 108 tries to cross
the deep water, and a walk to every named place. For example
`godot --headless --path . --fixed-fps 60 -- --run-script=res://tests/arena/roam.gd`
(the others are `bank_check.gd`, `river_check.gd` and `landmark_walk.gd`).

The picture tours need patience without a graphics card: under 16 minutes with all tests when our
machine was quiet, well over half an hour when it was busy.

## Known gaps

- **Nothing is verified on a Mac.** Metal (Apple's graphics system), full screen, Retina text size, trackpad and
  pointer capture are unproven.
- **The frame rate is unknown.** We counted what is drawn, not how fast: 295 draw calls and about one million
  triangles at the start point on Medium. If it stutters, press G for Low and send us the numbers from I.
- **The first ten seconds may stutter a little.** The other warriors are prepared in the background then, so that key
  C is instant. All five together need about 230 MB of memory for their textures (calculated).
- **Nobody has felt the controls.** All speeds, turns and camera movements were calculated and measured, never
  played. Expect to tune them.
- **Feet do not adapt to slopes.** On a hillside one foot hangs in the air or sinks in.
- **The KayKit knight hides his own sword.** His body is wide, and both of his attacks happen in front of it. The
  ranger's feet slide a little when he walks. Both come with these library figures.
- **Right behind a wall or trunk** you may see little more than the plume of the helmet. Tree crowns do not stop
  the camera, so it can end up among leaves.
- **Trees change to simpler models with distance.** Around 30 m you can see it if you look for it.
- **Movement was judged from still pictures and measurements only,** also wind, water and grass.
- **No sound,** and no enemies: that was the task.

What the agents learned about animation, terrain and testing in Godot is in
[docs/research-engine.md](docs/research-engine.md).

## Licence

The code and the agent-made assets are under the repository's [MIT licence](../../LICENSE). Third-party parts and
their licences are listed in [assets/character/MANIFEST.md](assets/character/MANIFEST.md).
