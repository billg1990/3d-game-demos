/** The debug overlay (F3 or backquote): frame numbers and every system's own lines. */
import type { GameContext } from '../core/contracts';
import { add } from './dom';
import { missingArt, rifleStandIn } from './format';

/** Seconds between two refreshes: readable, and the overlay does not cost frames itself. */
const REFRESH_SECONDS = 0.25;

export interface DebugOverlay {
  /** `dt` is real frame time. */
  update(dt: number): void;
  text(): string;
}

export function createDebugOverlay(ctx: GameContext, parent: HTMLElement): DebugOverlay {
  const root = add(parent, 'pre', 'debug');
  root.hidden = true;
  let wait = 0;
  let shownState = '';

  function lines(short: boolean): string {
    const { diagnostics } = ctx;
    if (!diagnostics) return ctx.state;
    const { render, fps, errors, warnings } = diagnostics;
    const ratio = ctx.renderer.getPixelRatio();
    const text = [
      `${fps > 0 ? fps.toFixed(0) : '-'} fps   ${render.frameMs.toFixed(1)} ms   ${ctx.settings.get().quality}   ${ctx.state}`,
      `${render.calls} draw calls   ${render.triangles.toLocaleString('en')} triangles`,
      `${render.width} x ${render.height} pixels (ratio ${Number(ratio.toFixed(2))})`,
    ];
    // Over the panels only the numbers, so that nothing covers the settings. Those name missing art too.
    if (short) return text.join('\n');
    const systems = diagnostics.debugInfo();
    text.push(...missingArt(ctx.level.source, rifleStandIn(systems), warnings).map((line) => `! ${line}`));
    for (const { system, info } of systems) {
      const entries = Object.entries(info).map(([key, value]) => `${key} ${value}`);
      if (entries.length > 0) text.push(`${system}: ${entries.join(' \u00b7 ')}`);
    }
    for (const error of errors) text.push(`ERROR ${error}`);
    for (const warning of warnings) text.push(`note: ${warning}`);
    return text.join('\n');
  }

  return {
    update(dt) {
      const visible = ctx.settings.get().showDebug && ctx.state !== 'loading';
      if (root.hidden === visible) {
        root.hidden = !visible;
        wait = 0;
      }
      if (!visible) return;
      wait -= dt;
      if (wait > 0 && shownState === ctx.state && !ctx.testMode) return;
      wait = REFRESH_SECONDS;
      shownState = ctx.state;
      const short = ctx.state !== 'playing';
      root.classList.toggle('short', short);
      root.textContent = lines(short);
    },
    text: () => (root.hidden ? '' : root.textContent),
  };
}
