/**
 * The sound system in a real browser: starts with play, plays a voice per event, cleans up after
 * itself, follows volume, mute and pause. Nothing is drawn. The audio clock runs in real time, so
 * these tests wait for short sounds to end; they never wait a fixed time.
 */
import { expect, type Page, test } from '@playwright/test';
import type { AudioStats } from '../../src/audio/engine';
import type { SoundMeasurement } from '../../src/audio/measure';
import type { GameEvents } from '../../src/core/contracts';
import { openGame, watchErrors } from './helpers';

test.use({ viewport: { width: 640, height: 360 } });

interface AudioExtension {
  emit(name: string, payload: unknown): void;
  stats(): AudioStats;
  peak(): number;
  renderOffline(name: string, params?: object): Promise<SoundMeasurement>;
}

const call = <T>(page: Page, method: keyof AudioExtension, ...args: unknown[]) =>
  page.evaluate(
    ({ method, args }) => {
      const audio = window.__fps!.ext.audio as unknown as Record<string, (...args: unknown[]) => unknown>;
      return audio[method]!(...args);
    },
    { method, args },
  ) as Promise<T>;

const stats = (page: Page) => call<AudioStats>(page, 'stats');
const emit = <K extends keyof GameEvents>(page: Page, name: K, payload: GameEvents[K]) =>
  call<void>(page, 'emit', name, payload);

async function startPlaying(page: Page): Promise<void> {
  await openGame(page);
  await page.evaluate(() => window.__fps!.play());
  await expect.poll(async () => (await stats(page)).context).toBe('running');
}

const silence = (page: Page) => expect.poll(async () => (await stats(page)).voicesTotal, { timeout: 20_000 });

test('sound starts with play, and test mode is mute', async ({ page }) => {
  const errors = watchErrors(page);
  await openGame(page);
  expect(await stats(page)).toMatchObject({ context: 'none', nodesCreated: 0 });
  // Events before the first start are ignored, not queued.
  await emit(page, 'weapon:dryfire', {});
  await page.evaluate(() => window.__fps!.play());
  await expect.poll(async () => (await stats(page)).context).toBe('running');
  await expect.poll(async () => (await stats(page)).fadeGain).toBeCloseTo(1);
  const now = await stats(page);
  // The rifle may add its own 'draw' here; the early click must not be among the sounds.
  expect(now.started['ui.start']).toBe(1);
  expect(now.started.dryfire).toBeUndefined();
  expect(now.volumeGain).toBeCloseTo(0.64, 2);
  expect(now.masterGain).toBe(0);
  // Something real happens in front of the muted output.
  await emit(page, 'weapon:dryfire', {});
  await expect.poll(() => call<number>(page, 'peak')).toBeGreaterThan(0.02);
  expect(errors).toEqual([]);
});

test('every event starts its sound and every sound ends', async ({ page }) => {
  const errors = watchErrors(page);
  await startPlaying(page);
  const point = { x: 5, y: 1, z: -20 };
  const shot = (surface: 'wood' | 'rock' | 'dirt' | 'water' | 'foliage'): GameEvents['weapon:shot'] => ({
    origin: point,
    direction: { x: 0, y: 0, z: -1 },
    hit: { distance: 20, point, normal: point, surface, kind: 'collider', colliderIndex: 0 },
    targetId: null,
    ammo: 10,
  });
  const cases: Array<[keyof GameEvents, unknown, string]> = [
    ['weapon:shot', shot('wood'), 'impact.wood'],
    ['weapon:shot', shot('rock'), 'impact.rock'],
    ['weapon:shot', shot('dirt'), 'impact.dirt'],
    ['weapon:shot', shot('water'), 'impact.water'],
    ['weapon:shot', shot('foliage'), 'impact.foliage'],
    ['weapon:dryfire', {}, 'dryfire'],
    ['weapon:reload', { stage: 'start', ammo: 0 }, 'reload.start'],
    ['weapon:reload', { stage: 'mag_out', ammo: 0 }, 'reload.mag_out'],
    ['weapon:reload', { stage: 'mag_in', ammo: 30 }, 'reload.mag_in'],
    ['weapon:reload', { stage: 'charge', ammo: 30 }, 'reload.charge'],
    ['weapon:reload', { stage: 'ready', ammo: 30 }, 'reload.ready'],
    ['weapon:cue', { clip: 'reload', name: 'mag_touch' }, 'reload.mag_touch'],
    ['weapon:reload', { stage: 'mag_in', ammo: 30, cues: ['mag_touch'] }, 'reload.seat'],
    ['weapon:cue', { clip: 'reload', name: 'handle_pull' }, 'reload.handle_pull'],
    ['weapon:cue', { clip: 'reload', name: 'handle_back' }, 'reload.handle_back'],
    ['weapon:reload', { stage: 'charge', ammo: 30, cues: ['bolt_home'] }, 'reload.release'],
    ['weapon:cue', { clip: 'inspect', name: 'bolt_home' }, 'reload.bolt_home'],
    ['weapon:cue', { clip: 'inspect', name: 'selector' }, 'selector'],
    ['weapon:cue', { clip: 'draw', name: 'shoulder' }, 'draw.shoulder'],
    ['weapon:magazine', { point, surface: 'grass' }, 'magazine.drop'],
    ['weapon:magazine', { point, surface: 'water' }, 'magazine.water'],
    ['weapon:draw', {}, 'draw'],
    ['weapon:firemode', { automatic: false }, 'firemode'],
    ['weapon:casing', { point, surface: 'rock' }, 'casing.hard'],
    ['weapon:casing', { point, surface: 'grass' }, 'casing.soft'],
    ['weapon:casing', { point, surface: 'water' }, 'casing.water'],
    ['target:hit', { id: 'test_a', kind: 'gong', point, energy: 1 }, 'target.gong'],
    ['target:hit', { id: 'test_b', kind: 'plate', point, energy: 1 }, 'target.plate_fall'],
    ['target:hit', { id: 'test_c', kind: 'spinner', point, energy: 1 }, 'target.spinner'],
    ['player:footstep', { surface: 'grass', wading: false, foot: 0 }, 'step.grass'],
    ['player:footstep', { surface: 'grass', wading: true, foot: 1 }, 'step.wade'],
    ['player:jump', {}, 'jump'],
    ['player:land', { speed: 6 }, 'land'],
    ['player:land', { speed: 6, surface: 'wood' }, 'step.wood'],
    ['player:land', { speed: 6, surface: 'rock' }, 'step.rock'],
  ];
  for (const [name, payload, sound] of cases) {
    const { before, after } = await page.evaluate(
      ({ name, payload, sound }) => {
        const audio = window.__fps!.ext.audio as unknown as AudioExtension;
        const before = audio.stats().started[sound] ?? 0;
        audio.emit(name, payload);
        return { before, after: audio.stats() };
      },
      { name, payload, sound },
    );
    expect(after.started[sound], `${name} -> ${sound}`).toBeGreaterThan(before);
    expect(after.voicesTotal).toBeGreaterThan(0);
  }
  await silence(page).toBe(0);
  const end = await stats(page);
  expect(end.nodesEnded).toBe(end.nodesCreated);
  expect(errors).toEqual([]);
});

