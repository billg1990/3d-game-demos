/**
 * The picture tour: remakes every picture in docs/screenshots with one command, for example after the
 * art has changed. `node scripts/tour.mjs --help`.
 *
 * Each picture is a recipe: a few lines that drive the real game through its test hook (`window.__fps`).
 * Recipes read places from the map and times from the rifle's metadata, never fixed coordinates, so they
 * survive a changed level or a changed reload. Server and browser come from the same library as
 * scripts/shot.mjs.
 *
 * All recipes of one quality level share one game, because loading and the first frame take longest. So
 * a recipe has to choose its own place and may not count on a full magazine or untouched targets.
 */
/* global window, document, fetch -- recipes run in the browser, inside the game's page */
import { mkdir, readFile, stat } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { chromium } from '@playwright/test';
import { collectProblems, gameUrl, readCommon, withGamePage } from './lib/browser-run.mjs';

const SCRIPTS = path.dirname(fileURLToPath(import.meta.url));
const PROJECT = path.resolve(SCRIPTS, '..');

const SIZE = '1280x720';
/** The repository should stay small: leaves and grass compress badly, so the quality is lowered in steps
 *  until a picture fits. */
const JPEG_QUALITIES = [88, 84, 80, 76, 72];
const MAX_BYTES = 280_000;

/**
 * Helpers for the recipes. This function is sent to the page as text, so it may use nothing from
 * outside itself.
 */
function tools(fps) {
  const rifle = fps.ext.weapon;
  const here = () => fps.snapshot().player;

  /** Lets the rifle come up and the "first steps" hints go away (they stay for 12 s of play). */
  function settle() {
    fps.step(13 * 60);
    rifle.log();
  }

  /** Steps until `done()` holds. A recipe that waits in vain must fail, not photograph something else. */
  function until(what, done, seconds) {
    for (let i = 0; i < seconds * 60; i++) {
      if (done()) return;
      fps.step(1);
    }
    throw new Error(`${what}: did not happen within ${seconds} s`);
  }

  /** The first of these poses that this level has. */
  function goTo(...names) {
    const known = fps.poseNames();
    const name = names.find((candidate) => known.includes(candidate));
    if (!name) throw new Error(`none of these poses exists: ${names.join(', ')}`);
    fps.setPose(name);
    return name;
  }

  /** What lies on the ground here: looks straight down from high above. */
  function groundAt(x, z) {
    fps.setPose({ x, y: 80, z, yaw: 0, pitch: -Math.PI / 2 });
    return rifle.probe();
  }

  /** Plants, rocks and props of the kit's map as circles; the built-in level needs none. */
  async function obstacles() {
    if (fps.snapshot().levelSource !== 'kit') return [];
    const map = await (await fetch('assets/forest/map.json')).json();
    const list = [];
    for (const { model, data } of map.instances) {
      const { category, bounds } = map.models[model];
      if (category === 'groundcover' && bounds.height_m < 1) continue; // grass does not hide a target
      for (let i = 0; i < data.length; i += 5) {
        // Leaves hang lower than the crown is wide: count half of it.
        const radius = bounds.radius_m * data[i + 4] * (category === 'tree' ? 0.5 : 1);
        list.push({ x: data[i], z: data[i + 2], radius });
      }
    }
    return list;
  }

  /**
   * Stands `distance` metres in front of a target of this kind and looks at its middle. Of all such
   * targets and of several angles it takes the one with the freest view.
   */
  async function faceTarget(kind, distance) {
    const things = await obstacles();
    const candidates = [];
    for (const target of rifle.targets()) {
      if (target.kind !== kind) continue;
      for (const turn of [0, 0.15, -0.15, 0.3, -0.3, 0.45, -0.45]) {
        const dx = Math.sin(target.yaw + turn);
        const dz = Math.cos(target.yaw + turn);
        let room = 4;
        for (const { x, z, radius } of things) {
          // Distance from the line of sight, which starts a little behind the eye.
          const along = (x - target.position.x) * dx + (z - target.position.z) * dz;
          const nearest = Math.min(Math.max(along, 0.4), distance + 1);
          const away = Math.hypot(x - target.position.x - dx * nearest, z - target.position.z - dz * nearest);
          room = Math.min(room, away - radius);
        }
        const x = target.position.x + dx * distance;
        const z = target.position.z + dz * distance;
        candidates.push({ id: target.id, x, z, score: room - Math.abs(turn) });
      }
    }
    candidates.sort((a, b) => b.score - a.score);
    for (const { id, x, z, score } of candidates) {
      const ground = groundAt(x, z);
      if (!ground || ground.kind !== 'terrain') continue; // water, a trunk or a rock
      fps.setPose({ x, y: ground.point.y + here().eyeHeight, z, yaw: 0, pitch: 0 });
      const aim = rifle.aimAt(id);
      const seen = rifle.probe();
      if (seen && Math.abs(seen.distance - aim.distance) < 0.3) {
        return { target: id, metres: +aim.distance.toFixed(1), room: +score.toFixed(2) };
      }
    }
    throw new Error(`no free view of a ${kind}`);
  }

  return { rifle, here, settle, until, goTo, faceTarget };
}

