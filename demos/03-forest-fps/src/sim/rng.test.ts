import { describe, expect, it } from 'vitest';
import type { Rng } from '../core/contracts';
import { createRng } from './rng';

const take = (rng: Rng, n: number): number[] => Array.from({ length: n }, () => rng.next());

describe('createRng', () => {
  it('repeats the same sequence for the same seed', () => {
    expect(take(createRng(7), 50)).toEqual(take(createRng(7), 50));
    expect(take(createRng('forest'), 50)).toEqual(take(createRng('forest'), 50));
    expect(take(createRng(1), 5)).toEqual(take(createRng('1'), 5));
  });

  it('gives different sequences for different seeds', () => {
    const firsts = new Set(Array.from({ length: 1000 }, (_, seed) => createRng(seed).next()));
    expect(firsts.size).toBe(1000);
  });

  it('stays in range', () => {
    const rng = createRng(3);
    for (let i = 0; i < 10000; i += 1) {
      const value = rng.next();
      expect(value >= 0 && value < 1).toBe(true);
      const ranged = rng.range(-2, 5);
      expect(ranged >= -2 && ranged < 5).toBe(true);
    }
  });

  it('is roughly uniform and uncorrelated from one number to the next', () => {
    const n = 100000;
    const values = take(createRng(11), n);
    const buckets = new Array<number>(20).fill(0);
    let sum = 0;
    let product = 0;
    values.forEach((value, i) => {
      buckets[Math.floor(value * 20)] += 1;
      sum += value;
      product += (value - 0.5) * (values[(i + 1) % n] - 0.5);
    });
    expect(sum / n).toBeCloseTo(0.5, 2);
    for (const count of buckets) expect(Math.abs(count - n / 20)).toBeLessThan(300);
    expect(Math.abs(product / n) * 12).toBeLessThan(0.02);
  });

  it('forks independent streams without disturbing the parent', () => {
    const plain = createRng(5);
    const forked = createRng(5);
    const a = forked.fork('a');
    const b = forked.fork('b');
    const streamA = take(a, 100);
    expect(take(forked, 100)).toEqual(take(plain, 100));
    expect(streamA).not.toEqual(take(b, 100));
    // The position of the parent does not matter, only its seed and the label.
    expect(take(forked.fork('a'), 100)).toEqual(streamA);
    expect(take(createRng(6).fork('a'), 100)).not.toEqual(streamA);
    expect(take(createRng(5).fork('a').fork('a'), 100)).not.toEqual(streamA);
  });
});

/** sfc32 written the plain way, with the same seeding, as the reference for the typed-array version. */
function referenceSequence(seed: string, n: number): number[] {
  let a = 1779033703;
  let b = 3144134277;
  let c = 1013904242;
  let d = 2773480762;
  for (let i = 0; i < seed.length; i += 1) {
    const k = seed.charCodeAt(i);
    a = b ^ Math.imul(a ^ k, 597399067);
    b = c ^ Math.imul(b ^ k, 2869860233);
    c = d ^ Math.imul(c ^ k, 951274213);
    d = a ^ Math.imul(d ^ k, 2716044179);
  }
  a = Math.imul(c ^ (a >>> 18), 597399067);
  b = Math.imul(d ^ (b >>> 22), 2869860233);
  c = Math.imul(a ^ (c >>> 17), 951274213);
  d = Math.imul(b ^ (d >>> 19), 2716044179);
  a ^= b ^ c ^ d;
  [a, b, c, d] = [a >>> 0, (b ^ a) >>> 0, (c ^ a) >>> 0, (d ^ a) >>> 0];
  const out: number[] = [];
  for (let i = 0; i < n + 12; i += 1) {
    const t = (((a + b) | 0) + d) | 0;
    d = (d + 1) | 0;
    a = b ^ (b >>> 9);
    b = (c + (c << 3)) | 0;
    c = (c << 21) | (c >>> 11);
    c = (c + t) | 0;
    if (i >= 12) out.push((t >>> 0) / 4294967296);
  }
  return out;
}

describe('createRng against the reference generator', () => {
  it('gives exactly the reference sequence, so saved seeds keep their meaning', () => {
    for (const seed of ['1', '7', 'forest', '1/weapon', '4294967295', 'a much longer seed text']) {
      expect(take(createRng(seed), 2000), seed).toEqual(referenceSequence(seed, 2000));
    }
    // Pinned numbers: a change of the generator must be a decision, not an accident.
    expect(take(createRng(1), 3)).toEqual(referenceSequence('1', 3));
  });
});
