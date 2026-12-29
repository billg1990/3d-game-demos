import { describe, expect, it } from 'vitest';
import { atDisplayLimit, frameStats, median, percentile, refreshRate } from './stats';

const repeat = (value: number, times: number): number[] => new Array<number>(times).fill(value);

describe('percentile', () => {
  it('uses the nearest rank', () => {
    const list = Array.from({ length: 100 }, (_, i) => i + 1);
    expect(percentile(list, 0.5)).toBe(50);
    expect(percentile(list, 0.95)).toBe(95);
    expect(percentile(list, 0.99)).toBe(99);
    expect(percentile(list, 1)).toBe(100);
    expect(percentile(list, 0)).toBe(1);
    expect(percentile([7], 0.99)).toBe(7);
    expect(percentile([], 0.5)).toBe(0);
    expect(median([9, 1, 5])).toBe(5);
  });
});

describe('frameStats', () => {
  it('describes a perfectly even run', () => {
    const stats = frameStats(repeat(16, 125));
    expect(stats).toMatchObject({ frames: 125, seconds: 2, medianMs: 16, p99Ms: 16, longestMs: 16 });
    expect(stats.averageFps).toBeCloseTo(62.5, 9);
    expect(stats.low1Fps).toBeCloseTo(62.5, 9);
    expect(stats.over20ms).toBe(0);
  });

  it('shows hitches where the average hides them', () => {
    // 196 good frames, two of 40 ms, two of 100 ms, in any order.
    const stats = frameStats([40, ...repeat(10, 100), 100, 100, ...repeat(10, 96), 40]);
    expect(stats.frames).toBe(200);
    expect(stats.seconds).toBeCloseTo(2.24, 9);
    expect(stats.averageFps).toBeCloseTo(200 / 2.24, 9);
    expect(stats.low1Fps).toBeCloseTo(10, 9); // the slowest 1 % are the two of 100 ms
    expect(stats.medianMs).toBe(10);
    expect(stats.p95Ms).toBe(10);
    expect(stats.p99Ms).toBe(40);
    expect(stats.longestMs).toBe(100);
    expect(stats.over20ms).toBeCloseTo(0.02, 9);
    expect(stats.over33ms).toBeCloseTo(0.02, 9);
  });

  it('counts at least one frame as the slowest', () => {
    expect(frameStats([10, 10, 50]).low1Fps).toBeCloseTo(20, 9);
  });

  it('gives zeros, not NaN, without frames', () => {
    expect(Object.values(frameStats([])).every((value) => value === 0)).toBe(true);
  });
});

describe('the display', () => {
  it('is recognised in spite of rounded times', () => {
    expect(refreshRate(repeat(16.7, 60))).toBe(60);
    expect(refreshRate([8, 9, 8, 8, 9, 8, 8.4, 8.3, 30])).toBe(120);
    expect(refreshRate(repeat(1000 / 144, 100))).toBe(144);
    expect(refreshRate(repeat(1000 / 48, 40))).toBeCloseTo(48, 6);
    expect(refreshRate([])).toBeNull();
    expect(refreshRate(repeat(83, 12))).toBeNull(); // a busy computer, not a 12 Hz display
  });

  it('limits a pass whose median sits on it', () => {
    expect(atDisplayLimit(16.7, 60)).toBe(true);
    expect(atDisplayLimit(18, 60)).toBe(false);
    expect(atDisplayLimit(16.7, 120)).toBe(false);
    expect(atDisplayLimit(16.7, null)).toBe(false);
  });
});
