import { describe, expect, it } from 'vitest';
import type { Heightfield } from '../core/contracts';
import { heightAt, normalAt } from './heightfield';
import { createRng } from './rng';
import { makeHeightfield } from './testing/fixtures';
import { fileExists, readBytes, readJson } from './testing/node-files';

const bumpy = makeHeightfield(40, 21, (x, z) => Math.sin(x * 0.7) * 2 + Math.cos(z * 0.5) + x * 0.1);

describe('heightAt', () => {
  it('is exact at the grid points', () => {
    for (let iz = 0; iz < 21; iz += 1) {
      for (let ix = 0; ix < 21; ix += 1) {
        expect(heightAt(bumpy, -20 + ix * 2, -20 + iz * 2)).toBe(bumpy.data[iz * 21 + ix]);
      }
    }
  });

  it('interpolates bilinearly inside a cell', () => {
    const field: Heightfield = {
      size: 2,
      resolution: 3,
      data: new Float32Array([0, 1, 0, 2, 7, 0, 0, 0, 0]),
      minHeight: 0,
      maxHeight: 7,
    };
    expect(heightAt(field, -0.5, -0.5)).toBeCloseTo((0 + 1 + 2 + 7) / 4, 12);
    expect(heightAt(field, -0.75, -1)).toBeCloseTo(0.25, 12);
    expect(heightAt(field, -1, -0.25)).toBeCloseTo(1.5, 12);
  });

  it('uses column = +X and row = +Z', () => {
    const field = makeHeightfield(10, 11, (x, z) => x + 100 * z);
    expect(heightAt(field, 2.5, -3.5)).toBeCloseTo(2.5 - 350, 3);
  });

  it('clamps outside the level and survives NaN', () => {
    expect(heightAt(bumpy, -1000, 3)).toBe(heightAt(bumpy, -20, 3));
    expect(heightAt(bumpy, 1000, 1000)).toBe(heightAt(bumpy, 20, 20));
    expect(Number.isFinite(heightAt(bumpy, NaN, NaN))).toBe(true);
  });
});

describe('normalAt', () => {
  it('matches a known plane everywhere, edges included', () => {
    const plane = makeHeightfield(20, 11, (x, z) => 0.5 * x - 0.25 * z);
    const length = Math.hypot(0.5, 1, 0.25);
    for (const [x, z] of [
      [0, 0],
      [3.3, -7.1],
      [-10, 10],
      [10, -10],
      [50, 0],
    ]) {
      const n = normalAt(plane, x, z, { x: 0, y: 0, z: 0 });
      expect(n.x).toBeCloseTo(-0.5 / length, 6);
      expect(n.y).toBeCloseTo(1 / length, 6);
      expect(n.z).toBeCloseTo(0.25 / length, 6);
    }
  });

  it('has unit length and points up', () => {
    const rng = createRng(1);
    const n = { x: 0, y: 0, z: 0 };
    for (let i = 0; i < 500; i += 1) {
      normalAt(bumpy, rng.range(-25, 25), rng.range(-25, 25), n);
      expect(Math.hypot(n.x, n.y, n.z)).toBeCloseTo(1, 10);
      expect(n.y).toBeGreaterThan(0);
    }
  });
});

/** The parts of map.json this check needs (shared/forest-kit/map.schema.md). */
interface RawMap {
  world: { size_m: number };
  terrain: { samples: number; height_file: string; height_min_m: number; height_max_m: number };
  instances: Array<{ model: string; count: number; data: number[] }>;
}

/** Largest difference between an instance's `y` and our terrain height, in metres. */
function largestInstanceError(folder: string, file: string): { error: number; checked: number } {
  const map = readJson(folder + file) as RawMap;
  const { samples, height_file, height_min_m, height_max_m } = map.terrain;
  const bytes = readBytes(folder + height_file);
  expect(bytes.length).toBe(samples * samples * 2);
  const data = new Float32Array(samples * samples);
  for (let i = 0; i < data.length; i += 1) {
    const raw = bytes[2 * i] + 256 * bytes[2 * i + 1];
    data[i] = height_min_m + (raw / 65535) * (height_max_m - height_min_m);
  }
  const field: Heightfield = {
    size: map.world.size_m,
    resolution: samples,
    data,
    minHeight: height_min_m,
    maxHeight: height_max_m,
  };
  let error = 0;
  let checked = 0;
  for (const group of map.instances) {
    if (group.model.startsWith('bridge')) continue;
    for (let i = 0; i < group.count; i += 1) {
      const [x, y, z] = group.data.slice(i * 5, i * 5 + 3);
      error = Math.max(error, Math.abs(heightAt(field, x, z) - y));
      checked += 1;
    }
  }
  return { error, checked };
}

describe('agreement with the forest kit', () => {
  it('puts every instance of the sample map on the ground', () => {
    const folder = '../../../../../shared/forest-kit/sample/';
    const { error, checked } = largestInstanceError(folder, 'map.sample.json');
    expect(checked).toBeGreaterThan(30);
    expect(error).toBeLessThan(0.002);
  });

  // The real map: the kit's master copy and the copy inside this demo, whichever exist.
  for (const folder of ['../../../../../shared/forest-kit/', '../../../public/assets/forest/']) {
    it.runIf(fileExists(`${folder}map.json`))(
      `puts every instance of ${folder}map.json on the ground`,
      () => {
        const { error, checked } = largestInstanceError(folder, 'map.json');
        expect(checked).toBeGreaterThan(100);
        expect(error).toBeLessThan(0.002);
      },
    );
  }
});
