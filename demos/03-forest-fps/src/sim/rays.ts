/**
 * Ray tests against simple shapes, written with plain numbers and without allocations.
 *
 * Common rules:
 *  - `direction` must have unit length; the result is a distance in metres.
 *  - Every surface is two-sided. A ray reports the first surface it crosses, so a ray that starts
 *    inside a solid reports the point where it leaves.
 *  - A ray that starts exactly on a surface hits it at distance 0 when it heads into the solid and
 *    ignores it when it heads away.
 *  - The return value is `Infinity` when nothing is hit within `maxDistance`.
 *  - `outNormal`, when given, receives the unit normal facing the ray origin. It is written only
 *    when there is a hit.
 */
import type { Vec3Like } from '../core/contracts';

const SURFACE_EPSILON = 1e-9;
const PARALLEL_EPSILON = 1e-12;

export interface CylinderShape {
  readonly x: number;
  readonly z: number;
  readonly y0: number;
  readonly y1: number;
  readonly radius: number;
}

export interface BoxShape {
  readonly x: number;
  readonly y: number;
  readonly z: number;
  readonly hx: number;
  readonly hy: number;
  readonly hz: number;
  /** Rotation about +Y. */
  readonly yaw: number;
}

function setVector(out: Vec3Like | undefined, x: number, y: number, z: number): void {
  if (!out) return;
  // `+ 0` turns -0 into 0, which keeps results comparable.
  out.x = x + 0;
  out.y = y + 0;
  out.z = z + 0;
}

/** Ray against a solid upright cylinder (side and both caps). */
export function rayVsCylinder(
  origin: Vec3Like,
  direction: Vec3Like,
  cylinder: CylinderShape,
  maxDistance: number,
  outNormal?: Vec3Like,
): number {
  const { radius, y0, y1 } = cylinder;
  const ox = origin.x - cylinder.x;
  const oz = origin.z - cylinder.z;
  let enter = -Infinity;
  let exit = Infinity;
  let enterCap = false;
  let exitCap = false;

  // Interval in which the ray is inside the infinite cylinder.
  const a = direction.x * direction.x + direction.z * direction.z;
  const c = ox * ox + oz * oz - radius * radius;
  if (a < PARALLEL_EPSILON) {
    if (c > 0) return Infinity;
  } else {
    const b = ox * direction.x + oz * direction.z;
    const discriminant = b * b - a * c;
    if (discriminant < 0) return Infinity;
    const root = Math.sqrt(discriminant);
    enter = (-b - root) / a;
    exit = (-b + root) / a;
  }

  // Cut it down to the slab between the caps.
  if (Math.abs(direction.y) < PARALLEL_EPSILON) {
    if (origin.y < y0 || origin.y > y1) return Infinity;
  } else {
    const tBottom = (y0 - origin.y) / direction.y;
    const tTop = (y1 - origin.y) / direction.y;
    const near = Math.min(tBottom, tTop);
    const far = Math.max(tBottom, tTop);
    if (near > enter) {
      enter = near;
      enterCap = true;
    }
    if (far < exit) {
      exit = far;
      exitCap = true;
    }
  }
  if (enter > exit || exit <= SURFACE_EPSILON) return Infinity;

  const outside = enter >= -SURFACE_EPSILON;
  const distance = outside ? Math.max(enter, 0) : exit;
  if (distance > maxDistance) return Infinity;
  if (outNormal) {
    if (outside ? enterCap : exitCap) {
      setVector(outNormal, 0, direction.y > 0 ? -1 : 1, 0);
    } else {
      const sign = outside ? 1 : -1;
      const nx = (ox + direction.x * distance) / radius;
      const nz = (oz + direction.z * distance) / radius;
      setVector(outNormal, nx * sign, 0, nz * sign);
    }
  }
  return distance;
}

