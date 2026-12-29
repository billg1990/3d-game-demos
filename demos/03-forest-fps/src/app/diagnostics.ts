/**
 * Collects what went wrong and how the last frame did. The HUD reads it through
 * `ctx.diagnostics`, tests through `__fps.snapshot()` and `__fps.problems()`.
 */
import type { Diagnostics, RenderStats } from '../core/contracts';

const MAX_MESSAGES = 100;

export function errorText(error: unknown): string {
  if (error instanceof Error) return `${error.name}: ${error.message}`;
  return typeof error === 'string' ? error : String(error);
}

type DebugInfoList = ReturnType<Diagnostics['debugInfo']>;

export class DiagnosticsLog implements Diagnostics {
  readonly errors: string[] = [];
  readonly warnings: string[] = [];
  readonly render: RenderStats = { calls: 0, triangles: 0, width: 0, height: 0, frameMs: 0 };
  fps = 0;
  playRefused = false;
  antialiasNeedsReload = false;
  readonly startup: Record<string, number> = {};
  /** Set by the shell once the systems exist. */
  debugInfoSource: () => DebugInfoList = () => [];

  debugInfo(): DebugInfoList {
    return this.debugInfoSource();
  }

  /** Records an error once and prints it. */
  error(context: string, error: unknown): void {
    const text = `${context}: ${errorText(error)}`;
    if (this.add(this.errors, text)) this.originalError(text, error);
  }

  warn(text: string): void {
    if (this.add(this.warnings, text)) this.originalWarn(text);
  }

  /** Catches errors nobody handled. The browser prints those itself. */
  listen(target: Window): void {
    const record = (context: string, error: unknown) =>
      this.add(this.errors, `${context}: ${errorText(error)}`);
    target.addEventListener('error', (event) => record('uncaught', event.error ?? event.message));
    target.addEventListener('unhandledrejection', (event) => record('unhandled rejection', event.reason));
  }

  /** Test mode: also record what libraries print. three.js reports shader errors only this way. */
  captureConsole(): void {
    console.error = (...args: unknown[]) => {
      this.add(this.errors, `console.error: ${args.map(errorText).join(' ')}`);
      this.originalError(...args);
    };
    console.warn = (...args: unknown[]) => {
      this.add(this.warnings, `console.warn: ${args.map(errorText).join(' ')}`);
      this.originalWarn(...args);
    };
  }

  private readonly originalError = console.error.bind(console);
  private readonly originalWarn = console.warn.bind(console);

  private add(list: string[], text: string): boolean {
    if (list.includes(text) || list.length >= MAX_MESSAGES) return false;
    list.push(text);
    return true;
  }
}
