/**
 * Seeded random numbers. All gameplay randomness goes through these generators so that a run can
 * be repeated exactly from its seed.
 *
 * Generator: sfc32 (Chris Doty-Humphrey's "small fast counting" generator, 128 bits of state).
 * Seeding: the seed is turned into text and hashed to four 32-bit words, so `1` and `'1'` give the
 * same sequence and neighbouring seeds give unrelated ones.
 */
import type { Rng } from '../core/contracts';

/** Hashes text to four 32-bit words (the public-domain "cyrb128" mixer). */
function hashText(text: string): [number, number, number, number] {
  let a = 1779033703;
  let b = 3144134277;
  let c = 1013904242;
  let d = 2773480762;
  for (let i = 0; i < text.length; i += 1) {
    const k = text.charCodeAt(i);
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
  return [a >>> 0, (b ^ a) >>> 0, (c ^ a) >>> 0, (d ^ a) >>> 0];
}

/** Seeded random number generator. The same seed always gives the same sequence. */
export function createRng(seed: number | string): Rng {
  const name = String(seed);
  let [a, b, c, d] = hashText(name);

  const next = (): number => {
    const t = (((a + b) | 0) + d) | 0;
    d = (d + 1) | 0;
    a = b ^ (b >>> 9);
    b = (c + (c << 3)) | 0;
    c = (c << 21) | (c >>> 11);
    c = (c + t) | 0;
    return (t >>> 0) / 4294967296;
  };
  for (let i = 0; i < 12; i += 1) next();

  return {
    next,
    range: (min, max) => {
      const value = min + (max - min) * next();
      // Rounding can land exactly on `max` for very narrow ranges; keep the range half open.
      return value < max ? value : min;
    },
    // Derived from the seed, not from the current position: forking never disturbs the parent and
    // the same label always names the same stream.
    fork: (label) => createRng(`${name}/${label}`),
  };
}
