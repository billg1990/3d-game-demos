/** Does the shell work: loading, the test hook, input, pointer lock, settings, resizing. */
import { expect, test } from '@playwright/test';
import { ASSEMBLED, canvasColours, openGame, snapshot, watchErrors } from './helpers';

const WALK_SPEED = 4.3;
const SMALL = { width: 320, height: 180 };

test('loads without errors and draws a picture', async ({ page }) => {
  const errors = watchErrors(page);
  await openGame(page);
  await page.evaluate(() => window.__fps!.render());
  expect(await canvasColours(page)).toBeGreaterThan(20);
  const after = await snapshot(page);
  expect(after.state).toBe('ready');
  expect(after.render).toMatchObject({ width: 960, height: 540 });
  expect(after.render.calls).toBeGreaterThan(1);
  expect(after.errors).toEqual([]);
  expect(errors).toEqual([]);
});

test('all the art is in place', async ({ page }) => {
  test.skip(!ASSEMBLED, 'only with E2E_ASSEMBLED=1');
  const errors = watchErrors(page);
  await openGame(page);
  await page.evaluate(() => window.__fps!.render());
  const found = await page.evaluate(() => {
    const missing = document.querySelector<HTMLElement>('.settings .missing')!;
    return {
      problems: window.__fps!.problems(),
      level: window.__fps!.snapshot().levelSource,
      missingArt: missing.hidden ? '' : missing.textContent, // names a missing map and a stand-in rifle
    };
  });
  expect(found).toEqual({ problems: { errors: [], warnings: [] }, level: 'kit', missingArt: '' });
  expect(errors).toEqual([]);
});

test('walks forward and looks around', async ({ page }) => {
  await openGame(page);
  const before = await snapshot(page);
  const after = await page.evaluate(() => {
    const fps = window.__fps!;
    fps.play();
    fps.setInput('forward', true);
    fps.step(60);
    fps.setInput('forward', false);
    return fps.snapshot();
  });
  const { yaw } = before.player;
  const dx = after.player.position.x - before.player.position.x;
  const dz = after.player.position.z - before.player.position.z;
  const forward = dx * -Math.sin(yaw) + dz * -Math.cos(yaw);
  const sideways = dx * Math.cos(yaw) + dz * -Math.sin(yaw);
  // One second including the acceleration at the start.
  expect(forward).toBeGreaterThan(WALK_SPEED * 0.7);
  expect(forward).toBeLessThan(WALK_SPEED * 1.1);
  expect(Math.abs(sideways)).toBeLessThan(0.5);
  expect(after.time.tick).toBe(60);

  // Mouse movement as the browser would deliver it: 40 to the right, 30 up.
  const moveMouse = (invertY: boolean) =>
    page.evaluate((invert) => {
      const fps = window.__fps!;
      fps.setPose('spawn');
      fps.setSettings({ invertY: invert });
      const start = fps.snapshot().player;
      document.dispatchEvent(new MouseEvent('mousemove', { movementX: 40, movementY: -30 }));
      // A spike like the ones headless Chromium reports; it must be ignored.
      document.dispatchEvent(new MouseEvent('mousemove', { movementX: 650, movementY: 0 }));
      fps.render();
      const end = fps.snapshot().player;
      return { yaw: end.yaw - start.yaw, pitch: end.pitch - start.pitch };
    }, invertY);
  const normal = await moveMouse(false);
  expect(normal.yaw).toBeCloseTo(-40 * 0.0022, 5);
  expect(normal.pitch).toBeCloseTo(30 * 0.0022, 5);
  const inverted = await moveMouse(true);
  expect(inverted.yaw).toBeCloseTo(-40 * 0.0022, 5);
  expect(inverted.pitch).toBeCloseTo(-30 * 0.0022, 5);
  expect((await snapshot(page)).errors).toEqual([]);
});

test('the same seed and input give the same result', async ({ page }) => {
  const run = async () => {
    await openGame(page, 'quality=low&seed=7');
    return page.evaluate(() => {
      const fps = window.__fps!;
      fps.play();
      fps.setInput('forward', true);
      fps.setInput('sprint', true);
      fps.look(120, 0);
      fps.step(90);
      fps.setInput('jump', true);
      fps.step(30);
      return fps.snapshot().player;
    });
  };
  expect(await run()).toEqual(await run());
});

test('a click captures the mouse, losing it pauses', async ({ page }) => {
  const errors = watchErrors(page);
  await openGame(page);
  const body = page.locator('body');
  await page.mouse.click(480, 270);
  await expect(body).toHaveAttribute('data-state', 'playing');
  expect(await page.evaluate(() => document.pointerLockElement?.id)).toBe('game');

  await page.keyboard.down('KeyW');
  await page.evaluate(() => document.exitPointerLock());
  await expect(body).toHaveAttribute('data-state', 'paused');
  // The held key must not make the player walk after resuming.
  await page.evaluate(() => {
    window.__fps!.play();
    window.__fps!.step(30);
  });
  expect((await snapshot(page)).player.speed).toBeLessThan(0.01);
  expect(errors).toEqual([]);
});

