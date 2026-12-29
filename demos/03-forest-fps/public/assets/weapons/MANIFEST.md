# Weapons kit - demo 03 (PLACEHOLDER MODEL, REAL CLIPS)

**Status: the model is a placeholder, the animations are not.** `rifle.glb` is a grey-box blockout (276 triangles)
with the final node names, axes and origin, and the real clips. The detailed, textured rifle replaces it under the
same file names. Read timings and the view-model transform from `rifle.meta.json` at load time; do not copy them.

| file | what |
|---|---|
| `rifle.glb` | the rifle with its clips (node animation, no skeleton) |
| `rifle.meta.json` | machine-readable contract: axes, node names, clip durations, event times (seconds), view-model transform, eject direction, magazine capacity, rate of fire |

## Conventions (final)

- glTF 2.0 binary, metres, +Y up, +X = shooter's right, **barrel points along -Z** with identity rotation
  (parent the `rifle` node to a Three.js camera and it points where the camera looks).
- Origin of `rifle`: centre plane of the weapon, top of the pistol grip.
- No Draco, meshopt or quantization. Textures embedded.

## Nodes (final names)

```
rifle                 static root - the game positions/rotates THIS node (view-model placement, sway, procedural recoil)
`- body               animated by the clips: whole-weapon motion (recoil kick, reload tilt, idle sway); main mesh
   |- magazine        mesh; rest pose = seated
   |- bolt            mesh; rest pose = closed
   |- charging_handle mesh; left side; rest pose = forward
   |- trigger         mesh
   |- selector        mesh; fire-selector lever
   |- muzzle          empty at the muzzle crown; barrel direction = its local -Z
   |- eject           empty at the ejection port (right side); casing direction: `ejectDirection` in rifle.meta.json
   `- aim             empty on the sight line behind the optic (camera position for aiming down sights)
```

The final model adds child nodes (for example `optic_glass`); the names above stay.
Find nodes by name (`getObjectByName`), never by index.

## Clips

| clip | seconds | loop | events (seconds) | notes |
|---|---|---|---|---|
| `idle` | 4.0 | yes | - | breathing: under 1 mm and 0.3 degrees |
| `fire` | 0.25 | no | `shot` 0, `eject` 0.033 | bolt, handle and trigger are done by 0.1 s, so restarting it every 0.1 s works; small `body` kick (about 10 mm, 1 degree), the game adds its own recoil |
| `reload` | 2.4 | no | `mag_out` 0.4, `mag_in` 1.417, `charge` 1.85, `ready` 2.2 | hands-free; `charge` = the handle is let go, the bolt is home 0.05 s later |
| `draw` | 0.6 | no | `ready` 0.45 | starts with the rifle below the frame, ends in the rest pose |
| `inspect` | 3.6 | no | `handle_back` 0.783, `charge` 1.183, `selector` 1.417, `selector_back` 1.717 | left side, half-pull of the handle, selector, right side; here `charge` = bolt home |

Clips only animate `body` and its children, never `rifle`. A node that does not move in a clip has no track in it.
One-shot clips end in the rest pose, and all but `draw` start in it. The `magazine` node plays both the old and the
fresh magazine; it is off screen for about 0.35 s in between (checked for 16:10, 16:9 and 21:9 at the default view).
Play one-shots with `LoopOnce`.

Optional fields in `rifle.meta.json`: `magazineCapacity`, `roundsPerMinute`, and `extras` (`casing`, `spareMagazine`,
`muzzleFlash`), whose entries are `null` until such an asset ships.

## Made by

`tools/weapon-pipeline/build.py --ship` (scripted Blender, `bpy` 5.3.1; see `tools/weapon-pipeline/README.md`).
Previews of every clip: `tools/weapon-pipeline/previews/anim_*`. Original work of this repository, no third-party material.
