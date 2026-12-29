/**
 * Shooting targets: their exact shapes, how they react to hits, and ray tests against their moving
 * steel plates.
 *
 * Shapes are given in the target's own space: origin on the ground at the base, +Y up, face along
 * +Z. The moving part of every kind turns about a horizontal axis (the target's X axis) through its
 * pivot, so drawing a target needs only this scene graph:
 *
 *   group      position = target.position, rotation.y = target.yaw, scale = target.scale
 *   +- static parts (TARGET_SHAPES[kind].parts)
 *   `- pivot   position = (0, pivotHeight, 0), rotation.x = target.angle
 *      `- plate   centred at (0, plate.offsetY, 0), its faces along +-Z
 *
 * `TargetHit.local` is in the space of `pivot`, so bullet marks can be attached to it directly.
 *
 * Like on a real range, targets further from the spawn point are larger (`targetScale`): plate, stand
 * and hit shape grow together, about the point where the target stands. The motion is that of the
 * unscaled target, so every kind keeps its character.
 */
import type {
  CollisionWorld,
  RayHit,
  RaycastOptions,
  StaticCollider,
  SurfaceKind,
  TargetDef,
  Vec3Like,
} from '../core/contracts';
import { createRayHit, raycastInto } from './collision-world';
import { rayVsBox, rayVsDisc } from './rays';

export type TargetKind = 'gong' | 'plate' | 'spinner';

/** The kinds in the order in which targets of the map receive them. */
export const TARGET_CYCLE: readonly TargetKind[] = ['gong', 'plate', 'gong', 'spinner'];

export const TARGET_SURFACE: SurfaceKind = 'metal';

/** A part of a stand, in target space. Cylinders are upright. */
export type TargetPart =
  | {
      readonly shape: 'cylinder';
      readonly x: number;
      readonly z: number;
      readonly y0: number;
      readonly y1: number;
      readonly radius: number;
    }
  | {
      readonly shape: 'box';
      readonly x: number;
      readonly y: number;
      readonly z: number;
      readonly hx: number;
      readonly hy: number;
      readonly hz: number;
    };

export type TargetPlate =
  | { readonly shape: 'disc'; readonly radius: number; readonly thickness: number; readonly offsetY: number }
  | {
      readonly shape: 'box';
      readonly width: number;
      readonly height: number;
      readonly thickness: number;
      readonly offsetY: number;
    };

export interface TargetShape {
  /** Height of the turning axis above the ground. */
  readonly pivotHeight: number;
  /** The moving steel; `offsetY` is the height of its centre above the pivot at rest. */
  readonly plate: TargetPlate;
  /** The stand. Posts reach 0.25 m into the ground so that slopes do not expose their ends. */
  readonly parts: readonly TargetPart[];
}

export const TARGET_SHAPES: Readonly<Record<TargetKind, TargetShape>> = {
  /** Steel disc, centre 1.35 m above the ground, hanging on two chains from a frame. */
  gong: {
    pivotHeight: 1.87,
    plate: { shape: 'disc', radius: 0.25, thickness: 0.012, offsetY: -0.52 },
    parts: [
      { shape: 'cylinder', x: -0.45, z: 0, y0: -0.25, y1: 1.95, radius: 0.04 },
      { shape: 'cylinder', x: 0.45, z: 0, y0: -0.25, y1: 1.95, radius: 0.04 },
      { shape: 'box', x: 0, y: 1.9, z: 0, hx: 0.45, hy: 0.03, hz: 0.03 },
    ],
  },
  /** Knock-down plate, hinged at its bottom edge 0.5 m above the ground. */
  plate: {
    pivotHeight: 0.5,
    plate: { shape: 'box', width: 0.45, height: 0.75, thickness: 0.014, offsetY: 0.375 },
    parts: [
      { shape: 'cylinder', x: 0, z: 0, y0: -0.25, y1: 0.46, radius: 0.05 },
      { shape: 'box', x: 0, y: 0.47, z: 0, hx: 0.24, hy: 0.02, hz: 0.04 },
    ],
  },
  /** Paddle on a horizontal axle through its middle, 1.2 m above the ground, between two posts. */
  spinner: {
    pivotHeight: 1.2,
    plate: { shape: 'box', width: 0.2, height: 0.6, thickness: 0.014, offsetY: 0 },
    parts: [
      { shape: 'cylinder', x: -0.17, z: 0, y0: -0.25, y1: 1.25, radius: 0.025 },
      { shape: 'cylinder', x: 0.17, z: 0, y0: -0.25, y1: 1.25, radius: 0.025 },
    ],
  },
};

