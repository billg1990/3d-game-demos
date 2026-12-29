# Demo 02: Forest Warrior

A small slice of a third-person action game: a warrior with a sword in a forest with a river, seen from
behind. You run, jump, wade and swing the sword at training posts; there are no enemies. It was made by AI
agents without an artist and without a graphical editor, and its main question is the **character**: can
agents make a warrior that moves well, and what does the game around him need?

<!-- FINAL: delete this note when the final warriors and the final forest are in assets/ -->
> **State on 29 December 2026.** The game is playable. The final warriors and the final forest are still
> being put in place. Until they are, you see a plain mannequin from a free library and a small test forest.
> The view over the shoulder (key V) and the steadier paces are being added now; the pictures follow last.

![The start of the game: the warrior from behind, training posts, the forest](docs/screenshots/start.jpg)

More pictures: [running](docs/screenshots/jog.jpg), [a sword swing](docs/screenshots/attack.jpg),
[the same swing over the shoulder](docs/screenshots/attack_shoulder.jpg),
[hitting a post](docs/screenshots/hit.jpg), [a jump](docs/screenshots/jump.jpg),
[wading through the ford](docs/screenshots/wade.jpg), [the bridge](docs/screenshots/bridge.jpg),
[among the trees](docs/screenshots/forest.jpg), [the warriors](docs/screenshots/characters.jpg),
[the debug numbers](docs/screenshots/overlay.jpg),
[the movements, picture by picture](docs/screenshots/anim_contact_sheet.jpg).
All pictures are rendered on Linux by software, without a graphics card. **The game has not been tried on a
Mac.** <!-- FINAL: the picture files are made by the final pass; until then these links lead nowhere -->

## Run on a Mac

There is no download yet; run the game from its source files.
<!-- FINAL: link to the app download and run-on-mac notes, from the Build domain -->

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

<!-- FINAL: check against scripts/ui/controls_hint.gd -->

**Warrior**

| Input | Action |
|---|---|
| W A S D | Run (a jog), relative to the camera |
| Shift (hold) | Sprint |
| Ctrl (hold) | Walk |
| Space | Jump. Hold it for a higher jump |
| Left mouse button, or F | Swing the sword. Click again during a swing to follow up with another |
| C | Next warrior. His name appears for a moment |
| T | Attack style: the whole body commits to the swing, or the legs keep running under it |
| R | Back to the start point |

**Camera**

| Input | Action |
|---|---|
| Mouse, or one finger on the trackpad | Look around |
| Arrow keys | Look around without a mouse |
| Mouse wheel, two-finger scroll, or pinch | Closer, farther away |
| V | View over the right shoulder, or centred |
| `[` and `]` | Turn slower or faster (remembered) |
| Esc | Give the pointer back. The next click only takes it again and does not swing |

**Game**

| Input | Action |
|---|---|
| G | Graphics quality: Low, Medium, High |
| H | Show or hide the list of controls |
| I | Show or hide the debug numbers |
| Option+Enter | Full screen on or off (F11 too, where macOS lets it through) |
| Cmd+Q, or Ctrl+Q | Quit |

## What to look at

1. **Swing at the training posts** in front of you. The post rocks, chips fly, and the blade stops for an
   instant when it meets the wood.
2. **Click twice** in a row, so that a second swing follows the first.
3. **Run into the river** away from the crossings. Water slows you down, and where it gets deeper than about
   40 cm you slide along the edge instead of going in.
4. **Cross at the ford and over the bridge.** Jump off the bridge: from the deep part you can always wade out.
5. **Watch the feet** while you walk, run and sprint. They should not slide over the ground.
6. **Press C** to go through the warriors, and read who made each one.
   <!-- FINAL: check the names and the number of warriors against assets/character/characters.json -->
   Five are planned: the default knight, whose body and armour are code written by agents; a second knight made by
   agents down to skeleton and movements; a man-at-arms around a free human model; and a ranger and a toy-like
   knight from free libraries. The wooden figure at the end is the game's stand-in.
