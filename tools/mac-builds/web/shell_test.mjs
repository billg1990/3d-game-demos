/**
 * Drives the game inside Electron from outside, through Playwright. Started by run_shell_test.sh.
 *   node shell_test.mjs <work folder with program/> <folder with node_modules/playwright>
 *
 * Mouse and keys go through webContents.sendInputEvent. Playwright's own keyboard skips the step in which Chromium
 * itself reacts to Esc, and would show a pointer that is never released.
 */
import { execFile } from 'node:child_process';
import { appendFileSync, existsSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { promisify } from 'node:util';

const [work, modules] = process.argv.slice(2).map((name) => path.resolve(name));
const { _electron } = createRequire(path.join(modules, 'package.json'))('playwright');

const PROGRAM = path.join(work, 'program/electron');
const PROFILE = path.join(work, 'profile');
const NETLOG = path.join(work, 'network.json');
const TEST_ONLY = [
  '--no-sandbox',
  '--enable-unsafe-swiftshader',
  '--use-gl=angle',
  '--use-angle=swiftshader',
  '--use-fake-device-for-media-stream', // otherwise the microphone is "not found" before it is refused
];
const LOAD_MS = 240_000;
const version = JSON.parse(
  readFileSync(path.join(work, 'program/resources/app/package.json'), 'utf8'),
).version;

let failures = 0;
function check(name, passed, seen) {
  if (!passed) failures += 1;
  console.log(`${passed ? 'ok     ' : 'FAIL   '} ${name}${passed ? '' : `; seen: ${JSON.stringify(seen)}`}`);
}
const same = (name, seen, wanted) => check(name, JSON.stringify(seen) === JSON.stringify(wanted), seen);

const environment = { ...process.env, XDG_CONFIG_HOME: PROFILE, FORESTFPS_LOG: '1' };

async function launch(extra = []) {
  const app = await _electron.launch({
    executablePath: PROGRAM,
    args: [...TEST_ONLY, ...extra],
    env: environment,
  });
  const child = app.process();
  for (const stream of [child.stdout, child.stderr])
    stream.on('data', (data) => appendFileSync(path.join(work, 'program.log'), data));
  const page = await app.firstWindow({ timeout: 90_000 });
  page.setDefaultTimeout(60_000);
  await loaded(page);
  return { app, page, child };
}

const loaded = (page) =>
  page.waitForFunction(() => ['ready', 'error'].includes(document.body?.dataset.state), null, {
    timeout: LOAD_MS,
  });

/** Waits until `read` gives a true value; returns the last value either way. */
async function until(read, ms = 30_000) {
  const end = Date.now() + ms;
  for (;;) {
    const value = await read();
    if (value || Date.now() > end) return value;
    await sleep(200);
  }
}

const state = (page) => page.evaluate(() => document.body.dataset.state);
const lockedTo = (page) => page.evaluate(() => document.pointerLockElement?.id ?? null);
const main = (app, code, argument) => app.evaluate(code, argument);

const send = (app, events) =>
  main(
    app,
    ({ BrowserWindow }, list) => {
      for (const event of list) BrowserWindow.getAllWindows()[0].webContents.sendInputEvent(event);
    },
    events,
  );
const press = (app, keyCode) =>
  send(app, [
    { type: 'keyDown', keyCode },
    { type: 'keyUp', keyCode },
  ]);
const click = (app, x, y, button = 'left', modifiers = []) =>
  send(
    app,
    ['mouseDown', 'mouseUp'].map((type) => ({ type, x, y, button, clickCount: 1, modifiers })),
  );
async function clickOn(app, locator) {
  const box = await locator.boundingBox();
  await click(app, Math.round(box.x + box.width / 2), Math.round(box.y + box.height / 2));
}

/** What the log of the shell says went wrong. */
const complaints = () =>
  readFileSync(path.join(PROFILE, 'Forest FPS/log.txt'), 'utf8')
    .split('\n')
    .filter((line) => /^\S+Z /.test(line) && !/^\S+ (start|diagnostics|page (info|debug)):/.test(line));

/** Addresses that Chromium's network code was asked for, from its own log. */
function networkRequests() {
  const text = readFileSync(NETLOG, 'utf8');
  const log = JSON.parse(text);
  const names = Object.fromEntries(
    Object.entries(log.constants.logEventTypes).map(([name, id]) => [id, name]),
  );
  const found = new Set();
  for (const { type, params } of log.events) {
    if (
      /^(URL_REQUEST_START_JOB|HOST_RESOLVER_MANAGER_REQUEST|TCP_CONNECT_ATTEMPT|UDP_CONNECT)$/.test(
        names[type],
      )
    )
      for (const key of ['url', 'host', 'address'])
        if (params?.[key]) found.add(`${names[type]} ${params[key]}`);
  }
  return [...found];
}

async function firstStart() {
  const { app, page, child } = await launch([`--log-net-log=${NETLOG}`]);
  same('the game loads and reaches its start panel', await state(page), 'ready');
  same('it comes from app://game/index.html', page.url(), 'app://game/index.html');
  const place = await main(app, ({ app: a, BrowserWindow }) => ({
    code: a.getAppPath(),
    data: a.getPath('userData'),
    name: a.getName(),
    version: a.getVersion(),
    windows: BrowserWindow.getAllWindows().map((w) => w.getTitle()),
    web: BrowserWindow.getAllWindows()[0].webContents.getLastWebPreferences(),
  }));
  same(
    'Electron prefers resources/app to default_app.asar',
    place.code,
    path.join(work, 'program/resources/app'),
  );
  same("name and version are the game's", [place.name, place.version], ['Forest FPS', version]);
  same('settings are kept in a folder "Forest FPS"', place.data, path.join(PROFILE, 'Forest FPS'));
  same('one window with the title "Forest FPS"', place.windows, ['Forest FPS']);
  const { sandbox, contextIsolation, nodeIntegration } = place.web;
  same('page is sandboxed and isolated', [sandbox, contextIsolation, nodeIntegration], [true, true, false]);
  const facts = await page.evaluate(() => ({
    secure: isSecureContext,
    node: typeof globalThis.require + typeof globalThis.process,
    webgl2: Boolean(document.createElement('canvas').getContext('webgl2')),
    pictures: Number(document.body.dataset.frame),
  }));
  same(
    'secure page, WebGL 2, no Node in the page',
    [facts.secure, facts.webgl2, facts.node],
    [true, true, 'undefinedundefined'],
  );
  const drawn = await until(() =>
    page.evaluate((before) => Number(document.body.dataset.frame) > before + 2, facts.pictures),
  );
  check('pictures are drawn one after the other', drawn, facts.pictures);
  await menuItems(app);
  await page.screenshot({ path: path.join(work, 'start.png') });

  await page.evaluate(() => {
    window.seen = [];
    for (const type of ['keydown', 'mousedown'])
      window.addEventListener(
        type,
        (event) => {
          window.seen.push(event.code ?? `button ${event.button}`);
          // Noted, but kept from the game: it would draw at High from here on, many times slower.
          if (event.code === 'KeyG') event.stopImmediatePropagation();
        },
        true,
      );
  });
  await main(app, ({ BrowserWindow }) => {
    globalThis.contextMenus = 0;
    BrowserWindow.getAllWindows()[0].webContents.on('context-menu', () => (globalThis.contextMenus += 1));
  });
  await clickOn(app, page.locator('button.start'));
  same('a click on the start button captures the pointer', await until(() => lockedTo(page)), 'game');
  same('and the game is being played', await until(async () => (await state(page)) === 'playing'), true);
  await page.evaluate(() => (window.seen = []));
  const keys = {
    W: 'KeyW',
    A: 'KeyA',
    S: 'KeyS',
    D: 'KeyD',
    R: 'KeyR',
    E: 'KeyE',
    F: 'KeyF',
    B: 'KeyB',
    M: 'KeyM',
    G: 'KeyG',
  };
  Object.assign(keys, { Space: 'Space', F3: 'F3', '`': 'Backquote', Tab: 'Tab', Up: 'ArrowUp' });
  for (const key of Object.keys(keys)) await press(app, key);
  await click(app, 500, 400);
  await click(app, 500, 400, 'right');
  await click(app, 500, 400, 'left', ['control']);
  const wanted = [...Object.values(keys), 'button 0', 'button 2', 'button 0'];
  await until(() => page.evaluate((n) => window.seen.length >= n, wanted.length));
  same('all keys and mouse buttons of the game reach it', await page.evaluate(() => window.seen), wanted);
  same('right click and Ctrl+click open no menu', await main(app, () => globalThis.contextMenus), 0);
  await until(() => page.evaluate((n) => Number(document.body.dataset.frame) > n + 40, facts.pictures), 8000);
  await page.screenshot({ path: path.join(work, 'playing.png') });
  await press(app, 'Escape');
  same('Esc releases the pointer', await until(async () => (await lockedTo(page)) === null), true);
  same('and the game pauses', await until(async () => (await state(page)) === 'paused'), true);
  await page.screenshot({ path: path.join(work, 'paused.png') });

  await clickOn(app, page.getByRole('button', { name: 'Fullscreen' }));
  const full = () => page.evaluate(() => document.fullscreenElement !== null);
  same("the game's Fullscreen button works", await until(full), true);
  await press(app, 'Escape');
  same('Esc leaves full screen', await until(async () => !(await full())), true);
  const kept = await page.evaluate(() => {
    localStorage.setItem('shell-test', 'kept');
    return Object.keys(localStorage).length;
  });
  check('the game stored its settings', kept > 1, kept);

  const ended = new Promise((resolve) => child.once('exit', resolve));
  await main(app, ({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].close());
  same('closing the window quits the app', await Promise.race([ended, sleep(20_000, 'still running')]), 0);
  same('no error, warning, missing file or failed request', complaints(), []);
  same('no request, name lookup or connection to any address', networkRequests(), []);
}

async function menuItems(app) {
  const menu = await main(app, ({ Menu }) =>
    Menu.getApplicationMenu().items.map(({ label, submenu }) => ({
      label,
      items: submenu.items.filter((item) => item.type !== 'separator').map((item) => item.label),
      keys: submenu.items.map((item) => item.accelerator).filter(Boolean),
    })),
  );
  same(
    'menus',
    menu.map(({ label }) => label),
    ['Forest FPS', 'Game', 'Edit', 'View', 'Window'],
  );
  const game = ['Restart', 'Run Benchmark', 'Back to the Game', 'Save Diagnostics...'];
  same('the Game menu', menu[1].items, game);
  const bare = menu.flatMap(({ keys }) => keys).filter((key) => !/(Cmd|Command|Ctrl|Control)/.test(key));
  same('no menu shortcut takes a key from the game (F11 exists on Linux only)', bare, ['F11']);
}

async function secondStart() {
  const { app, page } = await launch();
  same(
    'settings survive a restart of the app',
    await page.evaluate(() => localStorage.getItem('shell-test')),
    'kept',
  );

  const second = await promisify(execFile)(PROGRAM, TEST_ONLY, { env: environment, timeout: 30_000 }).then(
    () => 'ended',
    (error) => `failed: ${error.message}`,
  );
  const windows = await main(app, ({ BrowserWindow }) => BrowserWindow.getAllWindows().length);
  same('a second start ends itself and opens no second window', [second, windows], ['ended', 1]);

  const choose = (label) =>
    main(
      app,
      ({ Menu }, text) =>
        Menu.getApplicationMenu()
          .items[1].submenu.items.find((i) => i.label === text)
          .click(),
      label,
    );
  await choose('Run Benchmark');
  same('the menu opens the benchmark', await until(async () => page.url().endsWith('?bench=1')), true);
  await benchmarkResults(app, page);
  await choose('Back to the Game');
  same(
    'the menu leads back to the game',
    await until(async () => page.url() === 'app://game/index.html'),
    true,
  );
  await loaded(page);

  await attempts(app, page);
  await diagnostics(app, choose);
  await app.close();
}

async function benchmarkResults(app, page) {
  // One short pass; the full benchmark takes minutes with software drawing.
  await page.goto('app://game/index.html?bench=1&benchSeconds=2&benchQuality=low');
  const copyButton = page.getByRole('button', { name: 'Copy results' });
  await copyButton.waitFor({ timeout: LOAD_MS });
  await page.screenshot({ path: path.join(work, 'benchmark.png') });
  await clickOn(app, copyButton);
  const copied = await until(() =>
    main(app, ({ clipboard }) => clipboard.readText()).then((text) => text.startsWith('{') && text),
  );
  check('"Copy results" reaches the clipboard', copied && 'passes' in JSON.parse(copied), copied);
  const file = path.join(work, 'benchmark.json');
  await main(
    app,
    ({ session }, target) =>
      session.defaultSession.once('will-download', (_event, item) => {
        globalThis.saveDialog = item.getSaveDialogOptions().defaultPath;
        item.setSavePath(target); // instead of the dialog, which nobody could answer here
      }),
    file,
  );
  await clickOn(app, page.getByRole('button', { name: 'Download results' }));
  await until(() => existsSync(file));
  await sleep(500);
  check('"Download results" saves the same text', readFileSync(file, 'utf8') === copied, null);
  const offered = await main(app, () => globalThis.saveDialog);
  check(
    'and would offer a file name in Downloads',
    /forest-fps-benchmark-.*\.json$/.test(offered ?? ''),
    offered,
  );
}

/** Things the page must not be able to do. */
async function attempts(app, page) {
  const outcome = await page.evaluate(async () => {
    const result = (promise) => promise.then(String, (error) => error.name);
    const status = (address) => fetch(address).then((r) => r.status);
    return {
      fetch: await result(fetch('https://example.com/planted')),
      image: await new Promise((done) => {
        const image = new Image();
        image.onload = () => done('loaded');
        image.onerror = () => done('error');
        image.src = 'http://example.com/planted.png';
      }),
      window: String(window.open('https://example.com/planted-window')),
      camera: await result(navigator.mediaDevices.getUserMedia({ audio: true })),
      notifications: await Notification.requestPermission(),
      outside: await Promise.all(
        ['..%2fmain.js', '%2e%2e%2fpackage.json', 'nothing.png', 'assets', '%00', '..%5cmain.js'].map(
          (name) => status(`app://game/${name}`),
        ),
      ),
    };
  });
  same(
    'a planted fetch and a planted picture get nothing',
    [outcome.fetch, outcome.image],
    ['TypeError', 'error'],
  );
  same('a new window is refused', outcome.window, 'null');
  same(
    'microphone and notifications are refused',
    [outcome.camera, outcome.notifications],
    ['NotAllowedError', 'denied'],
  );
  same('only existing files of the game are served', outcome.outside, Array(6).fill(404));
  await page.evaluate(() => void (location.href = 'https://example.com/planted-page'));
  await sleep(1000);
  same('the window does not leave the game', page.url(), 'app://game/index.html');
  const lookup = await main(app, ({ session }) =>
    session
      .fromPartition('test')
      .fetch('https://example.com/planted-behind')
      .then(String, (error) => error.message),
  );
  same('requests that bypass the page filter cannot find any host', lookup, 'net::ERR_NAME_NOT_RESOLVED');
  const log = complaints().join('\n');
  const noted = ['planted', 'planted.png', 'planted-window', 'planted-page'].filter((name) =>
    log.includes(`example.com/${name}`),
  );
  same('every attempt is in the log', noted.length, 4);
}

async function diagnostics(app, choose) {
  const file = path.join(work, 'diagnostics.txt');
  await main(
    app,
    ({ dialog }, filePath) => {
      dialog.showSaveDialog = () => Promise.resolve({ canceled: false, filePath });
    },
    file,
  );
  await choose('Save Diagnostics...');
  await until(() => existsSync(file) && readFileSync(file, 'utf8').length > 0);
  const text = readFileSync(file, 'utf8');
  const parts = [
    `Forest FPS ${version}`,
    'Chromium ',
    'Graphics features: ',
    'Graphics: ',
    'blocked request: ',
  ];
  same(
    'the diagnostics name version, Chromium, graphics and messages',
    parts.filter((part) => !text.includes(part)),
    [],
  );
  console.log(`info    ${text.split('\n')[2]}; diagnostics ${text.length} bytes`);
}

try {
  await firstStart();
  await secondStart();
} catch (error) {
  failures += 1;
  console.log(`FAIL    the test could not go on: ${error.message.split('\n')[0]}`);
  console.error(error);
}
process.exit(failures ? 1 : 0);
