import { describe, expect, it } from 'vitest';
import type { Heightfield } from '../core/contracts';
import { buildChunkGeometry, chunkSpans } from './terrain';
import { bakeFlow } from './water';

const N = 9;
const field: Heightfield = {
  resolution: N,
  size: 16,
  minHeight: -2,
  maxHeight: 2,
  data: Float32Array.from({ length: N * N }, (_, i) => Math.sin(i % N) + Math.cos(Math.floor(i / N) * 1.3)),
};

describe('terrain chunks', () => {
  it('cover all cells once', () => {
    expect(chunkSpans(8, 4)).toEqual([
      [0, 4],
      [4, 8],
    ]);
    const spans = chunkSpans(10, 4);
    expect(spans[0]![0]).toBe(0);
    expect(spans.at(-1)![1]).toBe(10);
    for (let k = 1; k < spans.length; k++) expect(spans[k]![0]).toBe(spans[k - 1]![1]);
  });

  it('share positions and normals along their common edge, so no seam shows', () => {
    const west = buildChunkGeometry(field, [0, 4], [0, 8]);
    const east = buildChunkGeometry(field, [4, 8], [0, 8]);
    for (const name of ['position', 'normal']) {
      const a = west.getAttribute(name);
      const b = east.getAttribute(name);
      for (let j = 0; j <= 8; j++) {
        for (let k = 0; k < 3; k++) {
          expect(a.getComponent(j * 5 + 4, k)).toBe(b.getComponent(j * 5, k));
        }
      }
    }
  });

  it('face upwards and put sample (0, 0) in the north-west corner', () => {
    const geometry = buildChunkGeometry(field, [0, 8], [0, 8]);
    const p = geometry.getAttribute('position');
    expect([p.getX(0), p.getY(0), p.getZ(0)]).toEqual([-8, field.data[0], -8]);
    const index = geometry.index!;
    for (let t = 0; t < index.count; t += 3) {
      const [a, b, c] = [index.getX(t), index.getX(t + 1), index.getX(t + 2)];
      // y of (b - a) x (c - a)
      const up =
        (p.getZ(b) - p.getZ(a)) * (p.getX(c) - p.getX(a)) - (p.getX(b) - p.getX(a)) * (p.getZ(c) - p.getZ(a));
      expect(up).toBeGreaterThan(0);
    }
  });
});

describe('bakeFlow', () => {
  it('points along the river: east first, then south', () => {
    const at = (x: number, z: number) => ({ x, z, halfWidth: 2 });
    const size = 16;
    const flow = bakeFlow([at(-50, -20), at(20, -20), at(20, 50)], 100, size);
    const direction = (x: number, z: number) => {
      const o = (Math.floor((z / 100 + 0.5) * size) * size + Math.floor((x / 100 + 0.5) * size)) * 4;
      return [(flow[o]! - 128) / 127, (flow[o + 1]! - 128) / 127];
    };
    const [ex, ez] = direction(-30, -20);
    expect(ex).toBeGreaterThan(0.8);
    expect(Math.abs(ez!)).toBeLessThan(0.6);
    const [sx, sz] = direction(20, 40);
    expect(sz).toBeGreaterThan(0.8);
    expect(Math.abs(sx!)).toBeLessThan(0.6);
  });
});
