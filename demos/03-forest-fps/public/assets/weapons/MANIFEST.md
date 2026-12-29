# Weapons kit - demo 03: FR-27 Kestrel

An original, fictional rifle with its animations, made entirely by code (no artist, no 3D program with a window).
Everything a program needs is in `rifle.meta.json`; read numbers from there at load time instead of copying them from
this page.

| file | what |
|---|---|
| `rifle.glb` | the rifle with five clips (moving parts are plain nodes, no skeleton) |
| `rifle.meta.json` | axes, node names, clip lengths, event times, view-model placement, eject direction, extras |
| `casing.glb` | spent casing, standing on +Y, mouth up, centred on its origin |
| `magazine.glb` | the magazine alone, same origin and orientation as the `magazine` node; child `magazine_round` = the visible cartridge |
| `muzzle_flash.png` | sprite sheet for additive blending: left column seen along the barrel, right column from the side, one variant per row |

The last three belong to the kit only if `extras` in `rifle.meta.json` names them; an entry of `null` means "not shipped, use
your own".

## Final numbers (ship of 2026-12-29, 17:06 UTC)

| file | bytes | triangles | sha256 |
|---|---|---|---|
| `rifle.glb` | 4,162,860 | 39,915 (body 31,329; magazine 4,751; bolt 1,421; charging handle 1,328; selector 696; trigger 364; lens 26) | `3d5d33598534301e1862edd354a724886178b074cd444acf420c0a29c0946501` |
| `rifle.meta.json` | 2,571 | - | `45a85c17803c316237efba13a9e16bbd1d1dc0a016017c4a29cae17d30be8880` |
| `casing.glb` | 20,236 | 288 | `879825b64d79af5dc35b4490d3462e518b4191d9d6668a54ff4a77b35b5b0c1b` |
| `magazine.glb` | 375,760 | 4,751 | `dce4eb93d841e1d86b717fb52b91b42830a95a55d14bc868553059d4892fa78b` |
| `muzzle_flash.png` | 218,959 | - (512 x 1024 pixels, 2 x 4 cells) | `1ded2524c730c9a7c2de70d4d097c06ec97f0264b7bf729da57447884ca42dc3` |

All five together: 4,780,386 bytes (limit for the folder: 6 MB; for `rifle.glb`: 5 MB and 40,000 triangles). The same
checksums are in `tools/weapon-pipeline/checksums.sha256`; `build.py --verify` rebuilds the kit from nothing and compares.
Textures inside `rifle.glb`: three 2048 x 2048 JPEG images (colour 737 KB, normal 1,052 KB, occlusion/roughness/metal
898 KB) and a 128 x 128 PNG for the lens.

## Conventions

- glTF 2.0 binary, metres, +Y up, +X = shooter's right, **barrel along -Z**: parent the `rifle` node to a Three.js camera and
  it points where the camera looks.
- Origin of `rifle`: centre plane of the weapon, top of the pistol grip.
- No Draco, meshopt or quantization; textures embedded; no required extensions.
- Two materials: `rifle` (one 2048 atlas: base colour, normal, occlusion/roughness/metal) and `optic_glass` (alpha blended,
  with a small tint texture of its own).

## Nodes

```
rifle                  static root - the GAME moves this node (placement, sway, recoil); no clip touches it
`- body                main mesh; the clips move it for whole-weapon motion
   |- magazine         mesh; rest = seated. Plays both the old and the fresh magazine in `reload`
   |- bolt             mesh; rest = closed; seen through the ejection port on the right
   |- charging_handle  mesh; left side; rest = forward; moves with the bolt
   |- trigger          mesh; rest = released
   |- selector         mesh; fire-selector lever, left side
   |- optic_glass      mesh; the lens of the sight (no reticle)
   |- muzzle           empty at the muzzle crown; the barrel points along its -Z
   |- eject            empty at the ejection port; throw casings along `ejectDirection`
   `- aim              empty on the sight line behind the optic: bring it onto the camera axis to aim
```

Find nodes by name, never by index; more child nodes may appear. All rest rotations are identity, all scales 1.

## Clips and events

Times in seconds. All clips are keyed at 60 per second and all events lie on a key. In the metadata the times are rounded
down to 5 decimals, so an event is never later than its key.

| clip | length | loop | events |
|---|---|---|---|
| `idle` | 4.0 | yes | - |
| `fire` | 0.25 | no | `shot` 0, `eject` 0.033 |
| `reload` | 2.2 | no | `mag_out` 0.367, `mag_touch` 1.083, `mag_in` 1.183, `handle_pull` 1.433, `handle_back` 1.567, `charge` 1.617, `bolt_home` 1.667, `ready` 1.967 |
| `draw` | 0.6 | no | `raise` 0, `shoulder` 0.25, `ready` 0.45 |
| `inspect` | 3.5 | no | `handle_pull` 0.55, `handle_back` 0.733, `charge` and `bolt_home` 1.1, `selector` 1.35, `selector_back` 1.65 |

