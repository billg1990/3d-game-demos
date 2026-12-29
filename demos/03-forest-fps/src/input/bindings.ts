/** Which key or mouse button does what. Keys use `KeyboardEvent.code`, so WASD stays in the same
 *  place on every keyboard layout. */
import type { InputAction } from '../core/contracts';

export const KEY_BINDINGS: Readonly<Record<string, InputAction>> = {
  KeyW: 'forward',
  ArrowUp: 'forward',
  KeyS: 'back',
  ArrowDown: 'back',
  KeyA: 'left',
  ArrowLeft: 'left',
  KeyD: 'right',
  ArrowRight: 'right',
  ShiftLeft: 'sprint',
  ShiftRight: 'sprint',
  Space: 'jump',
  KeyR: 'reload',
  KeyF: 'inspect',
  KeyB: 'fireMode',
  KeyM: 'toggleMute',
  F3: 'toggleDebug',
  Backquote: 'toggleDebug',
  KeyG: 'cycleQuality',
};

/** Indexed by `MouseEvent.button`. */
export const MOUSE_BINDINGS: Readonly<Record<number, InputAction>> = { 0: 'fire', 2: 'ads' };

/** Actions that belong to the shell and work in every state, not only while playing. */
export const SHELL_ACTIONS: ReadonlySet<InputAction> = new Set<InputAction>(['toggleDebug', 'cycleQuality']);
