/**
 * Runs the systems' updates. A system that throws is reported once and skipped from then on, so
 * one broken part does not stop the game (or flood the console 60 times a second).
 */
import type { GameSystem } from '../core/contracts';

export class SystemRunner {
  private readonly failed = new Set<GameSystem>();

  constructor(
    private readonly systems: readonly GameSystem[],
    private readonly onError: (context: string, error: unknown) => void,
  ) {}

  fixedUpdate(dt: number): void {
    for (const system of this.systems) {
      if (!system.fixedUpdate || this.failed.has(system)) continue;
      try {
        system.fixedUpdate(dt);
      } catch (error) {
        this.fail(system, 'fixedUpdate', error);
      }
    }
  }

  frameUpdate(dt: number, alpha: number): void {
    for (const system of this.systems) {
      if (!system.frameUpdate || this.failed.has(system)) continue;
      try {
        system.frameUpdate(dt, alpha);
      } catch (error) {
        this.fail(system, 'frameUpdate', error);
      }
    }
  }

  debugInfo(): Array<{ system: string; info: Record<string, string | number> }> {
    const lines = [];
    for (const system of this.systems) {
      if (this.failed.has(system)) {
        lines.push({ system: system.name, info: { status: 'stopped after an error' } });
        continue;
      }
      try {
        const info = system.debugInfo?.();
        if (info) lines.push({ system: system.name, info });
      } catch (error) {
        this.fail(system, 'debugInfo', error);
      }
    }
    return lines;
  }

  private fail(system: GameSystem, method: string, error: unknown): void {
    this.failed.add(system);
    this.onError(`system "${system.name}" stopped in ${method}`, error);
  }
}
