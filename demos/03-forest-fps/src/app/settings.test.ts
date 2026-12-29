import { describe, expect, it } from 'vitest';
import { parsePageParams } from './params';
import { nextQuality, QUALITY_ORDER, QUALITY_PROFILES } from './quality';
import { createSettingsStore, DEFAULT_SETTINGS, sanitizeSettings, SETTINGS_KEY } from './settings';

function fakeStorage(initial?: string) {
  const data = new Map<string, string>(initial === undefined ? [] : [[SETTINGS_KEY, initial]]);
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => void data.set(key, value),
    read: () => JSON.parse(data.get(SETTINGS_KEY) ?? 'null') as unknown,
  };
}

describe('sanitizeSettings', () => {
  it('returns the defaults for anything that is not an object', () => {
    for (const raw of [null, undefined, 3, 'x', []]) expect(sanitizeSettings(raw)).toEqual(DEFAULT_SETTINGS);
  });

  it('keeps good fields and replaces bad ones', () => {
    const result = sanitizeSettings({ quality: 'ultra', fovDeg: 80, volume: 7, invertY: 'yes', extra: 1 });
    expect(result).toEqual({ ...DEFAULT_SETTINGS, fovDeg: 80 });
  });
});

describe('createSettingsStore', () => {
  it('loads saved values and survives broken storage', () => {
    expect(createSettingsStore({ storage: fakeStorage('{"volume":0.25}') }).get().volume).toBe(0.25);
    expect(createSettingsStore({ storage: fakeStorage('{oops') }).get()).toEqual(DEFAULT_SETTINGS);
    const blocked = {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('blocked');
      },
    };
    const store = createSettingsStore({ storage: blocked });
    store.set({ volume: 0.5 });
    expect(store.get().volume).toBe(0.5);
  });

  it('saves changes, and tells subscribers only what changed', () => {
    const storage = fakeStorage();
    const store = createSettingsStore({ storage });
    const seen: unknown[] = [];
    const off = store.subscribe((_, changed) => seen.push(changed));
    store.set({ quality: 'high', volume: DEFAULT_SETTINGS.volume });
    store.set({ quality: 'high' });
    off();
    store.set({ volume: 0.1 });
    expect(seen).toEqual([{ quality: 'high' }]);
    expect(storage.read()).toEqual({ ...DEFAULT_SETTINGS, quality: 'high', volume: 0.1 });
    expect(store.profile()).toBe(QUALITY_PROFILES.high);
  });

  it('applies URL overrides without saving them', () => {
    const storage = fakeStorage();
    const store = createSettingsStore({ storage, quality: 'low', showDebug: true });
    expect(store.get()).toMatchObject({ quality: 'low', showDebug: true });
    store.set({ volume: 0.3 });
    expect(storage.read()).toEqual({ ...DEFAULT_SETTINGS, volume: 0.3 });
  });

  it('starts without head bob when the system asks for less motion, unless the player chose it', () => {
    expect(createSettingsStore({ storage: null }).get().headBob).toBe(true);
    expect(createSettingsStore({ storage: null, reducedMotion: true }).get().headBob).toBe(false);
    const chosen = fakeStorage('{"headBob":true}');
    expect(createSettingsStore({ storage: chosen, reducedMotion: true }).get().headBob).toBe(true);
  });

  it('rejects invalid patches', () => {
    const store = createSettingsStore({ storage: null });
    store.set({ fovDeg: Number.NaN });
    expect(store.get().fovDeg).toBe(DEFAULT_SETTINGS.fovDeg);
  });
});

describe('quality', () => {
  it('cycles low, medium, high, low', () => {
    expect(QUALITY_ORDER.map(nextQuality)).toEqual(['medium', 'high', 'low']);
  });

  it('never gets cheaper from one level to the next', () => {
    const [low, medium, high] = QUALITY_ORDER.map((name) => QUALITY_PROFILES[name]);
    for (const key of [
      'maxPixelRatio',
      'shadowMapSize',
      'shadowDistance',
      'grassDensity',
      'grassDistance',
      'vegetationDistance',
      'maxDecals',
      'maxParticles',
    ] as const) {
      expect(low![key]).toBeLessThan(medium![key]);
      expect(medium![key]).toBeLessThan(high![key]);
    }
  });
});

describe('parsePageParams', () => {
  it('has sensible defaults', () => {
    expect(parsePageParams('')).toEqual({
      test: false,
      loop: true,
      seed: 1,
      noAssets: false,
      quality: null,
      debug: null,
    });
  });

  it('reads every parameter', () => {
    expect(parsePageParams('?test=1&quality=low&seed=42&noassets=1&debug=1')).toEqual({
      test: true,
      loop: false,
      seed: 42,
      noAssets: true,
      quality: 'low',
      debug: true,
    });
    expect(parsePageParams('?test=1&loop=1&seed=abc&quality=ultra&debug=0')).toMatchObject({
      loop: true,
      seed: 'abc',
      quality: null,
      debug: false,
    });
  });
});
