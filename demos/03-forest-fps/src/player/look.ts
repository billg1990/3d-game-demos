/** Mouse movement to look angles. No smoothing and no acceleration: raw input feels best. */
import { MathUtils } from 'three';

/** Straight up is the end of the way, also when recoil pushes further. */
const VERTICAL = Math.PI / 2 - 1e-3;

/** New pitch after the mouse moved `dy` pixels down, kept within +-`maxPitch`. */
export function lookPitch(
  pitch: number,
  dy: number,
  scale: number,
  invertY: boolean,
  maxPitch: number,
): number {
  return MathUtils.clamp(pitch - dy * scale * (invertY ? -1 : 1), -maxPitch, maxPitch);
}

/** Look pitch plus recoil and nod: may pass the look limit, but never turns over. */
export function cameraPitch(pitch: number, extra: number): number {
  return MathUtils.clamp(pitch + extra, -VERTICAL, VERTICAL);
}
