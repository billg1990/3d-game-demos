import { describe, expect, it } from 'vitest';
import type { Vec3Like } from '../core/contracts';
import { rayVsBox, rayVsCylinder, rayVsDisc, rayVsSphere } from './rays';
import { createRng } from './rng';

const v = (x: number, y: number, z: number): Vec3Like => ({ x, y, z });
const unit = (x: number, y: number, z: number): Vec3Like => {
  const l = Math.hypot(x, y, z);
  return v(x / l, y / l, z / l);
};
const expectVector = (actual: Vec3Like, x: number, y: number, z: number): void => {
  expect(actual.x).toBeCloseTo(x, 9);
  expect(actual.y).toBeCloseTo(y, 9);
  expect(actual.z).toBeCloseTo(z, 9);
};

describe('rayVsCylinder', () => {
  const cylinder = { x: 1, z: 2, y0: 0, y1: 4, radius: 0.5 };
  const n = v(0, 0, 0);

  it('hits the side from outside', () => {
    expect(rayVsCylinder(v(1, 1, 10), v(0, 0, -1), cylinder, 100, n)).toBeCloseTo(7.5, 12);
    expectVector(n, 0, 0, 1);
  });
  it('hits the caps', () => {
    expect(rayVsCylinder(v(1.2, 10, 2), v(0, -1, 0), cylinder, 100, n)).toBeCloseTo(6, 12);
    expectVector(n, 0, 1, 0);
    expect(rayVsCylinder(v(1.2, -3, 2), v(0, 1, 0), cylinder, 100, n)).toBeCloseTo(3, 12);
    expectVector(n, 0, -1, 0);
    // Slanted through the top although the side line passes above it.
    const d = unit(0, -1, -1);
    expect(rayVsCylinder(v(1, 5, 3), d, cylinder, 100, n)).toBeCloseTo(Math.SQRT2, 9);
    expectVector(n, 0, 1, 0);
  });
  it('reports the way out when starting inside', () => {
    expect(rayVsCylinder(v(1, 1, 2), v(1, 0, 0), cylinder, 100, n)).toBeCloseTo(0.5, 12);
    expectVector(n, -1, 0, 0);
    expect(rayVsCylinder(v(1, 1, 2), v(0, 1, 0), cylinder, 100, n)).toBeCloseTo(3, 12);
    expectVector(n, 0, -1, 0);
  });
  it('misses when passing beside, above, away or too far', () => {
    expect(rayVsCylinder(v(1.51, 1, 10), v(0, 0, -1), cylinder, 100)).toBe(Infinity);
    expect(rayVsCylinder(v(1, 4.01, 10), v(0, 0, -1), cylinder, 100)).toBe(Infinity);
    expect(rayVsCylinder(v(1, 1, 10), v(0, 0, 1), cylinder, 100)).toBe(Infinity);
    expect(rayVsCylinder(v(1, 1, 10), v(0, 0, -1), cylinder, 7)).toBe(Infinity);
    expect(rayVsCylinder(v(2, 9, 2), v(0, -1, 0), cylinder, 100)).toBe(Infinity);
  });
  it('accepts a grazing ray', () => {
    expect(rayVsCylinder(v(1.4999999, 1, 10), v(0, 0, -1), cylinder, 100)).toBeCloseTo(8, 2);
  });
  it('starting on the surface: hits when heading in, ignores it when heading out', () => {
    expect(rayVsCylinder(v(1, 1, 2.5), v(0, 0, -1), cylinder, 100)).toBe(0);
    expect(rayVsCylinder(v(1, 1, 2.5), v(0, 0, 1), cylinder, 100)).toBe(Infinity);
  });
});

describe('rayVsBox', () => {
  const crate = { x: 0, y: 1, z: 0, hx: 2, hy: 1, hz: 0.5, yaw: 0 };
  const n = v(0, 0, 0);

  it('hits each face from outside', () => {
    expect(rayVsBox(v(0, 1, 5), v(0, 0, -1), crate, 100, n)).toBeCloseTo(4.5, 12);
    expectVector(n, 0, 0, 1);
    expect(rayVsBox(v(-5, 1, 0), v(1, 0, 0), crate, 100, n)).toBeCloseTo(3, 12);
    expectVector(n, -1, 0, 0);
    expect(rayVsBox(v(1, 5, 0), v(0, -1, 0), crate, 100, n)).toBeCloseTo(3, 12);
    expectVector(n, 0, 1, 0);
  });
  it('follows the yaw', () => {
    const turned = { ...crate, yaw: Math.PI / 2 }; // the long side now runs along Z
    expect(rayVsBox(v(0, 1, 5), v(0, 0, -1), turned, 100, n)).toBeCloseTo(3, 9);
    expectVector(n, 0, 0, 1);
    const diagonal = { x: 0, y: 0, z: 0, hx: 1, hy: 1, hz: 1, yaw: Math.PI / 4 };
    expect(rayVsBox(v(0.5, 0, 5), v(0, 0, -1), diagonal, 100, n)).toBeCloseTo(5 - (Math.SQRT2 - 0.5), 9);
    expectVector(n, Math.SQRT1_2, 0, Math.SQRT1_2);
  });
  it('turns the same way as three.js rotation.y', () => {
    // A long box along +X turned by +30 degrees points towards (cos, -sin).
    const beam = { x: 0, y: 0, z: 0, hx: 5, hy: 0.1, hz: 0.1, yaw: Math.PI / 6 };
    const x = 4 * Math.cos(Math.PI / 6);
    const z = -4 * Math.sin(Math.PI / 6);
    expect(rayVsBox(v(x, 3, z), v(0, -1, 0), beam, 100)).toBeCloseTo(2.9, 9);
    expect(rayVsBox(v(x, 3, -z), v(0, -1, 0), beam, 100)).toBe(Infinity);
  });
  it('reports the way out when starting inside', () => {
    expect(rayVsBox(v(0, 1, 0), v(0, 0, 1), crate, 100, n)).toBeCloseTo(0.5, 12);
    expectVector(n, 0, 0, -1);
  });
  it('handles parallel, away, short and grazing rays', () => {
    expect(rayVsBox(v(0, 2.001, 5), v(0, 0, -1), crate, 100)).toBe(Infinity);
    expect(rayVsBox(v(0, 1.999, 5), v(0, 0, -1), crate, 100)).toBeCloseTo(4.5, 9);
    expect(rayVsBox(v(0, 1, 5), v(0, 0, 1), crate, 100)).toBe(Infinity);
    expect(rayVsBox(v(0, 1, 5), v(0, 0, -1), crate, 4)).toBe(Infinity);
  });
});