| event | meaning |
|---|---|
| `shot` | the round goes off: flash, tracer, recoil |
| `eject` | the bolt is at its rearmost point and the casing leaves the port |
| `mag_out` | the catch lets go of the old magazine; it slides out about 0.05 s later |
| `mag_touch` | the lips of the fresh magazine meet the mouth of the well: a light contact |
| `mag_in` | the magazine hits its stop, seated: the heavy contact; the ammunition count may change here |
| `handle_pull` | the charging handle starts to move back |
| `handle_back` | the handle hits its rear stop |
| `charge` | in `reload`: the handle is let go at the rear; **in `inspect`: the bolt closes** (kept from an earlier version) |
| `bolt_home` | bolt and handle hit the front stop: the loudest click; use this one instead of `charge` in new code |
| `ready` | the rifle is back in the firing pose and may fire; the rest of the clip is only settling |
| `raise` | the rifle starts to come up |
| `shoulder` | the stock meets the shoulder: a soft thud |
| `selector`, `selector_back` | the selector lever clicks into its other position, and back |

- One-shot clips end in the rest pose, and all but `draw` start in it. `draw` starts with the rifle below the picture.
- A node that does not move in a clip has no track in it.
- In `reload` the magazine is out of the picture for about 0.3 s between old and new (checked for 16:10, 16:9 and
  21:9 with the placement below). There are no hands: the magazine and the handle move by themselves.

## `rifle.meta.json`

| key | content |
|---|---|
| `schemaVersion`, `name`, `generator`, `placeholder` | 1, the rifle's name, the command that made the file, `true` only for the grey-box stand-in |
| `axes`, `nodes`, `fps` | the conventions above in machine-readable form |
| `clips` | per clip: `duration`, `loop`, `events` {name: seconds}. Programs must ignore event names they do not know |
| `viewModel` | recommended placement of `rifle` in the space of its own camera: `position`, `rotationEulerXYZDeg`, `fovDeg` (vertical), `near` |
| `ejectDirection` | direction in which casings leave, in the axes of `rifle` |
| `hands` | `false`: there are none in the file |
| `magazineCapacity`, `roundsPerMinute` | 30 and 600; the clips are made for this rate |
| `extras` | `casing`, `spareMagazine`, `muzzleFlash`: `null`, or an object with `file` and the facts needed to use it (sizes in metres, triangles, columns and rows of the sheet) |

## Notes for the game

- **Draw the rifle with its own camera** on top of the world (vertical field of view 50 degrees, near plane 0.01 m) at
  `viewModel`. The clips are staged for that view: the off-screen moment, the visible sides and the framing.
- **An environment map is needed.** Without one the metal is nearly black.
- **The lens has no reticle.** The game draws the dot, on the line through `aim` (0.132 m above the origin).
- **Automatic fire** restarts `fire` every 0.1 s. Bolt, handle, trigger and kick are complete within that time; the clip's own
  kick is small (about 10 mm, 1 degree) because the game adds its recoil.
- **Leave aiming before `reload`, `draw` or `inspect`**: seen through the sight the staging does not work.
- Play one-shots with `LoopOnce`.

## How it is made

`tools/weapon-pipeline/build.py --model detailed --ship` (scripted Blender, `bpy` 5.3.1; see
`tools/weapon-pipeline/README.md`). Previews of every clip: `tools/weapon-pipeline/previews/anim_*`, all clips in ten seconds:
`anim_showcase.mp4`.

Licence: original work of this repository. No third-party models, textures or animations; the markings on the rifle are
fictional.

## Verified and not verified

Checked on every build: Khronos glTF validator 0 errors (warnings only about tangents, which are left out on purpose); loads
and plays in Three.js r188 (headless Chromium, software rendering); mechanism at the event times; no moving part cuts into
another on any frame; no view into the hollow model in the default placement; re-import into Blender; a second build from
nothing gives the same bytes.

Checked once for this ship (2026-12-29, by the Weapons manager): the kit in a build of demo 03 through the game's own
`scripts/rifle-strips.mjs --weapons <folder>` (build of 16:12 UTC): resting pose, draw, single shot, burst, reload and inspect
look right in the forest, the muzzle flash and the flying casing are in the pictures, the game reports no warning or error
about a kit file, and `--clearance` finds no part cut by the near plane at 16:9 and 21:9. Which file the falling magazine in
those pictures comes from was not told apart.

Not checked: a real graphics card, a Mac, any other browser, and how the timing feels to a person watching it live. The motion
was judged from single frames, contact sheets and tables of screen positions.
