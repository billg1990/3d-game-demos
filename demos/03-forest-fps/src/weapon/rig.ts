/**
 * How the rifle sits in the view and moves with the player: hip and aimed pose, sway, bob, jump and
 * landing dip, sprint pose, recoil. It hangs the rifle's root under the view camera through a chain of
 * groups, one per kind of motion, and never writes to the nodes the clips animate.
 *
 * The motion is simulated in fixed steps (`step`) and interpolated for drawing (`apply`), so it does
 * not depend on the frame rate and a simulated moment always looks the same.
 */
import type { Matrix4 } from 'three';
import { Euler, Group, MathUtils, type Object3D, Quaternion, Vector3 } from 'three';
import type { PlayerState, Rng } from '../core/contracts';
import { stepSpring, type Spring } from '../sim';
import type { RifleModel } from './model';
import { aimedRootPose, clamp, smooth, steadyPose } from './poseMath';

const { lerp } = MathUtils;

export const RIG_TUNING = {
  /** Seconds from hip to eye, and into and out of the sprint pose. */
  aimTime: 0.18,
  sprintTime: 0.22,
  /** World field of view and mouse sensitivity when fully aimed. */
  aimFov: 0.72,
  aimSensitivity: 0.7,
  /** Extra distance between eye and sight along the line of sight, metres. */
  aimRelief: 0.05,
  /** Share of every "hand" motion that is left when aimed. */
  aimMotion: 0.1,
  /** Share of the clips' turning that is taken out when aimed (see `steadyPose`). */
  aimSteady: 0.9,

  /** Sway: radians of lag per rad/s of turning, the limit, and the spring. */
  swayGain: 0.014,
  swayLimit: 0.055,
  swayRollGain: 0.012,
  swayRollLimit: 0.06,
  swayStiffness: 13,
  /** Sideways shift in metres per radian of lag: the hands lag as well as the muzzle. */
  swayShift: 0.16,

  /** Bob at walking speed: metres sideways and down, radians of roll. */
  bobSide: 0.006,
  bobDown: 0.006,
  bobRoll: 0.007,
  bobSpeed: 4.3,
  bobMax: 1.7,
  bobEase: 10,

  /** Dip on take-off and per m/s of landing speed (downward push in m/s), and the spring. */
  jumpPush: 0.55,
  landPush: 0.17,
  landPushMax: 1.6,
  dipStiffness: 13,
  /** Radians the muzzle drops per metre of dip. */
  dipPitch: 2.2,
  /** In the air the rifle floats against the vertical speed: metres per m/s, and the limit. */
  floatGain: 0.0025,
  floatLimit: 0.014,

  /** Sprint pose relative to the hip pose: metres, and degrees about the grip. */
  sprintShift: [-0.05, 0.012, 0.0],
  sprintTurnDeg: [-9, 40, 14],

  /** Kick per shot on top of the clip: metres back, radians up, largest random roll and yaw. */
  kickBack: 0.016,
  kickPitch: 0.017,
  kickRoll: 0.018,
  kickYaw: 0.006,
  kickStiffness: 21,
  /** Kick multipliers when aimed: the shove stays, the turning would hide the target. */
  aimKickBack: 0.6,
  aimKickTurn: 0.12,
} as const;

/** A number that is simulated in steps and drawn in between. */
class Channel {
  readonly spring: Spring = { value: 0, velocity: 0 };
  value = 0;
  private before = 0;

  /** Call once at the start of every step, before changing `value`. */
  remember(): void {
    this.before = this.value;
  }

  at(alpha: number): number {
    return lerp(this.before, this.value, alpha);
  }

  set(value: number): void {
    this.value = value;
    this.before = value;
    this.spring.value = 0;
    this.spring.velocity = 0;
  }

  /** Moves towards `target` on a critically damped spring. */
  follow(target: number, stiffness: number, dt: number): void {
    this.spring.value = this.value - target;
    stepSpring(this.spring, stiffness, dt);
    this.value = target + this.spring.value;
  }

  /** Moves towards `target` (0 or 1) at a constant rate. */
  slide(target: number, seconds: number, dt: number): void {
    const step = dt / seconds;
    this.value += clamp(target - this.value, -step, step);
    // Sums of steps end a rounding error short of the target.
    if (Math.abs(target - this.value) < 1e-9) this.value = target;
  }
}

export class RifleRig {
  /** Hangs under the view camera; everything else hangs under this. */
  readonly top = new Group();
  private readonly place = new Group();
  private readonly carry = new Group();
  private readonly sway = new Group();
  private readonly kick = new Group();
  private readonly steady = new Group();

