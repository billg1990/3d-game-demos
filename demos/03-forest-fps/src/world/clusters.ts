/**
 * Which instances of a model to draw, and with which level of detail. Pure numbers, no WebGL.
 *
 * Instances are grouped into clusters: a cell of ground for grass, a single plant for everything
 * else. Every frame each cluster is tested against the camera, and the matrices of the visible ones
 * are packed into one array per level of detail. So a model costs one draw call per level and
 * material, however many map chunks it is spread over. (One `InstancedMesh` per chunk, as the kit's
 * schema suggests, would need several hundred draw calls for the same picture.)
 */
import type { InstanceGroup } from '../core/contracts';
import { hash2 } from '../level/noise';

export const HIDDEN = 255;

export interface ClusterSet {
  readonly clusterCount: number;
  /** Per cluster: first instance and number of instances, in the order of `matrices`. */
  readonly start: Uint32Array;
  readonly size: Uint32Array;
  /** Per cluster: bounding sphere x, y, z, radius. */
  readonly spheres: Float32Array;
  /** Column-major 4 x 4 matrices, one per instance, sorted by cluster. */
  readonly matrices: Float32Array;
  readonly instanceCount: number;
}

export interface ClusterOptions {
  /** Cell size in metres, or 0 for one cluster per instance. */
  cellSize: number;
  worldSize: number;
  bounds: { readonly radius: number; readonly height: number };
}

/** Sorts the instances into clusters. Inside a cell the order is a fixed shuffle, so the first
 *  60 % of a cell are an even 60 % of it: that is how grass density is reduced without flicker. */
export function buildClusters(groups: readonly InstanceGroup[], options: ClusterOptions): ClusterSet {
  const total = groups.reduce((sum, g) => sum + g.count, 0);
  const rows: Array<{ data: Float32Array; at: number; cell: number; order: number }> = [];
  const columns = options.cellSize > 0 ? Math.ceil(options.worldSize / options.cellSize) : 0;
  for (const group of groups) {
    for (let i = 0; i < group.count; i++) {
      const at = i * 5;
      const x = group.data[at]!;
      const z = group.data[at + 2]!;
      const cell =
        columns > 0
          ? Math.floor((z + options.worldSize / 2) / options.cellSize) * (columns + 1) +
            Math.floor((x + options.worldSize / 2) / options.cellSize)
          : rows.length;
      rows.push({ data: group.data, at, cell, order: hash2(Math.round(x * 100), Math.round(z * 100), 7) });
    }
  }
  if (columns > 0) rows.sort((a, b) => a.cell - b.cell || a.order - b.order);

  const start: number[] = [];
  const size: number[] = [];
  let previous = NaN;
  rows.forEach((row, i) => {
    if (row.cell !== previous) {
      previous = row.cell;
      start.push(i);
      size.push(0);
    }
    size[size.length - 1]!++;
  });

  const matrices = new Float32Array(total * 16);
  const spheres = new Float32Array(start.length * 4);
  const plantRadius = Math.hypot(options.bounds.radius, options.bounds.height / 2) + 0.3;
  for (let c = 0; c < start.length; c++) {
    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    let largest = 0;
    for (let i = start[c]!; i < start[c]! + size[c]!; i++) {
      const { data, at } = rows[i]!;
      const x = data[at]!;
      const y = data[at + 1]!;
      const z = data[at + 2]!;
      const scale = data[at + 4]!;
      writeMatrix(matrices, i * 16, x, y, z, data[at + 3]!, scale);
      const centre = [x, y + (options.bounds.height / 2) * scale, z];
      for (let k = 0; k < 3; k++) {
        min[k] = Math.min(min[k]!, centre[k]!);
        max[k] = Math.max(max[k]!, centre[k]!);
      }
      largest = Math.max(largest, plantRadius * scale);
    }
    for (let k = 0; k < 3; k++) spheres[c * 4 + k] = (min[k]! + max[k]!) / 2;
    spheres[c * 4 + 3] = Math.hypot(max[0]! - min[0]!, max[1]! - min[1]!, max[2]! - min[2]!) / 2 + largest;
  }
  return {
    clusterCount: start.length,
    start: Uint32Array.from(start),
    size: Uint32Array.from(size),
    spheres,
    matrices,
    instanceCount: total,
  };
}

/** translate(x, y, z) * rotateY(yaw) * scale(s), column-major. */
export function writeMatrix(
  out: Float32Array,
  o: number,
  x: number,
  y: number,
  z: number,
  yaw: number,
  scale: number,
): void {
  const c = Math.cos(yaw) * scale;
  const s = Math.sin(yaw) * scale;
  out[o] = c;
  out[o + 2] = -s;
  out[o + 5] = scale;
  out[o + 8] = s;
  out[o + 10] = c;
  out[o + 12] = x;
  out[o + 13] = y;
  out[o + 14] = z;
  out[o + 15] = 1;
}

