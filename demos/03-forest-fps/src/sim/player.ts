/**
 * First-person player movement: a kinematic upright capsule, treated as a circle in X/Z plus a
 * feet height. One call of `stepPlayer` advances it by one fixed step. Pure and deterministic.
 *
 * Order inside a step: read the input -> jump -> accelerate -> move sideways (terrain walls, then
 * colliders, then level bounds) -> move vertically (land, follow the ground, fall) -> eye height
 * and footsteps. Long or fast steps are cut into pieces short enough that nothing can be skipped.
 */
import type {
  CollisionWorld,
  PlayerEvent,
  PlayerInput,
  PlayerState,
  SpawnDef,
  StaticCollider,
  SurfaceKind,
  Vec3Like,
} from '../core/contracts';
import { stepSpring, type Spring } from './spring';

export const PLAYER_TUNING = {
  /** Body: radius and height of the capsule, eye height above the feet (metres). */
  radius: 0.35,
  height: 1.8,
  eyeHeight: 1.7,

  /** Ground speeds in m/s and their share when walking sideways or backwards. */
  walkSpeed: 4.3,
  sprintSpeed: 6.8,
  sideFactor: 0.9,
  backFactor: 0.75,
  /** m/s^2 towards the wished velocity while there is input. */
  groundAcceleration: 45,
  /** 1/s without input; below `stopSpeed` the braking stays constant so that stops are crisp. */
  groundFriction: 10,
  stopSpeed: 3.5,

  gravity: 22,
  airAcceleration: 12,
  maxFallSpeed: 40,

  /** Take-off speed in m/s (apex = jumpSpeed^2 / (2 * gravity) = 1.08 m). */
  jumpSpeed: 6.9,
  /** A jump press this long before landing still counts. */
  jumpBuffer: 0.12,
  /** Jumping is still possible this long after walking off an edge. */
  coyoteTime: 0.1,

  /** The feet stay on ground that drops away by at most this much. */
  snapDown: 0.3,
  /** Walkable tops up to this height above the feet are stepped onto. */
  stepHeight: 0.35,
  /** Any top up to this height above the feet is stepped onto (kerbs, edges after a jump). */
  tripHeight: 0.15,
  /** Terrain steeper than this cannot be walked up; the player slides down it. */
  maxSlopeDeg: 50,
  maxSlideSpeed: 9,

  /** Speed multiplier in water: 1 at depth 0, falling to `wadeSlowest` at `wadeSlowestDepth`. */
  wadeSlowest: 0.45,
  wadeSlowestDepth: 1.0,
  maxSprintDepth: 0.5,
  /** Jump take-off falls to zero at this depth. */
  maxJumpDepth: 1.0,
  /** Feet deeper than this make wading footsteps. */
  wadingDepth: 0.05,
  /** True: stop the player at `maxWadeDepth` instead of letting him wade anywhere. */
  blockDeepWater: false,
  maxWadeDepth: 0.4,

  /** Landing dip of the eyes: largest dip, impact speeds where it starts and is full, spring. */
  maxDip: 0.12,
  dipMinSpeed: 3,
  dipMaxSpeed: 12,
  dipStiffness: 24,
  /** Speed (1/s) at which the eyes catch up after a step up or down. */
  stepSmoothing: 14,

  /** `land` is reported only after at least this long in the air. */
  minLandAirTime: 0.15,
  /** Metres per stride (two footfalls) at walking and at sprint speed. */
  walkStride: 1.5,
  sprintStride: 2.1,

  maxPitch: 1.55,
};

export type PlayerTuning = typeof PLAYER_TUNING;

/** What the movement code must remember between steps besides the public `PlayerState`. */
export interface PlayerInternals {
  /** Jump key at the previous step, to find new presses. */
  jumpHeld: boolean;
  /** Seconds a jump press stays valid. */
  jumpBuffer: number;
  /** Seconds since the feet stood on walkable ground; very large after a jump. */
  sinceGrounded: number;
  /** In contact with terrain that is too steep to stand on. */
  sliding: boolean;
  /** Surface under the feet; null = the terrain. */
  supportSurface: SurfaceKind | null;
  /** Landing dip of the eyes in metres. */
  dip: Spring;
  /** Eye offset left over from the last step up (negative) or down (positive). */
  stepOffset: number;
}

