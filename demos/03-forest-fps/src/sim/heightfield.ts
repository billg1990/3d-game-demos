/**
 * Terrain height queries. The height is the bilinear interpolation of the four samples around a
 * point (section 4.1 of the forest kit schema), so it agrees with the `y` of every map instance.
 */
import type { Heightfield, Vec3Like } from '../core/contracts';

/** Position along one axis in grid units, clamped to the grid. */
function gridCoordinate(value: number, size: number, resolution: number): number {
  const g = ((value + size / 2) / size) * (resolution - 1);
  // Written so that NaN ends up at 0 instead of spreading.
  return g > 0 ? Math.min(g, resolution - 1) : 0;
}

/** Bilinear terrain height in metres; x and z are clamped to the level. */
export function heightAt(heightfield: Heightfield, x: number, z: number): number {
  const { size, resolution, data } = heightfield;
  const gx = gridCoordinate(x, size, resolution);
  const gz = gridCoordinate(z, size, resolution);
  const ix = Math.min(Math.floor(gx), resolution - 2);
  const iz = Math.min(Math.floor(gz), resolution - 2);
  const u = gx - ix;
  const v = gz - iz;
  const row = iz * resolution + ix;
  const north = data[row] * (1 - u) + data[row + 1] * u;
  const south = data[row + resolution] * (1 - u) + data[row + resolution + 1] * u;
  return north * (1 - v) + south * v;
}

/**
 * Unit terrain normal at a point, written to `out` and returned. It comes from the height
 * differences one grid cell to each side, so it changes smoothly instead of jumping at cell edges.
 */
export function normalAt(heightfield: Heightfield, x: number, z: number, out: Vec3Like): Vec3Like {
  const half = heightfield.size / 2;
  const cell = heightfield.size / (heightfield.resolution - 1);
  const px = Math.min(Math.max(x, -half), half);
  const pz = Math.min(Math.max(z, -half), half);
  const x0 = Math.max(px - cell, -half);
  const x1 = Math.min(px + cell, half);
  const z0 = Math.max(pz - cell, -half);
  const z1 = Math.min(pz + cell, half);
  const slopeX = (heightAt(heightfield, x1, pz) - heightAt(heightfield, x0, pz)) / (x1 - x0);
  const slopeZ = (heightAt(heightfield, px, z1) - heightAt(heightfield, px, z0)) / (z1 - z0);
  const inverse = 1 / Math.sqrt(slopeX * slopeX + slopeZ * slopeZ + 1);
  out.x = -slopeX * inverse;
  out.y = inverse;
  out.z = -slopeZ * inverse;
  return out;
}
