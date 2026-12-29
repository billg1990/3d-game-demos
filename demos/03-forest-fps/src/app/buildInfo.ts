/** Version and build time, filled in by `vite.config.ts` when the game is built. */
declare const __APP_VERSION__: string | undefined;
declare const __BUILD_TIME__: string | undefined;

// `typeof` because unit tests run the source without Vite's replacements.
export const BUILD_INFO = {
  version: typeof __APP_VERSION__ === 'string' ? __APP_VERSION__ : 'unknown',
  /** ISO time, UTC. */
  builtAt: typeof __BUILD_TIME__ === 'string' ? __BUILD_TIME__ : 'unknown',
} as const;
