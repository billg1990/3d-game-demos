/**
 * The small tool kit every sound is built from: shaped noise, shaped tones, filters. A `Patch`
 * is one playing sound. It remembers its nodes, so that they can be disconnected when the last
 * source has ended; nothing stays behind in the audio graph.
 *
 * It works on any `BaseAudioContext`: the game plays through an `AudioContext`, the preview script
 * and the tests render the same sounds through an `OfflineAudioContext`.
 */
import type { Rng } from '../core/contracts';
import { applyEnvelope, envelope, envelopeLength } from './envelope';
import {
  BANK_RATE,
  brownNoise,
  crackleNoise,
  makeLoop,
  type NoiseColour,
  pinkNoise,
  riverLoop,
  whiteNoise,
} from './noise';
import type { Variation } from './variation';

/** Prepared noise, shared by all sounds. */
export interface NoiseBank {
  readonly noise: Readonly<Record<NoiseColour, AudioBuffer>>;
  readonly river: AudioBuffer;
}

export function toBuffer(channels: readonly Float32Array[], sampleRate: number): AudioBuffer {
  const length = channels[0]?.length ?? 1;
  const buffer = new AudioBuffer({ length, numberOfChannels: channels.length, sampleRate });
  channels.forEach((data, i) => buffer.copyToChannel(data as Float32Array<ArrayBuffer>, i));
  return buffer;
}

/** Takes some tens of milliseconds; needs no running audio context, so it happens while loading. */
export function createNoiseBank(rng: Rng): NoiseBank {
  const fade = 2048;
  const loop = (data: Float32Array) => toBuffer([makeLoop(data, fade)], BANK_RATE);
  const length = 3 * BANK_RATE + fade;
  return {
    noise: {
      white: loop(whiteNoise(length, rng.fork('white'))),
      pink: loop(pinkNoise(length, rng.fork('pink'))),
      brown: loop(brownNoise(length, rng.fork('brown'))),
      crackle: loop(crackleNoise(length, rng.fork('crackle'))),
    },
    river: toBuffer([riverLoop(7, rng.fork('river'))], BANK_RATE),
  };
}

export interface FilterSpec {
  type: BiquadFilterType;
  frequency: number;
  q?: number;
  /** Frequency at the end of the sound's envelope (a falling low-pass is a sound losing force). */
  to?: number;
}

interface Shape {
  /** Seconds after the start of the sound. */
  at?: number;
  attack?: number;
  hold?: number;
  /** Seconds down to -60 dB. */
  decay: number;
  level: number;
  /** Where it goes; the sound's output when left out. */
  into?: AudioNode;
}

export interface NoiseSpec extends Shape {
  colour: NoiseColour;
  filters?: readonly FilterSpec[];
  /** Playback speed of the noise: lower is coarser. */
  speed?: number;
}

export interface ToneSpec extends Shape {
  type?: OscillatorType;
  frequency: number;
  /** Frequency at the end of the glide. */
  to?: number;
  /** Seconds the glide takes; the whole sound when left out. */
  glide?: number;
}

/** One ringing mode of a struck object. */
export interface Mode {
  frequency: number;
  level: number;
  /** Seconds down to -60 dB. */
  decay: number;
}

const curves = new Map<number, Float32Array<ArrayBuffer>>();

/** A wave shaper only accepts -1..1; signals up to this factor louder are scaled into that range. */
const DRIVE_RANGE = 4;

/** Soft saturation: rounds peaks off and adds the overtones that small speakers need. */
export function saturationCurve(amount: number): Float32Array<ArrayBuffer> {
  let curve = curves.get(amount);
  if (!curve) {
    curve = new Float32Array(2049);
    for (let i = 0; i < curve.length; i++) {
      curve[i] = Math.tanh(((i - 1024) / 1024) * DRIVE_RANGE * amount) / Math.tanh(amount);
    }
    curves.set(amount, curve);
  }
  return curve;
}

export class Patch {
  /** The sound's own volume; everything goes through it. */
  readonly out: GainNode;
  readonly nodes: AudioNode[] = [];
  /** Called once when every source has ended and the nodes have been disconnected. */
  onEnded: (() => void) | null = null;
  /** When the last source stops, in the context's time. */
  endTime: number;

  private readonly sources: AudioScheduledSourceNode[] = [];
  private running = 0;

