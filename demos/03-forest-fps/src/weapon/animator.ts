/**
 * Plays the rifle's clips. Every clip's time is computed from the simulation's clock, never
 * accumulated from frame times: a picture taken after n simulated steps shows exactly the pose of that
 * moment, and the magazine is seated in the same step in which the ammunition counter refills.
 *
 * `idle` runs under everything. The one-shots start and end in the rest pose; they are faded in and
 * out briefly, so cutting one short does not make the rifle jump.
 */
import { type AnimationAction, type AnimationClip, AnimationMixer, LoopOnce, type Object3D } from 'three';
import { clamp } from './poseMath';

/** Seconds. `fire` starts at full strength: its first frames are the kick. */
const FADE_IN: Readonly<Record<string, number>> = { fire: 0, draw: 0, reload: 0.08, inspect: 0.1 };
const FADE_OUT = 0.08;

interface OneShot {
  readonly name: string;
  readonly action: AnimationAction;
  readonly duration: number;
  active: boolean;
  startedAt: number;
  /** When it was cut short, or Infinity. */
  cutAt: number;
  weight: number;
}

export class RifleAnimator {
  private readonly mixer: AnimationMixer;
  private readonly idle: { name: string; action: AnimationAction; duration: number } | null = null;
  private readonly shots = new Map<string, OneShot>();

  constructor(root: Object3D, clips: ReadonlyMap<string, AnimationClip>, idleName: string) {
    this.mixer = new AnimationMixer(root);
    for (const [name, clip] of clips) {
      const action = this.mixer.clipAction(clip);
      if (name === idleName) {
        action.play();
        this.idle = { name, action, duration: clip.duration };
        continue;
      }
      action.setLoop(LoopOnce, 1);
      action.clampWhenFinished = true;
      this.shots.set(name, {
        name,
        action,
        duration: clip.duration,
        active: false,
        startedAt: 0,
        cutAt: Infinity,
        weight: 0,
      });
    }
  }

  has(name: string): boolean {
    return this.shots.has(name);
  }

  /** Length of a clip as it is in the model, in seconds. */
  lengthOf(name: string): number | null {
    if (this.idle?.name === name) return this.idle.duration;
    return this.shots.get(name)?.duration ?? null;
  }

  /** Starts or restarts a one-shot clip whose first moment is at simulated time `at`. */
  play(name: string, at: number): void {
    const shot = this.shots.get(name);
    if (!shot) return;
    shot.startedAt = at;
    shot.cutAt = Infinity;
    if (shot.active) return;
    shot.active = true;
    shot.action.reset().play();
  }

  /** Fades a clip out from simulated time `at` on. */
  cut(name: string, at: number): void {
    const shot = this.shots.get(name);
    if (shot?.active) shot.cutAt = Math.min(shot.cutAt, at);
  }

  /** 0..1 at the given time, without touching the model. */
  weightAt(name: string, time: number): number {
    const shot = this.shots.get(name);
    if (!shot?.active) return 0;
    const elapsed = time - shot.startedAt;
    if (elapsed >= shot.duration) return 0;
    const fadeIn = FADE_IN[name] ?? 0;
    const rise = fadeIn > 0 ? clamp(elapsed / fadeIn, 0, 1) : 1;
    const fall = clamp(1 - (time - shot.cutAt) / FADE_OUT, 0, 1);
    return rise * fall;
  }

  /** True until the clip has ended or faded out completely. */
  isPlaying(name: string, time: number): boolean {
    const shot = this.shots.get(name);
    return (
      shot !== undefined &&
      shot.active &&
      time - shot.startedAt < shot.duration &&
      time < shot.cutAt + FADE_OUT
    );
  }

  /** The strongest one-shot, for the debug overlay and tests. */
  current(time: number): { clip: string; time: number } {
    let best: OneShot | null = null;
    let bestWeight = -1;
    for (const shot of this.shots.values()) {
      if (!this.isPlaying(shot.name, time)) continue;
      const weight = this.weightAt(shot.name, time) + (shot.name === 'fire' ? 0.5 : 0);
      if (weight > bestWeight) {
        bestWeight = weight;
        best = shot;
      }
    }
    return best ? { clip: best.name, time: time - best.startedAt } : { clip: 'idle', time: 0 };
  }

  /**
   * Poses the model. `time` is simulated time, `idleTime` may be any clock, `calm` (0..1) takes the
   * breathing away: at 1 the sight stands still.
   */
  update(time: number, idleTime: number, calm: number): void {
    let strongest = 0;
    for (const shot of this.shots.values()) {
      if (!shot.active) continue;
      if (!this.isPlaying(shot.name, time)) {
        shot.active = false;
        shot.action.stop(); // puts parts that only this clip moves back to rest
        continue;
      }
      const weight = this.weightAt(shot.name, time);
      strongest = Math.max(strongest, weight);
      shot.action.time = clamp(time - shot.startedAt, 0, shot.duration);
      shot.action.setEffectiveWeight(weight);
    }
    if (this.idle) {
      this.idle.action.time = idleTime % this.idle.duration;
      this.idle.action.setEffectiveWeight((1 - strongest) * (1 - calm));
    }
    this.mixer.update(0);
  }
}
