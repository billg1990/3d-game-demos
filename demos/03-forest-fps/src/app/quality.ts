/** The three quality levels and what they mean. */
import type { QualityName, QualityProfile } from '../core/contracts';

export const QUALITY_ORDER: readonly QualityName[] = ['low', 'medium', 'high'];

export const QUALITY_PROFILES: Readonly<Record<QualityName, QualityProfile>> = {
  low: {
    name: 'low',
    maxPixelRatio: 1,
    shadowMapSize: 0,
    shadowDistance: 0,
    grassDensity: 0.3,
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
    shadowMapSize: 1024,
    shadowDistance: 40,
    grassDensity: 0.65,
    grassDistance: 40,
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

export function nextQuality(current: QualityName): QualityName {
  return QUALITY_ORDER[(QUALITY_ORDER.indexOf(current) + 1) % QUALITY_ORDER.length]!;
}
