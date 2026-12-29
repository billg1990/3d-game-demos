/** The benchmark's result and the advice drawn from it. Pure. */
import type { QualityName } from '../core/contracts';
import type { FrameStats } from './stats';

/** 'ok' = measured to the end; 'cut short' = far too slow, stopped after some seconds. */
export type PassStatus = 'ok' | 'cut short' | 'skipped: too slow';

export interface PassResult extends FrameStats {
  quality: QualityName;
  status: PassStatus;
  /** The computer kept up with the display; it may be able to do more than the numbers say. */
  atDisplayLimit: boolean;
  /** Milliseconds of the game's own code per frame, up to the end of the draw calls. The graphics chip
   *  works on after that: its time is NOT in here. */
  codeMs: { average: number; p95: number; longest: number };
  /** Milliseconds the graphics chip needed per frame; null when the browser does not tell. EXPERIMENTAL:
   *  see `gpuTimer.ts`. */
  gpuMs: { average: number; p95: number } | null;
  drawCalls: { average: number; most: number };
  triangles: { average: number; most: number };
  /** Size of the drawn picture, and pixels per CSS pixel. */
  canvas: { width: number; height: number; pixelRatio: number };
  /** Times the pass started again because the page was hidden. */
  restarts: number;
}

export interface Advice {
  /** The level to play with, or null when even the lowest one does not run smoothly. */
  quality: QualityName | null;
  text: string;
}

/** A level runs smoothly when even its slowest 1 % of frames reach this rate ... */
export const SMOOTH_FPS = 50;
/** ... or this share of what the display can show, for displays slower than 60 Hz. */
export const SMOOTH_SHARE = 0.85;

export const ADVICE_RULE =
  `the highest level whose slowest 1 % of frames average at least ${SMOOTH_FPS} frames per second, ` +
  `or at least ${SMOOTH_SHARE * 100} % of the display's rate where that is less`;

const TITLES: Readonly<Record<QualityName, string>> = { low: 'Low', medium: 'Medium', high: 'High' };
export const titleOf = (quality: QualityName): string => TITLES[quality];

export function isSmooth(pass: Pick<PassResult, 'status' | 'low1Fps'>, displayHz: number | null): boolean {
  const enough = displayHz === null ? SMOOTH_FPS : Math.min(SMOOTH_FPS, displayHz * SMOOTH_SHARE);
  return pass.status === 'ok' && pass.low1Fps >= enough;
}

/** A rate as people read it: 60, but 5.4. */
export const showRate = (value: number): string => value.toFixed(value < 10 ? 1 : 0);

/** `passes` in the order low, medium, high, as far as they were asked for. */
export function advise(passes: readonly PassResult[], displayHz: number | null): Advice {
  const smooth = passes.filter((pass) => isSmooth(pass, displayHz));
  const best = smooth[smooth.length - 1];
  const highest = passes[passes.length - 1];
  if (!best || !highest) {
    const least = passes.find(({ status }) => status !== 'skipped: too slow');
    if (!least) return { quality: null, text: 'Nothing was measured.' };
    const numbers = `${showRate(least.averageFps)} frames per second on average, ${showRate(least.low1Fps)} in the slowest moments`;
    const text =
      least.quality === 'low'
        ? `Even Low is slow here: ${numbers}. A smaller window helps.`
        : `${titleOf(least.quality)} is slow here: ${numbers}. Low was not measured.`;
    return { quality: null, text };
  }
  if (best === highest) {
    const text = `This computer runs ${titleOf(best.quality)} smoothly.`;
    return {
      quality: best.quality,
      text: best.quality === 'high' ? text : `${text} Higher levels were not measured.`,
    };
  }
  const next = passes[passes.indexOf(best) + 1]!;
  return {
    quality: best.quality,
    text:
      `Use ${titleOf(best.quality)}: it runs smoothly on this computer. ` +
      `${titleOf(next.quality)} does not (${showRate(next.low1Fps)} frames per second in its slowest moments).`,
  };
}

/** Everything about the computer and the build that explains the numbers. */
export interface BenchFacts {
  game: { version: string; builtAt: string };
  map: string;
  /** True when the rifle is a stand-in, not the finished model. */
  riflePlaceholder: boolean;
  computer: {
    userAgent: string;
    cpus: number | null;
    memoryGb: number | null;
    window: { width: number; height: number };
    screen: { width: number; height: number };
    devicePixelRatio: number;
    fullscreen: boolean;
  };
  graphics: {
    vendor: string;
    renderer: string;
    maxTextureSize: number;
    maxAnisotropy: number;
    /** Whether multisampling was on. It is fixed when the page loads, so it is the same for all levels. */
    antialias: boolean;
  };
  /** Milliseconds of the stages of starting the game. */
  startup: Record<string, number>;
  problems: { errors: number; warnings: number };
}

export interface BenchResult extends BenchFacts {
  kind: 'forest-fps-benchmark';
  format: 1;
  finishedAt: string;
  secondsPerLevel: number;
  /** Measured before the tour, with nothing being drawn. */
  displayHz: number | null;
  /** The parts of the map the tour went through. */
  legs: string[];
  passes: PassResult[];
  advice: Advice & { rule: string };
  notes: string[];
}

export const NOTES: readonly string[] = [
  'Frame times are the times between two frames of the browser; it never shows more frames than the display can.',
  'codeMs is the time the processor spends in the game per frame. The time of the graphics chip is not in it.',
  'gpuMs (often null) is experimental and unverified: it had never produced a value on a real graphics chip when this was written.',
  'Antialiasing cannot change while the page is open: if one of the measured levels wants it, it is on for all.',
  'Frames within a tenth of a second after a jump to another part of the map are left out.',
];

/** Rounds every number in a result to `digits` decimals, so that the text stays readable. */
export function rounded<T>(value: T, digits = 2): T {
  return JSON.parse(
    JSON.stringify(value, (_key, entry: unknown) =>
      typeof entry === 'number' ? Number(entry.toFixed(digits)) : entry,
    ),
  ) as T;
}
