/**
 * Fixed-step timing: turns irregular display frames into whole simulation steps.
 * Pure (no clock of its own), so it can be unit-tested.
 */

/** Length of one simulation step in seconds. */
export const FIXED_STEP = 1 / 60;
/** Longest frame we try to catch up with. */
export const MAX_FRAME_DT = 0.1;
/** Most simulation steps in one display frame; time beyond that is dropped (the game slows down
 *  instead of falling further and further behind). */
export const MAX_STEPS_PER_FRAME = 5;

/** Clamps a measured frame time to something the game can digest. */
export function clampFrameDt(seconds: number): number {
  return Number.isFinite(seconds) ? Math.min(Math.max(seconds, 0), MAX_FRAME_DT) : 0;
}

export class FixedStepClock {
  private accumulator = 0;

  /** Adds frame time and returns how many fixed steps to run now. */
  advance(dt: number): number {
    // The epsilon absorbs rounding: a display running at exactly 60 Hz must give 1 step per
    // frame, not an occasional 0 followed by 2.
    this.accumulator += clampFrameDt(dt);
    const due = Math.floor(this.accumulator / FIXED_STEP + 1e-6);
    if (due > MAX_STEPS_PER_FRAME) {
      this.accumulator = 0;
      return MAX_STEPS_PER_FRAME;
    }
    this.accumulator = Math.max(0, this.accumulator - due * FIXED_STEP);
    return due;
  }

  /** How far the frame is between the last fixed step and the next one, 0..1. */
  get alpha(): number {
    return Math.min(1, this.accumulator / FIXED_STEP);
  }

  /** Forgets leftover time; call it whenever the game is not playing. */
  reset(): void {
    this.accumulator = 0;
  }
}

/** Rolling average of the last frame times. */
export class FrameAverage {
  private readonly samples: Float64Array;
  private count = 0;
  private next = 0;

  constructor(size = 60) {
    this.samples = new Float64Array(size);
  }

  add(seconds: number): void {
    this.samples[this.next] = seconds;
    this.next = (this.next + 1) % this.samples.length;
    this.count = Math.min(this.count + 1, this.samples.length);
  }

  /** Average in seconds, 0 when there are no samples yet. */
  get average(): number {
    if (this.count === 0) return 0;
    let sum = 0;
    for (let i = 0; i < this.count; i++) sum += this.samples[i]!;
    return sum / this.count;
  }
}