test('200 shots leave nothing behind', async ({ page }) => {
  await startPlaying(page);
  const busy = await page.evaluate(() => {
    const audio = window.__fps!.ext.audio as unknown as AudioExtension;
    const shot = { origin: {}, direction: {}, hit: null, targetId: null, ammo: 1 };
    for (let i = 0; i < 200; i++) audio.emit('weapon:shot', shot);
    return audio.stats();
  });
  expect(busy.started.shot).toBe(200);
  expect(busy.voices.shot).toBeLessThanOrEqual(6);
  expect(busy.voicesStolen).toBeGreaterThanOrEqual(194);
  await silence(page).toBe(0);
  // Stolen voices leave the count at once; their nodes follow when their sources have stopped.
  await expect
    .poll(async () => {
      const { nodesCreated, nodesEnded } = await stats(page);
      return nodesCreated - nodesEnded;
    })
    .toBe(0);
});

test('muted on the start panel, the game starts silent; unmuting works at once', async ({ page }) => {
  await openGame(page);
  await page.keyboard.press('KeyM'); // before the first sound: there is no audio context yet
  expect((await page.evaluate(() => window.__fps!.snapshot())).settings.muted).toBe(true);
  await page.evaluate(() => window.__fps!.play());
  await expect.poll(async () => (await stats(page)).context).toBe('running');
  expect((await stats(page)).volumeGain).toBe(0);
  await page.evaluate(() => window.__fps!.setSettings({ muted: false }));
  await expect.poll(async () => (await stats(page)).volumeGain).toBeCloseTo(0.64, 2);
});

test('volume, mute and pause', async ({ page }) => {
  await startPlaying(page);
  const volumeGain = () => expect.poll(async () => (await stats(page)).volumeGain);
  await page.evaluate(() => window.__fps!.setSettings({ volume: 0.5 }));
  await volumeGain().toBeCloseTo(0.25, 2);
  // M mutes and unmutes, and leaves the volume setting alone.
  const pressMute = () =>
    page.evaluate(() => {
      window.__fps!.setInput('toggleMute', true);
      window.__fps!.step(2);
      window.__fps!.setInput('toggleMute', false);
      return window.__fps!.snapshot().settings;
    });
  expect(await pressMute()).toMatchObject({ muted: true, volume: 0.5 });
  await volumeGain().toBeLessThan(0.001);
  expect(await pressMute()).toMatchObject({ muted: false, volume: 0.5 });
  await volumeGain().toBeCloseTo(0.25, 2);

  await page.evaluate(() => window.__fps!.pause());
  await expect.poll(async () => (await stats(page)).context).toBe('suspended');
  expect((await stats(page)).fadeGain).toBeLessThan(0.01);
  await page.evaluate(() => window.__fps!.play());
  await expect.poll(async () => (await stats(page)).fadeGain).toBeCloseTo(1);
  expect((await stats(page)).context).toBe('running');

  // A quick pause and resume must not end up suspended.
  await page.evaluate(() => {
    window.__fps!.pause();
    window.__fps!.play();
  });
  await expect.poll(async () => (await stats(page)).fadeGain).toBeCloseTo(1);
  expect((await stats(page)).context).toBe('running');
});

test('rendered offline, the shot is loud, does not clip and ends in silence', async ({ page }) => {
  await openGame(page);
  const shot = await call<SoundMeasurement>(page, 'renderOffline', 'shot');
  expect(shot.peakDb).toBeLessThan(-1);
  expect(shot.peakDb).toBeGreaterThan(-12);
  expect(shot.loudestAt).toBeLessThan(0.1);
  expect(Math.abs(shot.offset)).toBeLessThan(0.002);
  expect(shot.endsSilent).toBe(true);
  const step = await call<SoundMeasurement>(page, 'renderOffline', 'step.grass', { intensity: 0.7 });
  expect(shot.loudDb - step.loudDb).toBeGreaterThan(12);
});
