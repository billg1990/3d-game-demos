/** What the scripts that open the built game in a browser have in common: options, server, browser. */
import { stat } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';
import { startServer } from '../static-server.mjs';

const DEFAULT_DIST = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../dist');

/** For `parseArgs`. */
export const COMMON_OPTIONS = /** @type {const} */ ({
  size: { type: 'string', default: '1280x720' },
  scale: { type: 'string', default: '1' },
  kit: { type: 'string' },
  weapons: { type: 'string' },
  dist: { type: 'string', default: DEFAULT_DIST },
  noassets: { type: 'boolean', default: false },
  params: { type: 'string', default: '' },
  help: { type: 'boolean', short: 'h', default: false },
});

export const QUALITIES = ['low', 'medium', 'high'];

/**
 * Checks the common options; throws an Error that says what is wrong.
 * @returns {Promise<{ width: number, height: number, scale: number }>}
 */
export async function readCommon(values) {
  const size = /^(\d+)x(\d+)$/.exec(values.size);
  if (!size) throw new Error(`--size must look like 1280x720, got "${values.size}"`);
  const scale = Number(values.scale);
  if (!(scale >= 0.5 && scale <= 4)) throw new Error(`--scale must be 0.5 to 4, got "${values.scale}"`);
  for (const name of ['kit', 'weapons']) {
    const dir = values[name];
    if (dir && !(await stat(dir).catch(() => null))?.isDirectory())
      throw new Error(`--${name}: no folder ${dir}`);
  }
  if (!(await stat(path.join(values.dist, 'index.html')).catch(() => null))) {
    throw new Error(
      `${values.dist}/index.html is missing. Run "npm run build" in demos/03-forest-fps first.`,
    );
  }
  return { width: Number(size[1]), height: Number(size[2]), scale };
}

/** Address of the game with `--params`, `--noassets` and the given parameters. */
export function gameUrl(baseUrl, values, parameters) {
  const url = new URL(baseUrl);
  url.search = values.params;
  for (const [name, value] of Object.entries(parameters)) url.searchParams.set(name, value);
  if (values.noassets) url.searchParams.set('noassets', '1');
  return url.href;
}

/**
 * Serves the build, starts a browser, calls `use(page, baseUrl)` and closes both again.
 * No GL switches: the default software path is the fastest one on machines without a graphics chip.
 */
export async function withGamePage(values, { width, height, scale }, use, { headed = false } = {}) {
  const server = await startServer({ root: values.dist, kit: values.kit, weapons: values.weapons });
  let browser;
  try {
    browser = await chromium.launch({ headless: !headed });
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: scale });
    return await use(page, server.url);
  } finally {
    await browser?.close();
    await server.close();
  }
}

/**
 * Collects what the page reports as broken. A missing asset is legal: the game has stand-ins and lists
 * it as a warning.
 * @returns {Set<string>}
 */
export function collectProblems(page) {
  const problems = new Set();
  page.on('pageerror', (error) => problems.add(`page error: ${error.message}`));
  page.on('console', (message) => {
    const missingAsset = /status of 404/.test(message.text()) && message.location().url.includes('/assets/');
    if (message.type() === 'error' && !missingAsset) problems.add(message.text());
  });
  return problems;
}
