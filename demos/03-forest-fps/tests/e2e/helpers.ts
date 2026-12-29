/** Shared helpers for the browser tests. */
import { inflateSync } from 'node:zlib';
import { expect, type Page } from '@playwright/test';
import type { TestApi } from '../../src/core/contracts';

declare global {
  interface Window {
    __fps?: TestApi;
  }
}

/** `E2E_ASSEMBLED=1`: the game is tested as it will be delivered, with all its art. */
export const ASSEMBLED = process.env.E2E_ASSEMBLED === '1';

/**
 * Collects console errors and uncaught exceptions. The browser prints a "404" line for every missing
 * file, which page code cannot suppress; it is let through only for files below assets/ whose path
 * starts with one of `mayBeMissing`. By default that is the forest kit, which the game replaces when
 * it has not been copied into the project. The rifle's files exist: a 404 there is a bug.
 * With `E2E_ASSEMBLED=1` nothing may be missing.
 */
export function watchErrors(
  page: Page,
  mayBeMissing: readonly string[] = ASSEMBLED ? [] : ['forest/'],
): string[] {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(`page error: ${error.message}`));
  page.on('console', (message) => {
    if (message.type() !== 'error') return;
    const { url } = message.location();
    const asset = url.split('/assets/')[1];
    const missing = /status of 404/.test(message.text()) && asset !== undefined;
    if (missing && mayBeMissing.some((path) => asset.startsWith(path))) return;
    errors.push(`${message.text()} (${url})`);
  });
  return errors;
}

/** Opens the game with the test hook and waits until it is ready to play. */
export async function openGame(page: Page, params = 'quality=low'): Promise<void> {
  await page.goto(`?test=1&${params}`);
  await page.waitForFunction(() => window.__fps !== undefined);
  const state = await page.evaluate(() => window.__fps!.whenReady());
  const { errors } = await page.evaluate(() => window.__fps!.problems());
  expect(errors, 'errors while loading').toEqual([]);
  expect(state).toBe('ready');
}

export interface LevelFrames {
  quality: string;
  notice: string;
  /** Pictures of the page in a row that showed this. */
  frames: number;
}

/**
 * Writes down, for every picture the browser paints, the graphics level in use and the notice about changing
 * it. Call it before the page is opened; the result is a function that returns what was seen so far.
 */
export async function watchLevels(page: Page): Promise<() => Promise<LevelFrames[]>> {
  await page.addInitScript(() => {
    const seen: LevelFrames[] = [];
    Object.assign(window, { levelsSeen: seen });
    const look = (): void => {
      // Registered before the game's own callback: this sees the page as it was painted last.
      requestAnimationFrame(look);
      if (['loading', undefined].includes(document.body?.dataset.state)) return;
      const { quality } = window.__fps!.snapshot().settings;
      const notice = document.querySelector('.changing')?.textContent ?? '';
      const last = seen.at(-1);
      if (last?.quality === quality && last.notice === notice) last.frames += 1;
      else seen.push({ quality, notice, frames: 1 });
    };
    requestAnimationFrame(look);
  });
  return () => page.evaluate(() => (window as unknown as { levelsSeen: LevelFrames[] }).levelsSeen);
}

/** What `watchLevels` must have seen when the level went from one to the next, always with the notice first. */
export function expectAnnouncedChanges(seen: readonly LevelFrames[], levels: readonly string[]): void {
  const notice = 'Changing graphics...';
  const expected = levels.flatMap((quality, i) => [
    ...(i > 0 ? [{ quality, notice }] : []), // the slow frame, with the notice still there
    { quality, notice: '' },
    ...(i < levels.length - 1 ? [{ quality, notice }] : []), // announced, not yet changed
  ]);
  expect(seen.map(({ quality, notice: text }) => ({ quality, notice: text }))).toEqual(expected);
  seen.forEach(({ quality, notice: text, frames }, i) => {
    const next = seen[i + 1];
    if (text && next && next.quality !== quality)
      expect(frames, 'pictures before the change').toBeGreaterThan(1);
  });
}

/** Number of different colours in the game picture itself, without HUD and panels. */
export async function canvasColours(page: Page): Promise<number> {
  const style = await page.addStyleTag({ content: '#overlay { visibility: hidden; }' });
  const png = await page.locator('#game').screenshot();
  await style.evaluate((element) => (element as Element).remove());
  return countColours(png);
}

export const snapshot = (page: Page) => page.evaluate(() => window.__fps!.snapshot());

/** Decodes the 8-bit RGB or RGBA PNGs that Playwright writes; avoids a dependency for one check. */
function decodePng(png: Buffer): { channels: number; width: number; rows: Buffer[] } {
  let width = 0;
  let channels = 0;
  const data: Buffer[] = [];
  for (let at = 8; at < png.length;) {
    const length = png.readUInt32BE(at);
    const type = png.toString('latin1', at + 4, at + 8);
    const body = png.subarray(at + 8, at + 8 + length);
    if (type === 'IHDR') {
      width = body.readUInt32BE(0);
      channels = body[9] === 6 ? 4 : 3;
    } else if (type === 'IDAT') data.push(body);
    at += length + 12;
  }
  const raw = inflateSync(Buffer.concat(data));
  const stride = width * channels;
  const rows: Buffer[] = [];
  let above = Buffer.alloc(stride);
  for (let at = 0; at < raw.length; at += stride + 1) {
    const filter = raw[at];
    const row = Buffer.from(raw.subarray(at + 1, at + 1 + stride));
    for (let i = 0; i < stride; i++) {
      const left = i >= channels ? row[i - channels]! : 0;
      const up = above[i]!;
      const corner = i >= channels ? above[i - channels]! : 0;
      let guess = 0;
      if (filter === 1) guess = left;
      else if (filter === 2) guess = up;
      else if (filter === 3) guess = (left + up) >> 1;
      else if (filter === 4) {
        const p = left + up - corner;
        const [a, b, c] = [Math.abs(p - left), Math.abs(p - up), Math.abs(p - corner)];
        guess = a <= b && a <= c ? left : b <= c ? up : corner;
      }
      row[i] = (row[i]! + guess) & 255;
    }
    rows.push(row);
    above = row;
  }
  return { channels, width, rows };
}

/** Number of clearly different colours in a picture (4 bits per channel, every 4th pixel). */
function countColours(png: Buffer): number {
  const { channels, width, rows } = decodePng(png);
  const seen = new Set<number>();
  for (let y = 0; y < rows.length; y += 4) {
    for (let x = 0; x < width; x += 4) {
      const [r = 0, g = 0, b = 0] = rows[y]!.subarray(x * channels);
      seen.add(((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4));
    }
  }
  return seen.size;
}