/** `PlayerState` plus the memory of the movement code. `createPlayerState` returns this. */
export interface PlayerSimState extends PlayerState {
  sim: PlayerInternals;
}

function createInternals(): PlayerInternals {
  return {
    jumpHeld: false,
    jumpBuffer: 0,
    sinceGrounded: 0,
    sliding: false,
    supportSurface: null,
    dip: { value: 0, velocity: 0 },
    stepOffset: 0,
  };
}

/** A player standing at the spawn point. */
export function createPlayerState(spawn: SpawnDef): PlayerSimState {
  return {
    position: { x: spawn.position.x, y: spawn.position.y, z: spawn.position.z },
    velocity: { x: 0, y: 0, z: 0 },
    yaw: spawn.yaw,
    pitch: 0,
    grounded: true,
    sprinting: false,
    eyeHeight: PLAYER_TUNING.eyeHeight,
    speed: 0,
    waterDepth: 0,
    stepPhase: 0,
    airTime: 0,
    sim: createInternals(),
  };
}

/** Puts the player somewhere else, standing still, and forgets jumps, dips and slides. */
export function placePlayer(
  state: PlayerState,
  x: number,
  y: number,
  z: number,
  yaw = state.yaw,
  pitch = state.pitch,
): void {
  state.position.x = x;
  state.position.y = y;
  state.position.z = z;
  state.velocity.x = 0;
  state.velocity.y = 0;
  state.velocity.z = 0;
  state.yaw = yaw;
  state.pitch = pitch;
  state.grounded = true;
  state.sprinting = false;
  state.eyeHeight = PLAYER_TUNING.eyeHeight;
  state.speed = 0;
  state.airTime = 0;
  (state as PlayerSimState).sim = createInternals();
}

/* ------------------------------------------------------------------------------------------ */
/* Scratch data (module level: no allocations per step)                                        */
/* ------------------------------------------------------------------------------------------ */

/** Gap kept free so that touching is not counted as overlapping. */
const SKIN = 1e-4;
/** Seconds; not Infinity, so that the state survives a trip through JSON. */
const LONG_AGO = 1e6;
const RESOLVE_ITERATIONS = 8;
const near: number[] = [];
const normal: Vec3Like = { x: 0, y: 1, z: 0 };
/** Result of `overlap`: push direction (unit, away from the collider). */
const push = { x: 0, z: 0 };
/** Result of `findSupport`. */
const support = { height: 0, collider: -1 };

const finite = (value: number): number => (Number.isFinite(value) ? value : 0);
const clamp = (value: number, min: number, max: number): number => Math.min(Math.max(value, min), max);
const bottomOf = (c: StaticCollider): number => (c.shape === 'cylinder' ? c.y0 : c.y - c.hy);
const topOf = (c: StaticCollider): number => (c.shape === 'cylinder' ? c.y1 : c.y + c.hy);

/**
 * How deep a circle reaches into the collider's X/Z footprint (<= 0: apart). Writes the direction
 * that separates them fastest to `push`.
 */
function overlap(c: StaticCollider, x: number, z: number, radius: number): number {
  const dx = x - c.x;
  const dz = z - c.z;
  if (c.shape === 'cylinder') {
    const distance = Math.sqrt(dx * dx + dz * dz);
    push.x = distance > 1e-9 ? dx / distance : 1;
    push.z = distance > 1e-9 ? dz / distance : 0;
    return c.radius + radius - distance;
  }
  const cos = Math.cos(c.yaw);
  const sin = Math.sin(c.yaw);
  const lx = dx * cos - dz * sin;
  const lz = dx * sin + dz * cos;
  const ox = lx - clamp(lx, -c.hx, c.hx);
  const oz = lz - clamp(lz, -c.hz, c.hz);
  const outside = Math.sqrt(ox * ox + oz * oz);
  let nx: number;
  let nz: number;
  let depth: number;
  if (outside > 1e-9) {
    nx = ox / outside;
    nz = oz / outside;
    depth = radius - outside;
  } else {
    // The centre itself is inside: leave through the nearest side.
    const toX = c.hx - Math.abs(lx);
    const toZ = c.hz - Math.abs(lz);
    nx = toX <= toZ ? (lx < 0 ? -1 : 1) : 0;
    nz = toX <= toZ ? 0 : lz < 0 ? -1 : 1;
    depth = radius + Math.min(toX, toZ);
  }
  push.x = nx * cos + nz * sin;
  push.z = -nx * sin + nz * cos;
  return depth;
}

