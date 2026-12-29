// Shared by verify.js, preview.js and khronos.js: where the npm modules are, and opening view.html headless.
//
// Modules come from $WEAPON_NODE_MODULES, or from viewer/node_modules (run `npm ci` here first).
const fs = require('fs');
const http = require('http');
const path = require('path');

const MODULES = process.env.WEAPON_NODE_MODULES || path.join(__dirname, 'node_modules');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json' };

function nodeModule(name) {
  const local = path.join(MODULES, name);
  return fs.existsSync(local) ? local : name; // fall back to a global install (NODE_PATH)
}

function serve(glb, meta) {
  const route = (url) => {
    if (url === '/model.glb') return glb;
    if (url === '/model.meta.json') return meta;
    if (url.startsWith('/node_modules/')) return path.join(MODULES, url.slice('/node_modules/'.length));
    return path.join(__dirname, path.basename(url));
  };
  const server = http.createServer((request, response) => {
    const file = route(decodeURIComponent(request.url.split('?')[0]));
    fs.readFile(file, (error, data) => {
      response.writeHead(error ? 404 : 200, { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream' });
      response.end(data);
    });
  });
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

/** Runs `work(open)`; open(query) loads view.html and returns {page, errors}, errors being everything the page complained about. */
async function withViewer(glb, meta, work) {
  const { chromium } = require(nodeModule('playwright'));
  const server = await serve(path.resolve(glb), path.resolve(meta));
  const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const open = async (query = '') => {
    const page = await browser.newPage();
    const errors = [];
    page.on('console', (m) => {
      const driverNoise = /GL Driver Message|GPU stall/.test(m.text()); // software WebGL complains about every read-back
      if (['error', 'warning'].includes(m.type()) && !driverNoise) errors.push(m.text());
    });
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto(`http://127.0.0.1:${server.address().port}/view.html?${query}`);
    await page.waitForFunction('window.viewer || window.failed', null, { timeout: 120000 });
    const failed = await page.evaluate('window.failed');
    if (failed) throw new Error(`view.html: ${failed}`);
    return { page, errors };
  };
  try {
    return await work(open);
  } finally {
    await browser.close();
    server.close();
  }
}

module.exports = { nodeModule, withViewer };
