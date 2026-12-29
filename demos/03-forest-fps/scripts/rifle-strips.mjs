/**
 * Picture strips of the rifle doing everything it can do, in the built game, for judging a new rifle
 * model or new clips without a screen: `node scripts/rifle-strips.mjs --help`.
 *
 * All moments come from `rifle.meta.json` as the game read it, so the strips keep fitting when the
 * art team changes a duration. The game is stepped in code; every picture is reproducible.
 */
/* global window, document -- code inside page.evaluate runs in the browser */
import { mkdir, stat, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { chromium } from '@playwright/test';
import { startServer } from './static-server.mjs';

const DEFAULT_DIST = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../dist');

/** One tick of the simulation, seconds. */
const TICK = 1 / 60;
const ticks = (seconds) => Math.round(seconds / TICK);

/** `count` moments spread over `seconds`, as numbers of ticks between two pictures. */
function spread(seconds, count, first = 0) {
  const at = Array.from({ length: count }, (_, i) => first + Math.round((ticks(seconds) * i) / (count - 1)));
  return at.map((tick, i) => ({ steps: i === 0 ? tick : tick - at[i - 1], label: `${tick} ticks` }));
}

/**
 * Every strip: where to stand, what to do first, and the pictures. `do` is code that runs in the page
 * before the picture's steps; it may use `fps` (the test hook) and `rifle` (the weapon's part of it).
 * The rifle is at rest and loaded, with nothing pressed, when a strip begins.
 */
const press = (key, down = true) => `fps.setInput('${key}', ${down});`;
const click = (key) => `${press(key)} fps.step(1); ${press(key, false)}`;
const STRIPS = {
  hip: () => [{ steps: 0, label: 'hip, at rest' }],
  draw: ({ drawSeconds }) => spread(drawSeconds, 6),
  shot: () => [
    { do: press('fire'), steps: 1, label: 'the shot' },
    ...Array.from({ length: 7 }, (_, i) => ({
      do: i === 0 ? press('fire', false) : '',
      steps: 1,
      label: `+${i + 1} ticks`,
    })),
  ],
  burst: ({ shotTicks }) => [
    { do: press('fire'), steps: 1, label: 'shot 1' },
    ...Array.from({ length: 19 }, (_, i) => ({
      steps: 3,
      label: `+${(i + 1) * 3} ticks (shot ${Math.floor(((i + 1) * 3) / shotTicks) + 1})`,
    })),
  ],
  reload: ({ reloadSeconds }) => {
    const frames = spread(reloadSeconds, 12, 1);
    frames[0].do = `${click('fire')} fps.step(30); ${press('reload')}`;
    frames[1].do = press('reload', false);
    return frames;
  },
  inspect: ({ inspectSeconds }) => {
    const frames = spread(inspectSeconds, 12, 1);
    frames[0].do = press('inspect');
    frames[1].do = press('inspect', false);
    return frames;
  },
  sprint: () => [
    { do: press('forward') + press('sprint'), steps: 5, label: 'into the sprint' },
    { steps: 5, label: '+10 ticks' },
    { steps: 25, label: 'sprinting' },
    { steps: 12, label: '+12 ticks' },
    { do: press('fire'), steps: 4, label: 'trigger: back up' },
    { do: press('fire', false), steps: 8, label: '+12 ticks' },
  ],
  sway: () => [
    {
      do: 'for (let i = 0; i < 12; i += 1) { fps.look(-60, 0); fps.step(1); }',
      steps: 0,
      label: 'turning left',
    },
    { steps: 8, label: 'left, +8 ticks' },
    {
      do: 'fps.step(60); for (let i = 0; i < 12; i += 1) { fps.look(60, 0); fps.step(1); }',
      steps: 0,
      label: 'turning right',
    },
    {
      do: 'fps.step(60); for (let i = 0; i < 8; i += 1) { fps.look(0, -40); fps.step(1); }',
      steps: 0,
      label: 'up',
    },
    {
      do: 'fps.step(60); for (let i = 0; i < 8; i += 1) { fps.look(0, 60); fps.step(1); }',
      steps: 0,
      label: 'down',
    },
    { do: `fps.setPose('spawn'); fps.step(60); ${press('jump')}`, steps: 30, label: 'in the air' },
  ],
  aim: () => [
    { do: press('ads'), steps: 5, label: 'raising' },
    { steps: 30, label: 'aimed, at rest' },
    { do: press('fire'), steps: 1, label: 'aimed, the shot' },
    { do: press('fire', false), steps: 2, label: '+2 ticks' },
    { do: press('fire'), steps: 25, label: 'aimed, burst' },
    { do: press('fire', false), steps: 20, label: 'after it' },
  ],
  target: () => [
    { do: `rifle.aimAt(rifle.targets()[0].id); ${press('ads')}`, steps: 30, label: 'on the first target' },
    { do: press('fire'), steps: 1, label: 'the shot' },
    { do: press('fire', false), steps: 10, label: '+10 ticks' },
  ],
  selector: () => [
    { do: 'fps.step(1);', steps: 0, label: 'automatic' },
    { do: click('fireMode'), steps: 20, label: 'single shots' },
    { do: click('fireMode'), steps: 20, label: 'automatic again' },
  ],
  places: ({ poses }) =>
    poses
      .filter((name) =>
        ['spawn', 'forest_interior', 'forest', 'bridge_eye', 'river', 'landmark_outcrop'].includes(name),
      )
      .map((name) => ({ do: `fps.setPose('${name}'); fps.step(30);`, steps: 0, label: name })),
};
const COLUMNS = { hip: 1, shot: 4, burst: 5, reload: 4, inspect: 4 };

const USAGE = `Picture strips of the rifle in the built game.

  node scripts/rifle-strips.mjs [options]

  --only <a,b>       which strips (default: all): ${Object.keys(STRIPS).join(', ')}
  --out <dir>        gets <strip>.png and, with --frames, every picture (default: out/rifle-strips)
  --frames           also keep the single pictures at full size
  --quality <level>  low, medium or high (default: low)
  --size <WxH>       page size in pixels (default: 1280x720)
  --cell <n>         width of one picture in the strip (default: 480)
  --pose <name>      where to stand (default: spawn)
  --kit <dir>        use this folder as assets/forest/
  --weapons <dir>    use this folder as assets/weapons/
  --dist <dir>       build to photograph (default: dist)
  --clearance        no pictures: check every tick of every clip, of a burst, of turning, jumping and
                     sprinting for parts of the rifle that the near plane cuts open (16:9 and 21:9)
  --help`;

const { values } = parseArgs({
  options: {
    only: { type: 'string' },
    out: { type: 'string', default: 'out/rifle-strips' },
    frames: { type: 'boolean', default: false },
    quality: { type: 'string', default: 'low' },
    size: { type: 'string', default: '1280x720' },
    cell: { type: 'string', default: '480' },
    pose: { type: 'string', default: 'spawn' },
    kit: { type: 'string' },
    weapons: { type: 'string' },
    dist: { type: 'string', default: DEFAULT_DIST },
    clearance: { type: 'boolean', default: false },
    help: { type: 'boolean', short: 'h', default: false },
  },
});

/**
 * Runs in the page: plays a movement tick by tick and looks for a fault that a strip of a few pictures
 * can miss: a surface of the rifle cut open by the near plane inside the picture. Nothing is drawn.
 */
function clearance({ name, prepare, count, aspect }) {
  const fps = window.__fps;
  const { view } = fps.ext.world.scenes();
  let camera = null;
  const meshes = [];
  view.traverse((node) => {
    if (node.isPerspectiveCamera) camera = node;
    if (node.isMesh && node.geometry.index && !/flash|dot|glass/.test(node.name)) meshes.push(node);
  });
  const { near } = camera;
  const high = near * Math.tan((camera.fov * Math.PI) / 360);
  const wide = high * aspect;
  const result = { name, cutTicks: 0, worst: 0, worstTick: -1, part: '' };
  new Function('fps', 'rifle', prepare)(fps, fps.ext.weapon);
  const point = camera.position.clone();
  for (let tick = 0; tick <= count; tick += 1) {
    if (tick > 0) fps.step(1);
    fps.ext.weapon.muzzleScreen(); // poses the rifle for this tick without drawing
    let cuts = 0;
    let part = '';
    for (const mesh of meshes) {
      const { position } = mesh.geometry.attributes;
      const index = mesh.geometry.index.array;
      const matrix = camera.matrixWorldInverse.clone().multiply(mesh.matrixWorld);
      const at = new Float32Array(position.count * 3);
      for (let i = 0; i < position.count; i += 1) {
        point
          .fromBufferAttribute(position, i)
          .applyMatrix4(matrix)
          .toArray(at, i * 3);
      }
      for (let i = 0; i < index.length; i += 3) {
        // Where the triangle's edges pass through the near plane: is that inside the picture?
        for (let k = 0; k < 3; k += 1) {
          const a = index[i + k] * 3;
          const b = index[i + ((k + 1) % 3)] * 3;
          const da = at[a + 2] + near;
          const db = at[b + 2] + near;
          if (da > 0 === db > 0) continue;
          const t = da / (da - db);
          const x = at[a] + (at[b] - at[a]) * t;
          const y = at[a + 1] + (at[b + 1] - at[a + 1]) * t;
          if (Math.abs(x) < wide && Math.abs(y) < high) {
            cuts += 1;
            part = mesh.name;
          }
        }
      }
    }
    if (cuts > 0) result.cutTicks += 1;
    if (cuts > result.worst) Object.assign(result, { worst: cuts, worstTick: tick, part });
  }
  return result;
}

/** Puts the pictures side by side, with their labels, using the browser itself. */
async function compose(browser, pictures, columns, cell, [width, height]) {
  const high = Math.round((cell * height) / width);
  const rows = Math.ceil(pictures.length / columns);
  const page = await browser.newPage({ viewport: { width: columns * cell, height: rows * high } });
  try {
    const html = pictures
      .map(
        ({ png, label }) =>
          `<figure><img src="data:image/png;base64,${png.toString('base64')}"><figcaption>${label}</figcaption></figure>`,
      )
      .join('');
    await page.setContent(
      `<style>body{margin:0;display:grid;grid-template-columns:repeat(${columns},${cell}px)}
       figure{margin:0;position:relative;height:${high}px}img{width:${cell}px;height:${high}px;display:block}
       figcaption{position:absolute;left:0;top:0;font:12px sans-serif;color:#fff;background:#000a;padding:2px 6px}
       </style>${html}`,
    );
    await page.waitForFunction(() => [...document.images].every((image) => image.complete));
    return await page.screenshot();
  } finally {
    await page.close();
  }
}

async function run() {
  const size = /^(\d+)x(\d+)$/.exec(values.size);
  if (!size) throw new Error(`--size must look like 1280x720, got "${values.size}"`);
  const [width, height] = [Number(size[1]), Number(size[2])];
  const wanted = values.only ? values.only.split(',') : Object.keys(STRIPS);
  const unknown = wanted.filter((name) => !(name in STRIPS));
  if (unknown.length > 0) throw new Error(`unknown strip ${unknown.join(', ')}`);
  await stat(path.join(values.dist, 'index.html')).catch(() => {
    throw new Error(`${values.dist}/index.html is missing; build first`);
  });
  await mkdir(values.out, { recursive: true });

  const server = await startServer({ root: values.dist, kit: values.kit, weapons: values.weapons });
  let browser;
  try {
    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage({ viewport: { width, height } });
    page.on('pageerror', (error) => console.error(`page error: ${error.message}`));
    await page.goto(`${server.url}?test=1&quality=${values.quality}`);
    await page.waitForFunction(() => window.__fps !== undefined);
    const state = await page.evaluate(() => window.__fps.whenReady());
    if (state !== 'ready') throw new Error(`the game did not load (state "${state}")`);
    await page.addStyleTag({ content: '#overlay { display: none !important; }' });

    // Raising the rifle happens once per page, so that strip has to be the first.
    wanted.sort((a, b) => Number(b === 'draw') - Number(a === 'draw'));
    const facts = await page.evaluate(() => {
      const { manifest } = window.__fps.ext.weapon.state();
      return { manifest, poses: window.__fps.poseNames() };
    });
    const { modelDurations, roundsPerMinute, drawReady } = facts.manifest;
    const moments = {
      drawSeconds: modelDurations.draw ?? drawReady + 0.15,
      inspectSeconds: modelDurations.inspect ?? 0.5,
      reloadSeconds: modelDurations.reload ?? facts.manifest.clipDurations.reload,
      shotTicks: 3600 / roundsPerMinute,
      poses: facts.poses,
    };
    if (values.clearance) return await checkClearance(page, moments);
    for (const name of wanted) {
      const started = Date.now();
      await page.evaluate(
        ({ pose, first }) => {
          const fps = window.__fps;
          const rifle = fps.ext.weapon;
          for (const key of ['fire', 'ads', 'reload', 'inspect', 'sprint', 'forward', 'jump'])
            fps.setInput(key, false);
          fps.setPose(pose);
          fps.play();
          if (first) return;
          fps.step(60);
          const { manifest, ammo } = rifle.state();
          if (ammo < manifest.magazineCapacity) {
            fps.setInput('reload', true);
            fps.step(1);
            fps.setInput('reload', false);
          }
          fps.step(480); // reloaded, and old casings are gone
          fps.setPose(pose);
          fps.step(1);
        },
        { pose: values.pose, first: name === 'draw' },
      );
      const pictures = [];
      for (const [i, frame] of STRIPS[name](moments).entries()) {
        await page.evaluate(
          `(() => { const fps = window.__fps, rifle = fps.ext.weapon; ${frame.do ?? ''}
            if (${frame.steps} > 0) fps.step(${frame.steps}); fps.render(); })()`,
        );
        const png = await page.screenshot({ timeout: 120_000 });
        pictures.push({ png, label: frame.label });
        if (values.frames)
          await writeFile(path.join(values.out, `${name}_${String(i).padStart(2, '0')}.png`), png);
      }
      const columns = Math.min(COLUMNS[name] ?? 3, pictures.length);
      const cell = name === 'hip' ? width : Number(values.cell);
      const file = path.join(values.out, `${name}.png`);
      await writeFile(file, await compose(browser, pictures, columns, cell, [width, height]));
      console.log(`${file}  ${pictures.length} pictures, ${((Date.now() - started) / 1000).toFixed(0)} s`);
    }
    const { errors, warnings } = await page.evaluate(() => window.__fps.problems());
    for (const text of warnings) console.log(`warning: ${text}`);
    for (const text of errors) console.error(`ERROR: ${text}`);
    return errors.length > 0 ? 1 : 0;
  } finally {
    await browser?.close();
    await server.close();
  }
}

async function checkClearance(page, { drawSeconds, inspectSeconds, reloadSeconds }) {
  const rest = `for (const key of ['fire', 'ads', 'reload', 'inspect', 'sprint', 'forward', 'jump']) fps.setInput(key, false);
    fps.setPose('spawn'); fps.play(); fps.step(400);`;
  const turn = (dx, dy) => `for (let i = 0; i < 12; i += 1) { fps.look(${dx}, ${dy}); fps.step(1); }`;
  const movements = [
    { name: 'draw', prepare: `fps.setPose('spawn'); fps.play();`, count: ticks(drawSeconds) },
    { name: 'burst from the hip', prepare: rest + press('fire'), count: 90 },
    { name: 'reload', prepare: rest + press('reload'), count: ticks(reloadSeconds) + 5 },
    { name: 'inspect', prepare: rest + press('inspect'), count: ticks(inspectSeconds) + 5 },
    {
      name: 'aim, burst, lower',
      prepare: `${rest + press('ads')} fps.step(20); ${press('fire')}`,
      count: 60,
    },
    { name: 'sprint', prepare: rest + press('forward') + press('sprint'), count: 120 },
    { name: 'turn left', prepare: rest + turn(-120, 0), count: 30 },
    { name: 'turn right', prepare: rest + turn(120, 0), count: 30 },
    { name: 'look up', prepare: rest + turn(0, -40), count: 30 },
    { name: 'look down', prepare: rest + turn(0, 60), count: 30 },
    { name: 'jump and land', prepare: rest + press('jump'), count: 90 },
  ];
  let faults = 0;
  for (const aspect of [16 / 9, 21 / 9]) {
    for (const movement of movements) {
      const result = await page.evaluate(`(${clearance})(${JSON.stringify({ ...movement, aspect })})`);
      const bad = result.cutTicks > 0;
      if (bad) faults += 1;
      console.log(
        `${aspect.toFixed(2)}  ${result.name.padEnd(20)} ` +
          (bad
            ? `CUT OPEN in ${result.cutTicks} ticks, worst at tick ${result.worstTick} (${result.part}, ${result.worst} edges)`
            : `clear for ${movement.count} ticks`),
      );
    }
  }
  return faults > 0 ? 1 : 0;
}

if (values.help) console.log(USAGE);
else {
  process.exitCode = await run().catch((error) => {
    console.error(`rifle-strips failed: ${error.message}`);
    return 1;
  });
}