/** Highest top above the feet that is stepped onto instead of being an obstacle. */
function stepAllowance(c: StaticCollider, grounded: boolean, tuning: PlayerTuning): number {
  return grounded && c.walkable ? tuning.stepHeight : tuning.tripHeight;
}

/** True when the collider blocks a body whose feet are at `feet` from moving sideways. */
function blocks(c: StaticCollider, feet: number, grounded: boolean, tuning: PlayerTuning): boolean {
  return (
    topOf(c) > feet + stepAllowance(c, grounded, tuning) + SKIN && bottomOf(c) < feet + tuning.height - SKIN
  );
}

/** Deepest overlap with a blocking collider at a position (0 when free). Uses `near`. */
function deepestOverlap(
  world: CollisionWorld,
  x: number,
  z: number,
  feet: number,
  grounded: boolean,
  tuning: PlayerTuning,
): number {
  let deepest = 0;
  for (const index of near) {
    const c = world.colliders[index];
    if (blocks(c, feet, grounded, tuning)) deepest = Math.max(deepest, overlap(c, x, z, tuning.radius));
  }
  return deepest;
}

/** Finds what carries the feet at (x, z): the terrain or the highest reachable collider top. */
function findSupport(
  world: CollisionWorld,
  x: number,
  z: number,
  feet: number,
  grounded: boolean,
  tuning: PlayerTuning,
): void {
  support.height = world.heightAt(x, z);
  support.collider = -1;
  for (const index of near) {
    const c = world.colliders[index];
    const top = topOf(c);
    if (top <= support.height || top > feet + stepAllowance(c, grounded, tuning) + SKIN) continue;
    if (overlap(c, x, z, tuning.radius) <= SKIN) continue;
    support.height = top;
    support.collider = index;
  }
}

function isSteep(world: CollisionWorld, x: number, z: number, minNormalY: number): boolean {
  world.normalAt(x, z, normal);
  return normal.y < minNormalY;
}

/* ------------------------------------------------------------------------------------------ */
/* The step                                                                                    */
/* ------------------------------------------------------------------------------------------ */

/**
 * Advances the player by one fixed step. Mutates `state`; appends what happened to `events`.
 * A `dt` that is not positive does nothing.
 */
