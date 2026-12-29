/** URL parameters of the page. Pure, so it can be unit-tested. */
import type { QualityName } from '../core/contracts';
import { isQualityName, QUALITY_ORDER } from './quality';

export interface BenchParams {
  /** `benchSeconds=<n>`: measured seconds per quality level. */
  readonly seconds: number;
  /** `benchQuality=low,high`: the levels to measure, lowest first. */
  readonly qualities: readonly QualityName[];
}

const BENCH_SECONDS = 15;
const BENCH_MIN_SECONDS = 0.5;
const BENCH_MAX_SECONDS = 120;

export interface PageParams {
  /** `test=1`: expose `window.__fps`, fixed time steps, no localStorage. */
  readonly test: boolean;
  /** `loop=1`: also run the real frame loop in test mode. Always true outside test mode. */
  readonly loop: boolean;
  readonly seed: number | string;
  /** `noassets=1`: behave as if every asset file were missing. */
  readonly noAssets: boolean;
  /** `quality=low|medium|high`: overrides the saved setting. */
  readonly quality: QualityName | null;
  /** `debug=1|0`: overrides the saved setting. */
  readonly debug: boolean | null;
  /** `bench=1`: run the benchmark after loading; null otherwise. */
  readonly bench: BenchParams | null;
}

function flag(value: string | null): boolean | null {
  if (value === null) return null;
  return value !== '0' && value !== 'false';
}

function benchParams(query: URLSearchParams): BenchParams | null {
  if (!flag(query.get('bench'))) return null;
  const seconds = Number(query.get('benchSeconds') ?? BENCH_SECONDS);
  const wanted = (query.get('benchQuality') ?? '').split(',').map((name) => name.trim());
  const chosen = QUALITY_ORDER.filter((name) => wanted.includes(name));
  return {
    seconds: seconds >= BENCH_MIN_SECONDS ? Math.min(seconds, BENCH_MAX_SECONDS) : BENCH_SECONDS,
    qualities: chosen.length > 0 ? chosen : QUALITY_ORDER,
  };
}

export function parsePageParams(search: string): PageParams {
  const query = new URLSearchParams(search);
  const test = flag(query.get('test')) ?? false;
  const quality = query.get('quality');
  const seedText = query.get('seed');
  const seedNumber = Number(seedText);
  return {
    test,
    loop: !test || (flag(query.get('loop')) ?? false),
    seed: seedText === null || seedText === '' ? 1 : Number.isFinite(seedNumber) ? seedNumber : seedText,
    noAssets: flag(query.get('noassets')) ?? false,
    quality: isQualityName(quality) ? quality : null,
    debug: flag(query.get('debug')),
    bench: benchParams(query),
  };
}
