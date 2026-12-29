/**
 * Notices when the game has been drawing slowly for a while. Pure: it is fed real frame times (never
 * simulated time) and answers once. It only informs; nothing switches the quality by itself.
 */
import { QUALITY_ORDER } from './quality';
import type { QualityName } from '../core/contracts';

/** The average is taken over this many seconds of play ... */
export const SLOW_WINDOW = 5;
/** ... and compared with this many frames per second. */
export const SLOW_FPS = 30;
/** A single frame longer than this says something about loading or another program, not the game. */
const LONGEST_FRAME = 2;

export class SlowWatch {
  private readonly frames: number[] = [];
  private total = 0;
  private told = false;

  /** Forgets the measured frames; call it when play starts or the quality changes. */
  restart(): void {
    this.frames.length = 0;
    this.total = 0;
  }

  /** Adds one frame of play. Returns the average rate the one time the player should be told. */
  add(seconds: number, quality: QualityName): number | null {
    if (this.told || quality === QUALITY_ORDER[0]) return null;
    if (!(seconds > 0)) return null;
    const frame = Math.min(seconds, LONGEST_FRAME);
    this.frames.push(frame);
    this.total += frame;
    if (this.total < SLOW_WINDOW) return null;
    const fps = this.frames.length / this.total;
    if (fps < SLOW_FPS) {
      this.told = true;
      return fps;
    }
    // Keep a window of just under the full length, so that the next frame completes it again.
    while (this.total >= SLOW_WINDOW) this.total -= this.frames.shift()!;
    return null;
  }
}