export function stepPlayer(
  state: PlayerState,
  input: PlayerInput,
  world: CollisionWorld,
  dt: number,
  events: PlayerEvent[],
  tuning: PlayerTuning = PLAYER_TUNING,
): void {
  if (!(dt > 0) || !Number.isFinite(dt)) return;
  const holder = state as PlayerSimState;
  holder.sim ??= createInternals();
  const sim = holder.sim;
  const { position, velocity } = state;

  state.yaw = finite(input.yaw);
  state.pitch = clamp(finite(input.pitch), -tuning.maxPitch, tuning.maxPitch);

  // --- Input -------------------------------------------------------------------------------
  let moveX = clamp(finite(input.moveX), -1, 1);
  let moveZ = clamp(finite(input.moveZ), -1, 1);
  const length = Math.sqrt(moveX * moveX + moveZ * moveZ);
  const amount = Math.min(length, 1);
  if (length > 0) {
    moveX /= length;
    moveZ /= length;
  }
  const hasInput = amount > 0.01;
  const forward = moveZ >= 0.5;

  if (input.jump && !sim.jumpHeld) sim.jumpBuffer = tuning.jumpBuffer;
  sim.jumpHeld = input.jump;

  const waterLevel = world.waterLevel;
  state.waterDepth = waterLevel === null ? 0 : Math.max(0, waterLevel - position.y);

  // --- Jump --------------------------------------------------------------------------------
  if (sim.jumpBuffer > 0 && (state.grounded || sim.sinceGrounded <= tuning.coyoteTime + 1e-9)) {
    const takeOff = tuning.jumpSpeed * clamp(1 - state.waterDepth / tuning.maxJumpDepth, 0, 1);
    sim.jumpBuffer = 0;
    if (takeOff > 0.5) {
      velocity.y = takeOff;
      state.grounded = false;
      sim.sliding = false;
      sim.sinceGrounded = LONG_AGO;
      events.push({ type: 'jump' });
    }
  }
  sim.jumpBuffer = Math.max(0, sim.jumpBuffer - dt);

  // --- Horizontal velocity -------------------------------------------------------------------
  if (state.grounded) {
    state.sprinting = input.sprint && hasInput && forward && state.waterDepth <= tuning.maxSprintDepth;
  } else if (!input.sprint || !hasInput || !forward) {
    state.sprinting = false; // a sprint can be carried through a jump, but not started in the air
  }

  // 1 forwards (diagonals included), `sideFactor` sideways, `backFactor` backwards.
  const directionFactor =
    moveZ >= 0
      ? tuning.sideFactor + (1 - tuning.sideFactor) * Math.min(moveZ * 2, 1)
      : tuning.sideFactor + (tuning.backFactor - tuning.sideFactor) * Math.min(-moveZ * 2, 1);
  const wadeFactor = 1 - (1 - tuning.wadeSlowest) * clamp(state.waterDepth / tuning.wadeSlowestDepth, 0, 1);
  const wishSpeed =
    (state.sprinting ? tuning.sprintSpeed : tuning.walkSpeed) * directionFactor * wadeFactor * amount;
  const sinYaw = Math.sin(state.yaw);
  const cosYaw = Math.cos(state.yaw);
  const wishX = hasInput ? (moveX * cosYaw - moveZ * sinYaw) * wishSpeed : 0;
  const wishZ = hasInput ? (-moveX * sinYaw - moveZ * cosYaw) * wishSpeed : 0;

  if (sim.sliding) {
    // Steep ground: gravity pulls along the slope and steering cannot work against it.
    world.normalAt(position.x, position.z, normal);
    const slope = Math.sqrt(normal.x * normal.x + normal.z * normal.z);
    const downX = slope > 1e-6 ? normal.x / slope : 0;
    const downZ = slope > 1e-6 ? normal.z / slope : 0;
    velocity.x += tuning.gravity * normal.y * normal.x * dt;
    velocity.z += tuning.gravity * normal.y * normal.z * dt;
    if (hasInput) {
      // The keys steer across the slope and may add speed downhill, but they never brake.
      const downhill = velocity.x * downX + velocity.z * downZ;
      const missing = Math.max(downhill - (wishX * downX + wishZ * downZ), 0);
      approach(velocity, wishX + downX * missing, wishZ + downZ * missing, tuning.airAcceleration * dt);
    }
    const speed = Math.sqrt(velocity.x * velocity.x + velocity.z * velocity.z);
    if (speed > tuning.maxSlideSpeed) {
      velocity.x *= tuning.maxSlideSpeed / speed;
      velocity.z *= tuning.maxSlideSpeed / speed;
    }
  } else if (state.grounded) {
    if (hasInput) {
      approach(velocity, wishX, wishZ, tuning.groundAcceleration * dt);
    } else {
      const speed = Math.sqrt(velocity.x * velocity.x + velocity.z * velocity.z);
      const drop = Math.max(speed, tuning.stopSpeed) * tuning.groundFriction * dt;
      const keep = speed > drop ? (speed - drop) / speed : 0;
      velocity.x *= keep;
      velocity.z *= keep;
    }
  } else if (hasInput) {
    // Pulling the velocity towards a wish of at most sprint speed can never exceed that speed.
    approach(velocity, wishX, wishZ, tuning.airAcceleration * dt);
  }

  // --- Movement in short pieces ----------------------------------------------------------------
  const horizontal = Math.sqrt(velocity.x * velocity.x + velocity.z * velocity.z) * dt;
  const vertical = state.grounded ? 0 : (Math.abs(velocity.y) + tuning.gravity * dt) * dt;
  const pieces = Math.min(
    Math.max(Math.ceil(horizontal / (tuning.radius * 0.4)), Math.ceil(vertical / 0.25), 1),
    1000,
  );
  const startX = position.x;
  const startZ = position.z;
  const pieceDt = dt / pieces;
  const reach = tuning.radius + horizontal + 0.5;
  near.length = 0;
  world.queryCircle(startX, startZ, reach, near);
  for (let i = 0; i < pieces; i += 1) movePiece(state, sim, world, pieceDt, events, tuning);

  // --- What the rest of the game reads ---------------------------------------------------------
  state.waterDepth = waterLevel === null ? 0 : Math.max(0, waterLevel - position.y);
  state.speed = Math.sqrt(velocity.x * velocity.x + velocity.z * velocity.z);

  stepSpring(sim.dip, tuning.dipStiffness, dt);
  sim.stepOffset *= Math.exp(-tuning.stepSmoothing * dt);
  if (Math.abs(sim.stepOffset) < 1e-5) sim.stepOffset = 0;
  state.eyeHeight = tuning.eyeHeight + sim.stepOffset - Math.min(sim.dip.value, tuning.maxDip);

  if (state.grounded) {
    const dx = position.x - startX;
    const dz = position.z - startZ;
    advanceFootsteps(state, sim, world, Math.sqrt(dx * dx + dz * dz), events, tuning);
  }
}

