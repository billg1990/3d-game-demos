import { describe, expect, it } from 'vitest';
import { MIN_PIXEL_RATIO, pixelRatioFor } from './canvasSize';
import { QUALITY_ORDER, QUALITY_PROFILES } from './quality';

const MACBOOK_14 = { width: 1512, height: 982, devicePixelRatio: 2 };

describe('pixelRatioFor', () => {
  it('uses the screen ratio when nothing limits it', () => {
    const limits = { maxPixelRatio: 2, maxPixels: 5e6 };
    expect(pixelRatioFor({ width: 1280, height: 720, devicePixelRatio: 1 }, limits)).toBe(1);
    expect(pixelRatioFor({ width: 1280, height: 720, devicePixelRatio: 1.25 }, limits)).toBe(1.25);
  });

  it('applies the ratio limit first', () => {
    const limits = { maxPixelRatio: 1.5, maxPixels: 5e6 };
    expect(pixelRatioFor({ width: 1280, height: 720, devicePixelRatio: 2 }, limits)).toBe(1.5);
  });

  it('keeps a MacBook Pro in full screen within every budget and close to it', () => {
    for (const name of QUALITY_ORDER) {
      const profile = QUALITY_PROFILES[name];
      const ratio = pixelRatioFor(MACBOOK_14, profile);
      // three.js rounds the canvas size down like this.
      const pixels = Math.floor(MACBOOK_14.width * ratio) * Math.floor(MACBOOK_14.height * ratio);
      expect(pixels).toBeLessThanOrEqual(profile.maxPixels);
      expect(pixels).toBeGreaterThan(profile.maxPixels * 0.99);
    }
  });

  it('never goes below half resolution because of the budget', () => {
    const limits = { maxPixelRatio: 1, maxPixels: 1000 };
    expect(pixelRatioFor(MACBOOK_14, limits)).toBe(MIN_PIXEL_RATIO);
    // ... but a page zoomed out to 25 % keeps its own, lower ratio.
    expect(pixelRatioFor({ ...MACBOOK_14, devicePixelRatio: 0.25 }, limits)).toBe(0.25);
  });

  it('survives nonsense from the browser', () => {
    const limits = { maxPixelRatio: 2, maxPixels: 5e6 };
    expect(pixelRatioFor({ width: 0, height: 0, devicePixelRatio: 0 }, limits)).toBe(1);
    expect(pixelRatioFor({ width: 10, height: 10, devicePixelRatio: Number.NaN }, limits)).toBe(1);
  });
});
