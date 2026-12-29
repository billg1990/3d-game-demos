/**
 * The HUD and the panels. Weapon and target events are sent by the tests themselves
 * (`ext.ui.emit`), so nothing here depends on the weapon system.
 */
import { expect, type Page, test } from '@playwright/test';
import type { GameEvents, WeaponState } from '../../src/core/contracts';
import { expectAnnouncedChanges, openGame, snapshot, watchErrors, watchLevels } from './helpers';

test.use({ viewport: { width: 640, height: 360 } });

interface UiTexts {
  ammo: string;
  capacity: string;
  mode: string;
  rifle: string;
  prompt: string;
  notice: string;
  hints: string;
  debug: string;
  title: string;
  button: string;
  hint: string;
}

/** The test extension of the UI system, seen from inside the page. */
interface UiExtension {
  emit<K extends keyof GameEvents>(name: K, payload: GameEvents[K]): void;
  texts(): UiTexts;
  crosshairGapPx(): number;
  hitMarkerVisible(): boolean;
  reloadBar(): number[] | null;
  setWeapon(patch: Partial<WeaponState>): void;
}

declare global {
  interface Window {
    ui: UiExtension;
  }
}

async function open(page: Page, params = 'quality=low'): Promise<void> {
  await openGame(page, params);
  await page.evaluate(() => {
    window.ui = window.__fps!.ext.ui as unknown as UiExtension;
  });
}

const texts = (page: Page) => page.evaluate(() => window.ui.texts());

