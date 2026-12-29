/**
 * Takes pictures of the built game in headless Chromium. `node scripts/shot.mjs --help`.
 * The game runs with its test hook (`?test=1`), so every picture is reproducible: nothing moves
 * except what `--steps` simulates.
 */
/* global window -- code inside page.evaluate runs in the browser */
import { mkdir, stat } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { chromium } from '@playwright/test';
import { startServer } from './static-server.mjs';

const DEFAULT_DIST = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../dist');

const USAGE = `Takes pictures of the built game (run "npm run build" first).

  node scripts/shot.mjs [--pose <name>]... [options]

  --pose <name>       named camera pose; repeat it, or use "all" (default: spawn).
                      "none" leaves the player where the game put it.
  --out <file|dir>    a .png file for one pose, otherwise a folder that gets <pose>-<quality>.png
                      (default: out/shots)
  --quality <level>   low, medium or high (default: medium)
  --size <WxH>        page size in pixels (default: 1280x720)
  --state <name>      ready (the start panel), playing or paused (default: playing)
  --steps <n>         simulate n steps of 1/60 s before each picture
  --eval '<js>'       run this in the page before each picture; may use window.__fps and await
  --kit <dir>         use this folder as assets/forest/
  --weapons <dir>     use this folder as assets/weapons/
  --dist <dir>        build to photograph (default: dist). Useful when several people build at once:
                      npx vite build --outDir out/my-build && node scripts/shot.mjs --dist out/my-build
  --noassets          pretend all assets are missing
  --params 'a=b&c=d'  more URL parameters
  --no-ui             hide panels and HUD
  --json              print the test snapshot after each picture
  --list              print the pose names and stop
  --help

Exits with 1 when the page reported an error.`;

const { values } = parseArgs({
  options: {
    pose: { type: 'string', multiple: true, default: ['spawn'] },
    out: { type: 'string', default: 'out/shots' },
    quality: { type: 'string', default: 'medium' },
    size: { type: 'string', default: '1280x720' },
    state: { type: 'string', default: 'playing' },
    steps: { type: 'string', default: '0' },
    eval: { type: 'string' },
    kit: { type: 'string' },
    weapons: { type: 'string' },
    dist: { type: 'string', default: DEFAULT_DIST },
    noassets: { type: 'boolean', default: false },
    params: { type: 'string', default: '' },
    'no-ui': { type: 'boolean', default: false },
    json: { type: 'boolean', default: false },
    list: { type: 'boolean', default: false },
    help: { type: 'boolean', short: 'h', default: false },
  },
});

if (values.help) {
  console.log(USAGE);
} else {
  process.exitCode = await run().catch((error) => {
    console.error(`shot failed: ${error.message}`);
    return 1;
  });
}

async function run() {
  const size = /^(\d+)x(\d+)$/.exec(values.size);
  if (!size) throw new Error(`--size must look like 1280x720, got "${values.size}"`);
  if (!['low', 'medium', 'high'].includes(values.quality)) {
    throw new Error(`--quality must be low, medium or high, got "${values.quality}"`);
  }
  if (!['ready', 'playing', 'paused'].includes(values.state)) {
    throw new Error(`--state must be ready, playing or paused, got "${values.state}"`);
  }
  const steps = Number(values.steps);
  if (!Number.isInteger(steps) || steps < 0)
    throw new Error(`--steps must be 0 or more, got "${values.steps}"`);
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

  const server = await startServer({ root: values.dist, kit: values.kit, weapons: values.weapons });
  let browser;
  try {
    // No GL switches: the default software path is the fastest one here.
    browser = await chromium.launch({ headless: true });
    return await takePictures(browser, server.url, {
      width: Number(size[1]),
      height: Number(size[2]),
      steps,
    });
  } finally {
    await browser?.close();
    await server.close();
  }
}

async function takePictures(browser, baseUrl, { width, height, steps }) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  const problems = new Set();
  page.on('pageerror', (error) => problems.add(`page error: ${error.message}`));
  page.on('console', (message) => {
    // A missing asset is legal (the game has stand-ins and lists it as a warning).
    const missingAsset = /status of 404/.test(message.text()) && message.location().url.includes('/assets/');
    if (message.type() === 'error' && !missingAsset) problems.add(message.text());
  });

  const url = new URL(baseUrl);
  url.search = values.params;
  url.searchParams.set('test', '1');
  url.searchParams.set('quality', values.quality);
  if (values.noassets) url.searchParams.set('noassets', '1');

  const started = Date.now();
  await page.goto(url.href);
  await page.waitForFunction(() => window.__fps !== undefined, null, { timeout: 30_000 });
  const state = await page.evaluate(() => window.__fps.whenReady());
  const reportProblems = async () => {
    const { errors, warnings } = await page.evaluate(() => window.__fps.problems());
    for (const text of warnings) console.log(`warning: ${text}`);
    // The same error usually arrives on the console as well, with a stack trace: keep one of them.
    const listed = errors.map((text) => text.replace(/^console\.error: /, ''));
    for (const text of listed) {
      if (![...problems].some((other) => other.startsWith(text))) problems.add(text);
    }
    for (const text of problems) console.error(`ERROR: ${text}`);
    return problems.size > 0 ? 1 : 0;
  };
  if (state !== 'ready') {
    console.error(`the game did not load (state "${state}")`);
    await reportProblems();
    return 1;
  }
  console.log(`loaded in ${Date.now() - started} ms`);

  const known = await page.evaluate(() => window.__fps.poseNames());
  if (values.list) {
    console.log(known.join('\n'));
    return reportProblems();
  }
  const poses = values.pose.flatMap((name) => (name === 'all' ? known : [name]));
  const unknown = poses.filter((name) => name !== 'none' && !known.includes(name));
  if (unknown.length)
    throw new Error(`unknown pose ${unknown.join(', ')}; known: ${known.join(', ')}, none, all`);
  const toFile = /\.png$/i.test(values.out);
  if (toFile && poses.length > 1) throw new Error('--out must be a folder when there are several poses');
  if (values['no-ui']) await page.addStyleTag({ content: '#overlay { display: none !important; }' });

  for (const pose of poses) {
    const file = toFile ? values.out : path.join(values.out, `${pose}-${values.quality}.png`);
    await mkdir(path.dirname(file), { recursive: true });
    await page.evaluate(
      ({ pose, steps, state }) => {
        if (pose !== 'none') window.__fps.setPose(pose);
        if (state !== 'ready') window.__fps.play();
        if (steps > 0) window.__fps.step(steps);
      },
      { pose, steps, state: values.state },
    );
    if (values.eval) {
      const result = await page.evaluate(`(async () => { ${values.eval} })()`);
      if (result !== undefined) console.log(`eval: ${JSON.stringify(result)}`);
    }
    if (values.state === 'paused') await page.evaluate(() => window.__fps.pause());
    // The first frame compiles shaders and uploads textures; the second one is the honest time.
    const first = await page.evaluate(() => window.__fps.render());
    const second = await page.evaluate(() => window.__fps.render());
    await page.screenshot({ path: file, timeout: 120_000 });
    const snapshot = await page.evaluate(() => window.__fps.snapshot());
    const { calls, triangles } = snapshot.render;
    console.log(
      `${file}  ${calls} draw calls  ${triangles} triangles  ` +
        `${second.toFixed(0)} ms per frame (first ${first.toFixed(0)} ms)`,
    );
    if (values.json) console.log(JSON.stringify(snapshot, null, 2));
  }
  return reportProblems();
}
