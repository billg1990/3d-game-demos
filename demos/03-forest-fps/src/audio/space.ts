/** Distances and directions: how far away sounds behave, and where the river is heard from. */
import type { Vec3Like, WaterDef } from '../core/contracts';

export const SPEED_OF_SOUND = 343;

export const distanceBetween = (a: Vec3Like, b: Vec3Like): number =>
  Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);

/** Seconds a sound needs to arrive. */
export const travelTime = (distance: number): number => Math.max(distance, 0) / SPEED_OF_SOUND;

/** Same formula as WebAudio's 'inverse' distance model. */
export function distanceGain(distance: number, reference: number, rolloff: number): number {
  return reference / (reference + rolloff * (Math.max(distance, reference) - reference));
}

/** Air and leaves swallow high tones first: the low-pass frequency for a sound from this far. */
export function airCutoff(distance: number): number {
  return Math.max(20000 * Math.exp(-Math.max(distance, 0) / 55), 1500);
}

export interface RiverPoint {
  x: number;
  z: number;
  /** Horizontal distance from the listener to the water's edge; 0 above the river. */
  distance: number;
}

/** Nearest point of the river's centre line and the distance to its edge. False: no river. */
export function nearestRiverPoint(
  path: WaterDef['riverPath'],
  x: number,
  z: number,
  out: RiverPoint,
): boolean {
  if (path.length === 0) return false;
  let best = Infinity;
  for (let i = 0; i < path.length; i++) {
    const a = path[i]!;
    const b = path[i + 1] ?? a;
    const dx = b.x - a.x;
    const dz = b.z - a.z;
    const lengthSquared = dx * dx + dz * dz;
    const along = lengthSquared > 0 ? ((x - a.x) * dx + (z - a.z) * dz) / lengthSquared : 0;
    const t = Math.min(Math.max(along, 0), 1);
    const px = a.x + dx * t;
    const pz = a.z + dz * t;
    const edge = Math.hypot(x - px, z - pz) - (a.halfWidth + (b.halfWidth - a.halfWidth) * t);
    if (edge < best) {
      best = edge;
      out.x = px;
      out.z = pz;
    }
  }
  out.distance = Math.max(best, 0);
  return true;
}

/** Loudness of the river: full at the bank, about a third at 12 m, next to nothing at 60 m. */
export function riverGain(distance: number): number {
  const near = 1 / (1 + (distance / 7) ** 1.35);
  const fade = Math.min(Math.max((75 - distance) / 25, 0), 1);
  return near * fade;
}

/** 1 at the bank (heard all around), 0 from 9 m on (heard from one direction). */
export function riverSurround(distance: number): number {
  const t = Math.min(Math.max(1 - distance / 9, 0), 1);
  return t * t * (3 - 2 * t);
}

/** Slow gusts between 0 and 1, made of a few sines that never line up the same way twice. */
export function gust(seconds: number): number {
  const wave =
    Math.sin(seconds * 0.23) * 0.5 +
    Math.sin(seconds * 0.61 + 1.7) * 0.3 +
    Math.sin(seconds * 1.37 + 0.4) * 0.2;
  return 0.5 + 0.5 * wave;
}

/**
 * Start time for the next shot of a burst. Events arrive once per drawn frame, so equal gaps
 * between shots come out uneven by up to a frame; this puts a shot at the time the simulation
 * meant, as long as that is no more than `maxAhead` seconds away.
 */
export function steadyStart(
  previous: { audio: number; sim: number } | null,
  sim: number,
  now: number,
  maxAhead = 0.02,
): number {
  if (!previous) return now;
  const gap = sim - previous.sim;
  if (!(gap > 0) || gap > 0.25) return now;
  return Math.min(Math.max(previous.audio + gap, now), now + maxAhead);
}
