/** Types of `target-sight-core.mjs` for the TypeScript files that import it. */
interface Place {
  x: number;
  z: number;
}
interface Point extends Place {
  y: number;
}
export interface SamplePoint extends Place {
  at: number;
}
export interface Thresholds {
  clearShare: number;
  clearPixels: number;
  hiddenShare: number;
  edgeOnDeg: number;
}
export type Verdict = 'clear' | 'partly' | 'hidden' | 'edge on' | 'too small';
export interface SightRow {
  kind: string;
  target: string;
  viewpoint: string;
  verdict: Verdict;
  share: number;
  distance: number;
  fromSpawn: number;
}
export const THRESHOLDS: Thresholds;
export function faceAngleDeg(target: Point, yaw: number, eye: Point): number;
export function bearingDeg(from: Place, cameraYaw: number, to: Place): number;
export function samplePath(points: readonly Place[], step: number, taken?: Place[]): SamplePoint[];
export function ringPoints(centre: Place, radius: number, count: number): SamplePoint[];
export function verdict(
  sight: { share: number; fullPixels: number; angleDeg: number },
  limits?: Thresholds,
): Verdict;
export function describeCover(
  counts: Record<string, number>,
  total: number,
): Array<{ name: string; share: number }>;
export function summarize(
  rows: readonly SightRow[],
  targets: ReadonlyArray<{ id: string }>,
): {
  targets: number;
  clearFromSpawn: string[];
  clearFromRing: string[];
  uncovered: string[];
  others: Array<{ target: string; clearAt: string | null; distance: number | undefined }>;
};
