/**
 * The state behind `ctx.input`: which actions are held, which were pressed since the last fixed
 * step, and how far the mouse moved. No DOM in here; `domInput.ts` feeds it from browser events
 * and the test hook feeds it from code.
 */
import type { InputAction, InputState } from '../core/contracts';
import { SHELL_ACTIONS } from './bindings';

/** Largest believable movement in one mouse event, CSS pixels per axis. */
export const MAX_LOOK_DELTA = 400;

/** Some browsers now and then report one huge jump under pointer lock (headless Chromium does it
 *  all the time). A single event that large is never a real hand movement. */
export function isLookOutlier(dx: number, dy: number): boolean {
  return !(Math.abs(dx) <= MAX_LOOK_DELTA && Math.abs(dy) <= MAX_LOOK_DELTA); // also catches NaN
}

const VIRTUAL = 'virtual';

export class InputCore implements InputState {
  /** Set by the DOM layer and by the test hook. */
  pointerLocked = false;
  /** Called when a shell action (quality, debug overlay) is pressed, in every game state. */
  onShellAction: ((action: InputAction) => void) | null = null;

  /** Per action, the keys and buttons that hold it: releasing the up arrow must not stop a
   *  player who still holds W. */
  private readonly holders = new Map<InputAction, Set<string>>();
  private readonly pressed = new Set<InputAction>();
  private lookX = 0;
  private lookY = 0;
  private active = false;

  /** Only an active input (state 'playing') reports anything. Deactivating releases everything. */
  setActive(active: boolean): void {
    if (active === this.active) return;
    this.active = active;
    this.releaseAll();
  }

  isActive(): boolean {
    return this.active;
  }

  isDown(action: InputAction): boolean {
    return (this.holders.get(action)?.size ?? 0) > 0;
  }

  wasPressed(action: InputAction): boolean {
    return this.pressed.has(action);
  }

  consumeLook(out: { dx: number; dy: number }): { dx: number; dy: number } {
    out.dx = this.lookX;
    out.dy = this.lookY;
    this.lookX = 0;
    this.lookY = 0;
    return out;
  }

  endTick(): void {
    this.pressed.clear();
  }

  setVirtual(action: InputAction, down: boolean): void {
    if (down) this.press(action, VIRTUAL);
    else this.release(action, VIRTUAL);
  }

  addVirtualLook(dx: number, dy: number): void {
    if (!this.active) return;
    this.lookX += dx;
    this.lookY += dy;
  }

  /** `source` names the key or button. Pressing a held source again changes nothing. */
  press(action: InputAction, source: string): void {
    if (SHELL_ACTIONS.has(action)) {
      this.onShellAction?.(action);
      return;
    }
    if (!this.active) return;
    let holders = this.holders.get(action);
    if (!holders) this.holders.set(action, (holders = new Set()));
    if (holders.size === 0) this.pressed.add(action);
    holders.add(source);
  }

  release(action: InputAction, source: string): void {
    this.holders.get(action)?.delete(source);
  }

  /** Mouse movement from a browser event. */
  addMouseMove(dx: number, dy: number): void {
    if (!this.pointerLocked || isLookOutlier(dx, dy)) return;
    this.addVirtualLook(dx, dy);
  }

  releaseAll(): void {
    for (const holders of this.holders.values()) holders.clear();
    this.pressed.clear();
    this.lookX = 0;
    this.lookY = 0;
  }
}