/** Up to `reference` metres from the spawn point a target has its plain size; it grows beyond. */
export const TARGET_SIZE = { reference: 32, largest: 1.8 };

/** How much larger than `TARGET_SHAPES` a target is that stands `distance` metres (on the map) away. */
export function targetScale(distance: number): number {
  if (!Number.isFinite(distance)) return 1;
  return Math.min(Math.max(distance / TARGET_SIZE.reference, 1), TARGET_SIZE.largest);
}

export const TARGET_TUNING = {
  gong: {
    /** Stiffness of the pendulum in 1/s^2 (gravity / length). */
    gravity: 18,
    /** Swing lost per second (1/s). */
    damping: 1.3,
    /** rad/s added by a hit of energy 1 on the disc's centre line. */
    impulse: 3.6,
    maxAngularVelocity: 6.5,
    /** The chains stop it here; it bounces back with `bounce` of its speed. */
    maxAngle: 1.45,
    bounce: 0.3,
  },
  plate: {
    /** How far it falls. */
    downAngle: (85 * Math.PI) / 180,
    /** rad/s from a hit: fixed part plus energy part. */
    impulse: 1.8,
    energyImpulse: 4,
    gravity: 16,
    /** Share of the speed kept when it bounces off its stop. */
    bounce: 0.25,
    downTime: 4,
    riseTime: 0.6,
  },
  spinner: {
    /** rad/s added by a hit of energy 1 at the paddle's end. */
    impulse: 20,
    /** Hits nearer to the axle than this share of the half height count as if they were this far. */
    minArm: 0.15,
    maxAngularVelocity: 40,
    damping: 0.8,
    /** Slow-down that does not depend on speed, so that it really stops. */
    friction: 0.4,
    /** The lower half is a little heavier: a weak pull (1/s^2) back to upright. */
    gravity: 6,
  },
};

/** One target with the state of its moving part. */
export interface TargetSim {
  readonly id: string;
  readonly kind: TargetKind;
  readonly position: Vec3Like;
  /** Facing yaw, equal to `rotation.y` of the model. */
  readonly yaw: number;
  /** Size relative to `TARGET_SHAPES`; fixed when the level is loaded. */
  readonly scale: number;
  /** `rotation.x` of the moving part. Negative: the upper side leans away from the shooter. */
  angle: number;
  angularVelocity: number;
  /** Knock-down plate only: true from the hit until it stands again. */
  down: boolean;
  phase: 'up' | 'falling' | 'down' | 'rising';
  phaseTime: number;
  /** Reactions so far. */
  hits: number;
}

export interface TargetHit {
  target: TargetSim;
  distance: number;
  point: Vec3Like;
  /** Unit normal of the struck face, towards the ray origin. */
  normal: Vec3Like;
  /** Hit position in the space of the moving part (origin at the pivot, +Z = the painted face), in the
   *  units of `TARGET_SHAPES`: the target's scale is taken out. */
  local: Vec3Like;
}

/** Result of `raycastAll`: what a bullet struck first. */
export interface ShotHit {
  /** For targets: kind 'collider', surface 'metal', colliderIndex -1. */
  hit: RayHit;
  /** Set when the moving part of a target was struck. */
  target: TargetHit | null;
}

/** The stand of a target as world-space colliders. */
function placeParts(target: TargetSim): StaticCollider[] {
  const cos = Math.cos(target.yaw);
  const sin = Math.sin(target.yaw);
  const { scale } = target;
  const { x, y, z } = target.position;
  return TARGET_SHAPES[target.kind].parts.map((part): StaticCollider => {
    const worldX = x + (part.x * cos + part.z * sin) * scale;
    const worldZ = z + (part.z * cos - part.x * sin) * scale;
    if (part.shape === 'cylinder') {
      return {
        shape: 'cylinder',
        x: worldX,
        z: worldZ,
        y0: y + part.y0 * scale,
        y1: y + part.y1 * scale,
        radius: part.radius * scale,
        surface: TARGET_SURFACE,
        walkable: false,
      };
    }
    return {
      shape: 'box',
      x: worldX,
      y: y + part.y * scale,
      z: worldZ,
      hx: part.hx * scale,
      hy: part.hy * scale,
      hz: part.hz * scale,
      yaw: target.yaw,
      surface: TARGET_SURFACE,
      walkable: false,
    };
  });
}