/** Moves the horizontal velocity towards a wished velocity by at most `maxChange`. */
function approach(velocity: Vec3Like, wishX: number, wishZ: number, maxChange: number): void {
  const dx = wishX - velocity.x;
  const dz = wishZ - velocity.z;
  const distance = Math.sqrt(dx * dx + dz * dz);
  const share = distance > maxChange ? maxChange / distance : 1;
  velocity.x += dx * share;
  velocity.z += dz * share;
}

function advanceFootsteps(
  state: PlayerState,
  sim: PlayerInternals,
  world: CollisionWorld,
  distance: number,
  events: PlayerEvent[],
  tuning: PlayerTuning,
): void {
  if (distance <= 1e-6) return;
  const pace = clamp((state.speed - tuning.walkSpeed) / (tuning.sprintSpeed - tuning.walkSpeed), 0, 1);
  const stride = tuning.walkStride + (tuning.sprintStride - tuning.walkStride) * pace;
  const before = Math.floor(state.stepPhase * 2);
  state.stepPhase += distance / stride;
  const after = Math.floor(state.stepPhase * 2);
  for (let footfall = before + 1; footfall <= after; footfall += 1) {
    events.push({
      type: 'footstep',
      surface: sim.supportSurface ?? world.surfaceAt(state.position.x, state.position.z),
      wading: state.waterDepth > tuning.wadingDepth,
      foot: footfall % 2 === 0 ? 0 : 1,
    });
  }
}

