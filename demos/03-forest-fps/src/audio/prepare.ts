/**
 * What the first click would otherwise have to wait for. A browser creates an audio context only for a
 * person who has clicked, but two costly things do not need one and are done while the game loads:
 *  - the echo of the forest, two arrays of noise at the sample rate of the loudspeakers;
 *  - the browser's own tables for sounds from a direction ("HRTF"). It builds them in the background when
 *    the first such sound is set up, which took half a second of a busy processor right after the click. It
 *    shares them between contexts of the same sample rate as long as one of them exists.
 */
import type { Rng } from '../core/contracts';
import { ECHO_SECONDS } from './master';
import { forestImpulse } from './noise';
import { toBuffer } from './patch';

/** What loudspeakers and headphones nearly always run at. Others work too, only without the head start. */
const USUAL_RATES = [48000, 44100];

export interface Prepared {
  /** The answer of the forest to a sound, for a context with this sample rate. */
  echo(sampleRate: number): AudioBuffer;
  /** Call this once the real context has its first directional sound. */
  release(): void;
}

export function createEcho(sampleRate: number, rng: Rng): AudioBuffer {
  return toBuffer(forestImpulse(sampleRate, ECHO_SECONDS, rng), sampleRate);
}

/** `createEchoRng` gives the same random numbers every time, so the echo does not depend on the moment. */
export function prepareAudio(createEchoRng: () => Rng): Prepared {
  const echoes = new Map(USUAL_RATES.map((rate) => [rate, createEcho(rate, createEchoRng())]));
  /** Keeps the browser from throwing the tables away before they are used. */
  const holders: AudioNode[] = [];
  try {
    for (const rate of USUAL_RATES) {
      const panner = new OfflineAudioContext(2, 128, rate).createPanner();
      panner.panningModel = 'HRTF';
      holders.push(panner);
    }
  } catch {
    // Only the head start is lost.
  }
  return {
    echo: (sampleRate) => echoes.get(sampleRate) ?? createEcho(sampleRate, createEchoRng()),
    release: () => void (holders.length = 0),
  };
}
