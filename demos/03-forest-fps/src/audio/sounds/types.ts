import type { Patch } from '../patch';
import type { VoiceCategory } from '../voices';

export interface SoundParams {
  /** 0..1: how hard, fast or energetic. */
  intensity: number;
  /** Which foot; the two sound slightly different. */
  foot: 0 | 1;
  /** Size of the struck thing relative to the plain one (1 when absent): larger steel rings lower. */
  size?: number;
}

export interface SoundDef {
  readonly category: VoiceCategory;
  /** Volume in dB. All sounds are balanced here, against each other. */
  readonly db: number;
  /** Share that goes to the forest echo, 0..1. */
  readonly echo: number;
  /** Builds the sound's graph. All times inside are seconds after the start of the sound. */
  readonly render: (patch: Patch, params: SoundParams) => void;
}