7. **Press T** and swing while running: which attack style do you prefer?
8. **Press V** and swing again. Is the sword easier to see from over the shoulder?
9. **Press G** for the quality levels, and look at grass, shadows and distant trees.
10. **Press I** for the numbers. A screenshot of that panel is the most useful thing to send us.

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
plants, textures and sky. One [map file](../../shared/forest-kit/map.schema.md) describes it, and
demo 03 uses the same forest in another engine. The warriors differ, and that is the point of the comparison.
<!-- FINAL: check this paragraph against the final assets/character/MANIFEST.md -->
The default knight's body, armour, textures and sword are made by agents, but his skeleton and some of his movements
come from a free library (Quaternius, CC0, which means free of conditions). Other warriors use free models as a
whole. The [character manifest](assets/character/MANIFEST.md) says for each file who made what and holds the
sources. How the warriors were made, and which method works best, is in
[How an AI agent team can make a game character](../../docs/research/character-pipelines.md).

## Develop and test without the editor

The setup is that of [demo 01](../01-solar-system/README.md#develop-and-test-without-the-editor): Godot
4.8-stable, and on Linux a virtual screen and a software graphics driver for the pictures. Run these in this
folder:

```
tools/run_checks.sh                            # prepare files, run all tests without a window
tools/run_checks.sh --shots <dir>              # the same, then save three picture tours to <dir>
tools/run_checks.sh --only camera              # only the scripts whose name contains "camera"

# one warrior on a treadmill, to look at; the second line prints his measured speeds
godot --path . res://scenes/character_lab.tscn
godot --headless --path . res://scenes/character_lab.tscn -- --metrics
```

After round 1 there were 1,333 checks in 14 test scripts, and three picture tours. All passed on 29 December
2026, on Linux. <!-- FINAL: numbers -->

| Tests cover | For example |
|---|---|
| Forest | The map is read correctly, the drawn ground is the solid ground, broken files are refused with a reason |
| Warrior | Every movement on every model found, feet that stay put, the moment in which the blade cuts |
| Body | Paces, jumps, slopes, steps, water, falling out of the world |
| Sword | Reach, chained swings, both attack styles, the posts |
| Camera | Never inside anything, passing trees, turning by itself, trackpad gestures |
| Display | Texts, keys, settings, and even movement when two pictures are drawn per physics step, as on a 120 Hz screen |

One script needs the real forest in `assets/forest/`. While that folder is missing it tests nothing and says so.
The picture tours need patience without a graphics card: up to a minute or more per picture on our busy machine.

## Known gaps

<!-- FINAL: update this list from the reports of round 2 and the final pass -->

- **Nothing is verified on a Mac.** Metal (Apple's graphics system), full screen, Retina text size, trackpad and
  pointer capture are unproven.
- **The frame rate is unknown.** We counted what is drawn, not how fast. If it stutters, press G for Low and
  send us the numbers from I.
- **Nobody has felt the controls.** All speeds, turns and camera movements were calculated and measured, never
  played. Expect to tune them.
- **Ctrl may clash with macOS.** Ctrl with an arrow key usually switches desktops, and Ctrl+Space can switch
  the keyboard language. Both can happen if you walk (Ctrl) while turning the camera with the arrow keys, or while
  jumping. Not tried.
- **Feet do not adapt to slopes.** On a hillside one foot hangs in the air or sinks in.
- **The sword is hard to see from behind.** The camera stands where the blade often points away from it.
- **Right behind a wall or trunk** the camera may show little more than the warrior's head, or hide him for a
  moment. Tree crowns do not stop the camera, so it can end up among leaves.
- **Trees change to a simpler model with distance.** Below about 20 m you can see it if you look for it.
- **Movement was judged from still pictures and measurements only,** also wind, water and grass.
- **No sound,** and no enemies: that was the task.

What the agents learned about animation, terrain and testing in Godot is in
[docs/research-engine.md](docs/research-engine.md).

## Licence

The code and the agent-made assets are under the repository's [MIT licence](../../LICENSE). Third-party parts and
their licences are listed in [assets/character/MANIFEST.md](assets/character/MANIFEST.md).
