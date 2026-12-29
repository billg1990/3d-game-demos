/** Volume curves as plain numbers, so that they can be tested without WebAudio. */

export interface EnvelopePoint {
  /** Seconds from the start of the sound. */
  time: number;
  value: number;
  /** How to get here from the previous point. `set` jumps and is only used for the first point. */
  curve: 'set' | 'linear' | 'exponential';
}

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

/** A knock or a swish: up in a line, held, then an exponential decay that ends at exactly zero. */
export function envelope({ attack, hold = 0, decay, level }: EnvelopeShape): EnvelopePoint[] {
  const rise = Math.max(attack, 0.0005);
  const top = rise + Math.max(hold, 0);
  const points: EnvelopePoint[] = [
    { time: 0, value: 0, curve: 'set' },
    { time: rise, value: level, curve: 'linear' },
  ];
  if (hold > 0) points.push({ time: top, value: level, curve: 'linear' });
  const end = top + Math.max(decay, 0.001);
  points.push({ time: end, value: level * SILENCE, curve: 'exponential' });
  points.push({ time: end + RELEASE, value: 0, curve: 'linear' });
  return points;
}

export function envelopeLength(points: readonly EnvelopePoint[]): number {
  return points.at(-1)?.time ?? 0;
}

/** Writes the points to a gain (or any other parameter) starting at `start`. */
export function applyEnvelope(param: AudioParam, points: readonly EnvelopePoint[], start: number): void {
  for (const { time, value, curve } of points) {
    if (curve === 'set') param.setValueAtTime(value, start + time);
    else if (curve === 'linear') param.linearRampToValueAtTime(value, start + time);
    else param.exponentialRampToValueAtTime(value, start + time);
  }
}

export const dbToGain = (db: number): number => 10 ** (db / 20);
export const gainToDb = (gain: number): number => (gain > 0 ? 20 * Math.log10(gain) : -Infinity);

/** The volume slider is squared: equal steps of the slider then sound like roughly equal steps. */
export function volumeToGain(volume: number, muted: boolean): number {
  if (muted || !(volume > 0)) return 0;
  return Math.min(volume, 1) ** 2;
}
