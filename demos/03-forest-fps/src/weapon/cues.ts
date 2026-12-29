/**
 * Announces the named moments of the rifle's clips ("the bolt is home") as the simulation reaches them.
 * It keeps its own record of which clip runs since when, because a moment of the simulation must not
 * depend on whether the model has the clip, or on which frames were drawn. Pure.
 */
import { momentReached } from '../sim/weapon';
import type { CueSheet } from './manifest';

interface Running {
  readonly clip: string;
  readonly cues: CueSheet[string];
  /** Names of all of them, for listeners that need to know what else is coming. */
  readonly names: readonly string[];
  startedAt: number;
  /** The next one to announce; past the end when the clip is not running. */
  next: number;
}

export type CueListener = (clip: string, name: string, names: readonly string[]) => void;

export class Cues {
  private readonly clips: readonly Running[];

  constructor(
    sheet: CueSheet,
    private readonly announce: CueListener,
  ) {
    this.clips = Object.entries(sheet).map(([clip, cues]) => ({
      clip,
      cues,
      names: cues.map(({ name }) => name),
      startedAt: 0,
      next: cues.length,
    }));
  }

  /** Names of the clip's events; empty when it has none. */
  namesOf(clip: string): readonly string[] {
    return this.find(clip)?.names ?? NONE;
  }

  /** The clip's first moment is at simulated time `at`. Starting it again forgets the rest of the old run. */
  start(clip: string, at: number): void {
    const running = this.find(clip);
    if (!running) return;
    running.startedAt = at;
    running.next = 0;
  }

  /** The clip was broken off: nothing more comes from it. */
  cut(clip: string): void {
    const running = this.find(clip);
    if (running) running.next = running.cues.length;
  }

  /** Announces everything that falls on the step of length `dt` that ends at `now`. */
  step(now: number, dt: number): void {
    for (const running of this.clips) {
      while (
        running.next < running.cues.length &&
        momentReached(now - running.startedAt, running.cues[running.next]!.time, dt)
      ) {
        const { name } = running.cues[running.next]!;
        running.next += 1; // first: a listener may start or cut a clip
        this.announce(running.clip, name, running.names);
      }
    }
  }

  private find(clip: string): Running | undefined {
    return this.clips.find((running) => running.clip === clip);
  }
}

const NONE: readonly string[] = [];
