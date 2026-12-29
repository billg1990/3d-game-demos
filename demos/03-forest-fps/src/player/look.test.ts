import { describe, expect, it } from 'vitest';
import { cameraPitch, lookPitch } from './look';

describe('look angles', () => {
  it('looks up when the mouse moves up, down when inverted', () => {
    expect(lookPitch(0, -30, 0.002, false, 1.55)).toBeCloseTo(0.06, 10);
    expect(lookPitch(0, -30, 0.002, true, 1.55)).toBeCloseTo(-0.06, 10);
  });

  it('stops at the limits', () => {
    expect(lookPitch(1.5, -5000, 0.002, false, 1.55)).toBe(1.55);
    expect(lookPitch(-1.5, 5000, 0.002, false, 1.55)).toBe(-1.55);
  });

  it('never turns over, whatever the recoil adds', () => {
    expect(cameraPitch(1.55, 0.2)).toBeLessThan(Math.PI / 2);
    expect(cameraPitch(0.3, 0.02)).toBeCloseTo(0.32, 10);
  });
});
