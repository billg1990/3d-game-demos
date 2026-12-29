/** The controls as the player reads them. The bindings themselves are in src/input/bindings.ts. */

export type ControlRow = readonly [keys: string, action: string];

/** The full table on the panels. */
export const CONTROLS: readonly ControlRow[] = [
  ['Mouse', 'look'],
  ['W A S D', 'move'],
  ['Shift', 'sprint'],
  ['Space', 'jump'],
  ['Left button', 'fire'],
  ['Right button, E', 'aim (hold)'],
  ['R', 'reload'],
  ['B', 'fire mode'],
  ['F', 'inspect rifle'],
  ['M', 'sound on / off'],
  ['G', 'graphics'],
  ['F3 or `', 'debug info'],
  ['Esc', 'pause'],
];

/** What a new player needs first; shown over the game for a few seconds. */
export const FIRST_STEPS: readonly ControlRow[] = [
  ['W A S D', 'move'],
  ['Shift', 'sprint'],
  ['Space', 'jump'],
  ['Left button', 'fire'],
  ['Right button', 'aim'],
  ['R', 'reload'],
];
