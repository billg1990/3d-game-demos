/** Builds one sound and connects it to the master chain: volume, direction, distance, echo. */
import type { Vec3Like } from '../core/contracts';
import { dbToGain } from './envelope';
import type { MasterChain } from './master';
import { type NoiseBank, Patch } from './patch';
import { SOUNDS, type SoundName, type SoundParams } from './sounds';
import { airCutoff, distanceBetween, distanceGain, travelTime } from './space';
import type { Variation } from './variation';
import type { VoiceCategory } from './voices';

/** Up to `reference` metres a sound is at full level; `rolloff` below 1 makes it carry further
 *  than in reality, so that a gong at 60 m is still a reward. */
const REACH: Readonly<Partial<Record<VoiceCategory, { reference: number; rolloff: number; hrtf: boolean }>>> =
  {
    target: { reference: 8, rolloff: 0.6, hrtf: true },
    bird: { reference: 10, rolloff: 0.8, hrtf: true },
    impact: { reference: 5, rolloff: 0.7, hrtf: false },
    casing: { reference: 2, rolloff: 1, hrtf: false },
  };
const DEFAULT_REACH = { reference: 5, rolloff: 1, hrtf: false };

export interface PlayOptions {
  /** Context time of the event; travel time is added for sounds with a position. */
  time: number;
  params: SoundParams;
  at: Vec3Like | null;
  listener: Vec3Like;
  variation: Variation;
}

export function playSound(
  context: BaseAudioContext,
  master: MasterChain,
  bank: NoiseBank,
  name: SoundName,
  { time, params, at, listener, variation }: PlayOptions,
): Patch {
  const sound = SOUNDS[name];
  const distance = at ? distanceBetween(at, listener) : 0;
  // The energy of steps and landings also sets their level; targets shape it themselves.
  const effort = sound.category === 'footstep' ? params.intensity ** 1.3 : 1;
  const patch = new Patch(context, bank, time + travelTime(distance), variation, dbToGain(sound.db) * effort);
  sound.render(patch, params);

  let echo = sound.echo;
  if (!at) {
    patch.out.connect(master.effects);
  } else {
    const reach = REACH[sound.category] ?? DEFAULT_REACH;
    const air = patch.own(context.createBiquadFilter());
    air.type = 'lowpass';
    air.Q.value = 0.5;
    air.frequency.value = Math.min(airCutoff(distance), context.sampleRate * 0.45);
    const panner = patch.own(context.createPanner());
    panner.panningModel = reach.hrtf ? 'HRTF' : 'equalpower';
    panner.distanceModel = 'inverse';
    panner.refDistance = reach.reference;
    panner.rolloffFactor = reach.rolloff;
    panner.maxDistance = 10000;
    setPosition(panner, at.x, at.y, at.z);
    patch.out.connect(air).connect(panner).connect(master.effects);
    // The echo weakens more slowly than the direct sound: far things sound far.
    echo *= Math.sqrt(distanceGain(distance, reach.reference, reach.rolloff));
  }
  if (echo > 0) patch.out.connect(patch.gain(echo, master.echo));
  return patch;
}

/** `positionX` and its siblings are missing in older browsers. */
export function setPosition(panner: PannerNode, x: number, y: number, z: number): void {
  if (panner.positionX) {
    panner.positionX.value = x;
    panner.positionY.value = y;
    panner.positionZ.value = z;
  } else {
    panner.setPosition(x, y, z);
  }
}

export function setListener(
  listener: AudioListener,
  position: Vec3Like,
  forward: Vec3Like,
  up: Vec3Like,
): void {
  if (listener.positionX) {
    listener.positionX.value = position.x;
    listener.positionY.value = position.y;
    listener.positionZ.value = position.z;
    listener.forwardX.value = forward.x;
    listener.forwardY.value = forward.y;
    listener.forwardZ.value = forward.z;
    listener.upX.value = up.x;
    listener.upY.value = up.y;
    listener.upZ.value = up.z;
  } else {
    listener.setPosition(position.x, position.y, position.z);
    listener.setOrientation(forward.x, forward.y, forward.z, up.x, up.y, up.z);
  }
}
