/**
 * The three quality levels and what they mean.
 *
 * `maxPixels` is the number to change first when a level turns out too slow or needlessly soft on a real
 * computer (`?bench=1` measures it): most of a frame's cost grows with the number of pixels. For
 * comparison, a 14 inch MacBook Pro in full screen has 1512 x 982 points, that is 1.5 million pixels at
 * ratio 1 and 5.9 million at its own ratio of 2.
 */
import type { QualityName, QualityProfile } from '../core/contracts';

export const QUALITY_ORDER: readonly QualityName[] = ['low', 'medium', 'high'];

export const QUALITY_PROFILES: Readonly<Record<QualityName, QualityProfile>> = {
  low: {
    name: 'low',
    maxPixelRatio: 1,
    maxPixels: 1.3e6,
    shadowMapSize: 0,
    shadowDistance: 0,
    grassDensity: 0.45,
    grassDistance: 25,
    vegetationDistance: 120,
    antialias: false,
    surfaceDetail: 'simple',
    textureAnisotropy: 1,
    maxDecals: 24,
    maxParticles: 120,
  },
  medium: {
    name: 'medium',
    maxPixelRatio: 1.5,
    maxPixels: 2.5e6,
    shadowMapSize: 1024,
    shadowDistance: 40,
    grassDensity: 0.9,
    grassDistance: 45,
    vegetationDistance: 170,
    antialias: true,
    surfaceDetail: 'full',
    textureAnisotropy: 4,
    maxDecals: 48,
    maxParticles: 300,
  },
  high: {
    name: 'high',
    maxPixelRatio: 2,
    maxPixels: 5e6,
    shadowMapSize: 2048,
    shadowDistance: 55,
    grassDensity: 1,
    grassDistance: 55,
    vegetationDistance: 260,
    antialias: true,
    surfaceDetail: 'full',
    textureAnisotropy: 8,
    maxDecals: 96,
    maxParticles: 600,
  },
};

export function isQualityName(value: unknown): value is QualityName {
  return value === 'low' || value === 'medium' || value === 'high';
}

/** What the G key does: one level lower each time, and from the lowest back to the highest. The game
 *  tells a player whose computer is too slow to press G, so the first press has to help. */
export function nextQuality(current: QualityName): QualityName {
  const { length } = QUALITY_ORDER;
  return QUALITY_ORDER[(QUALITY_ORDER.indexOf(current) + length - 1) % length]!;
}
