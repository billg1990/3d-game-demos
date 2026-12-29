/**
 * The player of the benchmark: decides, once per simulated step, which keys are held and how the mouse
 * moves, like a person who strolls along a trail, looks around, and fires at whatever is ahead. Pure:
 * reads the player's position and time, returns wishes. It never moves the player itself.
 */
import type { InputAction, PlayerState } from '../core/contracts';
import { type Leg, type Point, SPACING } from './route';

/** Walking speed in m/s, to know how far a leg gets. */
export const WALK_SPEED = 4.3;

export const PILOT_TUNING = {
  /** The walk aims at a point this far ahead on the trail, the eyes at one further on (metres). */
  steerAhead: 2.5,
  lookAhead: 9,
  /** Slow look from side to side: how far (radians) and how long for there and back (seconds). */
  panYaw: 0.35,
  panSeconds: 7,
  panPitch: 0.05,
  /** Mostly level, a little down: the ground is the most expensive thing to draw. */
  pitch: -0.05,
  /** How eagerly the view follows (1/s), and its limit (radians per second). */
  turnEase: 5,
  maxTurn: 1.8,
  /** A burst of this length every few seconds; every second one is aimed. */
  burstEvery: 3,
  burstSeconds: 0.6,
  aimBefore: 0.4,
  /** The rifle reloads right after the burst nearest to the middle of the pass. */
  reloadAt: 0.5,
  /** Slower than this for `stuckSeconds` = held up by something: jump. */
  stuckSpeed: 0.7,
  stuckSeconds: 0.4,
};

/** Actions the pilot uses. */
export const PILOT_ACTIONS = ['forward', 'back', 'left', 'right', 'jump', 'fire', 'ads', 'reload'] as const;
export type PilotAction = Extract<InputAction, (typeof PILOT_ACTIONS)[number]>;

export interface PilotWish {
  readonly held: Set<PilotAction>;
  /** How far the view should turn in this step, radians. */
  turnYaw: number;
  turnPitch: number;
}

/** An angle brought into -PI..PI. */
export const wrapAngle = (angle: number): number => Math.atan2(Math.sin(angle), Math.cos(angle));

/** Camera yaw that looks from one point to another. */
const yawTowards = (from: Point, to: Point): number => Math.atan2(from.x - to.x, from.z - to.z);

/** Point `metres` along the leg, between its points. */
export function pointAt(points: readonly Point[], metres: number): Point {
  const at = Math.min(Math.max(metres / SPACING, 0), points.length - 1);
  const index = Math.min(Math.floor(at), points.length - 2);
  const a = points[index]!;
  const b = points[index + 1]!;
  const t = at - index;
  return { x: a.x + (b.x - a.x) * t, z: a.z + (b.z - a.z) * t };
}

/** Start and end of every burst in a pass of `seconds`; `aimed` ones raise the rifle to the eye. */
export function burstTimes(seconds: number): Array<{ from: number; to: number; aimed: boolean }> {
  const { burstEvery, burstSeconds } = PILOT_TUNING;
  const bursts = [];
  const length = Math.min(burstSeconds, seconds * 0.25);
  for (let from = Math.min(1, seconds * 0.15); from + length <= seconds; from += burstEvery) {
    bursts.push({ from, to: from + length, aimed: bursts.length % 2 === 1 });
  }
  return bursts;
}

/** When the reload key goes down. */
export function reloadTime(seconds: number): number {
  const wanted = seconds * PILOT_TUNING.reloadAt;
  const ends = burstTimes(seconds).map(({ to }) => to);
  return (
    ends.reduce((best, to) => (Math.abs(to - wanted) < Math.abs(best - wanted) ? to : best), Infinity) + 0.1
  );
}

export class Pilot {
  readonly wish: PilotWish = { held: new Set(), turnYaw: 0, turnPitch: 0 };
  /** Metres walked along the current leg. */
  progress = 0;
  private points: readonly Point[] = [];
  private readonly bursts: ReturnType<typeof burstTimes>;
  private readonly reloadFrom: number;
  private slowFor = 0;

  /** `seconds`: simulated length of the whole pass. */
  constructor(seconds: number) {
    this.bursts = burstTimes(seconds);
    this.reloadFrom = reloadTime(seconds);
  }

  startLeg(leg: Leg): void {
    this.points = leg.points;
    this.progress = 0;
    this.slowFor = 0;
  }

  /** Where a leg starts, and the yaw that looks along it. */
  static start({ points }: Leg): Point & { yaw: number } {
    const from = points[0]!;
    return { x: from.x, z: from.z, yaw: yawTowards(from, pointAt(points, PILOT_TUNING.lookAhead)) };
  }

  /** One step of `dt` seconds at `time` (simulated seconds since the start of the pass). */
  step(player: Readonly<PlayerState>, time: number, dt: number): PilotWish {
    const t = PILOT_TUNING;
    const { wish, points } = this;
    const { held } = wish;
    const { position } = player;
    held.clear();

    // Progress is the nearest place on the next few metres of the leg; it never goes back.
    let nearest = Infinity;
    for (let s = this.progress; s <= this.progress + 3; s += SPACING / 4) {
      const p = pointAt(points, s);
      const gap = Math.hypot(p.x - position.x, p.z - position.z);
      if (gap >= nearest) continue;
      nearest = gap;
      this.progress = Math.min(s, (points.length - 1) * SPACING);
    }

    const phase = (time / t.panSeconds) * Math.PI * 2;
    const view = yawTowards(position, pointAt(points, this.progress + t.lookAhead));
    const ease = Math.min(1, t.turnEase * dt);
    const limit = t.maxTurn * dt;
    const turn = (by: number): number => Math.min(Math.max(by * ease, -limit), limit);
    wish.turnYaw = turn(wrapAngle(view + Math.sin(phase) * t.panYaw - player.yaw));
    wish.turnPitch = turn(t.pitch + Math.sin(phase * 1.6) * t.panPitch - player.pitch);

    // Eight directions, as on a keyboard. Angles grow to the left.
    const way = wrapAngle(yawTowards(position, pointAt(points, this.progress + t.steerAhead)) - player.yaw);
    const eighth = Math.round(way / (Math.PI / 4));
    if (Math.abs(eighth) <= 1) held.add('forward');
    if (Math.abs(eighth) >= 3) held.add('back');
    if (eighth >= 1 && eighth <= 3) held.add('left');
    if (eighth <= -1 && eighth >= -3) held.add('right');

    this.slowFor = player.speed < t.stuckSpeed ? this.slowFor + dt : 0;
    if (this.slowFor > t.stuckSeconds) {
      held.add('jump');
      this.slowFor = 0;
    }

    for (const { from, to, aimed } of this.bursts) {
      if (time >= from && time < to) held.add('fire');
      if (aimed && time >= from - t.aimBefore && time < to) held.add('ads');
    }
    if (time >= this.reloadFrom && time < this.reloadFrom + 0.1) held.add('reload');
    return wish;
  }
}
