/** The arithmetic of `scripts/target-sight.mjs` (tested here because unit tests live in src). */
import { describe, expect, it } from 'vitest';
import {
  bearingDeg,
  describeCover,
  faceAngleDeg,
  ringPoints,
  samplePath,
  type SightRow,
  summarize,
  verdict,
} from '../../scripts/lib/target-sight-core.mjs';

describe('directions', () => {
  const target = { x: 10, y: 1, z: 0 };
  it('measures how far a face is turned away from the eye', () => {
    // Facing yaw 0 looks along +Z.
    expect(faceAngleDeg(target, 0, { x: 10, y: 1, z: 8 })).toBeCloseTo(0);
    expect(faceAngleDeg(target, 0, { x: 30, y: 1, z: 0 })).toBeCloseTo(90);
    expect(faceAngleDeg(target, 0, { x: 10, y: 1, z: -8 })).toBeCloseTo(180);
    expect(faceAngleDeg(target, Math.PI / 2, { x: 30, y: 1, z: 0 })).toBeCloseTo(0);
  });

  it('gives bearings relative to the camera, right positive', () => {
    // Camera yaw 0 looks along -Z, so +X is on the right.
    expect(bearingDeg({ x: 0, z: 0 }, 0, { x: 5, z: 0 })).toBeCloseTo(90);
    expect(bearingDeg({ x: 0, z: 0 }, 0, { x: -5, z: -5 })).toBeCloseTo(-45);
    // Yaw grows counter-clockwise: turned by half a turn, +X is on the left.
    expect(bearingDeg({ x: 0, z: 0 }, Math.PI, { x: 5, z: 0 })).toBeCloseTo(-90);
  });
});

describe('viewpoints', () => {
  const bend = [
    { x: 0, z: 0 },
    { x: 15, z: 0 },
    { x: 15, z: 12 },
  ];
  it('walks a trail in equal steps, across corners, up to its end', () => {
    expect(samplePath(bend, 10).map(({ x, z }) => [x, z])).toEqual([
      [0, 0],
      [10, 0],
      [15, 5],
      [15, 12],
    ]);
  });

  it('leaves out places another trail has covered', () => {
    const taken = [{ x: 1, z: 1 }];
    expect(samplePath(bend, 10, taken)).toHaveLength(3);
    expect(taken).toHaveLength(4);
  });

  it('survives trails without length', () => {
    expect(samplePath([], 10)).toEqual([]);
    expect(samplePath([bend[0]!, bend[0]!], 10)).toHaveLength(1);
  });

  it('puts a ring around a point, starting in the north', () => {
    const ring = ringPoints({ x: 2, z: 3 }, 4, 8);
    expect(ring).toHaveLength(8);
    expect(ring[0]).toMatchObject({ x: 2, z: -1, at: 0 });
    for (const p of ring) expect(Math.hypot(p.x - 2, p.z - 3)).toBeCloseTo(4);
    expect(ring[2]!.x).toBeCloseTo(6); // east
  });
});

describe('verdict', () => {
  const sight = { share: 1, fullPixels: 200, angleDeg: 10 };
  it.each([
    ['clear', {}],
    ['clear', { share: 0.6, fullPixels: 100 }],
    ['partly', { share: 0.59 }],
    ['partly', { share: 0.7, fullPixels: 80 }], // 56 pixels visible
    ['hidden', { share: 0.1 }],
    ['hidden', { share: 0, angleDeg: 90 }],
    ['edge on', { angleDeg: 80 }],
    ['edge on', { angleDeg: 80, fullPixels: 0 }],
    ['too small', { fullPixels: 50 }],
    ['clear', { angleDeg: 150 }], // the back is steel, but it is there
  ])('is "%s" for %o', (expected, change) => {
    expect(verdict({ ...sight, ...change })).toBe(expected);
  });
});

it('describeCover names the largest obstacle first and drops crumbs', () => {
  expect(describeCover({ grass: 1, tree_oak_a: 60, bush_a: 20 }, 100)).toEqual([
    { name: 'tree_oak_a', share: 0.6 },
    { name: 'bush_a', share: 0.2 },
  ]);
});

it('summarize counts targets once and finds the nearest trail point for the others', () => {
  const row = (viewpoint: string, target: string, change: Partial<SightRow>): SightRow => ({
    ...{ viewpoint, target, kind: viewpoint.split(' ')[0]!, verdict: 'clear', share: 1 },
    ...{ distance: 20, fromSpawn: 0 },
    ...change,
  });
  const rows = [
    row('spawn', 'a', {}),
    row('spawn', 'b', { verdict: 'hidden', share: 0 }),
    row('spawn', 'c', { verdict: 'too small' }),
    row('ring 1', 'b', {}),
    row('ring 2', 'b', {}),
    row('path far', 'c', { fromSpawn: 40, distance: 5 }),
    row('path near', 'c', { fromSpawn: 20, distance: 9 }),
  ];
  expect(summarize(rows, [{ id: 'a' }, { id: 'b' }, { id: 'c' }, { id: 'd' }])).toEqual({
    targets: 4,
    clearFromSpawn: ['a'],
    clearFromRing: ['a', 'b'],
    uncovered: ['a', 'c'],
    others: [
      { target: 'c', clearAt: 'path near', distance: 9 },
      { target: 'd', clearAt: null, distance: undefined },
    ],
  });
});