/**
 * Creates the targets of a level and adds their stands to the collision world. `spawn` is where the
 * player starts; the distance from there on the map sets each target's size.
 */
export function createTargets(
  defs: readonly TargetDef[],
  world: CollisionWorld,
  spawn: Pick<Vec3Like, 'x' | 'z'>,
): TargetSim[] {
  return defs.map((def, index) => {
    const target: TargetSim = {
      id: def.id,
      kind: TARGET_CYCLE[index % TARGET_CYCLE.length],
      position: { x: def.position.x, y: def.position.y, z: def.position.z },
      yaw: def.yaw,
      scale: targetScale(Math.hypot(def.position.x - spawn.x, def.position.z - spawn.z)),
      angle: 0,
      angularVelocity: 0,
      down: false,
      phase: 'up',
      phaseTime: 0,
      hits: 0,
    };
    for (const collider of placeParts(target)) world.addCollider(collider);
    return target;
  });
}

/* ------------------------------------------------------------------------------------------ */
/* Ray tests                                                                                   */
/* ------------------------------------------------------------------------------------------ */

const localOrigin: Vec3Like = { x: 0, y: 0, z: 0 };
const localDirection: Vec3Like = { x: 0, y: 0, z: 0 };
const localNormal: Vec3Like = { x: 0, y: 0, z: 0 };
const discCenter: Vec3Like = { x: 0, y: 0, z: 0 };
const FACE: Vec3Like = { x: 0, y: 0, z: 1 };

/** Rotates a world direction into the space of the moving part. */
function toLocal(target: TargetSim, x: number, y: number, z: number, out: Vec3Like): void {
  const cosYaw = Math.cos(target.yaw);
  const sinYaw = Math.sin(target.yaw);
  const cos = Math.cos(target.angle);
  const sin = Math.sin(target.angle);
  const tz = x * sinYaw + z * cosYaw;
  out.x = x * cosYaw - z * sinYaw;
  out.y = y * cos + tz * sin;
  out.z = -y * sin + tz * cos;
}

/** Rotates a direction of the moving part into world space. */
function toWorld(target: TargetSim, local: Vec3Like): Vec3Like {
  const cosYaw = Math.cos(target.yaw);
  const sinYaw = Math.sin(target.yaw);
  const cos = Math.cos(target.angle);
  const sin = Math.sin(target.angle);
  const ty = local.y * cos - local.z * sin;
  const tz = local.y * sin + local.z * cos;
  return { x: local.x * cosYaw + tz * sinYaw, y: ty, z: -local.x * sinYaw + tz * cosYaw };
}

/**
 * Prepares `localOrigin` / `localDirection` and returns the distance to the plate or Infinity. The test
 * runs in the target's own units, where the plate has its plain size and all distances are 1/scale.
 */
function rayVsPlate(target: TargetSim, origin: Vec3Like, direction: Vec3Like, maxDistance: number): number {
  const { pivotHeight, plate } = TARGET_SHAPES[target.kind];
  const { scale } = target;
  const { x, y, z } = target.position;
  toLocal(
    target,
    (origin.x - x) / scale,
    (origin.y - y) / scale - pivotHeight,
    (origin.z - z) / scale,
    localOrigin,
  );
  const range = maxDistance / scale;
  toLocal(target, direction.x, direction.y, direction.z, localDirection);
  if (plate.shape === 'disc') {
    discCenter.y = plate.offsetY;
    discCenter.z = (localOrigin.z >= 0 ? 0.5 : -0.5) * plate.thickness;
    return scale * rayVsDisc(localOrigin, localDirection, discCenter, FACE, plate.radius, range, localNormal);
  }
  const box = PLATE_BOXES[target.kind];
  return box ? scale * rayVsBox(localOrigin, localDirection, box, range, localNormal) : Infinity;
}