/** Moves the body for one short piece of the step. `near` holds the colliders within reach. */
function movePiece(
  state: PlayerState,
  sim: PlayerInternals,
  world: CollisionWorld,
  dt: number,
  events: PlayerEvent[],
  tuning: PlayerTuning,
): void {
  const { position, velocity } = state;
  const fromX = position.x;
  const fromZ = position.z;
  const feet = position.y;
  const minNormalY = Math.cos((tuning.maxSlopeDeg * Math.PI) / 180);

  moveSideways(state, world, dt, minNormalY, tuning);

  // Walking uphill under something low (a bridge near its bank): stop instead of being squeezed.
  if (state.grounded) {
    findSupport(world, position.x, position.z, feet, true, tuning);
    if (support.height > feet && hitsCeiling(world, position.x, position.z, feet, support.height, tuning)) {
      position.x = fromX;
      position.z = fromZ;
      velocity.x = 0;
      velocity.z = 0;
    }
  }

  // --- Vertical ---------------------------------------------------------------------------------
  const wasGrounded = state.grounded;
  const wasSliding = sim.sliding;
  let nextY = feet;
  if (!wasGrounded && !wasSliding) {
    nextY = feet + velocity.y * dt - 0.5 * tuning.gravity * dt * dt;
    velocity.y = Math.max(velocity.y - tuning.gravity * dt, -tuning.maxFallSpeed);
    if (nextY > feet) nextY = stopAtCeiling(state, world, feet, nextY, tuning);
  }
  const impact = -velocity.y;
  const rising = !wasGrounded && !wasSliding && nextY > feet;

  findSupport(world, position.x, position.z, feet, wasGrounded, tuning);
  const ground = support.height;
  const onTerrain = support.collider < 0;
  const steep = onTerrain && isSteep(world, position.x, position.z, minNormalY);

  let contact: boolean;
  if (wasGrounded || wasSliding) contact = ground >= feet - tuning.snapDown;
  else if (rising) contact = onTerrain && nextY <= ground;
  else contact = nextY <= ground;

  if (!contact) {
    if (wasGrounded || wasSliding) velocity.y = wasSliding ? Math.min(velocity.y, 0) : 0;
    position.y = Math.max(nextY, world.heightAt(position.x, position.z));
    state.grounded = false;
    sim.sliding = false;
    sim.supportSurface = null;
    sim.sinceGrounded += dt;
    state.airTime += dt;
    return;
  }

  if (wasGrounded) smoothStep(position, sim, fromX, fromZ, ground, tuning);
  else if (!wasSliding) {
    if (state.airTime > tuning.minLandAirTime) {
      const surface = onTerrain
        ? world.surfaceAt(position.x, position.z)
        : world.colliders[support.collider].surface;
      events.push({ type: 'land', speed: Math.max(impact, 0), surface });
    }
    const strength = clamp((impact - tuning.dipMinSpeed) / (tuning.dipMaxSpeed - tuning.dipMinSpeed), 0, 1);
    // This impulse makes the spring peak at `strength * maxDip`.
    sim.dip.velocity += strength * tuning.maxDip * Math.E * tuning.dipStiffness;
  }
  position.y = ground;
  state.airTime = 0;
  sim.supportSurface = onTerrain ? null : world.colliders[support.collider].surface;
  if (steep) {
    if (!wasSliding && !wasGrounded) {
      // Landing on a cliff: the part of the fall that points into the slope is lost.
      const into = velocity.x * normal.x + velocity.y * normal.y + velocity.z * normal.z;
      if (into < 0) {
        velocity.x -= normal.x * into;
        velocity.z -= normal.z * into;
      }
    }
    velocity.y = -(velocity.x * normal.x + velocity.z * normal.z) / normal.y;
    state.grounded = false;
    sim.sliding = true;
    sim.sinceGrounded += dt;
  } else {
    velocity.y = 0;
    state.grounded = true;
    sim.sliding = false;
    sim.sinceGrounded = 0;
  }
}

/** Hides sudden steps from the eyes: keeps the difference in `stepOffset`, which fades quickly. */
function smoothStep(
  position: Vec3Like,
  sim: PlayerInternals,
  fromX: number,
  fromZ: number,
  ground: number,
  tuning: PlayerTuning,
): void {
  const rise = ground - position.y;
  const dx = position.x - fromX;
  const dz = position.z - fromZ;
  // A slope explains some rise; only the rest is a step.
  const slopeRise = 1.2 * Math.sqrt(dx * dx + dz * dz) + 0.02;
  if (Math.abs(rise) <= slopeRise) return;
  sim.stepOffset = clamp(sim.stepOffset - rise, -tuning.stepHeight, tuning.stepHeight);
}

/** True when lifting the feet from `feet` to `ground` would push the head into a collider. */
function hitsCeiling(
  world: CollisionWorld,
  x: number,
  z: number,
  feet: number,
  ground: number,
  tuning: PlayerTuning,
): boolean {
  for (const index of near) {
    const c = world.colliders[index];
    const bottom = bottomOf(c);
    if (bottom < feet + tuning.height - SKIN || bottom >= ground + tuning.height - SKIN) continue;
    if (overlap(c, x, z, tuning.radius) > SKIN) return true;
  }
  return false;
}

/** Upward motion ends where the head meets the underside of a collider. Returns the feet height. */
function stopAtCeiling(
  state: PlayerState,
  world: CollisionWorld,
  feet: number,
  nextY: number,
  tuning: PlayerTuning,
): number {
  let y = nextY;
  for (const index of near) {
    const c = world.colliders[index];
    const bottom = bottomOf(c);
    if (bottom < feet + tuning.height - SKIN || bottom >= y + tuning.height) continue;
    if (overlap(c, state.position.x, state.position.z, tuning.radius) <= SKIN) continue;
    y = Math.max(feet, bottom - tuning.height);
    state.velocity.y = Math.min(state.velocity.y, 0);
  }
  return y;
}

