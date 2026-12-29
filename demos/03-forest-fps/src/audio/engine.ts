/**
 * Owns the browser's audio context: created at the first start of play (browsers allow sound only
 * after a click or key press), faded out and suspended on pause, faded in again on resume.
 */
import type { LevelData, Rng, Vec3Like } from '../core/contracts';
import { Ambience } from './ambience';
import { volumeToGain } from './envelope';
import { createMasterChain, type MasterChain } from './master';
import type { NoiseBank, Patch } from './patch';
import { playSound, setListener } from './play';
import { type Prepared, prepareAudio } from './prepare';
import { SOUNDS, type SoundName } from './sounds';
import { createVariationSource, type VariationSource } from './variation';
import { type VoiceCategory, VoicePool } from './voices';

export const FADE_SECONDS = 0.15;

export interface PlayRequest {
  sound: SoundName;
  intensity: number;
  foot: 0 | 1;
  size?: number;
  delay: number;
  at: Vec3Like | null;
}

export interface AudioStats {
  /** 'none' until play has started for the first time. */
  context: AudioContextState | 'interrupted' | 'none';
  voices: Partial<Record<VoiceCategory, number>>;
  voicesTotal: number;
  /** Sounds started since the beginning, by name. */
  started: Record<string, number>;
  /** Nodes of one-shot sounds. `created - ended` are alive. */
  nodesCreated: number;
  nodesEnded: number;
  voicesStolen: number;
  /** Gain that follows the volume setting and mute, now. */
  volumeGain: number;
  fadeGain: number;
  /** What reaches the loudspeakers: 0 in test mode. */
  masterGain: number;
}

interface Live {
  readonly context: AudioContext;
  readonly master: MasterChain;
  readonly ambience: Ambience;
  /** 0 in test mode, else 1. */
  readonly output: GainNode;
  /** Test mode only: listens in front of `output`. */
  readonly meter: AnalyserNode | null;
}

export interface EngineOptions {
  bank: NoiseBank;
  level: Pick<LevelData, 'wind' | 'water'>;
  rng: Rng;
  /** Test mode: everything runs, nothing is heard. */
  silent: boolean;
  onError: (error: unknown) => void;
}

export class AudioEngine {
  private live: Live | null = null;
  private failed = false;
  private volume = 1;
  private muted = false;
  private wanted = false;
  private suspendTimer: ReturnType<typeof setTimeout> | undefined;
  private readonly pool = new VoicePool<Patch>();
  private readonly prepared: Prepared;
  private readonly variations: VariationSource;
  private readonly started: Record<string, number> = {};
  private nodesCreated = 0;
  private nodesEnded = 0;
  private stolen = 0;

  constructor(private readonly options: EngineOptions) {
    this.variations = createVariationSource(options.rng.fork('variations'));
    this.prepared = prepareAudio(() => options.rng.fork('forest'));
  }

  get running(): boolean {
    return this.live?.context.state === 'running';
  }

  /** The context's clock, or null before the first start. */
  get now(): number | null {
    return this.live?.context.currentTime ?? null;
  }

  get ambience(): Ambience | null {
    return this.live?.ambience ?? null;
  }

  resume(): void {
    this.wanted = true;
    clearTimeout(this.suspendTimer);
    const live = (this.live ??= this.create());
    if (!live) return;
    this.unlock();
    this.fadeTo(1);
  }

  /** Fades out; the context stops a moment later, so paused sounds go on where they were. */
  pause(): void {
    this.wanted = false;
    const { live } = this;
    if (!live) return;
    this.fadeTo(0);
    clearTimeout(this.suspendTimer);
    this.suspendTimer = setTimeout(
      () => {
        if (!this.wanted) live.context.suspend().catch(() => {});
      },
      FADE_SECONDS * 1000 + 40,
    );
  }

  /** Some browsers start the context only inside a click or key handler; harmless to repeat. */
  unlock(): void {
    const context = this.live?.context;
    if (this.wanted && context && context.state !== 'running' && context.state !== 'closed') {
      context.resume().catch(() => {});
    }
  }

