/**
 * The visible forest: loads, looks like something from every named place, reacts to the quality setting
 * without leaking, and survives the loss of the graphics context.
 *
 * Runs on the built-in level always, and on the forest kit when there is one (E2E_KIT=<folder>, or a kit
 * in public/assets/forest/). Pictures are read back with `readPixels` in the same task that drew them,
 * so nothing drawn over the canvas can get in the way.
 */
import { expect, type Page, test } from '@playwright/test';
import { openGame, snapshot, watchErrors } from './helpers';

interface PlantStats {
  instances: number;
  triangles: number;
  shadowInstances: number;
}
interface Memory {
  geometries: number;
  textures: number;
  programs: number;
}

/** Functions that the tests call inside the page. Installed once per page as `window.look`. */
interface Look {
  world: {
    stats(): PlantStats;
    memory(): Memory;
    scenes(): { view: { visible: boolean } };
    setFog(on: boolean): void;
  };
  /** Draws a frame and returns its pixels (RGBA, bottom row first). */
  pixels(): Uint8Array;
}
declare global {
  interface Window {
    look?: Look;
  }
}

/** Big enough to judge a picture, small enough for a software renderer. */
const PICTURE = { width: 640, height: 360 };
/** For tests that draw many frames and never look at them. */
const THUMBNAIL = { width: 160, height: 90 };

for (const level of ['built-in level', 'forest kit'] as const) {
  test.describe(level, () => {
    async function open(page: Page, quality: string): Promise<void> {
      await openGame(page, `quality=${quality}${level === 'built-in level' ? '&noassets=1' : ''}`);
      const { levelSource } = await snapshot(page);
      test.skip(level === 'forest kit' && levelSource === 'builtin', 'no forest kit is installed');
      await page.evaluate(() => {
        const fps = window.__fps!;
        window.look = {
          world: fps.ext.world as unknown as Look['world'],
          pixels() {
            fps.render();
            const gl = document.querySelector('canvas')!.getContext('webgl2')!;
            const { drawingBufferWidth: width, drawingBufferHeight: height } = gl;
            const out = new Uint8Array(width * height * 4);
            gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, out);
            return out;
          },
        };
      });
    }

    test('every named place gives a real picture', async ({ page }) => {
      await page.setViewportSize(PICTURE);
      const errors = watchErrors(page);
      await open(page, 'low');
      const names = await page.evaluate(() => window.__fps!.poseNames());
      expect(names).toEqual(expect.arrayContaining(['river', 'forest', 'targets']));
      for (const name of names) {
        const { colours, largest, planning } = await page.evaluate((pose) => {
          const { world, pixels } = window.look!;
          world.scenes().view.visible = false; // the rifle would hide a camera that is stuck in a hill
          window.__fps!.setPose(pose);
          // The kit's planning views from far above the forest show fog, and the edge of the world.
          const planning = window.__fps!.snapshot().camera.y > 50;
          world.setFog(!planning);
          const data = pixels();
          // 4 bits per channel, every 4th pixel.
          const seen = new Map<number, number>();
          let total = 0;
          for (let i = 0; i < data.length; i += 16, total++) {
            const key = ((data[i]! >> 4) << 8) | ((data[i + 1]! >> 4) << 4) | (data[i + 2]! >> 4);
            seen.set(key, (seen.get(key) ?? 0) + 1);
          }
          return { colours: seen.size, largest: Math.max(...seen.values()) / total, planning };
        }, name);
        expect(colours, `${name}: number of colours`).toBeGreaterThan(40);
        expect(largest, `${name}: share of the most common colour`).toBeLessThan(planning ? 0.8 : 0.45);
      }
      expect((await snapshot(page)).errors).toEqual([]);
      expect(errors).toEqual([]);
    });

    test('quality changes what is drawn and leaks nothing', async ({ page }) => {
      await page.setViewportSize(THUMBNAIL);
      await open(page, 'low');
      const measure = (quality: 'low' | 'medium' | 'high') =>
        page.evaluate((name) => {
          const fps = window.__fps!;
          fps.setQuality(name);
          fps.setPose('spawn');
          fps.render();
          return { ...window.look!.world.stats(), memory: window.look!.world.memory() };
        }, quality);

      const low = await measure('low');
      const medium = await measure('medium');
      const high = await measure('high');
      expect(low.instances).toBeLessThan(medium.instances);
      expect(medium.instances).toBeLessThan(high.instances);
      expect(low.triangles).toBeLessThan(high.triangles);
      expect(low.shadowInstances).toBe(0);
      expect(medium.shadowInstances).toBeGreaterThan(0);

      // The first round has created everything there is; nine more must not add to it.
      const settled = (await measure('low')).memory;
      for (let round = 0; round < 9; round++) {
        await measure('medium');
        await measure('high');
        expect((await measure('low')).memory, `after round ${round + 2}`).toEqual(settled);
      }
      expect((await snapshot(page)).errors).toEqual([]);
    });

    test('the rifle keeps its reflections after the graphics context was lost', async ({ page }) => {
      await page.setViewportSize(PICTURE);
      await open(page, 'low');
      /** Average brightness of the pixels that the rifle covers. */
      const rifleBrightness = () =>
        page.evaluate(() => {
          const { world, pixels } = window.look!;
          const view = world.scenes().view;
          window.__fps!.step(120); // the rifle has been drawn and is held still
          view.visible = false;
          const empty = pixels();
          view.visible = true;
          const full = pixels();
          let sum = 0;
          let count = 0;
          for (let i = 0; i < full.length; i += 4) {
            const difference =
              Math.abs(full[i]! - empty[i]!) +
              Math.abs(full[i + 1]! - empty[i + 1]!) +
              Math.abs(full[i + 2]! - empty[i + 2]!);
            if (difference < 24) continue;
            sum += (full[i]! + full[i + 1]! + full[i + 2]!) / 3;
            count++;
          }
          return { brightness: sum / count, share: count / (full.length / 4) };
        });
      const before = await rifleBrightness();
      expect(before.share, 'the rifle is in the picture').toBeGreaterThan(0.02);

      await page.evaluate(() => {
        const gl = document.querySelector('canvas')!.getContext('webgl2')!;
        const extension = gl.getExtension('WEBGL_lose_context')!;
        Object.assign(window, { restoreGraphics: () => extension.restoreContext() });
        extension.loseContext();
      });
      await expect(page.locator('#boot')).toBeVisible();
      await page.evaluate(() => (window as unknown as { restoreGraphics(): void }).restoreGraphics());
      await expect(page.locator('#boot')).toBeHidden();

      const after = await rifleBrightness();
      expect(after.brightness / before.brightness).toBeGreaterThan(0.93);
      expect(after.brightness / before.brightness).toBeLessThan(1.07);
      expect((await snapshot(page)).errors).toEqual([]);
    });
  });
}
