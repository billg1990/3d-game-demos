/**
 * The rifle in the real page: shooting, reloading, aiming and the targets, driven step by step.
 * Drawing is slow in a software renderer, so frames are drawn only where the picture matters.
 */
import { expect, type Page, test } from '@playwright/test';
import type { RayHit, SurfaceKind, TestSnapshot, Vec3Like } from '../../src/core/contracts';
import type { TargetKind } from '../../src/sim';
import { openGame, snapshot, watchErrors } from './helpers';

interface LogEntry {
  type: string;
  time: number;
  ammo?: number;
  surface?: string | null;
  target?: string;
  clip?: string;
  name?: string;
}

/** The part of `src/weapon/testApi.ts` that is used here. */
interface WeaponApi {
  state(): {
    source: string;
    phase: string;
    ammo: number;
    clip: string;
    time: number;
    aim: number;
    fovScale: number;
    automatic: boolean;
    manifest: {
      magazineCapacity: number;
      roundsPerMinute: number;
      reloadEvents: { magOut: number; magIn: number; charge: number; ready: number };
      drawReady: number;
      cues: Record<string, Array<{ name: string; time: number }>>;
    };
  };
  aimAt(goal: string | Vec3Like): { distance: number };
  probe(): RayHit | null;
  findSurface(surface: SurfaceKind, minDistance?: number, minPitch?: number): RayHit | null;
  targets(): Array<{
    id: string;
    kind: TargetKind;
    position: Vec3Like;
    yaw: number;
    scale: number;
    centre: Vec3Like;
    angle: number;
    hits: number;
  }>;
  counts(): {
    marks: number;
    marksOnTargets: number[];
    particles: number;
    casings: number;
    magazines: number | null;
  };
  nodeOffset(name: string): number | null;
  muzzleScreen(): { x: number; y: number; depth: number } | null;
  dotScreen(): { x: number; y: number; visible: boolean } | null;
  log(): LogEntry[];
  programs(): number;
}
declare global {
  interface Window {
    rifle?: WeaponApi;
  }
}

const STEP = 1 / 60;
const SIZE = { width: 640, height: 360 };

test.use({ viewport: SIZE });

/** Opens the game, starts to play and waits (in simulated time) until the rifle is up. */
async function start(page: Page, params = 'quality=low'): Promise<void> {
  await openGame(page, params);
  await page.evaluate(() => {
    const fps = window.__fps!;
    window.rifle = fps.ext.weapon as unknown as WeaponApi;
    fps.play();
    fps.step(60);
    window.rifle.log();
  });
}

/** Lets go of everything after `steps` steps with the given keys down. */
async function hold(page: Page, actions: string[], steps: number): Promise<void> {
  await page.evaluate(
    ([keys, count]) => {
      const fps = window.__fps!;
      const press = (down: boolean) => {
        for (const key of keys) fps.setInput(key as Parameters<typeof fps.setInput>[0], down);
      };
      press(true);
      fps.step(count);
      press(false);
    },
    [actions, steps] as const,
  );
}

const step = (page: Page, steps: number) => page.evaluate((n) => window.__fps!.step(n), steps);
const state = (page: Page) => page.evaluate(() => window.rifle!.state());
const log = (page: Page) => page.evaluate(() => window.rifle!.log());
/** Without the casings, which land when they land, and the cues, which have a test of their own. */
const main = (events: LogEntry[]) => events.filter(({ type }) => !/^(casing|magazine|cue)$/.test(type));
const problems = (page: Page) => page.evaluate(() => window.__fps!.problems().errors);