  setVolume(volume: number, muted: boolean): void {
    this.volume = volume;
    this.muted = muted;
    const { live } = this;
    if (!live) return;
    live.master.volume.gain.setTargetAtTime(volumeToGain(volume, muted), live.context.currentTime, 0.015);
  }

  setListener(position: Vec3Like, forward: Vec3Like, up: Vec3Like): void {
    if (this.live) setListener(this.live.context.listener, position, forward, up);
  }

  /** `start` is in the context's time; the sound starts now when it is left out. */
  play({ sound, intensity, foot, size, delay, at }: PlayRequest, listener: Vec3Like, start?: number): void {
    const { live } = this;
    if (!live) return;
    const { context, master } = live;
    const patch = playSound(context, master, this.options.bank, sound, {
      time: Math.max(start ?? 0, context.currentTime) + delay,
      params: { intensity, foot, size },
      at,
      listener,
      variation: this.variations.next(sound),
    });
    const { category } = SOUNDS[sound];
    const count = patch.nodes.length;
    this.nodesCreated += count;
    this.started[sound] = (this.started[sound] ?? 0) + 1;
    patch.onEnded = () => {
      this.nodesEnded += count;
      this.pool.remove(category, patch);
    };
    const oldest = this.pool.add(category, patch);
    if (oldest) {
      this.stolen++;
      oldest.steal(context.currentTime);
    }
  }

  stats(): AudioStats {
    const { live } = this;
    const volumeGain = live?.master.volume.gain.value ?? 0;
    const fadeGain = live?.master.fade.gain.value ?? 0;
    return {
      context: live?.context.state ?? 'none',
      voices: this.pool.counts(),
      voicesTotal: this.pool.total(),
      started: { ...this.started },
      nodesCreated: this.nodesCreated,
      nodesEnded: this.nodesEnded,
      voicesStolen: this.stolen,
      volumeGain,
      fadeGain,
      masterGain: volumeGain * fadeGain * (live?.output.gain.value ?? 0),
    };
  }

  /** Test mode: highest sample of the last 0.7 s in front of the muted output. */
  peak(): number {
    const meter = this.live?.meter;
    if (!meter) return 0;
    const samples = new Float32Array(meter.fftSize);
    meter.getFloatTimeDomainData(samples);
    return samples.reduce((highest, value) => Math.max(highest, Math.abs(value)), 0);
  }

  dispose(): void {
    clearTimeout(this.suspendTimer);
    this.live?.context.close().catch(() => {});
    this.live = null;
    this.failed = true;
  }

  private fadeTo(value: number): void {
    const { live } = this;
    if (!live) return;
    const { gain } = live.master.fade;
    const now = live.context.currentTime;
    gain.cancelScheduledValues(now);
    gain.setValueAtTime(gain.value, now);
    gain.linearRampToValueAtTime(value, now + FADE_SECONDS);
  }

  private create(): Live | null {
    if (this.failed) return null;
    try {
      const { bank, level, silent } = this.options;
      const context = new AudioContext({ latencyHint: 'interactive' });
      const output = context.createGain();
      output.gain.value = silent ? 0 : 1;
      output.connect(context.destination);
      const master = createMasterChain(context, output, this.prepared.echo(context.sampleRate));
      master.fade.gain.value = 0;
      master.volume.gain.value = volumeToGain(this.volume, this.muted);
      let meter: AnalyserNode | null = null;
      if (silent) {
        meter = context.createAnalyser();
        meter.fftSize = 32768;
        master.volume.connect(meter);
        meter.connect(output);
      }
      const ambience = new Ambience(context, master.ambience, bank, level);
      this.prepared.release();
      return { context, master, output, meter, ambience };
    } catch (error) {
      // A game without sound is better than no game.
      this.failed = true;
      this.options.onError(error);
      return null;
    }
  }
}
