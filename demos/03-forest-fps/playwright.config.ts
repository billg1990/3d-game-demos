import { defineConfig, devices } from '@playwright/test';

// Browser tests run against the BUILT game (`npm run build` first), served below a path prefix to
// prove that the build works from any folder of any web server.
// Software rendering is slow, so: one worker, long timeouts, and tests that step the game in code
// instead of waiting for real time. No GL switches: the defaults are the fastest path in CI.
const PORT = Number(process.env.E2E_PORT ?? 8031);
const PREFIX = '/demo/03/';
const DIST = process.env.E2E_DIST ?? 'dist';
// Optional stand-ins for the asset folders: E2E_KIT replaces assets/forest/, E2E_WEAPONS assets/weapons/.
// E2E_ASSEMBLED=1 (read in tests/e2e/helpers.ts): the finished art must be there; no stand-in passes.
const OVERLAYS = [
  process.env.E2E_KIT ? `--kit ${process.env.E2E_KIT}` : '',
  process.env.E2E_WEAPONS ? `--weapons ${process.env.E2E_WEAPONS}` : '',
].join(' ');

export default defineConfig({
  testDir: 'tests/e2e',
  outputDir: 'test-results',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  forbidOnly: !!process.env.CI,
  timeout: 180_000,
  expect: { timeout: 30_000 },
  reporter: [['list']],
  use: {
    ...devices['Desktop Chrome'],
    baseURL: `http://127.0.0.1:${PORT}${PREFIX}`,
    viewport: { width: 960, height: 540 },
    deviceScaleFactor: 1,
    navigationTimeout: 60_000,
    actionTimeout: 60_000,
    screenshot: 'off',
    trace: 'off',
  },
  projects: [{ name: 'chromium' }],
  webServer: {
    command: `node scripts/static-server.mjs --root ${DIST} --port ${PORT} --prefix ${PREFIX} ${OVERLAYS}`,
    url: `http://127.0.0.1:${PORT}${PREFIX}`,
    reuseExistingServer: false,
    stdout: 'ignore',
    stderr: 'pipe', // says "Run npm run build first" when dist/ is missing
    timeout: 20_000,
  },
});
