/**
 * The Mac app's own code: one window that shows the web game from the folder `dist` beside this file.
 *
 * Runs unchanged inside the official Electron download (tools/mac-builds/build_demo03.sh puts it there).
 * No dependencies, no listening socket, no network: the page is handed out through the address app://game/.
 */
/* global require, process, __dirname, Response, URL, console */
/* eslint-disable @typescript-eslint/no-require-imports -- Electron starts this file directly, as CommonJS */
'use strict';

const { app, BrowserWindow, Menu, dialog, protocol, screen, session } = require('electron');
const { appendFileSync, writeFileSync } = require('node:fs');
const { readFile } = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');

const NAME = 'Forest FPS';
const HOME = 'app://game/index.html';
const BENCHMARK = `${HOME}?bench=1`;
const GAME_FILES = path.join(__dirname, 'dist');

// What the game asks for; everything else (camera, location, notifications...) is refused.
const PERMISSIONS = new Set(['pointerLock', 'fullscreen', 'clipboard-sanitized-write']);

const CONTENT_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.md': 'text/plain; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
  '.glb': 'model/gltf-binary',
  '.wasm': 'application/wasm',
};

/** @type {BrowserWindow | null} */
let gameWindow = null;

// ---- Diagnostics: the last messages, for a report the player can send back ----------------------

const MAX_LINES = 500;
const lines = [];
/** With FORESTFPS_LOG=1 every line also goes to the terminal and to this file, in case the app dies. */
let logFile = null;

function note(kind, text) {
  const line = `${new Date().toISOString()} ${kind}: ${text}`.slice(0, 20_000);
  lines.push(line);
  if (lines.length > MAX_LINES) lines.shift();
  if (!logFile) return;
  console.log(line);
  try {
    appendFileSync(logFile, `${line}\n`);
  } catch {
    logFile = null; // A log that cannot be written must not stop the game.
  }
}

async function diagnostics() {
  const { electron, chrome, node } = process.versions;
  const gpu = await app.getGPUInfo('basic').catch((error) => `not available: ${error.message}`);
  const display = screen.getPrimaryDisplay();
  return [
    `${NAME} ${app.getVersion()}`,
    `System: ${process.platform} ${process.getSystemVersion()} ${process.arch}, ${os.cpus()[0]?.model ?? '?'}, ` +
      `${Math.round(os.totalmem() / 2 ** 30)} GB`,
    `Electron ${electron}, Chromium ${chrome}, Node ${node}`,
    `Display: ${display.size.width} x ${display.size.height}, scale ${display.scaleFactor}, ` +
      `${display.displayFrequency} Hz`,
    `Graphics features: ${JSON.stringify(app.getGPUFeatureStatus(), null, 2)}`,
    `Graphics: ${JSON.stringify(gpu, null, 2)}`,
    `Last ${lines.length} messages:`,
    ...lines,
    '',
  ].join('\n');
}

async function saveDiagnostics() {
  const { filePath } = await dialog.showSaveDialog(gameWindow, {
    title: 'Save diagnostics',
    defaultPath: path.join(app.getPath('desktop'), 'forest-fps-diagnostics.txt'),
  });
  if (!filePath) return;
  try {
    writeFileSync(filePath, await diagnostics());
  } catch (error) {
    dialog.showErrorBox('The diagnostics could not be saved', error.message);
  }
}

// ---- The game's files ----------------------------------------------------------------------------

/** The file that an address means, or null if it lies outside the game's folder. */
function gameFile(address) {
  const { host, pathname } = new URL(address);
  let name;
  try {
    name = decodeURIComponent(pathname);
  } catch {
    return null;
  }
  if (host !== 'game' || /[\\\0]/.test(name) || name.split('/').includes('..')) return null;
  return path.join(GAME_FILES, name === '/' ? 'index.html' : name);
}

