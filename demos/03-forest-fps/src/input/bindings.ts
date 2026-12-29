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
  // A trackpad cannot hold its right button and click the left one: E aims as well.
  KeyE: 'ads',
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

/**
 * What a mouse button does. On a Mac, Ctrl+click means "right click"; browsers report it as the left
 * button with Ctrl held (Chrome, Safari) or as the right button (Firefox), so both have to aim.
 */
export function mouseAction(button: number, ctrlKey: boolean, mac: boolean): InputAction | undefined {
  return MOUSE_BINDINGS[button === 0 && ctrlKey && mac ? 2 : button];
}

/** Every action there is. The `Record` makes the compiler complain when one is missing. */
const ALL_ACTIONS: Readonly<Record<InputAction, true>> = {
  forward: true,
  back: true,
  left: true,
  right: true,
  sprint: true,
  jump: true,
  fire: true,
  ads: true,
  reload: true,
  inspect: true,
  fireMode: true,
  toggleMute: true,
  toggleDebug: true,
  cycleQuality: true,
};
export const INPUT_ACTIONS = Object.keys(ALL_ACTIONS) as InputAction[];

/** Actions that belong to the shell and work in every state, not only while playing. */
export const SHELL_ACTIONS: ReadonlySet<InputAction> = new Set<InputAction>([
  'toggleDebug',
  'cycleQuality',
  'toggleMute',
]);
