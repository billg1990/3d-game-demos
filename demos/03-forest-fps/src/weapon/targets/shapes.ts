/**
 * The meshes of the shooting targets, built from the exact shapes the simulation tests bullets
 * against (`TARGET_SHAPES`), plus chains, hinges and an axle that are only there to be looked at.
 */
import { BoxGeometry, type BufferGeometry, CylinderGeometry, Matrix4, TorusGeometry, Vector3 } from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { TARGET_SHAPES, type TargetKind, type TargetSim } from '../../sim';
import { PAINT, PAINT_COLUMNS } from './paint';

/** Keeps texture coordinates off the seams between the cells. */
const INSET = 0.012;

/** Moves the texture coordinates into a cell; `cellOf` picks it from a vertex normal. */
function useCells(
  geometry: BufferGeometry,
  cellOf: (nx: number, ny: number, nz: number) => number,
): BufferGeometry {
  const uv = geometry.getAttribute('uv');
  const normal = geometry.getAttribute('normal');
  for (let i = 0; i < uv.count; i += 1) {
    const cell = cellOf(normal.getX(i), normal.getY(i), normal.getZ(i));
    const u = INSET + uv.getX(i) * (1 - 2 * INSET);
    uv.setXY(i, (cell + u) / PAINT_COLUMNS, INSET + uv.getY(i) * (1 - 2 * INSET));
  }
  return geometry;
}

const steelOnly = (geometry: BufferGeometry) => useCells(geometry, () => PAINT.steel);

function merge(parts: BufferGeometry[]): BufferGeometry {
  const merged = mergeGeometries(parts);
  if (!merged) throw new Error('target parts do not fit together');
  for (const part of parts) part.dispose();
  return merged;
}

/** A chain from the pivot down to the disc: links that are turned a quarter each. */
function chain(x: number, top: number, bottom: number): BufferGeometry[] {
  const pitch = 0.036;
  const count = Math.max(2, Math.round((top - bottom) / pitch));
  const step = (top - bottom) / count;
  return Array.from({ length: count }, (_, i) => {
    const link = new TorusGeometry(0.0125, 0.0042, 5, 8);
    link.scale(0.85, (step * 1.25) / 0.0334, 1);
    if (i % 2 === 1) link.rotateY(Math.PI / 2);
    link.translate(x, top - (i + 0.5) * step, 0);
    return steelOnly(link);
  });
}

/** The part that moves: origin at the pivot, painted face towards +Z. */
export function createPlateGeometry(kind: TargetKind): BufferGeometry {
  const { plate } = TARGET_SHAPES[kind];
  const cell = PAINT[kind];
  const face = (_nx: number, _ny: number, nz: number) => (nz > 0.9 ? cell : PAINT.steel);
  if (plate.shape === 'disc') {
    const disc = new CylinderGeometry(plate.radius, plate.radius, plate.thickness, 40);
    disc.rotateX(Math.PI / 2).translate(0, plate.offsetY, 0);
    const parts = [useCells(disc, face)];
    const x = plate.radius * 0.6;
    const rim = plate.offsetY + Math.sqrt(plate.radius ** 2 - x ** 2);
    for (const side of [-x, x]) {
      parts.push(...chain(side, 0.03, rim - 0.035));
      const bolt = new CylinderGeometry(0.011, 0.011, plate.thickness + 0.012, 6);
      parts.push(steelOnly(bolt.rotateX(Math.PI / 2).translate(side, rim - 0.035, 0)));
    }
    return merge(parts);
  }
  const box = new BoxGeometry(plate.width, plate.height, plate.thickness);
  const parts = [useCells(box.translate(0, plate.offsetY, 0), face)];
  if (kind === 'plate') {
    // Two hinge knuckles at the bottom edge, just in front of the crossbar.
    for (const x of [-0.13, 0.13]) {
      const knuckle = new CylinderGeometry(0.014, 0.014, 0.07, 8).rotateZ(Math.PI / 2);
      parts.push(steelOnly(knuckle.translate(x, 0.004, 0)));
    }
  } else {
    // The sleeve on the axle.
    const sleeve = new CylinderGeometry(0.02, 0.02, plate.width + 0.04, 10).rotateZ(Math.PI / 2);
    parts.push(steelOnly(sleeve));
  }
  return merge(parts);
}

/** The stand of one target, in target space. */
function createStandGeometry(kind: TargetKind): BufferGeometry {
  const { parts, pivotHeight } = TARGET_SHAPES[kind];
  const pieces = parts.map((part) => {
    if (part.shape === 'cylinder') {
      const post = new CylinderGeometry(part.radius, part.radius, part.y1 - part.y0, 10);
      return steelOnly(post.translate(part.x, (part.y0 + part.y1) / 2, part.z));
    }
    const box = new BoxGeometry(part.hx * 2, part.hy * 2, part.hz * 2);
    return steelOnly(box.translate(part.x, part.y, part.z));
  });
  const posts = parts.filter((part) => part.shape === 'cylinder');
  for (const post of posts) {
    // A collar where the post goes into the ground.
    const collar = new CylinderGeometry(post.radius * 1.5, post.radius * 1.9, 0.09, 10);
    pieces.push(steelOnly(collar.translate(post.x, 0.02, post.z)));
  }
  if (kind === 'spinner') {
    const width = Math.abs(posts[0]!.x - posts[1]!.x) + 0.05;
    const axle = new CylinderGeometry(0.009, 0.009, width, 8).rotateZ(Math.PI / 2);
    pieces.push(steelOnly(axle.translate(0, pivotHeight, 0)));
  }
  if (kind === 'gong') {
    for (const x of [-0.15, 0.15]) {
      const eye = new TorusGeometry(0.018, 0.006, 5, 10).rotateY(Math.PI / 2);
      pieces.push(steelOnly(eye.translate(x, pivotHeight + 0.004, 0)));
    }
  }
  return merge(pieces);
}

/** All stands of the level in one mesh, in world space. Null without targets. */
export function createStandsGeometry(targets: readonly TargetSim[]): BufferGeometry | null {
  if (targets.length === 0) return null;
  const place = new Matrix4();
  const size = new Vector3();
  return merge(
    targets.map(({ kind, position, scale, yaw }) =>
      createStandGeometry(kind).applyMatrix4(
        place.makeRotationY(yaw).scale(size.setScalar(scale)).setPosition(position.x, position.y, position.z),
      ),
    ),
  );
}
