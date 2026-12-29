/** Pure geometric helpers shared by the level generator, the pose finder and the tests. */
import type { Heightfield } from '../core/contracts';
import { clamp } from './noise';

/** Bilinear height at a world position, exactly as section 4.1 of the kit's schema defines it. */
export function bilinearHeight(field: Heightfield, x: number, z: number): number {
  const n = field.resolution;
  const cell = field.size / (n - 1);
  const gx = clamp((x + field.size / 2) / cell, 0, n - 1);
  const gz = clamp((z + field.size / 2) / cell, 0, n - 1);
  const ix = Math.min(Math.floor(gx), n - 2);
  const iz = Math.min(Math.floor(gz), n - 2);
  const fx = gx - ix;
  const fz = gz - iz;
  const i = iz * n + ix;
  const a = field.data[i]!;
  const b = field.data[i + 1]!;
  const c = field.data[i + n]!;
  const d = field.data[i + n + 1]!;
  const top = a + (b - a) * fx;
  const bottom = c + (d - c) * fx;
  return top + (bottom - top) * fz;
}

/** Distance from a point to a segment in the ground plane, and where along it (0..1). */
export function distanceToSegment(
  px: number,
  pz: number,
  ax: number,
  az: number,
  bx: number,
  bz: number,
): { distance: number; t: number } {
  const dx = bx - ax;
  const dz = bz - az;
  const lengthSq = dx * dx + dz * dz;
  const t = lengthSq > 0 ? clamp(((px - ax) * dx + (pz - az) * dz) / lengthSq, 0, 1) : 0;
  return { distance: Math.hypot(px - (ax + dx * t), pz - (az + dz * t)), t };
}

export interface PolylineHit {
  distance: number;
  /** Index of the segment's first point. */
  segment: number;
  /** Position along that segment, 0..1. */
  t: number;
}

/** Closest point of a polyline in the ground plane. `distance` is Infinity for fewer than 2 points. */
export function closestOnPolyline(
  points: ReadonlyArray<{ readonly x: number; readonly z: number }>,
  x: number,
  z: number,
): PolylineHit {
  const best: PolylineHit = { distance: Infinity, segment: 0, t: 0 };
  let bestSq = Infinity;
  // Written out without helper calls: the level generator runs this 130,000 times.
  for (let i = 0; i + 1 < points.length; i++) {
    const a = points[i]!;
    const b = points[i + 1]!;
    const dx = b.x - a.x;
    const dz = b.z - a.z;
    const lengthSq = dx * dx + dz * dz;
    let t = lengthSq > 0 ? ((x - a.x) * dx + (z - a.z) * dz) / lengthSq : 0;
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    const ex = x - (a.x + dx * t);
    const ez = z - (a.z + dz * t);
    const sq = ex * ex + ez * ez;
    if (sq < bestSq) {
      bestSq = sq;
      best.segment = i;
      best.t = t;
    }
  }
  best.distance = Math.sqrt(bestSq);
  return best;
}

/** True when the straight line between two points stays above the terrain (sampled every 0.5 m). */
export function lineOfSight(
  field: Heightfield,
  ax: number,
  ay: number,
  az: number,
  bx: number,
  by: number,
  bz: number,
  clearance = 0.05,
): boolean {
  const steps = Math.ceil(Math.hypot(bx - ax, bz - az) / 0.5);
  for (let i = 1; i < steps; i++) {
    const t = i / steps;
    const y = ay + (by - ay) * t;
    if (y < bilinearHeight(field, ax + (bx - ax) * t, az + (bz - az) * t) + clearance) return false;
  }
  return true;
}