test('the real frame loop plays with real keys', async ({ page }) => {
  // The loop draws as fast as it can; a small page keeps a machine without a GPU responsive.
  await page.setViewportSize(SMALL);
  const errors = watchErrors(page);
  await openGame(page, 'quality=low&loop=1');
  const start = await snapshot(page);
  await page.mouse.click(SMALL.width / 2, SMALL.height / 2);
  await expect(page.locator('body')).toHaveAttribute('data-state', 'playing');
  await page.keyboard.down('KeyW');
  await page.waitForFunction(() => window.__fps!.snapshot().player.speed > 1);
  await page.keyboard.up('KeyW');
  await page.waitForFunction(() => window.__fps!.snapshot().player.speed < 0.1);
  const end = await snapshot(page);
  expect(end.time.tick).toBeGreaterThan(start.time.tick);
  expect(end.errors).toEqual([]);
  expect(errors).toEqual([]);
});

test('copes with browsers that refuse the mouse', async ({ page }) => {
  await openGame(page);
  const body = page.locator('body');
  // No browser here refuses on request, so the refusals are simulated: first raw mouse input is
  // unsupported AND the plain request comes too soon after Esc, then only raw input is unsupported.
  await page.evaluate(() => {
    const canvas = document.querySelector('canvas')!;
    const real = canvas.requestPointerLock.bind(canvas);
    let refuseAll = true;
    canvas.requestPointerLock = (options) => {
      if (options || refuseAll) return Promise.reject(new DOMException('no', 'NotSupportedError'));
      return real();
    };
    Object.assign(window, { allowPlainLock: () => (refuseAll = false) });
  });
  await page.mouse.click(480, 270);
  await expect(page.locator('#overlay')).toContainText(/click again/i);
  await expect(body).toHaveAttribute('data-state', 'ready');
  await page.evaluate(() => (window as unknown as { allowPlainLock(): void }).allowPlainLock());
  await page.mouse.click(480, 270);
  await expect(body).toHaveAttribute('data-state', 'playing');
  expect((await snapshot(page)).errors).toEqual([]);
});

test('plays in browsers with the older way of capturing the mouse', async ({ page }) => {
  await openGame(page);
  // Older Safari: no raw input, no promise; success and failure are reported by event only.
  await page.evaluate(() => {
    const canvas = document.querySelector('canvas')!;
    const real = canvas.requestPointerLock.bind(canvas);
    let refuse = true;
    canvas.requestPointerLock = (() => {
      if (refuse) setTimeout(() => document.dispatchEvent(new Event('pointerlockerror')), 0);
      else void real();
      refuse = false;
    }) as unknown as typeof canvas.requestPointerLock;
  });
  const body = page.locator('body');
  await page.mouse.click(480, 270);
  await expect(page.locator('#overlay')).toContainText(/click again/i);
  await expect(body).toHaveAttribute('data-state', 'ready');
  await page.mouse.click(480, 270);
  await expect(body).toHaveAttribute('data-state', 'playing');
  await page.evaluate(() => document.exitPointerLock());
  await expect(body).toHaveAttribute('data-state', 'paused');
  expect((await snapshot(page)).errors).toEqual([]);
});

test('leaving full screen pauses the game', async ({ page }) => {
  const errors = watchErrors(page);
  await openGame(page);
  const body = page.locator('body');
  const isFull = () => page.evaluate(() => document.fullscreenElement !== null);
  await page.getByRole('button', { name: 'Fullscreen' }).click();
  await expect.poll(isFull).toBe(true);
  await expect(page.getByRole('button', { name: 'Leave fullscreen' })).toBeVisible();
  await expect(body).toHaveAttribute('data-state', 'ready'); // the button beside does not start the game
  await page.locator('.start').click();
  await expect(body).toHaveAttribute('data-state', 'playing');
  await page.evaluate(() => document.exitFullscreen());
  await expect(body).toHaveAttribute('data-state', 'paused');
  expect(await page.evaluate(() => document.pointerLockElement)).toBeNull();
  await expect(page.getByRole('button', { name: 'Fullscreen', exact: true })).toBeVisible();
  await page.locator('.start').click();
  await expect(body).toHaveAttribute('data-state', 'playing');
  expect(errors).toEqual([]);
});

