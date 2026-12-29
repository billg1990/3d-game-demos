/** Pure helpers of the HUD: numbers in, numbers and texts out. No DOM. */
import type { Diagnostics, LevelData, ReloadStage } from '../core/contracts';

const clamp = (value: number, min: number, max: number): number => Math.min(Math.max(value, min), max);

/** Radius in CSS pixels of a cone of `radians` around the middle of the picture. */
export function spreadToPixels(radians: number, fovDeg: number, viewportHeight: number): number {
  const halfFov = (fovDeg * Math.PI) / 360;
  return (Math.tan(radians) / Math.tan(halfFov)) * (viewportHeight / 2);
}

/** 1 below `from`, 0 above `to`, smooth in between. */
export function fadeOut(value: number, from: number, to: number): number {
  const t = clamp((value - from) / (to - from), 0, 1);
  return 1 - t * t * (3 - 2 * t);
}

export type AmmoLevel = 'normal' | 'low' | 'empty';

export function ammoLevel(ammo: number, capacity: number): AmmoLevel {
  if (ammo <= 0) return 'empty';
  return ammo <= capacity / 4 ? 'low' : 'normal';
}

/** The four steps of a reload that fill the bar, in order. */
export const RELOAD_STAGES = ['mag_out', 'mag_in', 'charge', 'ready'] as const;

/** Seconds from the start of the reload at which each of them happens. */
export type ReloadTimes = readonly [number, number, number, number];

/**
 * How full each of the four segments is, 0..1. Finished stages are full; the one in progress grows
 * with time but fills up only when its event really comes.
 */
export function reloadSegments(
  stage: ReloadStage | null,
  time: number,
  times: ReloadTimes | null,
): [number, number, number, number] {
  const done = stage === null || stage === 'start' ? 0 : RELOAD_STAGES.indexOf(stage) + 1;
  const segment = (index: number): number => {
    if (index < done) return 1;
    if (index > done || stage === null || !times) return 0;
    const from = index === 0 ? 0 : times[index - 1]!;
    const length = times[index]! - from;
    return length > 0 ? clamp((time - from) / length, 0, 0.9) : 0;
  };
  return [segment(0), segment(1), segment(2), segment(3)];
}

/** Mouse sensitivity as the player sees it: 1 is the default. */
export function sensitivityFactor(sensitivity: number, normal: number): number {
  return Math.round((sensitivity / normal) * 20) / 20;
}

export const percent = (share: number): string => `${Math.round(share * 100)} %`;

/** Is the finished rifle shown? 'box': the one built in code, because the file is missing or broken;
 *  'grey box': the art team's own stand-in; null: the finished rifle. The weapon system says so in its
 *  lines for the debug overlay ("weapons/rifle.glb", "... (placeholder)", "box rifle"). */
export function rifleStandIn(info: ReturnType<Diagnostics['debugInfo']>): 'box' | 'grey box' | null {
  const model = String(info.find(({ system }) => system === 'weapon')?.info['model'] ?? '');
  if (model.startsWith('box rifle') || model === 'none') return 'box';
  return model.includes('(placeholder)') ? 'grey box' : null;
}

/** What the player should know about missing art, one sentence each; empty when nothing is missing. */
export function missingArt(
  level: LevelData['source'],
  rifle: ReturnType<typeof rifleStandIn>,
  warnings: readonly string[],
): string[] {
  const lines: string[] = [];
  if (level === 'builtin') lines.push('Forest art missing: a generated forest is shown');
  if (rifle === 'box') lines.push('Rifle art missing: a box rifle is shown');
  if (rifle === 'grey box') lines.push('Rifle art not final: a grey-box rifle is shown');
  // Files that explain one of the lines above are not counted again.
  const count = warnings.filter(
    (text) =>
      text.startsWith('missing asset') &&
      !(level === 'builtin' && text.includes(' forest/')) &&
      !(rifle === 'box' && text.includes(' weapons/')),
  ).length;
  if (count === 1) lines.push('1 art file missing: stand-in in use');
  if (count > 1) lines.push(`${count} art files missing: stand-ins in use`);
  return lines;
}
