/**
 * Small differences between repetitions of the same sound, so that automatic fire and footsteps
 * do not sound like one recording played again and again. Three base variants per sound, never the
 * same one twice in a row, plus a little continuous scatter.
 */
import type { Rng } from '../core/contracts';

export interface Variation {
  /** 0, 1 or 2; differs from the previous one of the same sound. */
  readonly index: number;
  /** Multiplies pitches of tones. */
  readonly pitch: number;
  /** Multiplies filter frequencies (brighter or duller). */
  readonly tone: number;
  /** Multiplies the time offsets inside the sound. */
  readonly timing: number;
  /** Multiplies the level. */
  readonly level: number;
  /** More random numbers in 0..1 for details, for example where in the noise to start. */
  random(): number;
}

const VARIANTS: ReadonlyArray<{ pitch: number; tone: number; timing: number; level: number }> = [
  { pitch: 1, tone: 1, timing: 1, level: 1 },
  { pitch: 0.965, tone: 1.13, timing: 1.09, level: 0.95 },
  { pitch: 1.04, tone: 0.89, timing: 0.93, level: 0.97 },
];

export interface VariationSource {
  next(sound: string): Variation;
}

export function createVariationSource(rng: Rng): VariationSource {
  const last = new Map<string, number>();
  const scatter = (amount: number) => 1 + rng.range(-amount, amount);
  const random = () => rng.next();
  return {
    next(sound) {
      const previous = last.get(sound);
      const index =
        previous === undefined
          ? Math.floor(rng.next() * VARIANTS.length)
          : (previous + 1 + Math.floor(rng.next() * (VARIANTS.length - 1))) % VARIANTS.length;
      last.set(sound, index);
      const base = VARIANTS[index]!;
      return {
        index,
        pitch: base.pitch * scatter(0.012),
        tone: base.tone * scatter(0.05),
        timing: base.timing * scatter(0.04),
        level: base.level * scatter(0.04),
        random,
      };
    },
  };
}
