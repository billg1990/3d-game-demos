/**
 * Pure simulation: terrain queries, collision, player movement, weapon logic, ray tests, targets.
 * No DOM, no rendering, no clock, deterministic. Runs in Node for unit tests. See README.md.
 */
export { createRng } from './rng';
export { heightAt, normalAt } from './heightfield';
export {
  buildColliders,
  createCollisionWorld,
  createRayHit,
  placeCollider,
  raycastInto,
  type SimCollisionWorld,
} from './collision-world';
export { rayVsBox, rayVsCylinder, rayVsDisc, rayVsSphere, type BoxShape, type CylinderShape } from './rays';
export { rayVsTerrain } from './terrain-ray';
export { stepSpring, type Spring } from './spring';
export {
  PLAYER_TUNING,
  createPlayerState,
  placePlayer,
  stepPlayer,
  type PlayerInternals,
  type PlayerSimState,
  type PlayerTuning,
} from './player';
export {
  WEAPON_TUNING,
  createWeaponState,
  spreadRadius,
  stepWeapon,
  type ShooterInfo,
  type WeaponInternals,
  type WeaponSimState,
  type WeaponTuning,
} from './weapon';
export {
  TARGET_CYCLE,
  TARGET_SHAPES,
  TARGET_SIZE,
  TARGET_SURFACE,
  TARGET_TUNING,
  createTargets,
  hitTarget,
  raycastAll,
  raycastTargets,
  stepTargets,
  targetScale,
  type ShotHit,
  type TargetHit,
  type TargetKind,
  type TargetPart,
  type TargetPlate,
  type TargetShape,
  type TargetSim,
} from './targets';
