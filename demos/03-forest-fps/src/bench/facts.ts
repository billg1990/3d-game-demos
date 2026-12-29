/** What the page can find out about the computer, the browser and the build. */
import { BUILD_INFO } from '../app/buildInfo';
import { readGraphicsChip } from '../app/graphicsChip';
import type { GameContext } from '../core/contracts';
import { rifleStandIn } from '../ui/format';
import type { BenchFacts } from './result';

export function collectFacts(ctx: GameContext): BenchFacts {
  const { renderer, level, diagnostics } = ctx;
  const gl = renderer.getContext();
  const { hardwareConcurrency, userAgent } = navigator;
  // Chrome and Edge only, and never more than 8: browsers do not want to identify the computer.
  const { deviceMemory } = navigator as { deviceMemory?: number };
  return {
    game: { version: BUILD_INFO.version, builtAt: BUILD_INFO.builtAt },
    map: level.source === 'builtin' ? 'built-in' : level.name,
    riflePlaceholder: rifleStandIn(diagnostics?.debugInfo() ?? []) !== null,
    computer: {
      userAgent,
      cpus: hardwareConcurrency || null,
      memoryGb: deviceMemory ?? null,
      window: { width: window.innerWidth, height: window.innerHeight },
      screen: { width: window.screen.width, height: window.screen.height },
      devicePixelRatio: window.devicePixelRatio,
      fullscreen: document.fullscreenElement !== null && document.fullscreenElement !== undefined,
    },
    graphics: {
      ...readGraphicsChip(gl),
      maxTextureSize: gl.getParameter(gl.MAX_TEXTURE_SIZE) as number,
      maxAnisotropy: renderer.capabilities.getMaxAnisotropy(),
      antialias: gl.getContextAttributes()?.antialias === true,
    },
    startup: { ...diagnostics?.startup },
    problems: { errors: diagnostics?.errors.length ?? 0, warnings: diagnostics?.warnings.length ?? 0 },
  };
}
