/**
 * The bed under everything: wind in the leaves, the river, now and then a bird. The first two run
 * all the time and are only steered; birds are one-shots that the audio system plays on request.
 */
import type { LevelData, Rng, Vec3Like } from '../core/contracts';
import { dbToGain } from './envelope';
import type { NoiseBank } from './patch';
import { setPosition } from './play';
import { BIRD_NAMES, type SoundName } from './sounds';
import { gust, nearestRiverPoint, riverGain, type RiverPoint, riverSurround } from './space';

const WIND_DB = -39;
const LEAVES_DB = -44;
const RIVER_DB = -39;
/** Seconds that steered values take to settle. */
const GLIDE = 0.4;

export class Ambience {
  private readonly windLevel: GainNode;
  private readonly windTone: BiquadFilterNode;
  private readonly leavesLevel: GainNode;
  private readonly river: { around: GainNode; direction: GainNode; panner: PannerNode } | null;
  private readonly riverPoint: RiverPoint = { x: 0, z: 0, distance: Infinity };
  private readonly strength: number;

  constructor(
    private readonly context: BaseAudioContext,
    output: AudioNode,
    bank: NoiseBank,
    private readonly level: Pick<LevelData, 'wind' | 'water'>,
  ) {
    this.strength = Math.min(Math.max(level.wind.strength, 0), 2);

    const filter = (type: BiquadFilterType, frequency: number, q: number) => {
      const node = context.createBiquadFilter();
      node.type = type;
      node.frequency.value = frequency;
      node.Q.value = q;
      return node;
    };
    const gain = (value: number, into: AudioNode) => {
      const node = context.createGain();
      node.gain.value = value;
      node.connect(into);
      return node;
    };
    /** The same noise from two places of the loop, one per ear: wide instead of in the head. */
    const wide = (buffer: AudioBuffer, speed: number, into: AudioNode) => {
      const merger = context.createChannelMerger(2);
      [0, 0.53].forEach((part, ear) => {
        const source = context.createBufferSource();
        source.buffer = buffer;
        source.loop = true;
        source.playbackRate.value = speed * (1 + ear * 0.013);
        source.connect(merger, 0, ear);
        source.start(0, part * buffer.duration);
      });
      merger.connect(into);
    };

    this.windLevel = gain(0, output);
    this.windTone = filter('lowpass', 700, 0.5);
    this.windTone.connect(this.windLevel);
    const windLow = filter('highpass', 140, 0.5);
    windLow.connect(this.windTone);
    wide(bank.noise.pink, 0.8, windLow);

    this.leavesLevel = gain(0, output);
    const leaves = filter('bandpass', 3600, 0.5);
    leaves.connect(this.leavesLevel);
    wide(bank.noise.pink, 1.1, leaves);

    this.river = null;
    if (level.water && level.water.riverPath.length > 0) {
      const around = gain(0, output);
      wide(bank.river, 1, around);
      const panner = context.createPanner();
      panner.panningModel = 'HRTF';
      panner.rolloffFactor = 0; // distance is handled by `riverGain`
      panner.connect(output);
      const direction = gain(0, panner);
      const source = context.createBufferSource();
      source.buffer = bank.river;
      source.loop = true;
      source.connect(direction);
      source.start(0, bank.river.duration * 0.27);
      this.river = { around, direction, panner };
    }
  }

  /** Steers wind and river. A few calls per second are enough. `seconds` is any running clock. */
  update(seconds: number, listener: Vec3Like, time = this.context.currentTime): void {
    const { strength, level } = this;
    const force = gust(seconds);
    const wind = strength * (0.45 + 0.55 * force);
    this.windLevel.gain.setTargetAtTime(dbToGain(WIND_DB) * wind * WIND_MAKEUP, time, GLIDE);
    this.windTone.frequency.setTargetAtTime(450 + 750 * force * Math.min(strength, 1), time, GLIDE);
    this.leavesLevel.gain.setTargetAtTime(dbToGain(LEAVES_DB) * wind * force * WIND_MAKEUP, time, GLIDE);

    if (!this.river || !level.water) return;
    nearestRiverPoint(level.water.riverPath, listener.x, listener.z, this.riverPoint);
    const { x, z, distance } = this.riverPoint;
    const loudness = dbToGain(RIVER_DB) * riverGain(distance) * RIVER_MAKEUP;
    const around = riverSurround(distance);
    this.river.around.gain.setTargetAtTime(loudness * Math.sqrt(around) * 0.8, time, GLIDE);
    this.river.direction.gain.setTargetAtTime(loudness * Math.sqrt(1 - around), time, GLIDE);
    setPosition(this.river.panner, x, level.water.level, z);
  }

  /** Metres to the river bank at the last update, for the debug overlay. */
  get riverDistance(): number {
    return this.riverPoint.distance;
  }
}

/** The noise arrays peak at 1 but average far lower; these bring them to about 0 dB RMS. */
const WIND_MAKEUP = 5;
const RIVER_MAKEUP = 7;

export interface BirdCall {
  sound: SoundName;
  at: Vec3Like;
}

/** Decides when and where the next bird sings: every 4 to 15 s, 14 to 45 m away, up in a tree. */
export class BirdClock {
  private wait: number;

  constructor(private readonly rng: Rng) {
    this.wait = rng.range(2, 7);
  }

  /** Advances the clock; returns a call when one is due. */
  advance(dt: number, listener: Vec3Like): BirdCall | null {
    this.wait -= dt;
    if (this.wait > 0) return null;
    const { rng } = this;
    this.wait = rng.range(4, 15);
    const angle = rng.range(0, 2 * Math.PI);
    const distance = rng.range(14, 45);
    return {
      sound: BIRD_NAMES[Math.floor(rng.next() * BIRD_NAMES.length)] ?? 'bird.call',
      at: {
        x: listener.x + Math.sin(angle) * distance,
        y: listener.y + rng.range(3, 9),
        z: listener.z + Math.cos(angle) * distance,
      },
    };
  }
}
