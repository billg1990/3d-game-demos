/**
 * The signal path behind all sounds, the same in the game and in offline renders:
 *
 *   effects ----------------------------+
 *   echo -> forest impulse response ----+-> compressor -> trim --+
 *   ambience ----------------------------------------------------+-> ceiling -> fade -> volume -> out
 *
 * The compressor levels automatic fire. The ceiling is a soft clipper that lets nothing past
 * -1 dBFS, whatever happens before it.
 */
import type { Rng } from '../core/contracts';
import { dbToGain } from './envelope';
import { forestImpulse } from './noise';
import { toBuffer } from './patch';

export const CEILING_DB = -1;
/** Length of the forest's answer in seconds. */
export const ECHO_SECONDS = 0.9;

export interface MasterChain {
  readonly effects: GainNode;
  readonly echo: GainNode;
  readonly ambience: GainNode;
  /** 1 while playing, 0 while paused. */
  readonly fade: GainNode;
  /** Player's volume setting. */
  readonly volume: GainNode;
}

/** The clipper accepts signals up to this factor above full scale. */
const CEILING_RANGE = 4;
/** Below this level the clipper does not touch the signal. */
const KNEE = 0.6;

/** Straight up to the knee, then bending towards the ceiling without ever crossing it. */
export function ceilingCurve(ceiling: number, size = 4097): Float32Array<ArrayBuffer> {
  const curve = new Float32Array(size);
  const middle = (size - 1) / 2;
  const room = ceiling - KNEE;
  for (let i = 0; i < size; i++) {
    const x = ((i - middle) / middle) * CEILING_RANGE;
    const size = Math.abs(x);
    const y = size <= KNEE ? size : KNEE + room * Math.tanh((size - KNEE) / room);
    curve[i] = Math.sign(x) * y;
  }
  return curve;
}

export function createMasterChain(context: BaseAudioContext, destination: AudioNode, rng: Rng): MasterChain {
  const gain = (value: number, into: AudioNode) => {
    const node = context.createGain();
    node.gain.value = value;
    node.connect(into);
    return node;
  };
  const volume = gain(1, destination);
  const fade = gain(1, volume);
  const ceiling = context.createWaveShaper();
  ceiling.curve = ceilingCurve(dbToGain(CEILING_DB));
  ceiling.connect(fade);
  const intoCeiling = gain(1 / CEILING_RANGE, ceiling);

  const compressor = context.createDynamicsCompressor();
  compressor.threshold.value = -8;
  compressor.knee.value = 8;
  compressor.ratio.value = 4;
  compressor.attack.value = 0.002;
  compressor.release.value = 0.14;
  // The browser adds its own make-up gain behind the compressor (2 dB with these settings, measured); take it back.
  compressor.connect(gain(dbToGain(COMPRESSOR_TRIM_DB), intoCeiling));

  const effects = gain(1, compressor);
  const convolver = context.createConvolver();
  convolver.buffer = toBuffer(forestImpulse(context.sampleRate, ECHO_SECONDS, rng), context.sampleRate);
  convolver.connect(gain(1, compressor));
  const echo = gain(1, convolver);
  const ambience = gain(1, intoCeiling);
  return { effects, echo, ambience, fade, volume };
}

const COMPRESSOR_TRIM_DB = -2;