/**
 * The pictures. `caption` goes under the picture on the contact sheet; `play` runs in the page after
 * the game has started (see `tools`), and what it returns is printed.
 */
const RECIPES = [
  { name: 'start', caption: 'Start panel', state: 'ready' }, // first: later the game is running
  { name: 'forest', caption: 'From the spawn point (medium)', play: standAtSpawn },
  {
    name: 'aim',
    caption: 'Aiming at a gong through the sight',
    async play(fps, { settle, faceTarget, rifle }) {
      settle();
      const where = await faceTarget('gong', 11);
      fps.setInput('ads', true);
      fps.step(45);
      return { ...where, aimed: rifle.state().aim };
    },
  },
  {
    name: 'fire',
    caption: 'Firing: muzzle flash, and the gong swings',
    async play(fps, { settle, faceTarget, rifle, until }) {
      settle();
      const where = await faceTarget('gong', 5);
      fps.step(20);
      rifle.log();
      let shots = 0;
      fps.setInput('fire', true);
      // One step after the second shot: the flash lives for three steps only.
      until('two shots', () => (shots += rifle.log().filter(({ type }) => type === 'shot').length) >= 2, 3);
      fps.step(1);
      const gong = rifle.targets().find(({ id }) => id === where.target);
      return { ...where, shots, gongDegrees: Math.round((gong.angle * 180) / Math.PI), ...rifle.counts() };
    },
  },
  {
    name: 'reload',
    caption: 'Reloading: the fresh magazine on its way in',
    play(fps, { settle, goTo, rifle, until }) {
      settle();
      goTo('spawn');
      // A full magazine cannot be reloaded, so one shot has to go first.
      fps.setInput('fire', true);
      fps.step(2);
      fps.setInput('fire', false);
      fps.step(40);
      fps.setInput('reload', true);
      fps.step(2);
      fps.setInput('reload', false);
      const { magIn } = rifle.state().manifest.reloadEvents;
      until(
        'the magazine change',
        () => rifle.state().clip === 'reload' && rifle.state().time > magIn - 0.2,
        5,
      );
      // Then the moment at which it is about to enter the well.
      until('the fresh magazine', () => rifle.nodeOffset('magazine') < 0.11, 1);
      const [second, magazineMetresAway] = [rifle.state().time, rifle.nodeOffset('magazine')];
      return { second: +second.toFixed(2), magazineMetresAway: +magazineMetresAway.toFixed(3) };
    },
  },
  {
    name: 'river',
    caption: 'The river and the bridge',
    play(fps, { settle, goTo }) {
      settle();
      const pose = goTo('landmark_bridge', 'river');
      fps.look(70, 0); // leaves room for the rifle at the right
      fps.step(20);
      return pose;
    },
  },
  {
    name: 'wading',
    caption: 'Wading: water slows the player',
    play(fps, { settle, goTo, until, here }) {
      settle();
      const wade = (pose) => {
        goTo(pose);
        fps.setInput('forward', true);
        until(`wading from "${pose}"`, () => here().waterDepth > 0.7, 15);
        fps.setInput('forward', false);
        fps.look(-180, 90); // along the stream and a little down, or it looks like standing on the bank
        return { pose, waterDepth: +here().waterDepth.toFixed(2) };
      };
      try {
        return wade('landmark_ford');
      } catch {
        return wade('river'); // no ford, or something stands in the way there
      }
    },
  },
  { name: 'pause', caption: 'Pause panel with the settings', state: 'paused', play: standAtSpawn },
  {
    name: 'debug',
    caption: 'Debug numbers (F3) in the dense forest',
    play(fps, { settle, goTo }) {
      settle();
      goTo('forest');
      fps.setSettings({ showDebug: true });
      fps.step(20);
      fps.render(); // the panel shows the numbers of the frame before
    },
  },
  { name: 'quality-low', caption: 'Low quality, same place', quality: 'low', play: standAtSpawn },
  { name: 'quality-high', caption: 'High quality, same place', quality: 'high', play: standAtSpawn },
];

