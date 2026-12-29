import { describe, expect, it } from 'vitest';
import { clampFrameDt, FIXED_STEP, FixedStepClock, FrameAverage, MAX_STEPS_PER_FRAME } from './loop';

function run(clock: FixedStepClock, dt: number, frames: number): number[] {
  return Array.from({ length: frames }, () => clock.advance(dt));
}

describe('FixedStepClock', () => {
  it('gives exactly one step per frame on a 60 Hz display', () => {
    expect(run(new FixedStepClock(), 1 / 60, 1000).every((steps) => steps === 1)).toBe(true);
  });

  it('gives a step every other frame at 120 Hz and reports the fraction', () => {
    const clock = new FixedStepClock();
    expect(clock.advance(1 / 120)).toBe(0);
    expect(clock.alpha).toBeCloseTo(0.5, 6);
    expect(clock.advance(1 / 120)).toBe(1);
    expect(clock.alpha).toBeCloseTo(0, 6);
  });

  it('keeps the total right for odd frame rates', () => {
    const total = run(new FixedStepClock(), 1 / 47, 470).reduce((a, b) => a + b, 0);
    expect(Math.abs(total - 600)).toBeLessThanOrEqual(1);
  });

  it('caps the steps of a long frame and drops the rest', () => {
    const clock = new FixedStepClock();
    expect(clock.advance(3)).toBe(MAX_STEPS_PER_FRAME);
    expect(clock.alpha).toBe(0);
    expect(clock.advance(FIXED_STEP)).toBe(1);
  });

  it('forgets leftover time on reset', () => {
    const clock = new FixedStepClock();
    clock.advance(FIXED_STEP * 0.9);
    clock.reset();
    expect(clock.advance(FIXED_STEP * 0.9)).toBe(0);
  });
});

describe('clampFrameDt', () => {
  it('rejects nonsense and limits long frames', () => {
    expect(clampFrameDt(-1)).toBe(0);
    expect(clampFrameDt(Number.NaN)).toBe(0);
    expect(clampFrameDt(0.02)).toBe(0.02);
    expect(clampFrameDt(9)).toBe(0.1);
  });
});

describe('FrameAverage', () => {
  it('averages only the most recent samples', () => {
    const average = new FrameAverage(2);
    expect(average.average).toBe(0);
    average.add(1);
    expect(average.average).toBe(1);
    average.add(2);
    average.add(4);
    expect(average.average).toBe(3);
  });
});