async function serve(request) {
  const file = gameFile(request.url);
  try {
    if (!file) throw new Error('outside the game');
    const body = await readFile(file);
    const type = CONTENT_TYPES[path.extname(file).toLowerCase()] ?? 'application/octet-stream';
    return new Response(body, { headers: { 'content-type': type, 'content-length': String(body.length) } });
  } catch {
    note('missing file', request.url);
    return new Response('Not found', { status: 404, headers: { 'content-type': 'text/plain' } });
  }
}

// ---- Nothing goes to the network -----------------------------------------------------------------

function isGameAddress(address) {
  return URL.canParse(address) && new URL(address).protocol === 'app:' && new URL(address).host === 'game';
}

/** Requests of pages. Chromium's own traffic is stopped by the switches at the end of this file. */
function blockNetwork() {
  const { webRequest } = session.defaultSession;
  webRequest.onBeforeRequest(({ url }, answer) => {
    const cancel = !/^(app|data|blob|devtools):/.test(url);
    if (cancel) note('blocked request', url);
    answer({ cancel });
  });
  // Only where Chromium brings its own spell checker (not on the Mac) this stops the download of its word lists.
  session.defaultSession.setSpellCheckerLanguages([]);
  webRequest.onErrorOccurred(({ url, error }) => note('failed request', `${error} ${url.slice(0, 500)}`));
}

function limitPermissions() {
  const allowed = (contents, permission) =>
    PERMISSIONS.has(permission) && contents !== null && isGameAddress(contents.getURL());
  session.defaultSession.setPermissionRequestHandler((contents, permission, answer) => {
    const yes = allowed(contents, permission);
    if (!yes) note('permission refused', permission);
    answer(yes);
  });
  session.defaultSession.setPermissionCheckHandler(allowed);
}

/** Every page of this app, whatever opened it, stays in the game. */
function keepInGame(contents) {
  const stay = (event) => {
    if (isGameAddress(event.url)) return;
    note('blocked navigation', event.url);
    event.preventDefault();
  };
  contents.on('will-frame-navigate', stay);
  contents.on('will-redirect', stay);
  contents.on('will-attach-webview', (event) => event.preventDefault());
  contents.setWindowOpenHandler(({ url }) => {
    note('blocked window', url);
    return { action: 'deny' };
  });
}

// ---- Window and menu -----------------------------------------------------------------------------

function openWindow() {
  const { width, height } = screen.getPrimaryDisplay().workAreaSize;
  gameWindow = new BrowserWindow({
    title: NAME,
    width: Math.min(1440, width),
    height: Math.min(900, height),
    minWidth: 800,
    minHeight: 500,
    backgroundColor: '#10160f', // the page's own background, so that nothing flashes white
    webPreferences: { contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: false },
  });
  const { webContents } = gameWindow;
  gameWindow.on('page-title-updated', (event) => event.preventDefault());
  gameWindow.on('closed', () => (gameWindow = null));
  webContents.on('console-message', ({ level, message }) => note(`page ${level}`, message));
  webContents.on('did-fail-load', (_event, code, text, url) => {
    if (code !== -3) note('page not loaded', `${text} (${code}) ${url}`); // -3: another page was asked for meanwhile
  });
  webContents.on('unresponsive', () => note('page', 'does not respond'));
  webContents.on('render-process-gone', (_event, { reason, exitCode }) => {
    note('page stopped', `${reason} (${exitCode})`);
    if (reason !== 'clean-exit') void offerRestart();
  });
  show(HOME);
}

/** Loads an address of the game; failures are noted by `did-fail-load`. */
function show(address) {
  gameWindow?.loadURL(address).catch(() => {});
}

async function offerRestart() {
  if (!gameWindow) return;
  const { response } = await dialog.showMessageBox(gameWindow, {
    type: 'error',
    message: 'The game stopped unexpectedly.',
    detail: 'You can start it again. The diagnostics help to find the reason.',
    buttons: ['Start Again', 'Save Diagnostics...', 'Quit'],
    defaultId: 0,
  });
  if (response === 2) return app.quit();
  if (response === 1) await saveDiagnostics();
  show(HOME);
}