function standAtSpawn(fps, { settle, goTo }) {
  settle();
  goTo('spawn');
  fps.step(20);
}

const USAGE = `Remakes the pictures in docs/screenshots (run "npm run build" first).

  node scripts/tour.mjs [options]

  --dist <dir>      build to photograph (default: dist)
  --kit <dir>       use this folder as assets/forest/
  --weapons <dir>   use this folder as assets/weapons/
  --out <dir>       where the pictures go (default: docs/screenshots of this project)
  --only <name>     only this picture; repeat it for several. The contact sheet is remade every time
                    from the pictures in the output folder
  --list            print the names and stop
  --help

Writes ${SIZE} JPEG files and a contact sheet, sheet.jpg. Exits with 1 when a picture failed or
the game reported an error.
Pictures: ${RECIPES.map(({ name }) => name).join(', ')}`;

const { values } = parseArgs({
  options: {
    dist: { type: 'string', default: path.join(PROJECT, 'dist') },
    kit: { type: 'string' },
    weapons: { type: 'string' },
    out: { type: 'string', default: path.join(PROJECT, 'docs/screenshots') },
    only: { type: 'string', multiple: true },
    list: { type: 'boolean', default: false },
    help: { type: 'boolean', short: 'h', default: false },
  },
});

/** Turns a recipe into the text that runs in the page. */
function pageCode({ play }) {
  // Written as a method, a function's text starts with its name and needs `function` in front.
  const source = play.toString().replace(/^(async )?(?!async|function)/, '$1function ');
  return `${tools}\nreturn (${source})(window.__fps, tools(window.__fps));`;
}

/** Opens the game and waits until it can be played. */
async function openGame(page, baseUrl, quality) {
  await page.goto(gameUrl(baseUrl, { params: '' }, { test: '1', quality }));
  await page.waitForFunction(() => window.__fps !== undefined, null, { timeout: 60_000 });
  const state = await page.evaluate(() => window.__fps.whenReady());
  if (state !== 'ready') throw new Error(`the game did not load (state "${state}")`);
}

/** Plays one recipe and photographs the result. Returns what the recipe reports and the JPEG quality. */
async function takePicture(page, recipe, file) {
  const state = recipe.state ?? 'playing';
  if (state !== 'ready') {
    await page.evaluate(() => {
      const fps = window.__fps;
      for (const action of ['forward', 'fire', 'ads', 'reload']) fps.setInput(action, false);
      fps.setSettings({ showDebug: false });
      fps.play();
    });
  }
  const facts = recipe.play ? await page.evaluate(`(async () => { ${pageCode(recipe)} })()`) : undefined;
  if (state === 'paused') await page.evaluate(() => window.__fps.pause());
  await page.evaluate(() => window.__fps.render());
  for (const quality of JPEG_QUALITIES) {
    await page.screenshot({ path: file, type: 'jpeg', quality, timeout: 120_000 });
    if ((await stat(file)).size <= MAX_BYTES) return { facts, quality };
  }
  return { facts, quality: JPEG_QUALITIES.at(-1) };
}

const dataUrl = async (file, type) => `data:image/${type};base64,${await readFile(file, 'base64')}`;
/** Short form of a path for the output, as long as it lies below the current folder. */
const shown = (file) => {
  const relative = path.relative(process.cwd(), file);
  return relative.startsWith('..') ? file : relative;
};
const kilobytes = async (file) => Math.round((await stat(file)).size / 1000);