test('the test hook refuses names it does not know', async ({ page }) => {
  await openGame(page);
  const messages = await page.evaluate(() => {
    const fps = window.__fps!;
    const attempt = (run: () => void) => {
      try {
        run();
        return 'accepted';
      } catch (error) {
        return (error as Error).message;
      }
    };
    return [
      attempt(() => fps.setInput('shoot' as 'fire', true)),
      attempt(() => fps.setPose('toString')),
      attempt(() => fps.setSettings({ sensitivty: 1 } as object)),
      attempt(() => fps.setQuality('ultra' as 'high')),
      attempt(() => fps.setInput('fire', false)),
    ];
  });
  expect(messages[0]).toMatch(/unknown action "shoot"; known: forward, .*fire/);
  expect(messages[1]).toMatch(/unknown pose "toString"; known: .*spawn/);
  expect(messages[2]).toMatch(/unknown setting "sensitivty"; known: .*sensitivity/);
  expect(messages[3]).toMatch(/unknown quality "ultra"; known: low, medium, high/);
  expect(messages[4]).toBe('accepted');
});

test('survives losing the graphics context', async ({ page }) => {
  await openGame(page);
  const body = page.locator('body');
  await page.evaluate(() => {
    window.__fps!.play();
    window.__fps!.render();
    const gl = document.querySelector('canvas')!.getContext('webgl2')!;
    const extension = gl.getExtension('WEBGL_lose_context')!;
    Object.assign(window, { restoreGraphics: () => extension.restoreContext() });
    extension.loseContext();
  });
  await expect(body).toHaveAttribute('data-state', 'paused');
  await expect(page.locator('#boot')).toBeVisible();
  await page.evaluate(() => (window as unknown as { restoreGraphics(): void }).restoreGraphics());
  await expect(page.locator('#boot')).toBeHidden();
  await page.evaluate(() => {
    window.__fps!.play();
    window.__fps!.render();
  });
  expect(await canvasColours(page)).toBeGreaterThan(20);
  expect((await snapshot(page)).errors).toEqual([]);
});

test('quality key, debug key and window size', async ({ page }) => {
  await openGame(page);
  expect((await snapshot(page)).settings).toMatchObject({ quality: 'low', showDebug: false });
  await page.keyboard.press('KeyG');
  await page.keyboard.press('Backquote');
  // Downwards, and from the lowest level back to the highest.
  expect((await snapshot(page)).settings).toMatchObject({ quality: 'high', showDebug: true });
  await page.keyboard.press('F3');
  expect((await snapshot(page)).settings.showDebug).toBe(false);

  await page.setViewportSize({ width: 800, height: 600 });
  await expect.poll(async () => (await snapshot(page)).render.width).toBe(800);
  await page.evaluate(() => window.__fps!.render());
  const after = await snapshot(page);
  expect(after.render.height).toBe(600);
  expect(after.errors).toEqual([]);
  // The picture must not be stretched: one pixel right and one pixel down cover the same angle.
  const aspect = await page.evaluate(() => window.__fps!.ext.shell!.cameraAspects!());
  expect(aspect).toEqual([800 / 600, 800 / 600]);
});

test('works without any asset files', async ({ page }) => {
  const errors = watchErrors(page);
  await openGame(page, 'quality=low&noassets=1');
  await page.evaluate(() => {
    window.__fps!.render();
    window.__fps!.step(10);
  });
  const after = await snapshot(page);
  expect(after.levelSource).toBe('builtin');
  expect(after.errors).toEqual([]);
  expect(errors).toEqual([]);
});

test('the normal page runs its own loop', async ({ page }) => {
  await page.setViewportSize(SMALL);
  const errors = watchErrors(page);
  await page.goto('');
  const body = page.locator('body');
  await expect(body).toHaveAttribute('data-state', 'ready', { timeout: 60_000 });
  await expect(page.locator('#boot')).toBeHidden();
  await expect(page.locator('#overlay')).toContainText(/click to play/i);
  // On a first visit the level fits the graphics chip.
  const software = await page.evaluate(() => {
    const gl = document.createElement('canvas').getContext('webgl2')!;
    const info = gl.getExtension('WEBGL_debug_renderer_info')!;
    return /swiftshader|llvmpipe/i.test(gl.getParameter(info.UNMASKED_RENDERER_WEBGL) as string);
  });
  const level = page.getByRole('button', { name: software ? 'Low' : 'Medium' });
  await expect(level).toHaveAttribute('aria-pressed', 'true');
  const frame = async () => Number(await body.getAttribute('data-frame'));
  const first = await frame();
  await expect.poll(frame, { timeout: 60_000 }).toBeGreaterThan(first + 1);
  expect(await page.evaluate(() => typeof window.__fps)).toBe('undefined');
  expect(errors).toEqual([]);
});
