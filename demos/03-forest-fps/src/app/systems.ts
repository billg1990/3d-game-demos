/** The list of the game's systems. */
import { createAudioSystem } from '../audio';
import type { GameContext, GameSystem } from '../core/contracts';
import { createPlayerSystem } from '../player';
import { createUiSystem } from '../ui';
import { createWeaponSystem } from '../weapon';
import { createWorldSystem } from '../world';

/** The parts of the game, in the order in which they are created, initialised and updated.
 *  `audioCtx`: another context for the sound system (the benchmark keeps the game's events from it). */
export function createSystems(ctx: GameContext, audioCtx: GameContext = ctx): GameSystem[] {
  return [
    createWorldSystem(ctx),
    createPlayerSystem(ctx),
    createWeaponSystem(ctx),
    createAudioSystem(audioCtx),
    createUiSystem(ctx),
  ];
}
