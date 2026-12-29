/**
 * Renders sounds to numbers instead of loudspeakers, through exactly the code the game uses.
 * `scripts/audio-preview.mjs` turns the results into WAV files and pictures; the browser test
 * measures one of them. Entry point of the preview build; the game itself only uses it for tests.
 */
import type { LevelData, Vec3Like } from '../core/contracts';
import { createRng } from '../sim';
import { Ambience } from './ambience';
import { volumeToGain } from './envelope';
import { createMasterChain, ECHO_SECONDS, type MasterChain } from './master';
import { measure, type SoundMeasurement, windowLevels } from './measure';
import { createNoiseBank, type NoiseBank } from './patch';
import { playSound } from './play';
import { createEcho } from './prepare';
import { SOUND_NAMES, SOUNDS, type SoundName, type SoundParams } from './sounds';
import { createVariationSource } from './variation';

export { measure, SOUND_NAMES, SOUNDS, windowLevels };
export type { SoundMeasurement };

export const PREVIEW_RATE = 44100;
/** The game's default volume setting. */
const DEFAULT_VOLUME = 0.8;
const EARS: Vec3Like = { x: 0, y: 1.7, z: 0 };

export interface TimelineEntry {
  sound: SoundName;
  /** Seconds. */
  at: number;
  params?: Partial<SoundParams>;
  /** Metres straight ahead and slightly to the right; at the player when left out. */
  distance?: number;
}

export interface RenderOptions {
  seconds: number;
  /** Runs before the first sound; may add the ambience. */
  setup?: (context: OfflineAudioContext, master: MasterChain, bank: NoiseBank) => void;
  volume?: number;
  seed?: number;
}

const banks = new Map<number, NoiseBank>();

export async function renderTimeline(
  entries: readonly TimelineEntry[],
  { seconds, setup, volume = DEFAULT_VOLUME, seed = 1 }: RenderOptions,
): Promise<Float32Array[]> {
  const rng = createRng(seed).fork('audio');
  let bank = banks.get(seed);
  if (!bank) banks.set(seed, (bank = createNoiseBank(rng.fork('noise'))));
  const context = new OfflineAudioContext(2, Math.ceil(seconds * PREVIEW_RATE), PREVIEW_RATE);
  const master = createMasterChain(
    context,
    context.destination,
    createEcho(PREVIEW_RATE, rng.fork('forest')),
  );
  master.volume.gain.value = volumeToGain(volume, false);
  setup?.(context, master, bank);
  const variations = createVariationSource(rng.fork('variations'));
  for (const { sound, at, params, distance } of entries) {
    playSound(context, master, bank, sound, {
      time: at,
      params: { intensity: 1, foot: 0, ...params },
      at: distance === undefined ? null : { x: distance * 0.17, y: EARS.y, z: -distance * 0.985 },
      listener: EARS,
      variation: variations.next(sound),
    });
  }
  const buffer = await context.startRendering();
  return Array.from({ length: buffer.numberOfChannels }, (_, i) => buffer.getChannelData(i));
}

/** Long enough for the longest sound and its echo. */
const lengthOf = (name: SoundName) =>
  name === 'target.gong' ? 3.6 : 0.05 + ECHO_SECONDS + (name.startsWith('bird') ? 1.6 : 1.1);

/** One sound, starting at 0.05 s. */
export function renderSound(
  name: SoundName,
  params: Partial<SoundParams> = {},
  options: Partial<RenderOptions> = {},
): Promise<Float32Array[]> {
  return renderTimeline([{ sound: name, at: 0.05, params }], { seconds: lengthOf(name), ...options });
}

export async function renderMeasured(
  name: SoundName,
  params?: Partial<SoundParams>,
): Promise<SoundMeasurement> {
  return measure(await renderSound(name, params), PREVIEW_RATE);
}

/** Wind and river as heard this far from the bank, without birds. */
export function renderAmbience(seconds: number, riverDistance: number): Promise<Float32Array[]> {
  const level = {
    wind: { direction: { x: 1, z: 0 }, strength: 1 },
    water: {
      level: 0,
      riverPath: [
        { x: -80, z: -riverDistance - 3.5, halfWidth: 3.5 },
        { x: 80, z: -riverDistance - 3.5, halfWidth: 3.5 },
      ],
    } as unknown as LevelData['water'],
  };
  return renderTimeline(
    [
      { sound: 'bird.call', at: 2, distance: 25 },
      { sound: 'bird.run', at: 5, distance: 18 },
      { sound: 'bird.whistle', at: 8, distance: 35 },
    ],
    {
      seconds,
      setup: (context, master, bank) => {
        const ambience = new Ambience(context, master.ambience, bank, level);
        for (let time = 0; time < seconds; time += 0.12) ambience.update(time + 4, EARS, time);
      },
    },
  );
}

/** How many WebAudio nodes one sound at the player needs. */
export function countNodes(name: SoundName): number {
  const context = new OfflineAudioContext(2, 128, PREVIEW_RATE);
  const master = createMasterChain(context, context.destination, createEcho(PREVIEW_RATE, createRng(1)));
  const bank = banks.values().next().value ?? createNoiseBank(createRng(1));
  return playSound(context, master, bank, name, {
    time: 0,
    params: { intensity: 1, foot: 0 },
    at: null,
    listener: EARS,
    variation: createVariationSource(createRng(1)).next(name),
  }).nodes.length;
}
