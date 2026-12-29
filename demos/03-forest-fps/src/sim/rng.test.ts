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
