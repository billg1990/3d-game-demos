/**
 * How the camera moves with the body: head bob, strafe lean, landing nod, wider view at a sprint.
 * Pure and deterministic. `stepCameraFeel` advances everything by one fixed step and leaves the
 * result in `feel.offsets`; the player system interpolates between two steps and adds it to the
 * camera. Nothing here ever changes `ctx.player`, so it cannot move where bullets go.
 */
import { MathUtils } from 'three';
import type { PlayerState } from '../core/contracts';
import { PLAYER_TUNING, stepSpring, type PlayerTuning, type Spring } from '../sim';

/** Movement as the simulation defines it, with longer strides: its 1.5 m walking stride means 5.7
 *  footfalls per second at 4.3 m/s, twice what a running person does. These give 3.1 and 3.5. */
export const MOVE_TUNING: PlayerTuning = { ...PLAYER_TUNING, walkStride: 2.8, sprintStride: 3.9 };

export const CAMERA_TUNING = {
  /** Head bob: how far the eyes leave their middle position, metres (up/down and left/right). */
  bobWalk: 0.025,
  bobSprint: 0.04,
  swayWalk: 0.012,
  swaySprint: 0.016,
  /** The bob fades in between these speeds (m/s), so creeping along a wall does not shake. */
  bobMinSpeed: 0.3,
  bobFullSpeed: 2,
  /** Eagerness of that fade, 1/s: about 0.35 s to settle. */
  bobEase: 14,
  /** Bob multiplier in water, reached at `wadeDepth` metres. */
  wadeBob: 1.35,
  wadeDepth: 0.4,
  /** Share of bob, lean and nod that is left while aiming. */
  aimShare: 0.3,

  /** Roll into the strafe direction, reached at `leanSpeed` m/s sideways. */
  lean: MathUtils.degToRad(0.7),
  leanSpeed: 3.8,
  leanEase: 10,

  /** Landing nod: largest angle, impact speeds where it starts and is full, spring. An ordinary
   *  jump lands at 6.9 m/s and nods by 0.6 degrees. */
  nod: MathUtils.degToRad(1.4),
  nodMinSpeed: 3,
  nodMaxSpeed: 12,
  nodStiffness: 14,

  /** Degrees added to the vertical field of view at sprint speed, settled after about 0.25 s. */
  sprintFov: 4,
  sprintFovEase: 19,
};

/** What gets added to the camera. */
export interface CameraOffsets {
  /** Metres to the camera's right and up. */
  right: number;
  up: number;
  /** Radians, in the camera's own sense: positive pitch looks up, positive roll tilts left. */
  pitch: number;
  roll: number;
  /** Degrees of field of view. */
  fov: number;
}

export interface CameraFeel {
  readonly offsets: CameraOffsets;
  /** 0 = no bob, 1 = full bob. */
  readonly bob: Spring;
  /** -1 = leaning left, 1 = leaning right. */
  readonly lean: Spring;
  /** Landing nod in radians, positive = looking down. */
  readonly nod: Spring;
  /** 0 = normal, 1 = full sprint. */
  readonly sprint: Spring;
}

const noOffsets = (): CameraOffsets => ({ right: 0, up: 0, pitch: 0, roll: 0, fov: 0 });
const rest = (): Spring => ({ value: 0, velocity: 0 });

export function createCameraFeel(): CameraFeel {
  return { offsets: noOffsets(), bob: rest(), lean: rest(), nod: rest(), sprint: rest() };
}

/** Back to a camera that stands still. */
export function resetCameraFeel(feel: CameraFeel): void {
  Object.assign(feel.offsets, noOffsets());
  for (const spring of [feel.bob, feel.lean, feel.nod, feel.sprint]) Object.assign(spring, rest());
}

export function copyOffsets(from: Readonly<CameraOffsets>, to: CameraOffsets): void {
  to.right = from.right;
  to.up = from.up;
  to.pitch = from.pitch;
  to.roll = from.roll;
  to.fov = from.fov;
}

/** Moves `spring` towards `target` without a kink at the start and without overshoot. */
export function ease(spring: Spring, target: number, omega: number, dt: number): void {
  spring.value -= target;
  stepSpring(spring, omega, dt);
  spring.value += target;
}

const ramp = (value: number, from: number, to: number): number =>
  MathUtils.clamp((value - from) / (to - from), 0, 1);

/** The feet hit the ground at `speed` m/s. */
export function landingNod(feel: CameraFeel, speed: number): void {
  const { nod, nodMinSpeed, nodMaxSpeed, nodStiffness } = CAMERA_TUNING;
  // A critically damped spring at rest that is pushed at v swings out to v / (omega * e).
  feel.nod.velocity += ramp(speed, nodMinSpeed, nodMaxSpeed) * nod * nodStiffness * Math.E;
}

/** Advances the effects by one step. Call it after `stepPlayer`, with how far the rifle is raised. */
export function stepCameraFeel(
  feel: CameraFeel,
  player: Readonly<PlayerState>,
  aim: number,
  dt: number,
): void {
  const t = CAMERA_TUNING;
  const { offsets } = feel;
  const { velocity, speed, grounded, yaw, stepPhase, waterDepth } = player;
  const share = MathUtils.lerp(1, t.aimShare, MathUtils.clamp(aim, 0, 1));
  const pace = ramp(speed, MOVE_TUNING.walkSpeed, MOVE_TUNING.sprintSpeed);

  // One stride is two footfalls: the eyes are lowest at each footfall (phase 0, 0.5, 1, ...) and
  // swing once to each side per stride. The phase stands still with the player, so stopping
  // anywhere in the curve only fades it out.
  ease(feel.bob, grounded ? ramp(speed, t.bobMinSpeed, t.bobFullSpeed) : 0, t.bobEase, dt);
  const wade = MathUtils.lerp(1, t.wadeBob, ramp(waterDepth, 0, t.wadeDepth));
  const amount = MathUtils.clamp(feel.bob.value, 0, 1) * wade * share;
  const phase = (stepPhase % 1) * Math.PI * 2;
  offsets.up = -Math.cos(phase * 2) * MathUtils.lerp(t.bobWalk, t.bobSprint, pace) * amount;
  offsets.right = Math.sin(phase) * MathUtils.lerp(t.swayWalk, t.swaySprint, pace) * amount;

  const sideways = velocity.x * Math.cos(yaw) - velocity.z * Math.sin(yaw);
  ease(feel.lean, MathUtils.clamp(sideways / t.leanSpeed, -1, 1), t.leanEase, dt);
  offsets.roll = -feel.lean.value * t.lean * share;

  stepSpring(feel.nod, t.nodStiffness, dt);
  offsets.pitch = -MathUtils.clamp(feel.nod.value, 0, t.nod) * share;

  ease(feel.sprint, player.sprinting ? pace : 0, t.sprintFovEase, dt);
  offsets.fov = feel.sprint.value * t.sprintFov;
}
