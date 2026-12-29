/**
 * Player settings: defaults, validation, and storage in the browser's localStorage.
 * Values given in the URL win over saved ones for this visit and are not written back by
 * themselves (changing another setting saves only what the player chose).
 */
import type { QualityName, Settings, SettingsStore } from '../core/contracts';
import { isQualityName, QUALITY_PROFILES } from './quality';

export const SETTINGS_KEY = 'forest-fps.settings.v1';

export const DEFAULT_SETTINGS: Readonly<Settings> = {
  quality: 'medium',
  sensitivity: 0.0022,
  invertY: false,
  fovDeg: 65,
  volume: 0.8,
  muted: false,
  headBob: true,
  showDebug: false,
};

function numberIn(value: unknown, min: number, max: number, fallback: number): number {
  return typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max
    ? value
    : fallback;
}

function booleanOr(value: unknown, fallback: boolean): boolean {
  return typeof value === 'boolean' ? value : fallback;
}

/** Turns anything into complete, valid settings; every bad or missing field becomes `base`'s. */
export function sanitizeSettings(raw: unknown, base: Readonly<Settings> = DEFAULT_SETTINGS): Settings {
  const from: Record<string, unknown> =
    typeof raw === 'object' && raw !== null ? (raw as Record<string, unknown>) : {};
  return {
    quality: isQualityName(from.quality) ? from.quality : base.quality,
    sensitivity: numberIn(from.sensitivity, 0.0001, 0.02, base.sensitivity),
    invertY: booleanOr(from.invertY, base.invertY),
    fovDeg: numberIn(from.fovDeg, 40, 110, base.fovDeg),
    volume: numberIn(from.volume, 0, 1, base.volume),
    muted: booleanOr(from.muted, base.muted),
    headBob: booleanOr(from.headBob, base.headBob),
    showDebug: booleanOr(from.showDebug, base.showDebug),
  };
}

/** The part of `Storage` we use, so tests can pass a fake and test mode can pass null. */
export type SettingsStorage = Pick<Storage, 'getItem' | 'setItem'>;

export interface SettingsOptions {
  /** Where to load from and save to; null keeps the settings in memory only. */
  storage: SettingsStorage | null;
  quality?: QualityName | null;
  showDebug?: boolean | null;
  /** The player asked the system for less motion: head bob starts switched off. */
  reducedMotion?: boolean;
}

function readStored(storage: SettingsStorage | null): unknown {
  try {
    return JSON.parse(storage?.getItem(SETTINGS_KEY) ?? 'null');
  } catch {
    return null; // unreadable or blocked storage: use the defaults
  }
}

export function createSettingsStore(options: SettingsOptions): SettingsStore {
  const { storage } = options;
  /** What gets saved: the player's own choices, without the URL overrides. */
  let saved = sanitizeSettings(readStored(storage), {
    ...DEFAULT_SETTINGS,
    headBob: !options.reducedMotion,
  });
  let current: Settings = {
    ...saved,
    ...(options.quality ? { quality: options.quality } : {}),
    ...(typeof options.showDebug === 'boolean' ? { showDebug: options.showDebug } : {}),
  };
  const listeners = new Set<(settings: Readonly<Settings>, changed: Partial<Settings>) => void>();

  return {
    get: () => current,
    set(patch) {
      const next = sanitizeSettings({ ...current, ...patch }, current);
      const changed: Partial<Settings> = {};
      for (const key of Object.keys(next) as Array<keyof Settings>) {
        if (next[key] !== current[key]) Object.assign(changed, { [key]: next[key] });
      }
      if (Object.keys(changed).length === 0) return;
      current = next;
      saved = { ...saved, ...changed };
      try {
        storage?.setItem(SETTINGS_KEY, JSON.stringify(saved));
      } catch {
        // Private windows may refuse storage; the setting still works for this visit.
      }
      for (const listener of [...listeners]) listener(current, changed);
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    profile: () => QUALITY_PROFILES[current.quality],
  };
}
