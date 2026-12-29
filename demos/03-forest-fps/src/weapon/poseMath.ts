/** Geometry behind the view model and its effects. Pure: three's math classes only. */
import { Matrix4, Quaternion, Vector3 } from 'three';
import type { Vec3Like } from '../core/contracts';

const DEG = Math.PI / 180;

export const clamp = (value: number, min: number, max: number): number =>
  Math.min(Math.max(value, min), max);

export const smooth = (t: number): number => {
  const x = clamp(t, 0, 1);
  return x * x * (3 - 2 * x);
};

/**
 * Where the rifle's root has to be, in camera space, for its `aim` empty to coincide with the camera:
 * at the origin, looking along -Z. `aimInRoot` is the empty's rest transform relative to the root.
 * `relief` moves the rifle that much further from the eye along the line of sight, which keeps the
 * sight picture centred.
 */
export function aimedRootPose(
  aimInRoot: Matrix4,
  relief: number,
  position: Vector3,
  quaternion: Quaternion,
): void {
  const scale = new Vector3();
  new Matrix4().copy(aimInRoot).invert().decompose(position, quaternion, scale);
  position.z -= relief;
}

/**
 * The rifle is drawn with another field of view than the world. A point at (x, y, z) in the rifle's
 * camera covers the same screen pixel as (k x, k y, z) in the world camera, at the same depth.
 */
export function viewToWorldFactor(viewFovDeg: number, worldFovDeg: number): number {
  return Math.tan((worldFovDeg * DEG) / 2) / Math.tan((viewFovDeg * DEG) / 2);
}

/** Moves a point from the rifle's camera space to the world, to where it appears on screen. */
export function viewPointToWorld(
  point: Vector3,
  factor: number,
  eye: Vec3Like,
  orientation: Quaternion,
  out: Vector3,
): Vector3 {
  out.set(point.x * factor, point.y * factor, point.z).applyQuaternion(orientation);
  out.x += eye.x;
  out.y += eye.y;
  out.z += eye.z;
  return out;
}

/** Unit vector a camera with these angles looks along (the convention of contracts.ts). */
export function lookDirection(yaw: number, pitch: number, out: Vec3Like): Vec3Like {
  const flat = Math.cos(pitch);
  out.x = -Math.sin(yaw) * flat;
  out.y = Math.sin(pitch);
  out.z = -Math.cos(yaw) * flat;
  return out;
}

const normalAxis = new Vector3();
const tangent = new Vector3();
const bitangent = new Vector3();

/**
 * Matrix of a unit quad (in its XY plane, facing +Z) that lies on a surface: centred `lift` metres
 * above `point`, facing along `normal`, turned by `roll`, `size` metres wide. Works for every normal,
 * straight up and down included.
 */
export function surfaceMatrix(
  point: Vec3Like,
  normal: Vec3Like,
  roll: number,
  size: number,
  lift: number,
  out: Matrix4,
): Matrix4 {
  normalAxis.set(normal.x, normal.y, normal.z);
  if (normalAxis.lengthSq() < 1e-12) normalAxis.set(0, 1, 0);
  normalAxis.normalize();
  if (Math.abs(normalAxis.y) > 0.9) tangent.set(1, 0, 0);
  else tangent.set(0, 1, 0);
  tangent.cross(normalAxis).normalize();
  bitangent.crossVectors(normalAxis, tangent);
  const cos = Math.cos(roll) * size;
  const sin = Math.sin(roll) * size;
  const { x: tx, y: ty, z: tz } = tangent;
  const { x: bx, y: by, z: bz } = bitangent;
  const { x: nx, y: ny, z: nz } = normalAxis;
  return out.set(
    tx * cos + bx * sin,
    bx * cos - tx * sin,
    nx * size,
    point.x + nx * lift,
    ty * cos + by * sin,
    by * cos - ty * sin,
    ny * size,
    point.y + ny * lift,
    tz * cos + bz * sin,
    bz * cos - tz * sin,
    nz * size,
    point.z + nz * lift,
    0,
    0,
    0,
    1,
  );
}

const inverseRest = new Quaternion();
const turned = new Quaternion();
const identity = new Quaternion();
const offset = new Vector3();

/**
 * While aiming, the clips' small turns of the whole rifle (breathing, recoil) would swing the sight
 * away from the point the bullets go to. This writes a transform for a parent of the root that takes
 * `share` of the turn back, about the sight itself, and leaves the shift (the kick you feel) alone.
 */
export function steadyPose(
  bodyPosition: Vector3,
  bodyQuaternion: Quaternion,
  restPosition: Vector3,
  restQuaternion: Quaternion,
  aimInRoot: Vector3,
  share: number,
  position: Vector3,
  quaternion: Quaternion,
): void {
  // The turn since the rest pose, in root space.
  turned.copy(bodyQuaternion).multiply(inverseRest.copy(restQuaternion).invert());
  // Where the sight is now: rest offset from the body, turned along, plus the body's position.
  offset.copy(aimInRoot).sub(restPosition).applyQuaternion(turned).add(bodyPosition);
  quaternion.copy(identity).slerp(turned.invert(), share);
  position.copy(offset).sub(offset.applyQuaternion(quaternion));
}