  constructor(
    readonly context: BaseAudioContext,
    private readonly bank: NoiseBank,
    readonly start: number,
    readonly variation: Variation,
    level = 1,
  ) {
    this.endTime = start;
    this.out = this.gain(level * variation.level);
  }

  /** Registers a node for the clean-up at the end. */
  own<T extends AudioNode>(node: T): T {
    this.nodes.push(node);
    return node;
  }

  gain(value: number, into?: AudioNode): GainNode {
    const node = this.own(this.context.createGain());
    node.gain.value = value;
    if (into) node.connect(into);
    return node;
  }

  /** A saturating stage; connect sounds to it with `into`. */
  drive(amount: number, into: AudioNode = this.out): AudioNode {
    const node = this.own(this.context.createWaveShaper());
    node.curve = saturationCurve(amount);
    node.connect(into);
    return this.gain(1 / DRIVE_RANGE, node);
  }

  noise({ colour, filters = [], speed = 1, ...shape }: NoiseSpec): void {
    const { context, variation } = this;
    const source = this.own(context.createBufferSource());
    const buffer = this.bank.noise[colour];
    source.buffer = buffer;
    source.loop = true;
    source.playbackRate.value = speed;
    const { start, end, gain } = this.shaped(shape);
    let node: AudioNode = source;
    for (const { type, frequency, q = 0.7, to } of filters) {
      const filter = this.own(context.createBiquadFilter());
      filter.type = type;
      filter.Q.value = q;
      filter.frequency.setValueAtTime(this.audible(frequency * variation.tone), start);
      if (to !== undefined) {
        filter.frequency.exponentialRampToValueAtTime(this.audible(to * variation.tone), end);
      }
      node = node.connect(filter);
    }
    node.connect(gain);
    this.play(source, start, end, variation.random() * buffer.duration);
  }

  tone({ type = 'sine', frequency, to, glide, ...shape }: ToneSpec): void {
    const { pitch } = this.variation;
    const oscillator = this.own(this.context.createOscillator());
    oscillator.type = type;
    const { start, end, gain } = this.shaped(shape);
    oscillator.frequency.setValueAtTime(this.audible(frequency * pitch), start);
    if (to !== undefined) {
      const until = glide === undefined ? end : start + glide;
      oscillator.frequency.exponentialRampToValueAtTime(this.audible(to * pitch), until);
    }
    oscillator.connect(gain);
    this.play(oscillator, start, end);
  }

  /** A struck object: all modes start together and fade at their own speed. */
  ring(modes: readonly Mode[], { at = 0, level = 1, attack = 0.001, into = this.out } = {}): void {
    for (const mode of modes) {
      if (mode.frequency > this.context.sampleRate * 0.45) continue;
      this.tone({
        frequency: mode.frequency,
        at,
        attack,
        decay: mode.decay,
        level: mode.level * level,
        into,
      });
    }
  }

  /** Fades out within 10 ms and stops: another sound needs the place. */
  steal(now: number): void {
    const { gain } = this.out;
    gain.cancelScheduledValues(now);
    gain.setValueAtTime(gain.value, now);
    gain.linearRampToValueAtTime(0, now + 0.01);
    // Never before the start: a source stopped before it starts may not report its end.
    for (const source of this.sources) source.stop(Math.max(now, this.start) + 0.015);
  }

  private shaped({ at = 0, attack = 0.001, hold, decay, level, into = this.out }: Shape) {
    const points = envelope({ attack, hold, decay, level });
    const start = this.start + at * this.variation.timing;
    const gain = this.gain(0, into);
    applyEnvelope(gain.gain, points, start);
    return { start, end: start + envelopeLength(points), gain };
  }

  private play(source: AudioScheduledSourceNode, start: number, end: number, offset?: number): void {
    if (offset === undefined) source.start(start);
    else (source as AudioBufferSourceNode).start(start, offset);
    source.stop(end + 0.002);
    this.endTime = Math.max(this.endTime, end + 0.002);
    this.sources.push(source);
    this.running++;
    source.onended = () => {
      this.running--;
      if (this.running > 0) return;
      for (const node of this.nodes) node.disconnect();
      this.onEnded?.();
    };
  }

  private audible(frequency: number): number {
    return Math.min(Math.max(frequency, 20), this.context.sampleRate * 0.45);
  }
}
