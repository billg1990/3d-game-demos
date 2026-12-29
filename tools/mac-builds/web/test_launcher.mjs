/**
 * Tests the browser launcher's Linux build: same source as the Mac program.
 *   node test_launcher.mjs <launcher> <dist it was built from> <folder with node_modules/playwright>
 * Uses ports 8040 to 8049. Prints "ok", "SKIPPED" and "FAIL" lines; exit code 1 after a failure.
 */
import { execFile } from 'node:child_process';
import { chmodSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import http from 'node:http';
import { createRequire } from 'node:module';
import { networkInterfaces, tmpdir } from 'node:os';
import path from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { promisify } from 'node:util';

const [launcher, dist, modules] = process.argv.slice(2).map((name) => path.resolve(name));
const PORT = 8040;
const IDLE_SECONDS = 25;
const TYPES = {
  html: 'text/html; charset=utf-8',
  js: 'text/javascript; charset=utf-8',
  css: 'text/css; charset=utf-8',
  json: 'application/json; charset=utf-8',
  md: 'text/plain; charset=utf-8',
  png: 'image/png',
  jpg: 'image/jpeg',
  glb: 'model/gltf-binary',
};

let failures = 0;
function same(name, seen, wanted) {
  const passed = JSON.stringify(seen) === JSON.stringify(wanted);
  if (!passed) failures += 1;
  console.log(`${passed ? 'ok     ' : 'FAIL   '} ${name}${passed ? '' : `; seen: ${JSON.stringify(seen)}`}`);
}

/** A raw request, because fetch() tidies paths such as "/../x" before sending them. */
const get = (port, target, method = 'GET') =>
  new Promise((resolve, reject) => {
    const request = http.request(
      { host: '127.0.0.1', port, path: target, method, agent: false },
      (response) => {
        const parts = [];
        response.on('data', (part) => parts.push(part));
        response.on('end', () =>
          resolve({ status: response.statusCode, headers: response.headers, body: Buffer.concat(parts) }),
        );
      },
    );
    request.on('error', reject);
    request.end();
  });

const folder = mkdtempSync(path.join(tmpdir(), 'launcher-test-'));
const opened = path.join(folder, 'opened.txt');
const opener = path.join(folder, 'open'); // stands in for /usr/bin/open
writeFileSync(opener, `#!/bin/sh\necho "$1" >>'${opened}'\n`);
chmodSync(opener, 0o755);
writeFileSync(opened, '');

const start = () =>
  promisify(execFile)(launcher, ['-port', String(PORT), '-idle', `${IDLE_SECONDS}s`, '-open-with', opener], {
    timeout: 20_000,
  });

const other = http.createServer((_request, response) => response.end('something else'));
await new Promise((resolve) => other.listen(PORT, '127.0.0.1', resolve));
try {
  await tests();
} catch (error) {
  failures += 1;
  console.log(`FAIL    the test could not go on: ${error.message.split('\n')[0]}`);
} finally {
  other.close();
  other.closeAllConnections();
  rmSync(folder, { recursive: true });
}
process.exit(failures ? 1 : 0);

async function tests() {
  const port = PORT + 1;
  const address = `http://127.0.0.1:${port}/`;
  await start();
  await start();
  const openings = readFileSync(opened, 'utf8').trim().split('\n');
  same('a port in use is passed over; a second start opens the same address again', openings, [
    address,
    address,
  ]);
  const next = await get(PORT + 2, '/').then(
    () => 'answers',
    () => 'free',
  );
  same('there is only one server', next, 'free');

  const names = readdirSync(dist, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => path.relative(dist, path.join(entry.parentPath, entry.name)));
  const wrong = [];
  for (const name of names) {
    const { status, headers, body } = await get(port, `/${name}`);
    const type = TYPES[name.split('.').at(-1)] ?? 'application/octet-stream';
    const right =
      status === 200 && headers['content-type'] === type && headers['cache-control'] === 'no-store';
    if (!right || !body.equals(readFileSync(path.join(dist, name))))
      wrong.push([name, status, headers['content-type']]);
  }
  same(`all ${names.length} files are served with the right content and type`, wrong, []);
  const home = await get(port, '/');
  same('the bare address is the page', home.body.equals(readFileSync(path.join(dist, 'index.html'))), true);
  const outside = [
    '/assets/',
    '/assets',
    '/nothing.png',
    '/../main.go',
    '/..%2fmain.go',
    '/assets/../../go.mod',
  ];
  const statuses = [];
  for (const target of outside) statuses.push((await get(port, target)).status);
  same(
    'folders, missing files and paths outside the game give 404',
    statuses,
    outside.map(() => 404),
  );
  same('nothing can be sent to it', (await get(port, '/', 'POST')).status, 405);
  const ours = Object.values(networkInterfaces())
    .flat()
    .find((entry) => entry.family === 'IPv4' && !entry.internal);
  if (ours) {
    const reached = await new Promise((resolve) => {
      const request = http.get({ host: ours.address, port, timeout: 3000 }, () => resolve('reached'));
      request.on('timeout', () => request.destroy());
      request.on('error', () => resolve('refused'));
    });
    same('other computers cannot reach it', reached, 'refused');
  } else console.log('SKIPPED other computers cannot reach it: this machine has no network address to try');

  await playInBrowser(address);

  await sleep((IDLE_SECONDS * 1.25 + 3) * 1000);
  const after = await get(port, '/').then(
    () => 'answers',
    () => 'ended',
  );
  same('the server ends by itself when nobody asks for anything', after, 'ended');
}

async function playInBrowser(address) {
  const { chromium } = createRequire(path.join(modules, 'package.json'))('playwright');
  const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader'] }).catch((error) => {
    console.log(`SKIPPED the game from the launcher in Chromium: ${error.message.split('\n')[0]}`);
    return null;
  });
  if (!browser) return;
  try {
    const page = await browser.newPage();
    const problems = [];
    page.on('pageerror', (error) => problems.push(error.message));
    page.on('console', (message) => message.type() === 'error' && problems.push(message.text()));
    page.on('requestfailed', (request) => problems.push(`failed: ${request.url()}`));
    await page.goto(`${address}?quality=low`);
    const loaded = () => ['ready', 'error'].includes(document.body?.dataset.state);
    await page.waitForFunction(loaded, null, { timeout: 240_000 });
    same(
      'the game loads in Chromium from the launcher',
      await page.evaluate(() => document.body.dataset.state),
      'ready',
    );
    same('without errors', problems, []);
  } finally {
    await browser.close();
  }
}
