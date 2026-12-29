import { describe, expect, it } from 'vitest';
import type { LevelData, ModelDef } from '../core/contracts';
import { Shade } from './shade';

const oak = { category: 'tree', bounds: { radius: 4, height: 10 } } as ModelDef;
const rock = { category: 'rock', bounds: { radius: 4, height: 10 } } as ModelDef;

/** One tree and one boulder; the sun stands 45 degrees high in the south (+Z). */
function shade(trees = [0, 0, 0, 0, 1]) {
  const level = {
    models: { oak, rock },
    instances: [
      { model: 'oak', count: trees.length / 5, data: Float32Array.from(trees) },
      { model: 'rock', count: 1, data: Float32Array.from([30, 0, 0, 0, 1]) },
    ],
    sun: { direction: { x: 0, y: Math.SQRT1_2, z: Math.SQRT1_2 }, color: [1, 1, 1], intensity: 1 },
  } satisfies Pick<LevelData, 'instances' | 'models' | 'sun'>;
  return new Shade(level);
}

describe('Shade', () => {
  it('is dark where the crown stands before the sun, and light elsewhere', () => {
    const s = shade();
    expect(s.sunAt(0, 0, -6.2)).toBeLessThan(0.2); // the crown's middle is 6.2 m up
    expect(s.sunAt(0, 0, 6.2)).toBe(1); // on the sunny side
    expect(s.sunAt(12, 0, -6.2)).toBe(1);
    expect(s.sunAt(0, 20, -6.2)).toBe(1); // above it
    expect(s.sunAt(30, 0, -6.2)).toBe(1); // boulders do not count
  });

  it('has a soft edge, and gets darker under more crowns', () => {
    const s = shade();
    const row = Array.from({ length: 41 }, (_, i) => s.sunAt(i * 0.15, 0, -6.2));
    for (let i = 1; i < row.length; i += 1) {
      expect(row[i]!).toBeGreaterThanOrEqual(row[i - 1]!);
      expect(row[i]! - row[i - 1]!).toBeLessThan(0.25);
    }
    expect(shade([0, 0, 0, 0, 1, 0, 0, 1, 0, 1]).sunAt(0, 0, -6.2)).toBeLessThan(s.sunAt(0, 0, -6.2));
  });
});
