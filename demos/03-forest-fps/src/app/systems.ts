/** The parts of the game, in the order in which they are created, initialised and updated. */
import { createAudioSystem } from '../audio';
import type { SystemFactory } from '../core/contracts';
import { createPlayerSystem } from '../player';
import { createUiSystem } from '../ui';
import { createWeaponSystem } from '../weapon';
import { createWorldSystem } from '../world';

export const SYSTEM_FACTORIES: readonly SystemFactory[] = [
  createWorldSystem,
  createPlayerSystem,
  createWeaponSystem,
  createAudioSystem,
  createUiSystem,
];
