/** Statistics of a list of frame times. Pure. */

export interface FrameStats {
  frames: number;
  /** Seconds covered by those frames. */
  seconds: number;
  /** Frames per second over the whole stretch. */
  averageFps: number;
  /** Average rate of the slowest 1 % of the frames (at least one frame). */
  low1Fps: number;
  medianMs: number;
  p95Ms: number;
  p99Ms: number;
  longestMs: number;
  /** Shares 0..1 of the frames that took longer than 20 ms and longer than 33.4 ms (two frames of a
   *  60 Hz display: a visible stutter). */
  over20ms: number;
  over33ms: number;
}

/** The smallest value that at least `share` (0..1) of the values do not exceed ("nearest rank"). */
export function percentile(sorted: readonly number[], share: number): number {
  if (sorted.length === 0) return 0;
  const rank = Math.ceil(share * sorted.length - 1e-9);
  return sorted[Math.min(Math.max(rank, 1), sorted.length) - 1]!;
}

const sum = (values: readonly number[]): number => values.reduce((total, value) => total + value, 0);

export function average(values: readonly number[]): number {
  return values.length > 0 ? sum(values) / values.length : 0;
}

const ascending = (values: readonly number[]): number[] => [...values].sort((a, b) => a - b);

export const median = (values: readonly number[]): number => percentile(ascending(values), 0.5);

/** `frameMs`: time between one frame and the next, in milliseconds. */
export function frameStats(frameMs: readonly number[]): FrameStats {
  const sorted = ascending(frameMs);
  const { length } = sorted;
  const total = sum(sorted);
  const slowest = sorted.slice(length - Math.max(1, Math.ceil(length * 0.01 - 1e-9)));
  const rate = (ms: number): number => (ms > 0 ? 1000 / ms : 0);
  const shareOver = (limit: number): number =>
    length > 0 ? sorted.filter((ms) => ms > limit).length / length : 0;
  return {
    frames: length,
    seconds: total / 1000,
    averageFps: rate(average(sorted)),
    low1Fps: rate(average(slowest)),
    medianMs: percentile(sorted, 0.5),
    p95Ms: percentile(sorted, 0.95),
    p99Ms: percentile(sorted, 0.99),
    longestMs: sorted[length - 1] ?? 0,
    over20ms: shareOver(20),
    over33ms: shareOver(33.4),
  };
}

/** Rates displays really have. Browsers round frame times, so a measured rate is a little off. */
const DISPLAY_RATES = [30, 50, 60, 75, 90, 100, 120, 144, 165, 240];

/** No display is slower than this: fewer idle frames mean that the computer was busy with other things. */
const SLOWEST_DISPLAY = 24;

/** The display's refresh rate, judged from frames in which nothing was drawn; null when they do not tell. */
export function refreshRate(idleFrameMs: readonly number[]): number | null {
  const typical = median(idleFrameMs);
  if (typical <= 0) return null;
  const measured = 1000 / typical;
  if (measured < SLOWEST_DISPLAY * 0.96) return null;
  const known = DISPLAY_RATES.find((rate) => Math.abs(measured / rate - 1) < 0.04);
  return known ?? Math.round(measured * 10) / 10;
}

/** True when the frames come as fast as the display shows them: the computer may be able to do more. */
export function atDisplayLimit(medianMs: number, displayHz: number | null): boolean {
  return displayHz !== null && medianMs > 0 && medianMs <= (1000 / displayHz) * 1.05;
}
