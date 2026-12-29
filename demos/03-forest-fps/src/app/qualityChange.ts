/**
 * Changes the graphics level so that the player knows what is going on. The first change to a level in a
 * visit builds its shader programs, and the picture stands still for that long. So the notice comes first,
 * the browser gets time to put it on the screen, and only then the change is made.
 *
 * Pure: the shell calls `beginFrame` at the start of every frame of its loop and brings the clock.
 */
import type { QualityName } from '../core/contracts';

/** Whole frames between showing the notice and the change: after one the browser has the text, after two it
 *  is on the screen even where another process paints the page. */
const FRAMES_AHEAD = 2;
/** A level that has been used before changes in no time; then the notice must not just flicker. */
const SHORTEST_MS = 500;

export interface QualityChangeOptions {
  /** False without a frame loop (tests that step by hand): every change is made at once. */
  readonly loopRuns: boolean;
  current(): QualityName;
  showNotice(visible: boolean): void;
}

interface Wanted {
  readonly quality: QualityName;
  readonly apply: () => void;
}

export class QualityChange {
  private wanted: Wanted | null = null;
  private framesSeen = 0;
  /** When the notice was first on the page; null while there is none. */
  private shownAt: number | null = null;

  constructor(private readonly options: QualityChangeOptions) {}

  /** The level the player will have when nothing else is asked for. */
  get target(): QualityName {
    return this.wanted?.quality ?? this.options.current();
  }

  /**
   * Calls `apply`, which has to set the level, after the notice has been painted; at once when `quality` is
   * the level in use or no loop runs. A newer request replaces one that is still waiting.
   */
  request(quality: QualityName, apply: () => void): void {
    if (!this.options.loopRuns || quality === this.options.current()) {
      this.wanted = null;
      apply();
      return;
    }
    if (!this.wanted) this.framesSeen = 0;
    this.wanted = { quality, apply };
    this.options.showNotice(true);
    this.shownAt ??= -1; // the next frame brings the time
  }

  /** `now` in milliseconds. */
  beginFrame(now: number): void {
    if (this.shownAt === null) return;
    if (this.shownAt < 0) this.shownAt = now;
    if (this.wanted) {
      this.framesSeen += 1;
      if (this.framesSeen <= FRAMES_AHEAD) return;
      const { apply } = this.wanted;
      this.wanted = null;
      apply(); // the frame that begins now is the slow one; the notice stays until the next
    } else if (now - this.shownAt >= SHORTEST_MS) {
      this.shownAt = null;
      this.options.showNotice(false);
    }
  }
}
