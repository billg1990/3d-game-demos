/** The benchmark mode. How fast this machine is must not matter: it may draw without a graphics chip. */
import { readFile } from 'node:fs/promises';
import { expect, type Page, test } from '@playwright/test';
import type { BenchResult } from '../../src/bench/result';
import { expectAnnouncedChanges, openGame, snapshot, watchErrors, watchLevels } from './helpers';

interface BenchExtension {
  stage(): string;
  result(): BenchResult | null;
  feed(frameMs: Record<string, number[]>, hz: number): BenchResult;
}

const SHORT = 'loop=1&bench=1&benchSeconds=1&benchQuality=low&quality=medium';

const stage = (page: Page) =>
  page.evaluate(() => (window.__fps!.ext.bench as unknown as BenchExtension).stage());

test('measures, shows the result and lets the player play', async ({ page }) => {
  test.slow(); // real frames, and on this machine perhaps a few per second
  await page.setViewportSize({ width: 320, height: 180 });
  const errors = watchErrors(page);
  const printed = page.waitForEvent('console', {
    predicate: (message) => message.text().startsWith('{"kind":"forest-fps-benchmark"'),
  });
  const levels = await watchLevels(page);
  await openGame(page, SHORT);
  await expect(page.locator('.bench-status')).toContainText(
    /Benchmark, low quality, \d+ s left\. Esc cancels/,
  );
  await expect.poll(() => stage(page), { timeout: 120_000 }).toBe('finished');

  const result = await page.evaluate(() => (window.__fps!.ext.bench as unknown as BenchExtension).result()!);
  expect(JSON.parse((await printed).text())).toEqual(result);
  expect(result).toMatchObject({ format: 1, secondsPerLevel: 1, legs: ['clearing', 'forest', 'river'] });
  expect(result.computer.window).toEqual({ width: 320, height: 180 });
  expect(result.graphics.renderer).not.toBe('');
  if (result.displayHz !== null) expect(result.displayHz).toBeGreaterThan(20); // null: too busy to tell
  expect(result.startup['total']).toBeGreaterThan(0);
  expect(result.problems.errors).toBe(0);
  expect(result.advice.text).not.toBe('');
  expect(result.passes).toHaveLength(1);
  const pass = result.passes[0]!;
  expect(pass).toMatchObject({ quality: 'low', canvas: { width: 320, height: 180, pixelRatio: 1 } });
  expect(['ok', 'cut short']).toContain(pass.status);
  expect(pass.frames).toBeGreaterThan(0);
  expect(pass.averageFps).toBeGreaterThan(0);
  expect(pass.medianMs).toBeLessThanOrEqual(pass.p95Ms);
  expect(pass.p95Ms).toBeLessThanOrEqual(pass.p99Ms);
  expect(pass.p99Ms).toBeLessThanOrEqual(pass.longestMs);
  expect(pass.codeMs.average).toBeGreaterThan(0);
  expect(pass.drawCalls.average).toBeGreaterThan(1);
  expect(pass.triangles.most).toBeGreaterThanOrEqual(pass.triangles.average);

  // Every change of the level was announced: to the measured one, and back to the player's.
  await expect.poll(async () => (await levels()).at(-1)!.notice, { timeout: 60_000 }).toBe('');
  expectAnnouncedChanges(await levels(), ['medium', 'low', 'medium']);

  // Nothing of the benchmark stays behind.
  expect((await snapshot(page)).settings).toMatchObject({ quality: 'medium', muted: false });
  await expect(page.locator('.panel')).toBeHidden();
  await page.getByRole('button', { name: 'Play', exact: true }).click();
  await expect(page.locator('body')).toHaveAttribute('data-state', 'playing');
  await expect(page.locator('.bench-result, .bench-status')).toHaveCount(0);
  expect(new URL(page.url()).search).toBe('?test=1&loop=1&quality=medium');
  await page.keyboard.down('KeyW');
  await page.waitForFunction(() => window.__fps!.snapshot().player.speed > 1);
  await page.keyboard.up('KeyW');
  expect(errors).toEqual([]);
});

test('Esc cancels', async ({ page }) => {
  test.slow(); // real frames, and on this machine perhaps a few per second
  await page.setViewportSize({ width: 320, height: 180 });
  await openGame(page, SHORT.replace('benchSeconds=1', 'benchSeconds=60'));
  await expect.poll(() => stage(page), { timeout: 60_000 }).toBe('measuring');
  await page.keyboard.press('Escape');
  await expect(page.locator('body')).toHaveAttribute('data-state', 'ready');
  await expect(page.locator('.bench-status')).toHaveCount(0);
  await expect(page.locator('.start')).toBeVisible();
  const after = await snapshot(page);
  expect(after.settings).toMatchObject({ quality: 'medium', muted: false });
  expect(after.errors).toEqual([]);
});

test('says what a fast computer can do; copies and saves the numbers', async ({ page }) => {
  await openGame(page, 'bench=1&quality=low');
  // Without the real loop there is nothing to measure, but the game works.
  const refusal = await page.evaluate(() => {
    try {
      return (window.__fps!.ext.bench as unknown as BenchExtension).result();
    } catch (error) {
      return (error as Error).message;
    }
  });
  expect(refusal).toMatch(/loop=1/);
  expect((await snapshot(page)).state).toBe('ready');

  await page.evaluate(() => {
    const frames = Array.from({ length: 900 }, () => 1000 / 60);
    (window.__fps!.ext.bench as unknown as BenchExtension).feed(
      { low: frames, medium: frames, high: frames },
      60,
    );
  });
  const panel = page.locator('.bench-result');
  await expect(panel).toContainText('This computer runs High smoothly.');
  await expect(panel.locator('tbody tr')).toHaveCount(3);

  const saving = page.waitForEvent('download');
  await panel.getByRole('button', { name: 'Download results' }).click();
  const file = await saving;
  expect(file.suggestedFilename()).toMatch(/^forest-fps-benchmark-[\d-]+\.json$/);
  const saved = JSON.parse(await readFile(await file.path(), 'utf8')) as BenchResult;
  expect(saved.passes.map(({ quality }) => quality)).toEqual(['low', 'medium', 'high']);

  // The browser refuses the clipboard: the text is offered instead.
  await page.evaluate(() => {
    navigator.clipboard.writeText = () => Promise.reject(new Error('no'));
  });
  await panel.getByRole('button', { name: 'Copy results' }).click();
  await expect(panel.locator('.message')).toContainText('did not allow copying');
  expect(await page.evaluate(() => window.getSelection()?.toString())).toContain('forest-fps-benchmark');
  await page.evaluate(() => {
    navigator.clipboard.writeText = (text) => {
      Object.assign(window, { copied: text });
      return Promise.resolve();
    };
  });
  await panel.getByRole('button', { name: 'Copy results' }).click();
  await expect(panel.locator('.message')).toContainText('Copied');
  const copied = await page.evaluate(() => (window as unknown as { copied: string }).copied);
  expect(JSON.parse(copied)).toEqual(saved);
});
