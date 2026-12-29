/**
 * Exact ray test against the terrain.
 *
 * The ray walks the height grid cell by cell. Inside one cell the bilinear surface is
 * h = h00 + a*u + b*v + k*u*v and u, v are linear in the ray distance, so "ray height minus terrain
 * height" is a quadratic with a closed solution. The hit therefore lies on exactly the surface that
 * `heightAt` describes, with no marching step that could jump over a ridge.
 *
 * The terrain is a two-sided sheet: a ray that starts below it reports the point where it comes up
 * through the ground (normal pointing down, towards the origin), or nothing when it never does.
 */
import type { Heightfield, Vec3Like } from '../core/contracts';

const T_EPSILON = 1e-7;

/** Sets `out.t0` and `out.t1` to the part of the ray inside a slab; returns false when empty. */
export function clipToSlab(
  origin: number,
  direction: number,
  min: number,
  max: number,
  range: { t0: number; t1: number },
): boolean {
  if (Math.abs(direction) < 1e-12) return origin >= min && origin <= max;
  const ta = (min - origin) / direction;
  const tb = (max - origin) / direction;
  range.t0 = Math.max(range.t0, Math.min(ta, tb));
  range.t1 = Math.min(range.t1, Math.max(ta, tb));
  return range.t0 <= range.t1;
}

const range = { t0: 0, t1: 0 };

/**
 * Distance to the first crossing of the terrain, or `Infinity`. `minHeight` and `maxHeight` must
 * enclose the real data. `outNormal` receives the normal facing the ray origin.
 */
export function rayVsTerrain(
  field: Heightfield,
  minHeight: number,
  maxHeight: number,
  origin: Vec3Like,
  direction: Vec3Like,
  maxDistance: number,
  outNormal?: Vec3Like,
): number {
  const { size, resolution, data } = field;
  const half = size / 2;
  const cell = size / (resolution - 1);

  range.t0 = 0;
  range.t1 = maxDistance;
  if (!clipToSlab(origin.x, direction.x, -half, half, range)) return Infinity;
  if (!clipToSlab(origin.z, direction.z, -half, half, range)) return Infinity;
  if (!clipToSlab(origin.y, direction.y, minHeight - 1e-3, maxHeight + 1e-3, range)) return Infinity;
  const end = range.t1;
  let t = range.t0;

  // Position and direction in grid units.
  const gx = (origin.x + half) / cell;
  const gz = (origin.z + half) / cell;
  const du = direction.x / cell;
  const dv = direction.z / cell;
  const last = resolution - 2;
  let ix = Math.min(Math.max(Math.floor(gx + du * t), 0), last);
  let iz = Math.min(Math.max(Math.floor(gz + dv * t), 0), last);
  const stepX = du > 0 ? 1 : -1;
  const stepZ = dv > 0 ? 1 : -1;

  for (;;) {
    const nextX = du === 0 ? Infinity : (ix + (du > 0 ? 1 : 0) - gx) / du;
    const nextZ = dv === 0 ? Infinity : (iz + (dv > 0 ? 1 : 0) - gz) / dv;
    const cellEnd = Math.min(nextX, nextZ, end);

    const row = iz * resolution + ix;
    const h00 = data[row];
    const h10 = data[row + 1];
    const h01 = data[row + resolution];
    const h11 = data[row + resolution + 1];
    const yA = origin.y + direction.y * t;
    const yB = origin.y + direction.y * cellEnd;
    if (
      Math.min(yA, yB) <= Math.max(h00, h10, h01, h11) + 1e-6 &&
      Math.max(yA, yB) >= Math.min(h00, h10, h01, h11) - 1e-6
    ) {
      const a = h10 - h00;
      const b = h01 - h00;
      const k = h11 - h10 - h01 + h00;
      const u0 = gx + du * t - ix;
      const v0 = gz + dv * t - iz;
      // f(s) = A s^2 + B s + C with s measured from the point where the ray enters the cell.
      const A = -k * du * dv;
      const B = direction.y - a * du - b * dv - k * (u0 * dv + v0 * du);
      const C = yA - (h00 + a * u0 + b * v0 + k * u0 * v0);
      const s = firstRoot(A, B, C, t, cellEnd - t);
      if (s !== Infinity) {
        const distance = Math.max(t + s, 0);
        if (outNormal) {
          const u = u0 + du * s;
          const v = v0 + dv * s;
          const slopeX = (a + k * v) / cell;
          const slopeZ = (b + k * u) / cell;
          const facing = -slopeX * direction.x + direction.y - slopeZ * direction.z;
          const scale = (facing > 0 ? -1 : 1) / Math.sqrt(slopeX * slopeX + slopeZ * slopeZ + 1);
          outNormal.x = -slopeX * scale + 0;
          outNormal.y = scale;
          outNormal.z = -slopeZ * scale + 0;
        }
        return distance;
      }
    }

    if (cellEnd >= end) return Infinity;
    if (nextX <= nextZ) ix += stepX;
    else iz += stepZ;
    if (ix < 0 || iz < 0 || ix > last || iz > last) return Infinity;
    t = Math.max(t, cellEnd);
  }
}

/**
 * Smallest root of A s^2 + B s + C in [0, length]. `tStart` is the ray distance of s = 0: a root
 * at the very start of the ray counts only when the ray goes down into the ground there.
 */
function firstRoot(A: number, B: number, C: number, tStart: number, length: number): number {
  let s0: number;
  let s1: number;
  if (Math.abs(A) < 1e-12) {
    if (Math.abs(B) < 1e-12) return Infinity;
    s0 = -C / B;
    s1 = Infinity;
  } else {
    const discriminant = B * B - 4 * A * C;
    if (discriminant < 0) return Infinity;
    const q = -0.5 * (B + (B < 0 ? -1 : 1) * Math.sqrt(discriminant));
    const r0 = q / A;
    const r1 = q === 0 ? 0 : C / q;
    s0 = Math.min(r0, r1);
    s1 = Math.max(r0, r1);
  }
  if (accept(A, B, s0, tStart, length)) return Math.max(s0, 0);
  if (accept(A, B, s1, tStart, length)) return Math.max(s1, 0);
  return Infinity;
}

function accept(A: number, B: number, s: number, tStart: number, length: number): boolean {
  if (!(s >= -T_EPSILON && s <= length + T_EPSILON)) return false;
  return tStart + s > T_EPSILON || 2 * A * s + B < 0;
}