/** Ray against a solid box rotated about +Y. */
export function rayVsBox(
  origin: Vec3Like,
  direction: Vec3Like,
  box: BoxShape,
  maxDistance: number,
  outNormal?: Vec3Like,
): number {
  const cos = Math.cos(box.yaw);
  const sin = Math.sin(box.yaw);
  const rx = origin.x - box.x;
  const rz = origin.z - box.z;
  // Into the box's own axes.
  const ox = rx * cos - rz * sin;
  const oy = origin.y - box.y;
  const oz = rx * sin + rz * cos;
  const dx = direction.x * cos - direction.z * sin;
  const dy = direction.y;
  const dz = direction.x * sin + direction.z * cos;

  let enter = -Infinity;
  let exit = Infinity;
  let enterAxis = 0;
  let exitAxis = 0;
  for (let axis = 0; axis < 3; axis += 1) {
    const o = axis === 0 ? ox : axis === 1 ? oy : oz;
    const d = axis === 0 ? dx : axis === 1 ? dy : dz;
    const h = axis === 0 ? box.hx : axis === 1 ? box.hy : box.hz;
    if (Math.abs(d) < PARALLEL_EPSILON) {
      if (Math.abs(o) > h) return Infinity;
      continue;
    }
    const t0 = (-h - o) / d;
    const t1 = (h - o) / d;
    const near = Math.min(t0, t1);
    const far = Math.max(t0, t1);
    if (near > enter) {
      enter = near;
      enterAxis = axis;
    }
    if (far < exit) {
      exit = far;
      exitAxis = axis;
    }
  }
  if (enter > exit || exit <= SURFACE_EPSILON) return Infinity;

  const outside = enter >= -SURFACE_EPSILON;
  const distance = outside ? Math.max(enter, 0) : exit;
  if (distance > maxDistance) return Infinity;
  if (outNormal) {
    const axis = outside ? enterAxis : exitAxis;
    // The face that is hit always looks against the ray, from outside and from inside.
    if (axis === 1) {
      setVector(outNormal, 0, dy > 0 ? -1 : 1, 0);
    } else {
      const lx = axis === 0 ? (dx > 0 ? -1 : 1) : 0;
      const lz = axis === 2 ? (dz > 0 ? -1 : 1) : 0;
      setVector(outNormal, lx * cos + lz * sin, 0, -lx * sin + lz * cos);
    }
  }
  return distance;
}

/** Ray against a flat round plate, two-sided. `normal` must have unit length. */
export function rayVsDisc(
  origin: Vec3Like,
  direction: Vec3Like,
  center: Vec3Like,
  normal: Vec3Like,
  radius: number,
  maxDistance: number,
  outNormal?: Vec3Like,
): number {
  const facing = direction.x * normal.x + direction.y * normal.y + direction.z * normal.z;
  if (Math.abs(facing) < PARALLEL_EPSILON) return Infinity;
  const rx = center.x - origin.x;
  const ry = center.y - origin.y;
  const rz = center.z - origin.z;
  const distance = (rx * normal.x + ry * normal.y + rz * normal.z) / facing;
  if (!(distance >= 0 && distance <= maxDistance)) return Infinity;
  const px = direction.x * distance - rx;
  const py = direction.y * distance - ry;
  const pz = direction.z * distance - rz;
  if (px * px + py * py + pz * pz > radius * radius) return Infinity;
  const sign = facing > 0 ? -1 : 1;
  setVector(outNormal, normal.x * sign, normal.y * sign, normal.z * sign);
  return distance;
}

/** Ray against a sphere. */
export function rayVsSphere(
  origin: Vec3Like,
  direction: Vec3Like,
  center: Vec3Like,
  radius: number,
  maxDistance: number,
  outNormal?: Vec3Like,
): number {
  const ox = origin.x - center.x;
  const oy = origin.y - center.y;
  const oz = origin.z - center.z;
  const b = ox * direction.x + oy * direction.y + oz * direction.z;
  const c = ox * ox + oy * oy + oz * oz - radius * radius;
  const discriminant = b * b - c;
  if (discriminant < 0) return Infinity;
  const root = Math.sqrt(discriminant);
  const exit = -b + root;
  if (exit <= SURFACE_EPSILON) return Infinity;
  const enter = -b - root;
  const outside = enter >= -SURFACE_EPSILON;
  const distance = outside ? Math.max(enter, 0) : exit;
  if (distance > maxDistance) return Infinity;
  const scale = (outside ? 1 : -1) / radius;
  setVector(
    outNormal,
    (ox + direction.x * distance) * scale,
    (oy + direction.y * distance) * scale,
    (oz + direction.z * distance) * scale,
  );
  return distance;
}