test('the start panel explains the game and does not start by accident', async ({ page }) => {
  const errors = watchErrors(page);
  await open(page);
  const start = page.getByRole('button', { name: 'Click to play' });
  await expect(start).toBeFocused();
  const overlay = page.locator('#overlay');
  await expect(overlay).toContainText('Forest FPS');
  await expect(overlay).toContainText('built entirely by AI agents');
  await expect(overlay).toContainText('Sounds are synthesized in code');
  for (const key of ['W A S D', 'Space', 'Left button', 'Right button', 'R', 'Esc']) {
    await expect(page.locator('.controls th', { hasText: key }).first()).toBeVisible();
  }
  await expect(page.locator('.settings input').first()).toBeHidden(); // settings are for the pause panel

  await page.getByRole('button', { name: 'Medium' }).click();
  await page.locator('.controls h2').click();
  expect(await snapshot(page)).toMatchObject({ state: 'ready', settings: { quality: 'medium' } });
  await expect(page.getByRole('button', { name: 'Medium' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('.settings')).toContainText('Reload the page to change antialiasing');
  await page.getByRole('button', { name: 'Low' }).click();
  await expect(page.getByText('Reload the page to change antialiasing').first()).toBeHidden();

  // The keyboard is enough to start.
  await start.focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('body')).toHaveAttribute('data-state', 'playing');
  expect(errors).toEqual([]);
});

test('ammunition, fire mode, reload bar and hit marker follow the events', async ({ page }) => {
  await open(page);
  const meta = await page.evaluate(
    async () => (await (await fetch('assets/weapons/rifle.meta.json')).json()) as Record<string, unknown>,
  );
  await page.evaluate(() => window.__fps!.play());
  await expect(page.locator('.crosshair')).toBeAttached();
  const start = await texts(page);
  expect(start).toMatchObject({
    ammo: String(meta.magazineCapacity),
    capacity: `/ ${String(meta.magazineCapacity)}`,
    rifle: meta.name,
    mode: 'AUTO',
    prompt: '',
    title: '',
  });

  const ammoLook = (ammo: number) =>
    page.evaluate((rounds) => {
      window.ui.setWeapon({ ammo: rounds });
      const { ammo: text, prompt } = window.ui.texts();
      return { text, prompt, low: document.querySelector('.ammo')!.classList.contains('low') };
    }, ammo);
  expect(await ammoLook(23)).toEqual({ text: '23', prompt: '', low: false });
  expect(await ammoLook(4)).toEqual({ text: '4', prompt: '', low: true });
  expect(await ammoLook(0)).toEqual({ text: '0', prompt: 'R - reload', low: true });

  const bars = await page.evaluate(() => {
    const seen: Array<number[] | null> = [window.ui.reloadBar()];
    for (const stage of ['start', 'mag_out', 'mag_in', 'charge', 'ready'] as const) {
      window.ui.emit('weapon:reload', { stage, ammo: 0 });
      seen.push(window.ui.reloadBar()!.map(Math.floor));
    }
    const prompt = window.ui.texts().prompt; // the bar takes its place
    window.__fps!.step(30);
    seen.push(window.ui.reloadBar());
    return { seen, prompt };
  });
  expect(bars.seen).toEqual([
    null,
    [0, 0, 0, 0],
    [1, 0, 0, 0],
    [1, 1, 0, 0],
    [1, 1, 1, 0],
    [1, 1, 1, 1],
    null,
  ]);
  expect(bars.prompt).toBe('');

  const hit = await page.evaluate(() => {
    const opacity = () => Number(getComputedStyle(document.querySelector('.hit-marker')!).opacity);
    const seen = [window.ui.hitMarkerVisible(), opacity()];
    window.ui.emit('target:hit', { id: 'target_0', kind: 'gong', point: { x: 0, y: 1, z: 0 }, energy: 1 });
    seen.push(window.ui.hitMarkerVisible(), opacity());
    window.__fps!.step(30);
    seen.push(window.ui.hitMarkerVisible(), opacity());
    window.ui.emit('weapon:firemode', { automatic: false });
    return { seen, mode: window.ui.texts().mode };
  });
  expect(hit.seen).toEqual([false, 0, true, 1, false, 0]);
  expect(hit.mode).toBe('SEMI');
});

test('the crosshair shows the accuracy', async ({ page }) => {
  await open(page);
  const gaps = await page.evaluate(() => {
    const fps = window.__fps!;
    fps.play();
    fps.step(30);
    const rest = window.ui.crosshairGapPx();
    fps.setInput('forward', true);
    fps.step(45);
    const walking = window.ui.crosshairGapPx();
    fps.setInput('sprint', true);
    fps.step(60);
    const sprinting = window.ui.crosshairGapPx();
    fps.setInput('jump', true);
    fps.step(20);
    return {
      rest,
      walking,
      sprinting,
      air: window.ui.crosshairGapPx(),
      grounded: fps.snapshot().player.grounded,
    };
  });
  expect(gaps.grounded).toBe(false);
  expect(gaps.walking).toBeGreaterThan(gaps.rest);
  expect(gaps.sprinting).toBeGreaterThan(gaps.walking);
  expect(gaps.air).toBeGreaterThan(gaps.sprinting + 2);
});

test('hints and notices come and go with game time', async ({ page }) => {
  await open(page);
  const seen = await page.evaluate(() => {
    const fps = window.__fps!;
    const hints = () => window.ui.texts().hints !== '';
    const list: boolean[] = [];
    fps.step(11 * 60);
    list.push(hints());
    fps.step(2 * 60);
    list.push(hints());
    fps.pause();
    fps.step(60);
    list.push(hints());
    fps.step(4 * 60);
    list.push(hints());

    fps.setQuality('medium');
    const notices = [window.ui.texts().notice];
    fps.step(155);
    notices.push(window.ui.texts().notice);
    fps.setQuality('low');
    fps.setSettings({ muted: true });
    notices.push(window.ui.texts().notice);
    fps.step(155);
    notices.push(window.ui.texts().notice);
    fps.step(155);
    notices.push(window.ui.texts().notice);
    return { list, notices };
  });
  expect(seen.list).toEqual([true, false, true, false]);
  expect(seen.notices).toEqual([
    'Graphics: medium',
    'Reload the page to change antialiasing',
    'Graphics: low', // back to the antialiasing the page started with: that notice is withdrawn
    'Sound off',
    '',
  ]);
});

test('the pause panel changes settings without resuming', async ({ page }) => {
  await open(page);
  await page.evaluate(() => {
    window.__fps!.play();
    window.__fps!.pause();
  });
  const panel = page.locator('.panel');
  await expect(panel).toContainText('Paused');
  expect(await texts(page)).toMatchObject({ title: 'Paused', button: 'Resume' });
  const before = (await snapshot(page)).settings;

  // Dragging the slider and letting go outside the card must not count as a click beside it.
  const slider = (await page.locator('input[name=sensitivity]').boundingBox())!;
  const y = slider.y + slider.height / 2;
  await page.mouse.move(slider.x + slider.width * 0.3, y);
  await page.mouse.down();
  await page.mouse.move(slider.x + slider.width * 0.8, y, { steps: 3 });
  await page.mouse.move(320, 330, { steps: 3 });
  await page.mouse.up();
  await page.locator('input[name=fovDeg]').fill('90');
  await page.locator('input[name=volume]').fill('0.3');
  for (const name of ['muted', 'invertY', 'headBob']) await page.locator(`input[name=${name}]`).click();

  const after = await snapshot(page);
  expect(after.state).toBe('paused');
  expect(after.settings.sensitivity).not.toBe(before.sensitivity);
  expect(after.settings).toMatchObject({
    fovDeg: 90,
    volume: 0.3,
    muted: true,
    invertY: true,
    headBob: false,
  });
  await expect(page.locator('.settings')).toContainText('30 %');

  // The dimmed background resumes.
  await page.mouse.click(320, 340);
  await expect(page.locator('body')).toHaveAttribute('data-state', 'playing');
  expect((await snapshot(page)).errors).toEqual([]);
});

test('sound and graphics keys work on the panels', async ({ page }) => {
  await open(page);
  const pressed = (name: string) =>
    expect(page.getByRole('button', { name })).toHaveAttribute('aria-pressed', 'true');
  await page.keyboard.press('KeyG');
  await pressed('High');
  await page.keyboard.press('KeyM');
  expect(await snapshot(page)).toMatchObject({ state: 'ready', settings: { quality: 'high', muted: true } });

  await page.evaluate(() => {
    window.__fps!.play();
    window.__fps!.pause();
  });
  const mute = page.locator('input[name=muted]');
  await expect(mute).toBeChecked();
  await page.keyboard.press('KeyM');
  await expect(mute).not.toBeChecked();
  await page.keyboard.press('KeyG');
  await pressed('Medium');
  expect(await snapshot(page)).toMatchObject({
    state: 'paused',
    settings: { quality: 'medium', muted: false },
  });
});

test('a new graphics level is announced before the picture stands still', async ({ page }) => {
  test.slow(); // real frames, and every level builds its shaders
  await page.setViewportSize({ width: 480, height: 270 });
  const errors = watchErrors(page);
  const levels = await watchLevels(page);
  await open(page, 'quality=low&loop=1');
  const settled = (quality: string) =>
    expect
      .poll(async () => (await levels()).at(-1), { timeout: 120_000 })
      .toMatchObject({ quality, notice: '' });
  await settled('low');
  // The key while playing, then a button on the pause panel.
  await page.evaluate(() => window.__fps!.play());
  await page.keyboard.press('KeyG');
  await settled('high');
  await page.evaluate(() => window.__fps!.pause());
  await page.getByRole('button', { name: 'Medium' }).click();
  await settled('medium');
  expectAnnouncedChanges(await levels(), ['low', 'high', 'medium']);
  expect((await snapshot(page)).errors).toEqual([]);
  expect(errors).toEqual([]);
});

test('the panels offer the benchmark and keep the other parameters', async ({ page }) => {
  await open(page, 'quality=low&seed=7');
  const link = page.getByRole('link', { name: 'Benchmark' });
  await expect(link).toBeVisible();
  const query = async () => new URL((await link.getAttribute('href'))!).searchParams.toString();
  expect(await query()).toBe('test=1&quality=low&seed=7&bench=1');
  await page.evaluate(() => {
    window.__fps!.play();
    window.__fps!.pause();
  });
  await expect(link).toBeVisible();
});

test('missing art is announced', async ({ page }) => {
  await open(page, 'quality=low&noassets=1&debug=1');
  const lines = [
    'Forest art missing: a generated forest is shown',
    'Rifle art missing: a box rifle is shown',
  ];
  for (const line of lines) await expect(page.locator('.settings')).toContainText(line);
  await page.evaluate(() => {
    window.__fps!.play();
    window.__fps!.ext.ui!.refreshDebug!();
  });
  const { debug } = await texts(page);
  for (const line of lines) expect(debug).toContain(line);
});

test('a slow computer gets one hint', async ({ page }) => {
  await open(page, 'quality=high');
  const seen = await page.evaluate(() => {
    const fps = window.__fps!;
    const { feedFrameTimes: feed } = fps.ext.shell as unknown as {
      feedFrameTimes(seconds: number, count: number): void;
    };
    const notice = () => window.ui.texts().notice;
    fps.play();
    feed(1 / 60, 1200);
    const list = [notice()];
    feed(1 / 20, 120);
    list.push(notice());
    fps.step(9 * 60);
    list.push(notice());
    feed(1 / 20, 400);
    list.push(notice());
    return list;
  });
  expect(seen).toEqual(['', 'Running slowly? Press G for lower graphics.', '', '']);
});

test('the debug overlay shows numbers', async ({ page }) => {
  await open(page, 'quality=low&debug=1');
  await page.evaluate(() => {
    window.__fps!.play();
    window.__fps!.render();
    window.__fps!.render(); // the numbers are those of the frame before
  });
  const { debug } = await texts(page);
  expect(debug).toMatch(/[1-9]\d* draw calls {3}[1-9][\d,]* triangles/);
  expect(debug).toMatch(/640 x 360 pixels \(ratio 1\)/);
  expect(debug).toMatch(/player: position /);
});

test('camera effects build up with movement, stay out of shared state and can be switched off', async ({
  page,
}) => {
  await open(page);
  const result = await page.evaluate(() => {
    const fps = window.__fps!;
    type Feel = Record<'eye' | 'right' | 'up' | 'pitch' | 'roll' | 'fov', number>;
    const player = fps.ext.player as unknown as { feel(): Feel; effects(on: boolean): void };
    const size = () => {
      const { right, up, pitch, roll, fov } = player.feel();
      return Math.abs(right) + Math.abs(up) + Math.abs(pitch) + Math.abs(roll) + Math.abs(fov);
    };
    const eyeError = () => {
      const { camera, player: body } = fps.snapshot();
      return Math.hypot(
        camera.x - body.position.x,
        camera.y - body.position.y - body.eyeHeight,
        camera.z - body.position.z,
      );
    };
    fps.play();
    fps.render();
    const atStart = { size: size(), error: eyeError() };
    fps.setInput('forward', true);
    fps.setInput('right', true);
    fps.setInput('sprint', true);
    fps.step(50);
    fps.render();
    const moving = { size: size(), error: eyeError() };
    player.effects(false);
    fps.render();
    const off = eyeError();
    fps.setPose('spawn');
    return { atStart, moving, off, afterPose: size() };
  });
  expect(result.atStart.size).toBe(0);
  expect(result.atStart.error).toBeCloseTo(0, 9);
  expect(result.moving.size).toBeGreaterThan(0.1);
  expect(result.moving.error).toBeGreaterThan(0.001);
  expect(result.moving.error).toBeLessThan(0.05);
  expect(result.off).toBeCloseTo(0, 9);
  expect(result.afterPose).toBe(0);
});

test('nothing overlaps or leaves the page at any window size', async ({ page }) => {
  await open(page, 'quality=low&debug=1');
  /** Every pair of these must stay apart; every one must lie inside the page. */
  const collisions = (selectors: string[]) =>
    page.evaluate((list) => {
      const problems: string[] = [];
      const boxes = list.map((selector) => {
        const element = document.querySelector(selector)!;
        const box = element.getBoundingClientRect();
        if (box.width === 0 || box.height === 0) problems.push(`${selector} is not visible`);
        if (box.left < 0 || box.top < 0 || box.right > innerWidth || box.bottom > innerHeight) {
          problems.push(`${selector} leaves the page`);
        }
        // The shade behind .ammo and .hints is wider than their text on purpose.
        const shaded = element.matches('.ammo, .hints');
        if (!shaded && element.scrollWidth > element.clientWidth + 1) {
          problems.push(`${selector} is cut off`);
        }
        return { selector, box };
      });
      boxes.forEach((a, i) => {
        for (const b of boxes.slice(i + 1)) {
          const apart =
            a.box.right <= b.box.left ||
            b.box.right <= a.box.left ||
            a.box.bottom <= b.box.top ||
            b.box.bottom <= a.box.top;
          if (!apart) problems.push(`${a.selector} overlaps ${b.selector}`);
        }
      });
      return problems;
    }, selectors);

  for (const [width, height] of [
    [640, 360],
    [1280, 720],
    [1728, 1117],
  ] as const) {
    await page.setViewportSize({ width, height });
    const at = `${width}x${height}`;
    await page.evaluate(() => window.__fps!.ext.ui!.refreshDebug!());
    const panel = ['.settings', '.heading h1', '.start', '.middle .hint', '.extras', '.controls', '.debug'];
    expect(await collisions(panel), `panel at ${at}`).toEqual([]);
    const button = await page.locator('.start').boundingBox();
    expect(Math.abs(button!.y + button!.height / 2 - height / 2), `button at ${at}`).toBeLessThan(2);

    await page.evaluate(() => {
      window.__fps!.play();
      window.ui.setWeapon({ ammo: 0 });
      window.__fps!.setSettings({ muted: !window.__fps!.snapshot().settings.muted });
      window.ui.texts();
      window.__fps!.ext.ui!.refreshDebug!();
    });
    expect(await collisions(['.ammo', '.notice', '.debug']), `HUD at ${at}`).toEqual([]);
    expect(await collisions(['.ammo', '.notice', '.hints']), `hints at ${at}`).toEqual([]);
    await page.evaluate(() => {
      window.__fps!.pause();
      window.__fps!.ext.ui!.refreshDebug!();
    });
    expect(await collisions(panel), `pause panel at ${at}`).toEqual([]);
  }
});
