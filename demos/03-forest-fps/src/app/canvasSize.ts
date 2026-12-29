/** How many pixels the picture gets. Pure, so it can be unit-tested. */
import type { QualityProfile } from '../core/contracts';

/** Below half the screen's points the picture is too blurred to play, however slow the computer is. */
export const MIN_PIXEL_RATIO = 0.5;

export interface Viewport {
  /** Size of the page in CSS pixels. */
  readonly width: number;
  readonly height: number;
  readonly devicePixelRatio: number;
}

/**
 * Pixels drawn per CSS pixel: the screen's own ratio, limited by the quality level's `maxPixelRatio` and
 * then lowered until the whole picture stays within `maxPixels`. The shape of the picture never changes.
 */
export function pixelRatioFor(
  { width, height, devicePixelRatio }: Viewport,
  limits: Pick<QualityProfile, 'maxPixelRatio' | 'maxPixels'>,
): number {
  const ratio = Math.min(devicePixelRatio > 0 ? devicePixelRatio : 1, limits.maxPixelRatio);
  const fitting = Math.sqrt(limits.maxPixels / Math.max(1, width * height));
  if (fitting >= ratio) return ratio;
  // A page that is zoomed out has a ratio below the minimum by itself; that is fine.
  return Math.max(fitting, Math.min(ratio, MIN_PIXEL_RATIO));
}
