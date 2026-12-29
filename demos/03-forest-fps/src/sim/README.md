# `src/sim` - the simulation library

Everything in the game that is logic rather than pixels. Plain functions over plain objects: no DOM, no WebGL, no
clock, no `Math.random`. The same inputs always give bit-identical results, so all of it is tested in Node
(`npx vitest run src/sim`). Import from `src/sim` (the `index.ts`), not from single files.

Units and conventions are those of `src/core/contracts.ts`: metres, seconds, radians, +Y up, north = -Z. Camera yaw 0
looks along -Z; targets carry a facing yaw (0 = +Z). Ray directions must have unit length.

## API

| Function                                                                                             | What it does                                                                                                          |
| ---------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `createRng(seed)`                                                                                    | Seeded random numbers (sfc32). `fork(label)` depends only on the seed and the label and never disturbs the parent     |
| `heightAt(field, x, z)`, `normalAt(field, x, z, out)`                                                | Bilinear terrain height and smooth unit normal, clamped at the level edge                                             |
| `createCollisionWorld(level)`                                                                        | Terrain, water and all model colliders behind the `CollisionWorld` interface, with an 8 m lookup grid                 |
| `raycastInto(world, origin, dir, max, stopAtWater, out)`                                             | `world.raycast` without allocations; `createRayHit()` makes the `out` object                                          |
| `placeCollider(...)`, `buildColliders(models, instances)`                                            | Model colliders to world space                                                                                        |
| `rayVsCylinder`, `rayVsBox`, `rayVsDisc`, `rayVsSphere`, `rayVsTerrain`                              | Distance to one shape or `Infinity`; optional normal output                                                           |
| `createPlayerState(spawn)`, `stepPlayer(state, input, world, dt, events, tuning?)`                   | First-person movement, one fixed step                                                                                 |
| `placePlayer(state, x, y, z, yaw?, pitch?)`                                                          | Teleport: use this instead of writing `position`, it also resets motion and timers                                    |
| `createWeaponState(timings)`, `stepWeapon(state, input, timings, shooter, dt, rng, events, tuning?)` | Trigger, ammunition, reload stages, recoil, spread                                                                    |
| `spreadRadius(burst, ads, shooter, tuning?)`                                                         | Current spread cone in radians, for the crosshair                                                                     |
| `createTargets(defs, world, spawn)`                                                                  | Gong, plate, gong, spinner, ... with their stands added to the world; larger beyond 32 m from `spawn` (`targetScale`) |
| `raycastTargets(...)`, `raycastAll(world, targets, origin, dir, max, options?)`                      | Nearest moving plate; nearest of world and plates (call this one for every shot)                                      |
| `hitTarget(target, hit, direction, energy)`, `stepTargets(targets, dt)`                              | Push a target (returns whether it reacted); advance all targets                                                       |
| `stepSpring(spring, omega, dt)`                                                                      | Critically damped spring towards 0, exact for any `dt`                                                                |

States returned by the `create...` functions carry an extra `sim` object with private memory (timers, key edges). It is
plain data; leave it in place when copying a state (`structuredClone` is fine).

### Rays

All surfaces are two-sided and a ray reports the first one it crosses. From inside a solid that is the way out; from
below the ground it is the point where the ray comes up through it (normal down), or nothing. A ray that starts exactly
on a surface hits it only when it heads into it. Rays end at the level edge. The terrain test solves the bilinear
surface exactly, so a hit lies on `heightAt`.

### Player

- `grounded` is false while sliding on terrain steeper than 50 degrees, although `airTime` stays 0.
- After a step up or down `position.y` jumps at once and `eyeHeight` makes up for it and fades back. Place the camera at
  `position.y + eyeHeight` and interpolate the sum, never the two separately.
- `footstep.surface` is the ground layer or the collider under the feet; `wading` says whether there is water.
- `land.surface` comes from the same source: on the river bed it is the bed, not 'water' (ask `waterDepth` for that).

### Targets

`target.angle` is `rotation.x` of a pivot at `TARGET_SHAPES[kind].pivotHeight`; the scene graph to draw is written at the
top of `targets.ts`. `TargetHit.local` is in the space of that pivot, so bullet marks can be parented to it.
`target.scale` (1 to 1.8, fixed when the level is loaded) enlarges plate, stand and hit shape together; `local` and the
motion are those of the unscaled target.

## Tuning

Exported objects; pass a changed copy as the last parameter to override (`TARGET_TUNING` is fixed).

| `PLAYER_TUNING`               |                                                                                                                  |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| walk / sprint                 | 4.3 / 6.8 m/s; sideways x0.9, backwards x0.75; diagonals forward x1                                              |
| ground acceleration, friction | 45 m/s^2; 10 1/s, constant braking of 35 m/s^2 below 3.5 m/s                                                     |
| air                           | gravity 22 m/s^2, steering 12 m/s^2, terminal speed 40 m/s                                                       |
| jump                          | 6.9 m/s (apex 1.08 m), press buffer 0.12 s, coyote time 0.10 s                                                   |
| ground contact                | snap down 0.30 m, step up 0.35 m (walkable tops) or 0.15 m (any top), steepest slope 50 degrees                  |
| water                         | speed x1 at the surface to x0.45 at 1.0 m, no sprint beyond 0.5 m, no jump beyond 1.0 m, `blockDeepWater: false` |
| eyes                          | 1.70 m; landing dip up to 0.12 m                                                                                 |
| strides                       | 1.5 m walking, 2.1 m sprinting; a footstep every half stride                                                     |

| `WEAPON_TUNING` |                                                                                                                                                       |
| --------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| kick per shot   | pitch 0.014 rad growing by 35 % over 5 shots, yaw up to 0.006 rad with drift; x0.7 while aiming                                                       |
| recovery        | critically damped, 11 1/s                                                                                                                             |
| spread radius   | hip 0.006, aimed 0.0012; + up to 0.012 at sprint speed (x0.3 while aiming); + 0.02 in the air; + up to 0.008 over 8 shots (hip)                       |
| empty magazine  | one click when the next shot would have come, automatic reload 0.25 s later, trigger held or not. `autoReload: false`: one click per press, no reload |
| timers          | burst reset 0.15 s                                                                                                                                    |

## Deliberate simplifications

- The body is an upright cylinder to colliders (a circle in X/Z plus heights), and only static things collide. The player
  walks through the moving plates of targets, not through their stands.
- Walking speed is horizontal: slopes up to the limit cost no speed.
- Water only slows; there is no swimming, current or buoyancy.
- Where rising ground leaves no headroom under a collider the player stops instead of sliding sideways.
- One cannot stand on terrain beyond 50 degrees, but the first half metre at the foot of such a slope is rounded by the
  smooth normal and can be stood on.
- Bullets are straight, instant lines. A chambered round is not counted separately from the magazine.
- Gongs only swing to and fro (no twist from off-centre hits); knock-down plates ignore hits from behind; a plate that is
  not fully up lets bullets pass.
