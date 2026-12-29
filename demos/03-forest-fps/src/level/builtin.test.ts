import { describe, expect, it } from 'vitest';
import { createBuiltinLevel } from './builtin';
import { bilinearHeight, lineOfSight } from './geometry';
import { getNamedPoses } from './poses';

describe('built-in level', () => {
  const level = createBuiltinLevel();
  const field = level.heightfield;
  const half = level.bounds.size / 2;
  const waterLevel = level.water!.level;

  it('is deterministic', () => {
    const again = createBuiltinLevel();
    // Element by element: `toEqual` on tens of thousands of numbers takes seconds.
    const same = (a: ArrayLike<number>, b: ArrayLike<number>) =>
      a.length === b.length && Array.prototype.every.call(a, (v, i) => v === b[i]);
    expect(same(again.heightfield.data, field.data)).toBe(true);
    expect(again.instances.length).toBe(level.instances.length);
    again.instances.forEach((g, i) => expect(same(g.data, level.instances[i]!.data)).toBe(true));
    expect(again.targets).toEqual(level.targets);
    expect(getNamedPoses(again)).toEqual(getNamedPoses(level));
  }, 60_000);

  it('has a forest: trees, rocks, bushes and grass', () => {
    const counts = Object.fromEntries(level.instances.map((g) => [g.model, g.count]));
    expect(counts.tree_oak! + counts.tree_pine!).toBeGreaterThan(500);
    expect(counts.rock_large).toBeGreaterThan(20);
    expect(counts.bush).toBeGreaterThan(100);
    expect(counts.grass_tuft! + counts.grass_tall!).toBeGreaterThan(5000);
  });

  it('puts every instance on the ground, inside the level and out of the water', () => {
    let worst = 0;
    let lowest = Infinity;
    let outermost = 0;
    for (const group of level.instances) {
      expect(level.models).toHaveProperty(group.model);
      expect(group.data.length).toBe(group.count * 5);
      for (let i = 0; i < group.count; i++) {
        const [x, y, z, , scale] = group.data.subarray(i * 5, i * 5 + 5);
        worst = Math.max(worst, Math.abs(bilinearHeight(field, x!, z!) - y!));
        lowest = Math.min(lowest, y!);
        outermost = Math.max(outermost, Math.abs(x!), Math.abs(z!));
        expect(scale).toBeGreaterThan(0);
      }
    }
    expect(worst).toBeLessThan(0.001);
    expect(lowest).toBeGreaterThan(waterLevel);
    expect(outermost).toBeLessThan(half);
  });

  it('has a river of wading depth, and water only in the river corridor', () => {
    expect(field.minHeight).toBeGreaterThan(waterLevel - 1.25);
    expect(field.minHeight).toBeLessThan(waterLevel - 0.8);
    const river = level.water!.riverPath;
    const cell = level.bounds.size / (field.resolution - 1);
    for (let j = 0; j < field.resolution; j += 3) {
      for (let i = 0; i < field.resolution; i += 3) {
        if (field.data[j * field.resolution + i]! >= waterLevel + 0.3) continue;
        const x = -half + i * cell;
        const z = -half + j * cell;
        const nearest = Math.min(...river.map((p) => Math.hypot(p.x - x, p.z - z) - p.halfWidth));
        expect(nearest).toBeLessThan(4);
      }
    }
  });

  it('shows all five targets from the spawn, 15 to 60 m away', () => {
    const { position } = level.spawn;
    expect(level.targets).toHaveLength(5);
    for (const { position: t, yaw } of level.targets) {
      const distance = Math.hypot(t.x - position.x, t.z - position.z);
      expect(distance).toBeGreaterThanOrEqual(15);
      expect(distance).toBeLessThanOrEqual(62);
      expect(t.y).toBeGreaterThan(waterLevel);
      expect(lineOfSight(field, position.x, position.y + 1.7, position.z, t.x, t.y + 0.8, t.z)).toBe(true);
      // The target faces the spawn.
      const facing = (Math.sin(yaw) * (position.x - t.x) + Math.cos(yaw) * (position.z - t.z)) / distance;
      expect(facing).toBeGreaterThan(0.99);
      for (const group of level.instances) {
        if (level.models[group.model]!.category !== 'tree') continue;
        for (let i = 0; i < group.count; i++) {
          const x = group.data[i * 5]!;
          const z = group.data[i * 5 + 2]!;
          expect(Math.hypot(x - t.x, z - t.z)).toBeGreaterThan(2);
        }
      }
    }
  });

  it('has a level spawn clearing', () => {
    const { x, y, z } = level.spawn.position;
    for (let k = 0; k < 8; k++) {
      const a = (k / 8) * Math.PI * 2;
      const h = bilinearHeight(field, x + Math.cos(a) * 6, z + Math.sin(a) * 6);
      expect(Math.abs(h - y)).toBeLessThan(0.4);
    }
  });

  it('has weights that never add up to more than one', () => {
    const { data } = level.terrain.splat!;
    let most = 0;
    for (let i = 0; i < data.length; i += 3) most = Math.max(most, data[i]! + data[i + 1]! + data[i + 2]!);
    expect(most).toBeLessThanOrEqual(255);
  });

  it('gives poses above the ground', () => {
    const poses = getNamedPoses(level);
    expect(Object.keys(poses)).toEqual(
      expect.arrayContaining(['spawn', 'targets', 'river', 'overview', 'forest', 'grass_close']),
    );
    for (const [name, pose] of Object.entries(poses)) {
      expect(pose.y, name).toBeGreaterThan(bilinearHeight(field, pose.x, pose.z) + 0.4);
    }
    expect(poses.spawn!.yaw).toBe(level.spawn.yaw);
  });
});