function plateBox(kind: TargetKind) {
  const { plate } = TARGET_SHAPES[kind];
  if (plate.shape !== 'box') return null;
  return {
    x: 0,
    y: plate.offsetY,
    z: 0,
    hx: plate.width / 2,
    hy: plate.height / 2,
    hz: plate.thickness / 2,
    yaw: 0,
  };
}
const PLATE_BOXES = { gong: plateBox('gong'), plate: plateBox('plate'), spinner: plateBox('spinner') };

/**
 * Nearest moving target part along the ray, in its current pose, or null. Plates that are down
 * (or falling, or rising) are skipped: bullets pass through to the world behind them.
 */
export function raycastTargets(
  targets: readonly TargetSim[],
  origin: Vec3Like,
  direction: Vec3Like,
  maxDistance: number,
): TargetHit | null {
  let best = maxDistance;
  let nearest: TargetSim | null = null;
  for (const target of targets) {
    if (target.down) continue;
    const distance = rayVsPlate(target, origin, direction, best);
    if (distance === Infinity || (nearest && distance >= best)) continue;
    best = distance;
    nearest = target;
  }
  if (!nearest) return null;
  rayVsPlate(nearest, origin, direction, Infinity); // fills the scratch data for the winner
  const depth = best / nearest.scale;
  return {
    target: nearest,
    distance: best,
    point: {
      x: origin.x + direction.x * best,
      y: origin.y + direction.y * best,
      z: origin.z + direction.z * best,
    },
    normal: toWorld(nearest, localNormal),
    local: {
      x: localOrigin.x + localDirection.x * depth,
      y: localOrigin.y + localDirection.y * depth,
      z: localOrigin.z + localDirection.z * depth,
    },
  };
}

const worldHit = createRayHit();

/** What a bullet strikes first: the static world or a target. Null when it flies out of the level. */
export function raycastAll(
  world: CollisionWorld,
  targets: readonly TargetSim[],
  origin: Vec3Like,
  direction: Vec3Like,
  maxDistance: number,
  options?: RaycastOptions,
): ShotHit | null {
  const found = raycastInto(world, origin, direction, maxDistance, options?.stopAtWater ?? false, worldHit);
  const target = raycastTargets(targets, origin, direction, found ? worldHit.distance : maxDistance);
  if (target) {
    return {
      hit: {
        distance: target.distance,
        point: { ...target.point },
        normal: { ...target.normal },
        surface: TARGET_SURFACE,
        kind: 'collider',
        colliderIndex: -1,
      },
      target,
    };
  }
  if (!found) return null;
  return { hit: { ...worldHit, point: { ...worldHit.point }, normal: { ...worldHit.normal } }, target: null };
}

/* ------------------------------------------------------------------------------------------ */
/* Reactions                                                                                   */
/* ------------------------------------------------------------------------------------------ */

const clamp = (value: number, min: number, max: number): number => Math.min(Math.max(value, min), max);

/**
 * Applies a bullet's push. `direction` is the bullet's flight direction (unit, world space),
 * `energy` is 0..1. Returns whether the target reacted: a plate that is not standing ignores hits,
 * and a standing one cannot fall forwards when it is hit from behind.
 */
export function hitTarget(target: TargetSim, hit: TargetHit, direction: Vec3Like, energy: number): boolean {
  const power = clamp(Number.isFinite(energy) ? energy : 0, 0, 1);
  toLocal(target, direction.x, direction.y, direction.z, localDirection);
  /** Share of the push that acts square to the plate; negative = pushed away from its face. */
  const square = localDirection.z;
  const { plate } = TARGET_SHAPES[target.kind];

  if (target.kind === 'plate') {
    const { impulse, energyImpulse } = TARGET_TUNING.plate;
    if (target.down || square >= 0) return false;
    target.down = true;
    target.phase = 'falling';
    target.phaseTime = 0;
    target.angularVelocity = -(impulse + energyImpulse * power * clamp(hit.local.y / 0.75, 0, 1));
  } else if (target.kind === 'gong') {
    const { impulse, maxAngularVelocity } = TARGET_TUNING.gong;
    const arm = hit.local.y / Math.abs(plate.offsetY);
    target.angularVelocity = clamp(
      target.angularVelocity + impulse * power * arm * square,
      -maxAngularVelocity,
      maxAngularVelocity,
    );
  } else {
    const { impulse, minArm, maxAngularVelocity } = TARGET_TUNING.spinner;
    const arm = plate.shape === 'box' ? hit.local.y / (plate.height / 2) : 0;
    const leverage = arm < 0 ? Math.min(arm, -minArm) : Math.max(arm, minArm);
    target.angularVelocity = clamp(
      target.angularVelocity + impulse * power * leverage * square,
      -maxAngularVelocity,
      maxAngularVelocity,
    );
  }
  target.hits += 1;
  return true;
}