  private readonly aim = new Channel();
  private readonly sprint = new Channel();
  private readonly swayYaw = new Channel();
  private readonly swayPitch = new Channel();
  private readonly swayRoll = new Channel();
  private readonly pace = new Channel();
  private readonly phase = new Channel();
  private readonly dip = new Channel();
  private readonly kickBack = new Channel();
  private readonly kickPitch = new Channel();
  private readonly kickRoll = new Channel();
  private readonly kickYaw = new Channel();
  private readonly channels = [
    this.aim,
    this.sprint,
    this.swayYaw,
    this.swayPitch,
    this.swayRoll,
    this.pace,
    this.phase,
    this.dip,
    this.kickBack,
    this.kickPitch,
    this.kickRoll,
    this.kickYaw,
  ];
  private lastYaw: number;
  private lastPitch: number;

  private readonly hipPosition = new Vector3();
  private readonly hipQuaternion = new Quaternion();
  private readonly aimPosition = new Vector3();
  private readonly aimQuaternion = new Quaternion();
  private readonly sprintQuaternion = new Quaternion();
  private readonly body: Object3D | null;
  private readonly bodyRestPosition = new Vector3();
  private readonly bodyRestQuaternion = new Quaternion();
  private readonly aimInRoot = new Vector3();
  readonly canAim: boolean;

  constructor(
    model: RifleModel,
    private readonly player: PlayerState,
  ) {
    const { hipPosition, hipRotationDeg } = model.manifest.view;
    const [rx, ry, rz] = hipRotationDeg.map(MathUtils.degToRad) as [number, number, number];
    this.hipPosition.set(...hipPosition);
    this.hipQuaternion.setFromEuler(new Euler(rx, ry, rz, 'XYZ'));
    const [sx, sy, sz] = RIG_TUNING.sprintTurnDeg.map(MathUtils.degToRad) as [number, number, number];
    this.sprintQuaternion.setFromEuler(new Euler(sx, sy, sz, 'YXZ'));

    const aimRest = model.parts.aim ? model.restInRoot.get(model.parts.aim) : undefined;
    this.canAim = aimRest !== undefined;
    if (aimRest) {
      aimedRootPose(aimRest, RIG_TUNING.aimRelief, this.aimPosition, this.aimQuaternion);
      this.aimInRoot.setFromMatrixPosition(aimRest);
    }
    this.body = model.parts.body;
    if (this.body) {
      model.restInRoot
        .get(this.body)!
        .decompose(this.bodyRestPosition, this.bodyRestQuaternion, new Vector3());
    }

    this.top.name = 'view-model';
    this.carry.name = 'bob-and-dip';
    this.place.name = 'hip-or-aimed';
    this.sway.name = 'sway-and-sprint';
    this.kick.name = 'recoil';
    this.steady.name = 'steady-sight';
    this.top.add(this.carry);
    this.carry.add(this.place);
    this.place.add(this.sway);
    this.sway.add(this.kick);
    this.kick.add(this.steady);
    this.steady.add(model.root);
    this.lastYaw = player.yaw;
    this.lastPitch = player.pitch;
  }

  /** How far the rifle is raised to the eye after the latest step, eased: 0..1. */
  get aimed(): number {
    return smooth(this.aim.value);
  }

  aimedAt(alpha: number): number {
    return smooth(this.aim.at(alpha));
  }

  /** 0 = ready to shoot, 1 = carried across the body. */
  get lowered(): number {
    return smooth(this.sprint.value);
  }

  /** The player was moved: forget turning and bobbing, or the jump would swing the rifle. */
  reset(): void {
    for (const channel of this.channels) channel.set(channel === this.aim ? this.aim.value : 0);
    this.lastYaw = this.player.yaw;
    this.lastPitch = this.player.pitch;
    this.phase.set(this.player.stepPhase);
  }

  shot(rng: Rng): void {
    const t = RIG_TUNING;
    const { aimed } = this;
    const turn = lerp(1, t.aimKickTurn, aimed);
    this.kickBack.value += t.kickBack * lerp(1, t.aimKickBack, aimed) * rng.range(0.85, 1.15);
    this.kickPitch.value += t.kickPitch * turn * rng.range(0.8, 1.2);
    this.kickRoll.value += t.kickRoll * turn * rng.range(-1, 1);
    this.kickYaw.value += t.kickYaw * turn * rng.range(-1, 1);
  }

  jump(): void {
    this.dip.spring.velocity -= RIG_TUNING.jumpPush;
  }

  land(speed: number): void {
    this.dip.spring.velocity -= Math.min(speed * RIG_TUNING.landPush, RIG_TUNING.landPushMax);
  }

