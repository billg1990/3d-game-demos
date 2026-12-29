/**
 * Captures the mouse. Hides the differences between browsers:
 * - `unadjustedMovement` (raw mouse input without pointer acceleration) is not available
 *   everywhere; without it we ask again for the ordinary kind.
 * - Older Safari returns nothing from `requestPointerLock` and reports by event only.
 * - Chrome refuses for about a second after the player pressed Esc.
 */
export interface PointerLockCallbacks {
  onChange(locked: boolean): void;
  onRefused(): void;
}

export interface PointerLock {
  request(): void;
  release(): void;
  isLocked(): boolean;
}

export function createPointerLock(canvas: HTMLCanvasElement, callbacks: PointerLockCallbacks): PointerLock {
  let requesting = false;
  let usesPromises = true;
  const isLocked = () => document.pointerLockElement === canvas;

  document.addEventListener('pointerlockchange', () => callbacks.onChange(isLocked()));
  document.addEventListener('pointerlockerror', () => {
    // With promises the rejection below is the better signal: this event also fires for the
    // first of the two attempts.
    if (!usesPromises) callbacks.onRefused();
  });

  async function attempt(options?: PointerLockOptions): Promise<void> {
    const result: Promise<void> | undefined = canvas.requestPointerLock(options);
    usesPromises = result !== undefined;
    await result;
  }

  return {
    isLocked,
    request() {
      if (requesting || isLocked()) return;
      requesting = true;
      attempt({ unadjustedMovement: true })
        .catch(() => attempt())
        .catch(() => callbacks.onRefused())
        .finally(() => (requesting = false));
    },
    release() {
      if (isLocked()) document.exitPointerLock();
    },
  };
}