/** Longest integration step; longer `dt` values are cut into pieces. */
const MAX_STEP = 1 / 120;

/** Advances all moving parts. */
export function stepTargets(targets: readonly TargetSim[], dt: number): void {
  if (!(dt > 0) || !Number.isFinite(dt)) return;
  const pieces = Math.ceil(dt / MAX_STEP - 1e-9);
  const h = dt / pieces;
  for (const target of targets) {
    if (target.phase === 'up' && target.angle === 0 && target.angularVelocity === 0) continue;
    for (let i = 0; i < pieces; i += 1) {
      if (target.kind === 'gong') stepGong(target, h);
      else if (target.kind === 'plate') stepPlate(target, h);
      else stepSpinner(target, h);
    }
  }
}

function restWhenSlow(target: TargetSim, angle: number, speed: number): void {
  if (Math.abs(target.angle) < angle && Math.abs(target.angularVelocity) < speed) {
    target.angle = 0;
    target.angularVelocity = 0;
  }
}

function stepGong(target: TargetSim, h: number): void {
  const { gravity, damping, maxAngle, bounce } = TARGET_TUNING.gong;
  target.angularVelocity -= gravity * Math.sin(target.angle) * h;
  target.angularVelocity *= Math.exp(-damping * h);
  target.angle += target.angularVelocity * h;
  if (Math.abs(target.angle) > maxAngle) {
    target.angle = clamp(target.angle, -maxAngle, maxAngle);
    target.angularVelocity *= -bounce;
  }
  restWhenSlow(target, 0.002, 0.008);
}

function stepSpinner(target: TargetSim, h: number): void {
  const { gravity, damping, friction } = TARGET_TUNING.spinner;
  target.angularVelocity -= gravity * Math.sin(target.angle) * h;
  target.angularVelocity *= Math.exp(-damping * h);
  const speed = Math.abs(target.angularVelocity);
  target.angularVelocity *= speed > friction * h ? 1 - (friction * h) / speed : 0;
  target.angle += target.angularVelocity * h;
  // Keep the angle in one turn; the drawn pose is the same.
  if (target.angle > Math.PI) target.angle -= 2 * Math.PI;
  else if (target.angle < -Math.PI) target.angle += 2 * Math.PI;
  restWhenSlow(target, 0.07, 0.03);
}

function stepPlate(target: TargetSim, h: number): void {
  const { downAngle, gravity, bounce, downTime, riseTime } = TARGET_TUNING.plate;
  target.phaseTime += h;
  if (target.phase === 'falling') {
    target.angularVelocity -= gravity * Math.sin(Math.abs(target.angle)) * h;
    target.angle = Math.min(target.angle + target.angularVelocity * h, 0);
    if (target.angle <= -downAngle) {
      target.angle = -downAngle;
      target.angularVelocity *= -bounce;
      if (target.angularVelocity < 0.4) enterPhase(target, 'down');
    }
  } else if (target.phase === 'down') {
    if (target.phaseTime >= downTime - 1e-9) enterPhase(target, 'rising');
  } else if (target.phase === 'rising') {
    const t = Math.min(target.phaseTime / riseTime, 1);
    const eased = t * t * (3 - 2 * t);
    const before = target.angle;
    target.angle = -downAngle * (1 - eased);
    target.angularVelocity = (target.angle - before) / h;
    if (t >= 1 - 1e-9) {
      target.angle = 0;
      target.down = false;
      enterPhase(target, 'up');
    }
  }
}

function enterPhase(target: TargetSim, phase: TargetSim['phase']): void {
  target.phase = phase;
  target.phaseTime = 0;
  target.angularVelocity = 0;
}