/** Level of detail for a distance. Changing back needs 6 % more or less distance than changing over,
 *  so a plant at the limit does not flip between two shapes while the player sways. */
export function selectLod(distance: number, distances: readonly number[], current: number): number {
  let lod = 0;
  for (let k = 0; k < distances.length; k++) {
    const limit = distances[k]! * (current === HIDDEN ? 1 : k < current ? 0.94 : 1.06);
    if (distance > limit) lod = k + 1;
  }
  return lod;
}

/** Six planes as nx, ny, nz, d; inside is positive. */
export type Planes = Float32Array;

export interface PackOptions {
  cameraX: number;
  cameraY: number;
  cameraZ: number;
  planes: Planes;
  lodDistances: readonly number[];
  /** Clusters whose nearest point is farther away than this are hidden. */
  maxDistance: number;
  /** 0..1: fraction of each cluster to draw. */
  density: number;
}

/** Chooses clusters and packs their matrices. Remembers the last choice, so nothing is copied (or
 *  sent to the GPU) while the set of visible clusters stays the same. */
export class ClusterPacker {
  /** Current level of detail per cluster, HIDDEN when not drawn. */
  private readonly drawn: Uint8Array;
  /** Last level of detail, kept while a cluster is out of view (for the hysteresis). */
  private readonly lod: Uint8Array;
  private lastDensity = -1;
  /** Instances per level of detail after the last `pack`. */
  readonly counts: number[];

  constructor(
    private readonly set: ClusterSet,
    private readonly targets: readonly Float32Array[],
  ) {
    this.drawn = new Uint8Array(set.clusterCount).fill(HIDDEN);
    this.lod = new Uint8Array(set.clusterCount).fill(HIDDEN);
    this.counts = targets.map(() => 0);
  }

  /** Forces the next call to pack again. */
  invalidate(): void {
    this.lastDensity = -1;
  }

  /** Returns true when the packed matrices changed. */
  pack(o: PackOptions): boolean {
    const { spheres, clusterCount } = this.set;
    let changed = o.density !== this.lastDensity;
    this.lastDensity = o.density;
    for (let c = 0; c < clusterCount; c++) {
      const x = spheres[c * 4]!;
      const y = spheres[c * 4 + 1]!;
      const z = spheres[c * 4 + 2]!;
      const r = spheres[c * 4 + 3]!;
      const distance = Math.hypot(x - o.cameraX, y - o.cameraY, z - o.cameraZ);
      let next = HIDDEN;
      if (distance - r < o.maxDistance && insidePlanes(o.planes, x, y, z, r)) {
        next = selectLod(distance, o.lodDistances, this.lod[c]!);
        this.lod[c] = next;
      }
      if (next !== this.drawn[c]) {
        this.drawn[c] = next;
        changed = true;
      }
    }
    if (changed) this.copy(o.density);
    return changed;
  }

  /** Packs the clusters accepted by `test` into the first target (used for shadow casters). */
  packWhere(test: (x: number, y: number, z: number, radius: number) => boolean): boolean {
    const { spheres, clusterCount } = this.set;
    let changed = this.lastDensity !== 1;
    this.lastDensity = 1;
    for (let c = 0; c < clusterCount; c++) {
      const next = test(spheres[c * 4]!, spheres[c * 4 + 1]!, spheres[c * 4 + 2]!, spheres[c * 4 + 3]!)
        ? 0
        : HIDDEN;
      if (next !== this.drawn[c]) {
        this.drawn[c] = next;
        changed = true;
      }
    }
    if (changed) this.copy(1);
    return changed;
  }

  private copy(density: number): void {
    const { start, size, matrices, clusterCount } = this.set;
    this.counts.fill(0);
    for (let c = 0; c < clusterCount; c++) {
      const lod = this.drawn[c]!;
      if (lod === HIDDEN) continue;
      const n = density >= 1 ? size[c]! : Math.ceil(size[c]! * density);
      const target = this.targets[lod]!;
      let to = this.counts[lod]! * 16;
      const from = start[c]! * 16;
      // A plain loop: `subarray` + `set` would allocate a view per cluster.
      for (let k = 0; k < n * 16; k++) target[to++] = matrices[from + k]!;
      this.counts[lod]! += n;
    }
  }
}

export function insidePlanes(planes: Planes, x: number, y: number, z: number, radius: number): boolean {
  for (let k = 0; k < 24; k += 4) {
    if (planes[k]! * x + planes[k + 1]! * y + planes[k + 2]! * z + planes[k + 3]! < -radius) return false;
  }
  return true;
}