/** Moves in X/Z and slides along steep terrain, colliders and the level bounds. */
function moveSideways(
  state: PlayerState,
  world: CollisionWorld,
  dt: number,
  minNormalY: number,
  tuning: PlayerTuning,
): void {
  const { position, velocity } = state;
  const { radius } = tuning;
  const { playableMin, playableMax } = world.bounds;
  const fromX = position.x;
  const fromZ = position.z;
  const feet = position.y;
  let x = fromX + velocity.x * dt;
  let z = fromZ + velocity.z * dt;

  // Steep terrain that rises above the feet acts as a wall across the slope direction.
  if (world.heightAt(x, z) > feet + SKIN && isSteep(world, x, z, minNormalY)) {
    slideAlong(velocity, normal.x, normal.z);
    x = fromX + velocity.x * dt;
    z = fromZ + velocity.z * dt;
    if (world.heightAt(x, z) > feet + 0.01 && isSteep(world, x, z, minNormalY)) {
      x = fromX;
      z = fromZ;
    }
  }
  if (tuning.blockDeepWater && state.grounded && isTooDeep(world, fromX, fromZ, x, z, feet, tuning)) {
    world.normalAt(x, z, normal);
    slideAlong(velocity, -normal.x, -normal.z);
    x = fromX + velocity.x * dt;
    z = fromZ + velocity.z * dt;
    if (isTooDeep(world, fromX, fromZ, x, z, feet, tuning)) {
      x = fromX;
      z = fromZ;
      velocity.x = 0;
      velocity.z = 0;
    }
  }

  // Push the circle out of everything it overlaps. Repeating this settles corners and gaps.
  let contacts = 0;
  for (let iteration = 0; iteration < RESOLVE_ITERATIONS; iteration += 1) {
    let moved = false;
    for (const index of near) {
      const c = world.colliders[index];
      if (!blocks(c, feet, state.grounded, tuning)) continue;
      const depth = overlap(c, x, z, radius);
      if (depth <= 0) continue;
      x += push.x * depth;
      z += push.z * depth;
      slideAlong(velocity, push.x, push.z);
      moved = moved || depth > 1e-9;
      contacts += 1;
    }
    const minX = playableMin.x + radius;
    const maxX = playableMax.x - radius;
    const minZ = playableMin.z + radius;
    const maxZ = playableMax.z - radius;
    if (x < minX) {
      x = minX;
      velocity.x = Math.max(velocity.x, 0);
    } else if (x > maxX) {
      x = maxX;
      velocity.x = Math.min(velocity.x, 0);
    }
    if (z < minZ) {
      z = minZ;
      velocity.z = Math.max(velocity.z, 0);
    } else if (z > maxZ) {
      z = maxZ;
      velocity.z = Math.min(velocity.z, 0);
    }
    if (!moved) break;
  }

  if (contacts > 1) {
    // Wedged between obstacles: if the pushes did not agree, stay where there was room.
    const left = deepestOverlap(world, x, z, feet, state.grounded, tuning);
    if (left > 1e-3 && deepestOverlap(world, fromX, fromZ, feet, state.grounded, tuning) < left) {
      x = fromX;
      z = fromZ;
      velocity.x = 0;
      velocity.z = 0;
    }
  }
  position.x = x;
  position.z = z;
}

/** Removes the part of the horizontal velocity that points against the direction (nx, nz). */
function slideAlong(velocity: Vec3Like, nx: number, nz: number): void {
  const lengthSquared = nx * nx + nz * nz;
  if (lengthSquared < 1e-12) return;
  const into = velocity.x * nx + velocity.z * nz;
  if (into >= 0) return;
  velocity.x -= (nx * into) / lengthSquared;
  velocity.z -= (nz * into) / lengthSquared;
}

/** Only with `blockDeepWater`: would this move lead into deeper water than allowed? */
function isTooDeep(
  world: CollisionWorld,
  fromX: number,
  fromZ: number,
  x: number,
  z: number,
  feet: number,
  tuning: PlayerTuning,
): boolean {
  const depth = world.waterDepthAt(x, z);
  if (depth <= tuning.maxWadeDepth || depth <= world.waterDepthAt(fromX, fromZ)) return false;
  findSupport(world, x, z, feet, true, tuning);
  return support.collider < 0;
}