  step(dt: number, wantAim: boolean, wantSprintPose: boolean): void {
    const t = RIG_TUNING;
    const { player } = this;
    for (const channel of this.channels) channel.remember();

    this.aim.slide(wantAim && this.canAim ? 1 : 0, t.aimTime, dt);
    this.sprint.slide(wantSprintPose ? 1 : 0, t.sprintTime, dt);

    const yawRate = (player.yaw - this.lastYaw) / dt;
    const pitchRate = (player.pitch - this.lastPitch) / dt;
    this.lastYaw = player.yaw;
    this.lastPitch = player.pitch;
    const lag = (rate: number) => clamp(-rate * t.swayGain, -t.swayLimit, t.swayLimit);
    this.swayYaw.follow(lag(yawRate), t.swayStiffness, dt);
    this.swayPitch.follow(lag(pitchRate), t.swayStiffness, dt);
    const roll = clamp(yawRate * t.swayRollGain, -t.swayRollLimit, t.swayRollLimit);
    this.swayRoll.follow(roll, t.swayStiffness, dt);

    const pace = player.grounded ? Math.min(player.speed / t.bobSpeed, t.bobMax) : 0;
    this.pace.follow(pace, t.bobEase, dt);
    this.phase.value = player.stepPhase;

    const float = player.grounded ? 0 : clamp(-player.velocity.y * t.floatGain, -t.floatLimit, t.floatLimit);
    this.dip.follow(float, t.dipStiffness, dt);

    this.kickBack.follow(0, t.kickStiffness, dt);
    this.kickPitch.follow(0, t.kickStiffness, dt);
    this.kickRoll.follow(0, t.kickStiffness, dt);
    this.kickYaw.follow(0, t.kickStiffness, dt);
  }

  /** Writes the groups for a moment between the two latest steps. Call after the clips are posed. */
  apply(alpha: number): void {
    const t = RIG_TUNING;
    const aimed = this.aimedAt(alpha);
    const hands = lerp(1, t.aimMotion, aimed);

    this.setPlacement(aimed, this.place.position, this.place.quaternion);

    const phase = this.phase.at(alpha) * Math.PI * 2;
    const pace = this.pace.at(alpha) * hands;
    const dip = this.dip.at(alpha) * hands;
    const lagYaw = this.swayYaw.at(alpha) * hands;
    const lagPitch = this.swayPitch.at(alpha) * hands;
    // A figure of eight: once to each side and twice down per stride, lowest at each footfall.
    this.carry.position.set(
      Math.sin(phase) * t.bobSide * pace - lagYaw * t.swayShift,
      -(Math.cos(phase * 2) + 1) * 0.5 * t.bobDown * pace + dip + lagPitch * t.swayShift,
      0,
    );

    const low = smooth(this.sprint.at(alpha));
    const [sx, sy, sz] = t.sprintShift;
    this.sway.position.set(sx * low, sy * low, sz * low);
    turn.set(
      lagPitch + dip * t.dipPitch,
      lagYaw,
      this.swayRoll.at(alpha) * hands + Math.sin(phase) * t.bobRoll * pace,
      'YXZ',
    );
    this.sway.quaternion.identity().slerp(this.sprintQuaternion, low).multiply(quaternion.setFromEuler(turn));

    this.kick.position.set(0, 0, this.kickBack.at(alpha));
    turn.set(this.kickPitch.at(alpha), this.kickYaw.at(alpha), this.kickRoll.at(alpha), 'YXZ');
    this.kick.quaternion.setFromEuler(turn);

    if (this.body) {
      const { steady, body } = this;
      steadyPose(
        body.position,
        body.quaternion,
        this.bodyRestPosition,
        this.bodyRestQuaternion,
        this.aimInRoot,
        aimed * t.aimSteady,
        steady.position,
        steady.quaternion,
      );
    }
  }

  /** Transform of the rifle's root in camera space without any motion, for the simulation side of
   *  effects (a casing's start must not depend on which frames were drawn). */
  restPose(out: Matrix4): Matrix4 {
    this.setPlacement(this.aimed, position, quaternion);
    return out.compose(position, quaternion, ONE);
  }

  private setPlacement(aimed: number, outPosition: Vector3, outQuaternion: Quaternion): void {
    outPosition.copy(this.hipPosition).lerp(this.aimPosition, aimed);
    outQuaternion.copy(this.hipQuaternion).slerp(this.aimQuaternion, aimed);
  }
}

const turn = new Euler();
const quaternion = new Quaternion();
const position = new Vector3();
const ONE = new Vector3(1, 1, 1);
