import { describe, expect, it } from 'vitest';
import { Ring } from './ring';

describe('Ring', () => {
  it('hands out every slot in turn and then the oldest again', () => {
    const ring = new Ring(4);
    const slots = Array.from({ length: 10 }, () => ring.next());
    expect(slots).toEqual([0, 1, 2, 3, 0, 1, 2, 3, 0, 1]);
    expect(ring.count).toBe(4);
  });

  it('knows how long an entry still has', () => {
    const ring = new Ring(4);
    ring.next();
    ring.next();
    expect([0, 1, 2, 3].map((slot) => ring.remaining(slot))).toEqual([2, 3, 0, 1]);
    for (let i = 0; i < 4; i += 1) {
      const slot = ring.next();
      expect(ring.remaining(slot)).toBe(3); // just written: last in line
    }
  });

  it('starts over when the limit changes and never exceeds its size', () => {
    const ring = new Ring(6, 3);
    for (let i = 0; i < 5; i += 1) ring.next();
    expect(ring.count).toBe(3);
    expect(ring.setLimit(3)).toBe(false);
    expect(ring.setLimit(100)).toBe(true);
    expect([ring.capacity, ring.count, ring.next()]).toEqual([6, 0, 0]);
    ring.setLimit(0);
    expect(ring.capacity).toBe(1);
    expect([ring.next(), ring.next()]).toEqual([0, 0]);
  });
});
