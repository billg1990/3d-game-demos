/** Every one-shot sound of the game by name. */
import { BIRD_SOUNDS } from './birds';
import { BODY_SOUNDS } from './body';
import { IMPACT_SOUNDS } from './impacts';
import type { SoundDef } from './types';
import { WEAPON_SOUNDS } from './weapon';

const ALL = { ...WEAPON_SOUNDS, ...IMPACT_SOUNDS, ...BODY_SOUNDS, ...BIRD_SOUNDS };

export type SoundName = keyof typeof ALL;
export const SOUNDS: Readonly<Record<SoundName, SoundDef>> = ALL;
export const SOUND_NAMES = Object.keys(ALL) as SoundName[];
export const BIRD_NAMES = Object.keys(BIRD_SOUNDS) as Array<keyof typeof BIRD_SOUNDS>;
export type { SoundDef, SoundParams } from './types';
