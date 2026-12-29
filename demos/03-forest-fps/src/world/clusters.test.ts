import { describe, expect, it } from 'vitest';
import type { InstanceGroup } from '../core/contracts';
import { buildClusters, ClusterPacker, HIDDEN, type PackOptions, selectLod } from './clusters';

const BOUNDS = { radius: 1, height: 2 };
/** Six planes that contain everything. */
const EVERYWHERE = new Float32Array(24).fill(0).map((_, i) => (i % 4 === 3 ? 1e6 : 0));

function group(...plants: Array<[number, number, number, number, number]>): InstanceGroup {
  return { model: 'm', count: plants.length, data: new Float32Array(plants.flat()) };
}

function options(change: Partial<PackOptions> = {}): PackOptions {
  return {
    cameraX: 0,
    cameraY: 0,
    cameraZ: 0,
    planes: EVERYWHERE,
    lodDistances: [30],
    maxDistance: Infinity,
    density: 1,
    ...change,
  };
}

/** x of every packed matrix. */
const packedX = (target: Float32Array, count: number) =>
  Array.from({ length: count }, (_, i) => target[i * 16 + 12]!);

describe('buildClusters', () => {
  it('makes one cluster per plant without a cell size', () => {
    const set = buildClusters([group([1, 2, 3, 0, 1]), group([4, 5, 6, 0, 2])], {
      cellSize: 0,
      worldSize: 100,
      bounds: BOUNDS,
    });
    expect(set.clusterCount).toBe(2);
    expect([...set.spheres.slice(4, 7)]).toEqual([4, 7, 6]);
    expect(set.spheres[7]).toBeGreaterThan(Math.SQRT2 * 2);
  });

  it('sorts plants into cells and keeps all of them inside the cell sphere', () => {
    const plants = Array.from({ length: 200 }, (_, i): [number, number, number, number, number] => [
      ((i * 37) % 100) - 50,
      0,
      ((i * 61) % 100) - 50,
      0,
      1,
    ]);
    const set = buildClusters([group(...plants)], { cellSize: 12.5, worldSize: 100, bounds: BOUNDS });
    expect(set.size.reduce((a, b) => a + b, 0)).toBe(200);
    for (let c = 0; c < set.clusterCount; c++) {
      for (let i = set.start[c]!; i < set.start[c]! + set.size[c]!; i++) {
        const dx = set.matrices[i * 16 + 12]! - set.spheres[c * 4]!;
        const dz = set.matrices[i * 16 + 14]! - set.spheres[c * 4 + 2]!;
        expect(Math.hypot(dx, dz)).toBeLessThan(set.spheres[c * 4 + 3]!);
      }
    }
  });

  it('turns by yaw like the rest of the game: +Z goes to (sin, cos)', () => {
    const yaw = 0.7;
    const { matrices } = buildClusters([group([0, 0, 0, yaw, 2])], {
      cellSize: 0,
      worldSize: 100,
      bounds: BOUNDS,
    });
    expect(matrices[8]).toBeCloseTo(Math.sin(yaw) * 2);
    expect(matrices[10]).toBeCloseTo(Math.cos(yaw) * 2);
  });
});

describe('selectLod', () => {
  it('changes at the limits, with a band in which it stays', () => {
    expect(selectLod(29, [30, 60], HIDDEN)).toBe(0);
    expect(selectLod(31, [30, 60], HIDDEN)).toBe(1);
    expect(selectLod(70, [30, 60], HIDDEN)).toBe(2);
    expect(selectLod(31, [30, 60], 0)).toBe(0);
    expect(selectLod(29, [30, 60], 1)).toBe(1);
    expect(selectLod(27, [30, 60], 1)).toBe(0);
    expect(selectLod(33, [30, 60], 0)).toBe(1);
  });
});

describe('ClusterPacker', () => {
  const set = buildClusters([group([5, 0, 0, 0, 1], [50, 0, 0, 0, 1], [200, 0, 0, 0, 1])], {
    cellSize: 0,
    worldSize: 500,
    bounds: BOUNDS,
  });
  const make = () => {
    const targets = [new Float32Array(48), new Float32Array(48)];
    return { targets, packer: new ClusterPacker(set, targets) };
  };

  it('splits by distance and hides what is too far away', () => {
    const { targets, packer } = make();
    expect(packer.pack(options({ maxDistance: 100 }))).toBe(true);
    expect(packer.counts).toEqual([1, 1]);
    expect(packedX(targets[0]!, 1)).toEqual([5]);
    expect(packedX(targets[1]!, 1)).toEqual([50]);
  });

  it('reports no change while the same plants are visible', () => {
    const { packer } = make();
    packer.pack(options());
    expect(packer.pack(options({ cameraX: 0.5 }))).toBe(false);
    expect(packer.pack(options({ cameraX: 190 }))).toBe(true);
    packer.invalidate();
    expect(packer.pack(options({ cameraX: 190 }))).toBe(true);
  });

  it('culls against the planes with the radius', () => {
    const { packer } = make();
    const planes = EVERYWHERE.slice();
    // Inside is x <= 48; the plant at 50 has a radius of about 1.7.
    planes.set([-1, 0, 0, 48.0], 0);
    packer.pack(options({ planes }));
    expect(packer.counts).toEqual([1, 0]);
    planes.set([-1, 0, 0, 49.0], 0);
    packer.pack(options({ planes }));
    expect(packer.counts).toEqual([1, 1]);
  });

  it('thins a cell out to a fixed subset', () => {
    const plants = Array.from({ length: 10 }, (_, i): [number, number, number, number, number] => [
      i,
      0,
      0,
      0,
      1,
    ]);
    const cell = buildClusters([group(...plants)], { cellSize: 50, worldSize: 100, bounds: BOUNDS });
    const target = new Float32Array(160);
    const packer = new ClusterPacker(cell, [target]);
    packer.pack(options({ lodDistances: [], density: 0.6 }));
    const some = packedX(target, packer.counts[0]!);
    expect(some).toHaveLength(6);
    packer.pack(options({ lodDistances: [], density: 1 }));
    expect(packedX(target, 6)).toEqual(some);
    expect(packer.counts[0]).toBe(10);
  });
});