/**
 * Shortcuts use Cmd (Ctrl elsewhere) or none at all: a bare key would be taken away from the game. Restart has none,
 * because Cmd lies beside the space bar and Cmd+R would be hit by accident while jumping and reloading.
 */
function createMenu() {
  const mac = process.platform === 'darwin';
  const separator = { type: 'separator' };
  return Menu.buildFromTemplate([
    {
      label: NAME,
      submenu: [
        { role: 'about', label: `About ${NAME}` },
        separator,
        ...(mac ? [{ role: 'hide' }, { role: 'hideOthers' }, { role: 'unhide' }, separator] : []),
        { role: 'quit', label: `Quit ${NAME}` },
      ],
    },
    {
      label: 'Game',
      submenu: [
        { label: 'Restart', click: () => gameWindow?.webContents.reload() },
        separator,
        { label: 'Run Benchmark', click: () => show(BENCHMARK) },
        { label: 'Back to the Game', click: () => show(HOME) },
        separator,
        { label: 'Save Diagnostics...', click: () => void saveDiagnostics() },
      ],
    },
    // Without this, Cmd+C does nothing in the benchmark's result text.
    { label: 'Edit', submenu: [{ role: 'copy' }] },
    {
      label: 'View',
      submenu: [{ role: 'togglefullscreen' }, separator, { role: 'toggleDevTools' }],
    },
    { label: 'Window', role: 'window', submenu: [{ role: 'minimize' }, { role: 'close' }] },
  ]);
}

// ---- Start ---------------------------------------------------------------------------------------

function start() {
  const { electron } = process.versions;
  if (process.env.FORESTFPS_LOG === '1') {
    logFile = path.join(app.getPath('userData'), 'log.txt');
    writeFileSync(logFile, '');
  }
  note('start', `${NAME} ${app.getVersion()}, Electron ${electron}, ${process.platform} ${process.arch}`);
  blockNetwork();
  limitPermissions();
  protocol.handle('app', serve);
  session.defaultSession.on('will-download', (_event, item) => {
    // "Download results" of the benchmark: ask where to put the file.
    item.setSaveDialogOptions({ defaultPath: path.join(app.getPath('downloads'), item.getFilename()) });
  });
  app.setAboutPanelOptions({
    applicationName: NAME,
    applicationVersion: app.getVersion(),
    version: `Electron ${electron}`,
    copyright: 'A demo made by AI agents. MIT licence.',
  });
  Menu.setApplicationMenu(createMenu());
  openWindow();
  if (logFile) void diagnostics().then((text) => note('diagnostics', text));
}

// Settings live in ~/Library/Application Support/Forest FPS/. Must be set before anything uses the folder.
app.setName(NAME);
app.setPath('userData', path.join(app.getPath('appData'), NAME));

// No name can be looked up and no proxy is asked, so neither a page nor Chromium itself reaches the outside.
app.commandLine.appendSwitch('host-resolver-rules', 'MAP * ~NOTFOUND');
app.commandLine.appendSwitch('no-proxy-server');
// Chromium would keep a key for encrypted cookies in the Mac's keychain, and macOS might ask for a password.
app.commandLine.appendSwitch('use-mock-keychain');

protocol.registerSchemesAsPrivileged([
  {
    scheme: 'app',
    privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: true, stream: true },
  },
]);

if (app.requestSingleInstanceLock()) {
  app.on('second-instance', () => {
    if (gameWindow?.isMinimized()) gameWindow.restore();
    gameWindow?.focus();
  });
  app.on('web-contents-created', (_event, contents) => keepInGame(contents));
  app.on('child-process-gone', (_event, { type, reason, exitCode }) => {
    if (reason !== 'clean-exit') note('helper stopped', `${type}: ${reason} (${exitCode})`);
  });
  app.on('window-all-closed', () => app.quit()); // on the Mac too: one window, one game
  void app.whenReady().then(start);
} else {
  app.quit();
}