describe('rayVsDisc', () => {
  const n = v(0, 0, 0);
  it('is two-sided and round', () => {
    expect(rayVsDisc(v(0, 1, 5), v(0, 0, -1), v(0, 1, 0), v(0, 0, 1), 0.5, 100, n)).toBeCloseTo(5, 12);
    expectVector(n, 0, 0, 1);
    expect(rayVsDisc(v(0, 1, -5), v(0, 0, 1), v(0, 1, 0), v(0, 0, 1), 0.5, 100, n)).toBeCloseTo(5, 12);
    expectVector(n, 0, 0, -1);
    expect(rayVsDisc(v(0.4, 1.4, 5), v(0, 0, -1), v(0, 1, 0), v(0, 0, 1), 0.5, 100)).toBe(Infinity);
    expect(rayVsDisc(v(0.35, 1.35, 5), v(0, 0, -1), v(0, 1, 0), v(0, 0, 1), 0.5, 100)).toBeCloseTo(5, 12);
  });
  it('misses edge-on, behind and out of range', () => {
    expect(rayVsDisc(v(0, 5, 0), v(0, -1, 0), v(0, 1, 0), v(0, 0, 1), 0.5, 100)).toBe(Infinity);
    expect(rayVsDisc(v(0, 1, 5), v(0, 0, 1), v(0, 1, 0), v(0, 0, 1), 0.5, 100)).toBe(Infinity);
    expect(rayVsDisc(v(0, 1, 5), v(0, 0, -1), v(0, 1, 0), v(0, 0, 1), 0.5, 4.9)).toBe(Infinity);
  });
});

describe('rayVsSphere', () => {
  const n = v(0, 0, 0);
  it('hits from outside, inside, and misses beside and behind', () => {
    expect(rayVsSphere(v(0, 0, 5), v(0, 0, -1), v(0, 0, 0), 1, 100, n)).toBeCloseTo(4, 12);
    expectVector(n, 0, 0, 1);
    expect(rayVsSphere(v(0, 0, 0), v(0, 1, 0), v(0, 0, 0), 1, 100, n)).toBeCloseTo(1, 12);
    expectVector(n, 0, -1, 0);
    expect(rayVsSphere(v(1.01, 0, 5), v(0, 0, -1), v(0, 0, 0), 1, 100)).toBe(Infinity);
    expect(rayVsSphere(v(0, 0, 5), v(0, 0, 1), v(0, 0, 0), 1, 100)).toBe(Infinity);
    expect(rayVsSphere(v(0, 0, 5), v(0, 0, -1), v(0, 0, 0), 1, 3.9)).toBe(Infinity);
  });
});

describe('random rays', () => {
  it('end on the surface of the solid, with a unit normal against the ray', () => {
    const rng = createRng(4);
    const cylinder = { x: 0.3, z: -0.2, y0: -1, y1: 1.5, radius: 0.8 };
    const crate = { x: -0.2, y: 0.1, z: 0.4, hx: 0.9, hy: 0.6, hz: 1.2, yaw: 0.7 };
    let hits = 0;
    for (let i = 0; i < 4000; i += 1) {
      const o = v(rng.range(-3, 3), rng.range(-3, 3), rng.range(-3, 3));
      const d = unit(rng.range(-1, 1), rng.range(-1, 1), rng.range(-1, 1));
      const n = v(0, 0, 0);
      for (const shape of [cylinder, crate]) {
        const t = 'radius' in shape ? rayVsCylinder(o, d, shape, 50, n) : rayVsBox(o, d, shape, 50, n);
        if (t === Infinity) continue;
        hits += 1;
        expect(Math.hypot(n.x, n.y, n.z)).toBeCloseTo(1, 9);
        expect(n.x * d.x + n.y * d.y + n.z * d.z).toBeLessThanOrEqual(0);
        const x = o.x + d.x * t - shape.x;
        const y = o.y + d.y * t;
        const z = o.z + d.z * t - shape.z;
        let surface: number; // signed distance to the nearest face along the axes, 0 = on it
        if ('radius' in shape) {
          surface = Math.max(Math.hypot(x, z) - shape.radius, shape.y0 - y, y - shape.y1);
        } else {
          const lx = x * Math.cos(shape.yaw) - z * Math.sin(shape.yaw);
          const lz = x * Math.sin(shape.yaw) + z * Math.cos(shape.yaw);
          surface = Math.max(
            Math.abs(lx) - shape.hx,
            Math.abs(y - shape.y) - shape.hy,
            Math.abs(lz) - shape.hz,
          );
        }
        expect(Math.abs(surface)).toBeLessThan(1e-9);
      }
    }
    expect(hits).toBeGreaterThan(500); // the loop above did test something
  });
});