for (const params of ['quality=low', 'quality=low&noassets=1']) {
  test(`shooting and reloading (${params})`, async ({ page }) => {
    const errors = watchErrors(page);
    await start(page, params);
    const { manifest, source } = await state(page);
    expect(source).toBe(params.includes('noassets') ? 'box rifle' : 'weapons/rifle.glb');
    const capacity = manifest.magazineCapacity;

    // One click, one shot. The mark is on the ground 10 m ahead.
    await page.evaluate(() => window.rifle!.aimAt(window.rifle!.findSurface('grass', 4)!.point));
    await hold(page, ['fire'], 1);
    await step(page, 30);
    let events = main(await log(page));
    expect(events).toMatchObject([{ type: 'shot', ammo: capacity - 1 }]);
    expect((await snapshot(page)).weapon.ammo).toBe(capacity - 1);
    expect(await page.evaluate(() => window.rifle!.counts())).toMatchObject({ marks: 1, casings: 1 });

    // Reload, and look for the magazine on the way.
    await hold(page, ['reload'], 1);
    const begin = (await snapshot(page)).time.sim;
    const { magOut, magIn, charge, ready } = manifest.reloadEvents;
    const offsets = await page.evaluate(
      ([from, to]) => {
        const out: Array<[time: number, offset: number]> = [];
        window.__fps!.setInput('fire', true); // no shot may come out of a rifle that is being reloaded
        for (let i = 0; window.rifle!.state().phase === 'reloading' && i < 600; i += 1) {
          const { clip, time } = window.rifle!.state();
          if (clip === 'reload') out.push([time, window.rifle!.nodeOffset('magazine')!]);
          if (time >= to! + 0.05) window.__fps!.setInput('fire', false);
          window.__fps!.step(1);
        }
        return { before: out.filter(([t]) => t < from!), out };
      },
      [magOut, magIn],
    );
    const away = offsets.out.filter(([t]) => t > magOut + 0.05 && t < magIn - 0.05);
    expect(Math.max(...away.map(([, offset]) => offset))).toBeGreaterThan(0.15);
    expect(Math.min(...away.map(([, offset]) => offset))).toBeGreaterThan(0.002);
    for (const [time, offset] of offsets.out) if (time >= magIn) expect(offset).toBeLessThan(0.002);

    events = main(await log(page));
    expect(events.map(({ type }) => type)).toEqual(['start', 'mag_out', 'mag_in', 'charge', 'ready']);
    [0, magOut, magIn, charge, ready].forEach((time, i) => {
      const late = events[i]!.time - begin - time;
      expect(Math.abs(late), events[i]!.type).toBeLessThan(STEP / 2 + 1e-6);
    });
    expect(events[2]!.ammo).toBe(capacity);

    // With a full magazine the key does nothing.
    await hold(page, ['reload'], 5);
    await step(page, 10);
    expect(main(await log(page))).toEqual([]);

    // The whole magazine at the rate of the rifle, one click, and the reload that follows by itself.
    const seconds = ((capacity - 1) * 60) / manifest.roundsPerMinute;
    await hold(page, ['fire'], Math.ceil((seconds + ready + 0.6) / STEP));
    events = main(await log(page));
    const shots = events.slice(0, capacity);
    expect(shots.every(({ type }) => type === 'shot')).toBe(true);
    expect(shots.at(-1)!.ammo).toBe(0);
    expect(shots.at(-1)!.time - shots[0]!.time).toBeCloseTo(seconds, 1);
    const rest = events.slice(capacity).map(({ type }) => type);
    expect(rest.slice(0, 6)).toEqual(['dry_fire', 'start', 'mag_out', 'mag_in', 'charge', 'ready']);

    // Reloading in the middle of a magazine.
    await page.evaluate(() => {
      const fps = window.__fps!;
      fps.setInput('fire', true);
      for (let i = 0; window.rifle!.state().ammo > 12 && i < 600; i += 1) fps.step(1);
      fps.setInput('fire', false);
    });
    expect((await state(page)).ammo).toBe(12);
    await hold(page, ['reload'], 1);
    await step(page, Math.ceil(ready / STEP) + 1);
    expect(await state(page)).toMatchObject({ ammo: capacity, phase: 'ready' });

    await page.evaluate(() => window.__fps!.render());
    expect(await problems(page)).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test('targets far from the start are larger, and are hit where they are drawn', async ({ page }) => {
  await openGame(page);
  const spawn = (await snapshot(page)).player.position;
  await start(page);
  const targets = await page.evaluate(() => window.rifle!.targets());
  for (const { position, scale, id } of targets) {
    const distance = Math.hypot(position.x - spawn.x, position.z - spawn.z);
    expect(scale, id).toBeCloseTo(Math.min(Math.max(distance / 32, 1), 1.8), 6);
  }
  // Every map we have hangs at least one gong further out than 32 m.
  const gongs = targets.filter(({ kind }) => kind === 'gong').sort((a, b) => b.scale - a.scale);
  const gong = gongs[0]!;
  expect(gong.scale).toBeGreaterThan(1.1);

  const radius = 0.25 * gong.scale;
  const shootBeside = (metres: number) =>
    page.evaluate(
      ([{ id, centre, yaw }, side]) => {
        const fps = window.__fps!;
        const rifle = window.rifle!;
        const index = rifle.targets().findIndex((target) => target.id === id);
        const [ax, az] = [Math.sin(yaw), Math.cos(yaw)];
        fps.setPose({ x: centre.x + ax * 5, y: centre.y, z: centre.z + az * 5, yaw: 0, pitch: 0 });
        fps.setInput('ads', true);
        fps.step(1200); // the steel comes to rest, the aim settles
        rifle.aimAt({ x: centre.x + az * side, y: centre.y, z: centre.z - ax * side });
        fps.setInput('fire', true);
        fps.step(1);
        fps.setInput('fire', false);
        fps.step(5);
        return { hits: rifle.targets()[index]!.hits, marks: rifle.counts().marksOnTargets[index]! };
      },
      [gong, metres] as const,
    );
  // The first shot is where a gong of plain size would be missed as soon as it is 1.1 times as large.
  expect(await shootBeside(radius * 0.93)).toEqual({ hits: 1, marks: 1 });
  expect(await shootBeside(-radius * 0.93)).toEqual({ hits: 2, marks: 2 });
  expect(await shootBeside(radius * 1.08)).toEqual({ hits: 2, marks: 2 });
  expect(await problems(page)).toEqual([]);
});

test('aiming puts the dot in the middle, and aimed shots move every kind of target', async ({ page }) => {
  await start(page);
  const kinds = await page.evaluate(() => {
    const seen = new Map<string, string>();
    for (const { id, kind } of window.rifle!.targets()) if (!seen.has(kind)) seen.set(kind, id);
    return [...seen];
  });
  expect(kinds.map(([kind]) => kind).sort()).toEqual(['gong', 'plate', 'spinner']);
  for (const [kind, id] of kinds) {
    const result = await page.evaluate((target) => {
      const fps = window.__fps!;
      const rifle = window.rifle!;
      const { centre, yaw } = rifle.targets().find((t) => t.id === target)!;
      const eye = { x: centre.x + Math.sin(yaw) * 8, y: centre.y, z: centre.z + Math.cos(yaw) * 8 };
      fps.setPose({ ...eye, yaw: 0, pitch: 0 });
      fps.setInput('ads', true);
      fps.step(20);
      // Not the exact centre: a spinner hit on its axle would not turn.
      rifle.aimAt({ x: centre.x, y: centre.y + 0.1, z: centre.z });
      const dot = rifle.dotScreen();
      const { aim, fovScale } = rifle.state();
      rifle.log();
      fps.setInput('fire', true);
      fps.step(1);
      fps.setInput('fire', false);
      const angles: number[] = [];
      for (let i = 0; i < 60; i += 1) {
        fps.step(1);
        angles.push(rifle.targets().find((t) => t.id === target)!.angle);
      }
      const events = rifle.log();
      fps.step(1200);
      fps.setInput('ads', false);
      const later = rifle.targets().find((t) => t.id === target)!.angle;
      return { dot, aim, fovScale, events, moved: Math.max(...angles.map(Math.abs)), later };
    }, id);
    expect(result.aim, kind).toBe(1);
    expect(result.fovScale).toBeLessThan(0.8);
    expect(result.dot!.visible).toBe(true);
    expect(Math.abs(result.dot!.x - SIZE.width / 2)).toBeLessThan(1);
    expect(Math.abs(result.dot!.y - SIZE.height / 2)).toBeLessThan(1);
    expect(result.events.filter(({ type }) => type === 'target')).toMatchObject([{ target: id }]);
    expect(result.events.find(({ type }) => type === 'shot')).toMatchObject({ target: id, surface: 'metal' });
    expect(result.moved, `${kind} moves`).toBeGreaterThan(0.1);
    // A spinner may come to rest after any number of whole turns.
    expect(Math.abs(Math.sin(result.later / 2)), `${kind} is back`).toBeLessThan(0.03);
  }
  await step(page, 20);
  expect(await state(page)).toMatchObject({ aim: 0, fovScale: 1 });
  expect(await problems(page)).toEqual([]);
});

test('every surface is reported as what it is, and new shots need no new shaders', async ({ page }) => {
  await start(page, 'quality=medium'); // low has no flash light, and lights are what shaders depend on
  const programs = await page.evaluate(() => {
    window.__fps!.render();
    return window.rifle!.programs();
  });
  const marksOf: Partial<Record<SurfaceKind, number>> = { wood: 1, rock: 1, grass: 1, water: 0 };
  for (const [surface, marks] of Object.entries(marksOf)) {
    const result = await page.evaluate((kind) => {
      const fps = window.__fps!;
      const rifle = window.rifle!;
      fps.setInput('ads', true);
      /** Goes there, lets the simulation put the feet on the ground, aims, and looks what is ahead. */
      const standBefore = (point: Vec3Like, from: Vec3Like, metres: number): boolean => {
        const flat = Math.hypot(from.x - point.x, from.z - point.z);
        const share = Math.min(metres / flat, 1);
        const x = point.x + (from.x - point.x) * share;
        const z = point.z + (from.z - point.z) * share;
        fps.setPose({ x, y: point.y + 1.7, z, yaw: 0, pitch: 0 });
        fps.step(40);
        rifle.aimAt(point);
        const ahead = rifle.probe();
        return ahead?.surface === kind && Math.abs(ahead.distance - rifle.aimAt(point).distance) < 0.1;
      };
      // Whatever the map looks like: the first place from which the surface can be shot at.
      const found = ['spawn', ...fps.poseNames()].some((pose) => {
        fps.setPose(pose);
        fps.step(20);
        const place = rifle.findSurface(kind as SurfaceKind);
        const from = fps.snapshot().player.position;
        return place !== null && [3, 2, 4, 6].some((metres) => standBefore(place.point, from, metres));
      });
      if (!found) throw new Error(`no ${kind} to shoot at`);
      const before = rifle.counts().marks;
      rifle.log();
      fps.setInput('fire', true);
      fps.step(1);
      fps.setInput('fire', false);
      fps.step(2);
      const { marks: after, particles } = rifle.counts();
      fps.render();
      const shot = rifle.log().find(({ type }) => type === 'shot');
      fps.setInput('ads', false);
      fps.setPose('spawn');
      fps.step(30);
      return { shot, marks: after - before, particles };
    }, surface);
    expect(result.shot).toMatchObject({ surface });
    expect(result.marks, surface).toBe(marks);
    expect(result.particles, surface).toBeGreaterThan(3);
  }
  expect(await page.evaluate(() => window.rifle!.programs())).toBe(programs);
  expect(await problems(page)).toEqual([]);
});

test('the rifle: drawn once, sprint pose, inspecting, fire selector', async ({ page }) => {
  await openGame(page, 'quality=low');
  const first = await page.evaluate(() => {
    const fps = window.__fps!;
    const rifle = (window.rifle = fps.ext.weapon as unknown as WeaponApi);
    rifle.log();
    fps.play();
    fps.setInput('fire', true); // too early: the rifle is still on its way up
    fps.step(60);
    fps.setInput('fire', false);
    return { events: rifle.log(), ready: rifle.state().manifest.drawReady };
  });
  expect(first.events[0]!.type).toBe('draw');
  const firstShot = first.events.find(({ type }) => type === 'shot')!;
  expect(firstShot.time - first.events[0]!.time).toBeGreaterThanOrEqual(first.ready - 2 * STEP);
  expect(first.events.filter(({ type }) => type === 'draw')).toHaveLength(1);

  // Sprinting lowers the rifle; a click brings it back up and is not lost.
  const lowered = await page.evaluate(() => {
    const fps = window.__fps!;
    const rifle = window.rifle!;
    fps.step(60);
    rifle.log();
    fps.setInput('forward', true);
    fps.setInput('sprint', true);
    fps.step(40);
    const pose = rifle.state() as unknown as { lowered: number };
    fps.setInput('fire', true);
    fps.step(1);
    fps.setInput('fire', false);
    fps.step(30);
    fps.setInput('forward', false);
    fps.setInput('sprint', false);
    return { pose: pose.lowered, shots: rifle.log().filter(({ type }) => type === 'shot').length };
  });
  expect(lowered).toEqual({ pose: 1, shots: 1 });

  await step(page, 60);
  await hold(page, ['inspect'], 1);
  await step(page, 20);
  expect((await state(page)).clip).toBe('inspect');
  await hold(page, ['ads'], 30); // cut short by aiming
  expect(await state(page)).toMatchObject({ clip: 'idle' });

  await step(page, 30);
  await log(page);
  await hold(page, ['fireMode'], 1);
  await hold(page, ['fire'], 60);
  const events = main(await log(page));
  expect(events.map(({ type }) => type)).toEqual(['firemode', 'shot']);
  expect((await state(page)).automatic).toBe(false);
  expect(await problems(page)).toEqual([]);
});

test('every shot shows its flash and its streak in the picture of its own step', async ({ page }) => {
  await start(page, 'quality=low');
  const seen = await page.evaluate(() => {
    const fps = window.__fps!;
    const world = fps.ext.world as unknown as {
      scenes(): Record<'world' | 'view', { getObjectByName(name: string): { visible: boolean } }>;
      renderer(): { render: () => void };
    };
    world.renderer().render = () => {}; // everything is prepared for the picture, nothing is drawn
    const { world: outside, view } = world.scenes();
    const flash = view.getObjectByName('muzzle-flash');
    const streak = outside.getObjectByName('tracers');
    const result = { shots: 0, flashes: 0, streaks: 0 };
    fps.setInput('fire', true);
    for (let i = 0; i < 1500; i += 1) {
      window.rifle!.log();
      fps.step(1);
      if (!window.rifle!.log().some(({ type }) => type === 'shot')) continue;
      fps.render();
      result.shots += 1;
      if (flash.visible) result.flashes += 1;
      if (streak.visible) result.streaks += 1;
    }
    return result;
  });
  expect(seen.shots).toBeGreaterThan(100);
  expect(seen).toMatchObject({ flashes: seen.shots, streaks: seen.shots });
});

test('every named moment of every clip is announced, once, in its step', async ({ page }) => {
  await openGame(page);
  const { cues, runs } = await page.evaluate(() => {
    const fps = window.__fps!;
    const rifle = (window.rifle = fps.ext.weapon as unknown as WeaponApi);
    const tap = (key: 'reload' | 'inspect' | 'fire', steps: number) => {
      rifle.log();
      const from = fps.snapshot().time.sim;
      fps.setInput(key, true);
      fps.step(1);
      fps.setInput(key, false);
      fps.step(steps);
      return { from: from + 1 / 60, log: rifle.log().filter(({ type }) => type === 'cue') };
    };
    rifle.log();
    fps.play();
    fps.step(120);
    const draw = { from: 0, log: rifle.log().filter(({ type }) => type === 'cue') };
    const inspect = tap('inspect', 300);
    const fire = tap('fire', 60);
    const reload = tap('reload', 300);
    return { cues: rifle.state().manifest.cues, runs: { draw, inspect, fire, reload } };
  });
  for (const [clip, { from, log: heard }] of Object.entries(runs)) {
    const listed = cues[clip] ?? [];
    expect(
      heard.map(({ clip: of, name }) => `${of} ${name}`),
      clip,
    ).toEqual(listed.map(({ name }) => `${clip} ${name}`));
    if (clip === 'draw') continue; // begins before the first step
    listed.forEach(({ name, time }, i) => {
      expect(Math.abs(heard[i]!.time - from - time), `${clip} ${name}`).toBeLessThan(STEP / 2 + 1e-6);
    });
  }

  // Breaking a clip off ends its cues; so does starting to shoot while inspecting.
  await page.evaluate(() => {
    const fps = window.__fps!;
    fps.setInput('inspect', true);
    fps.step(1);
    fps.setInput('inspect', false);
    fps.step(10);
    window.rifle!.log();
  });
  await hold(page, ['ads'], 300);
  expect((await log(page)).filter(({ clip }) => clip === 'inspect')).toEqual([]);
});

test('the same input gives exactly the same game', async ({ page }) => {
  const run = async (): Promise<{ after: TestSnapshot; targets: unknown }> => {
    await start(page, 'quality=low');
    await page.evaluate(() => window.rifle!.aimAt(window.rifle!.targets()[0]!.id));
    await hold(page, ['fire', 'right'], 95);
    await hold(page, ['reload', 'ads', 'back'], 90);
    await hold(page, ['fire', 'ads'], 50);
    return { after: await snapshot(page), targets: await page.evaluate(() => window.rifle!.targets()) };
  };
  const first = await run();
  const second = await run();
  expect(second.after.weapon).toEqual(first.after.weapon);
  expect(second.after.player).toEqual(first.after.player);
  expect(second.targets).toEqual(first.targets);
});