/** All pictures of the output folder on one page, in the order of the recipes. */
async function writeSheet(out) {
  const file = path.join(out, 'sheet.jpg');
  const cells = [];
  for (const { name, caption } of RECIPES) {
    const picture = path.join(out, `${name}.jpg`);
    if (!(await stat(picture).catch(() => null))) continue;
    cells.push(
      `<figure><img src="${await dataUrl(picture, 'jpeg')}"><figcaption>${caption}</figcaption></figure>`,
    );
  }
  const browser = await chromium.launch({ headless: true });
  try {
    // The height grows with the content.
    const page = await browser.newPage({ viewport: { width: 1600, height: 200 } });
    await page.setContent(`<style>
      body { margin: 0; align-content: start; padding: 8px; background: #1b201a; color: #f3efe4; font: 17px/1.3 sans-serif;
             display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
      figure { margin: 0; } img { width: 100%; display: block; } figcaption { padding: 4px 2px 6px; }
    </style>${cells.join('')}`);
    await page.evaluate(() => Promise.all([...document.images].map((image) => image.decode())));
    await page.screenshot({ path: file, type: 'jpeg', quality: 80, fullPage: true });
  } finally {
    await browser.close();
  }
  console.log(`${shown(file)}  ${await kilobytes(file)} kB  (${cells.length} pictures)`);
}

async function main() {
  if (values.help) return void console.log(USAGE);
  const names = RECIPES.map(({ name }) => name);
  if (values.list) return void console.log(names.join('\n'));
  const unknown = (values.only ?? []).filter((name) => !names.includes(name));
  if (unknown.length) throw new Error(`unknown picture ${unknown.join(', ')}; known: ${names.join(', ')}`);
  const selected = RECIPES.filter(({ name }) => values.only?.includes(name) ?? true);

  const forest = values.kit ?? path.join(values.dist, 'assets/forest');
  if (!(await stat(path.join(forest, 'map.json')).catch(() => null))) {
    console.log(`note: no map.json in ${forest}, so the pictures show the built-in forest`);
  }
  await mkdir(values.out, { recursive: true });
  const view = await readCommon({ ...values, size: SIZE, scale: '1' });
  const started = Date.now();
  const seconds = (since) => `${((Date.now() - since) / 1000).toFixed(0)} s`.padStart(5);
  let failed = 0;

  for (const quality of ['medium', 'low', 'high']) {
    const recipes = selected.filter((recipe) => (recipe.quality ?? 'medium') === quality);
    if (recipes.length === 0) continue;
    // One browser at a time.
    await withGamePage(values, view, async (page, baseUrl) => {
      const problems = collectProblems(page);
      const loading = Date.now();
      await openGame(page, baseUrl, quality);
      console.log(`${quality}: loaded in ${seconds(loading).trim()}`);
      for (const recipe of recipes) {
        const file = path.join(values.out, `${recipe.name}.jpg`);
        const begin = Date.now();
        try {
          const { facts, quality: jpeg } = await takePicture(page, recipe, file);
          const { errors } = await page.evaluate(() => window.__fps.problems());
          for (const text of errors) problems.add(text);
          if (problems.size > 0) throw new Error([...problems].join('\n      '));
          console.log(
            `ok    ${recipe.name.padEnd(13)} ${seconds(begin)}  ${await kilobytes(file)} kB, JPEG ${jpeg}  ` +
              `${facts === undefined ? '' : JSON.stringify(facts)}`,
          );
        } catch (error) {
          failed++;
          console.log(`FAIL  ${recipe.name.padEnd(13)} ${seconds(begin)}\n      ${error.message}`);
          problems.clear();
        }
      }
      const { warnings } = await page.evaluate(() => window.__fps.problems());
      for (const text of warnings) console.log(`warning: ${text}`);
    });
  }
  await writeSheet(values.out);
  console.log(`${selected.length - failed} of ${selected.length} pictures in ${seconds(started).trim()}`);
  if (failed) process.exitCode = 1;
}

main().catch((error) => {
  console.error(`tour failed: ${error.message}`);
  process.exitCode = 1;
});
