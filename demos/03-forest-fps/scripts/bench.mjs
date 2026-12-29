/**
 * Runs the game's benchmark (`?bench=1`) in a browser and prints its result as JSON.
 * `node scripts/bench.mjs --help`. The numbers mean something only on a computer with a graphics chip.
 */
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { parseArgs } from 'node:util';
import {
  collectProblems,
  COMMON_OPTIONS,
  gameUrl,
  QUALITIES,
  readCommon,
  withGamePage,
} from './lib/browser-run.mjs';

const USAGE = `Measures how fast this computer runs the built game (run "npm run build" first).

  node scripts/bench.mjs [options]

  --seconds <n>       measured seconds per quality level (default: 15)
  --quality <list>    levels to measure, for example low,high (default: low,medium,high)
  --headed            show the browser window. Use this on a real computer: a hidden browser may draw
                      without the graphics chip
  --size <WxH>        page size (default: 1280x720)
  --scale <n>         device pixel ratio, 2 = a Retina screen (default: 1)
  --kit <dir>         use this folder as assets/forest/
  --weapons <dir>     use this folder as assets/weapons/
  --dist <dir>        build to measure (default: dist)
  --noassets          pretend all assets are missing
  --params 'a=b&c=d'  more URL parameters
  --out <file>        also write the JSON to this file
  --picture <file>    also save a picture of the result panel
  --help

Prints progress to the error output and only the JSON to the standard output.
Exits with 1 when the page reported an error.`;

/** How the game's result line starts on the console. */
const RESULT = '{"kind":"forest-fps-benchmark"';

const { values } = parseArgs({
  options: {
    ...COMMON_OPTIONS,
    seconds: { type: 'string', default: '15' },
    quality: { type: 'string', default: QUALITIES.join(',') },
    headed: { type: 'boolean', default: false },
    out: { type: 'string' },
    picture: { type: 'string' },
  },
});

if (values.help) {
  console.log(USAGE);
} else {
  process.exitCode = await run().catch((error) => {
    console.error(`bench failed: ${error.message}`);
    return 1;
  });
}

async function run() {
  const seconds = Number(values.seconds);
  if (!(seconds >= 0.5 && seconds <= 120))
    throw new Error(`--seconds must be 0.5 to 120, got "${values.seconds}"`);
  const levels = values.quality.split(',');
  const unknown = levels.filter((name) => !QUALITIES.includes(name));
  if (unknown.length) throw new Error(`--quality: unknown level "${unknown.join(', ')}"`);
  const view = await readCommon(values);
  return withGamePage(values, view, (page, baseUrl) => measure(page, baseUrl, seconds, levels), values);
}

async function measure(page, baseUrl, seconds, levels) {
  const problems = collectProblems(page);
  const url = gameUrl(baseUrl, values, {
    bench: '1',
    benchSeconds: String(seconds),
    benchQuality: levels.join(','),
  });
  // Loading, and per level its warm-up, the measured part, and the giving up of a slow machine.
  const timeout = 120_000 + levels.length * (seconds * 1000 + 60_000);
  const line = page.waitForEvent('console', {
    predicate: (message) => message.text().startsWith(RESULT),
    timeout,
  });
  console.error(`measuring ${levels.join(', ')} for ${seconds} s each ...`);
  await page.goto(url);
  const result = JSON.parse((await line).text());
  const json = JSON.stringify(result, null, 2);
  console.log(json);
  console.error(result.advice.text);
  if (values.out) await save(values.out, (file) => writeFile(file, `${json}\n`));
  if (values.picture) await save(values.picture, (file) => page.screenshot({ path: file, timeout: 120_000 }));
  for (const text of problems) console.error(`ERROR: ${text}`);
  return problems.size > 0 ? 1 : 0;
}

async function save(file, write) {
  await mkdir(path.dirname(path.resolve(file)), { recursive: true });
  await write(file);
}
