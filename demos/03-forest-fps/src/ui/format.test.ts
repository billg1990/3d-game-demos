import { describe, expect, it } from 'vitest';
import {
  ammoLevel,
  fadeOut,
  missingArt,
  reloadSegments,
  rifleStandIn,
  sensitivityFactor,
  spreadToPixels,
  type ReloadTimes,
} from './format';

describe('spreadToPixels', () => {
  it('puts half the field of view at the edge of the picture', () => {
    expect(spreadToPixels((65 * Math.PI) / 360, 65, 720)).toBeCloseTo(360, 9);
    expect(spreadToPixels(0, 65, 720)).toBe(0);
  });

  it('grows with the picture and with zoom', () => {
    const base = spreadToPixels(0.006, 65, 720);
    expect(base).toBeCloseTo(3.39, 2);
    expect(spreadToPixels(0.006, 65, 1440)).toBeCloseTo(base * 2, 9);
    expect(spreadToPixels(0.006, 40, 720)).toBeGreaterThan(base);
  });
});

describe('ammunition', () => {
  it('warns from a quarter of the magazine down', () => {
    expect([30, 8, 7, 1, 0].map((n) => ammoLevel(n, 30))).toEqual([
      'normal',
      'normal',
      'low',
      'low',
      'empty',
    ]);
    expect(ammoLevel(5, 20)).toBe('low');
  });
});

describe('reloadSegments', () => {
  const times: ReloadTimes = [0.4, 1.4, 1.8, 2.2];

  it('fills a segment when its stage is reached', () => {
    expect(reloadSegments(null, 0, times)).toEqual([0, 0, 0, 0]);
    expect(reloadSegments('start', 0, times)).toEqual([0, 0, 0, 0]);
    expect(reloadSegments('mag_out', 0.4, times)).toEqual([1, 0, 0, 0]);
    expect(reloadSegments('charge', 0, null)).toEqual([1, 1, 1, 0]);
    expect(reloadSegments('ready', 0, times)).toEqual([1, 1, 1, 1]);
  });

  it('lets the current segment grow, but never full before the event', () => {
    expect(reloadSegments('start', 0.2, times)[0]).toBeCloseTo(0.5, 9);
    expect(reloadSegments('mag_out', 0.9, times)[1]).toBeCloseTo(0.5, 9);
    expect(reloadSegments('mag_out', 99, times)).toEqual([1, 0.9, 0, 0]);
  });
});

describe('small texts and curves', () => {
  it('shows the sensitivity relative to the default, in steps of 0.05', () => {
    expect(sensitivityFactor(0.0022, 0.0022)).toBe(1);
    expect(sensitivityFactor(0.0022 * 1.449, 0.0022)).toBe(1.45);
  });

  it('names missing art, and counts other missing files', () => {
    expect(missingArt('kit', null, [])).toEqual([]);
    expect(missingArt('builtin', null, [])).toEqual(['Forest art missing: a generated forest is shown']);
    expect(missingArt('builtin', 'box', ['missing asset: weapons/rifle.glb'])).toEqual([
      'Forest art missing: a generated forest is shown',
      'Rifle art missing: a box rifle is shown',
    ]);
    expect(missingArt('kit', 'grey box', [])).toHaveLength(1);
    expect(missingArt('kit', null, ['console.warn: something else'])).toEqual([]);
    expect(missingArt('kit', null, ['missing asset: forest/a.png'])).toEqual([
      '1 art file missing: stand-in in use',
    ]);
    const two = ['missing asset: forest/a.png', 'x', 'missing asset: weapons/b.png'];
    expect(missingArt('kit', null, two)[0]).toMatch(/^2 art files /);
  });

  it('recognises the rifle from the debug lines', () => {
    const weapon = (model: string) => rifleStandIn([{ system: 'weapon', info: { model } }]);
    expect(weapon('weapons/rifle.glb')).toBeNull();
    expect(weapon('weapons/rifle.glb (placeholder)')).toBe('grey box');
    expect(weapon('box rifle (placeholder)')).toBe('box');
    expect(rifleStandIn([])).toBeNull();
  });

  it('fades from 1 to 0', () => {
    expect([-1, 0, 1, 2, 3].map((v) => fadeOut(v, 0, 2))).toEqual([1, 1, 0.5, 0, 0]);
  });
});
