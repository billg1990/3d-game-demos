/** Volume curves as plain numbers, so that they can be tested without WebAudio. */

/** -60 dB: where an exponential decay counts as over. The last bit to zero is a short line. */
export const SILENCE = 0.001;
const RELEASE = 0.006;

export interface EnvelopeShape {
  /** Seconds from silence to `level`. Below 0.5 ms the start would click. */
  attack: number;
  /** Seconds at `level`. */
  hold?: number;
  /** Seconds from `level` down to -60 dB. */
  decay: number;
  level: number;
}

/** What is needed of an AudioParam. */
export type Automation = Pick<
  AudioParam,
  'setValueAtTime' | 'linearRampToValueAtTime' | 'exponentialRampToValueAtTime'
>;

/**
 * A knock or a swish: up in a line, held, then an exponential decay that ends at exactly zero. Writes it
 * to `param` from context time `start` on and returns its length in seconds. (A shot has two dozen of
 * these; a list of points in between would be a tenth of all the garbage it makes.)
 */
export function writeEnvelope(
  param: Automation,
  { attack, hold = 0, decay, level }: EnvelopeShape,
  start: number,
): number {
  const rise = Math.max(attack, 0.0005);
  const top = rise + Math.max(hold, 0);
  const end = top + Math.max(decay, 0.001);
  param.setValueAtTime(0, start);
  param.linearRampToValueAtTime(level, start + rise);
  if (hold > 0) param.linearRampToValueAtTime(level, start + top);
  param.exponentialRampToValueAtTime(level * SILENCE, start + end);
  param.linearRampToValueAtTime(0, start + end + RELEASE);
  return end + RELEASE;
}

export const dbToGain = (db: number): number => 10 ** (db / 20);
export const gainToDb = (gain: number): number => (gain > 0 ? 20 * Math.log10(gain) : -Infinity);

/** The volume slider is squared: equal steps of the slider then sound like roughly equal steps. */
export function volumeToGain(volume: number, muted: boolean): number {
  if (muted || !(volume > 0)) return 0;
  return Math.min(volume, 1) ** 2;
}
