/**
 * A small web server for the built game. No dependencies: `node scripts/static-server.mjs`.
 *
 * It exists because a browser refuses to run the game from a file:// address. It also lets tests
 * serve the build below a path prefix and swap in other asset folders. Also importable:
 * `const server = await startServer({ root: 'dist' }); ... await server.close();`
 */
import { createReadStream } from 'node:fs';
import { stat } from 'node:fs/promises';
import http from 'node:http';
import path from 'node:path';
import { pipeline } from 'node:stream';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { mimeType, normalizePrefix, resolveInside } from './lib/safe-path.mjs';

const PROJECT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const USAGE = `Serves the built game (run "npm run build" first).

  node scripts/static-server.mjs [options]

  --root <dir>      folder to serve (default: dist of this project)
  --port <n>        port; 0 picks a free one (default: 8030, or a free one when it is taken)
  --prefix <path>   serve below this path (default: /)
  --kit <dir>       use this folder as assets/forest/
  --weapons <dir>   use this folder as assets/weapons/
  --host <address>  address to listen on (default: 127.0.0.1, this computer only)`;

/**
 * @param {{ root?: string, port?: number, prefix?: string, host?: string, kit?: string | null, weapons?: string | null }} [options]
 */
export async function startServer(options = {}) {
  const root = path.resolve(options.root ?? path.join(PROJECT, 'dist'));
  const prefix = normalizePrefix(options.prefix ?? '/');
  const host = options.host ?? '127.0.0.1';
  /** An overlay replaces the whole folder: files missing from it are missing. */
  const mounts = [
    { at: 'assets/forest/', dir: options.kit },
    { at: 'assets/weapons/', dir: options.weapons },
  ].filter((mount) => mount.dir);

  const locate = (urlPath) => {
    if (!urlPath.startsWith(prefix)) return null;
    const relative = urlPath.slice(prefix.length);
    const mount = mounts.find(({ at }) => relative.startsWith(at));
    if (mount) return resolveInside(mount.dir, relative.slice(mount.at.length));
    return resolveInside(
      root,
      relative === '' || relative.endsWith('/') ? `${relative}index.html` : relative,
    );
  };

  const server = http.createServer(async (request, response) => {
    const fail = (status, headers = {}) => {
      response.writeHead(status, { 'content-type': 'text/plain; charset=utf-8', ...headers });
      response.end(request.method === 'HEAD' ? undefined : `${status} ${http.STATUS_CODES[status]}\n`);
    };
    if (request.method !== 'GET' && request.method !== 'HEAD') return fail(405, { allow: 'GET, HEAD' });
    // Not `new URL()`: that would resolve '..' before we can see it.
    const urlPath = (request.url ?? '/').split(/[?#]/, 1)[0];
    if (prefix !== '/' && (urlPath === '/' || `${urlPath}/` === prefix)) {
      return fail(302, { location: prefix });
    }
    const file = locate(urlPath);
    const info = file ? await stat(file).catch(() => null) : null;
    if (!info?.isFile()) return fail(404);
    response.writeHead(200, {
      'content-type': mimeType(file),
      'content-length': info.size,
      'cache-control': 'no-cache',
    });
    if (request.method === 'HEAD') return response.end();
    pipeline(createReadStream(file), response, () => {});
  });

  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(options.port ?? 0, host, resolve);
  });
  const { port } = server.address();
  return {
    url: `http://${host.includes(':') ? `[${host}]` : host}:${port}${prefix}`,
    port,
    close: () =>
      new Promise((resolve) => {
        server.close(resolve);
        server.closeAllConnections();
      }),
  };
}

async function main() {
  const { values } = parseArgs({
    options: {
      root: { type: 'string' },
      port: { type: 'string' },
      prefix: { type: 'string' },
      host: { type: 'string' },
      kit: { type: 'string' },
      weapons: { type: 'string' },
      help: { type: 'boolean', short: 'h' },
    },
  });
  if (values.help) return console.log(USAGE);
  const root = path.resolve(values.root ?? path.join(PROJECT, 'dist'));
  if (!(await stat(path.join(root, 'index.html')).catch(() => null))) {
    throw new Error(`${root} has no index.html. Run "npm run build" first.`);
  }
  const options = { ...values, root };
  let server;
  if (values.port !== undefined) {
    const port = Number(values.port);
    if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error(`bad port "${values.port}"`);
    server = await startServer({ ...options, port });
  } else {
    server = await startServer({ ...options, port: 8030 }).catch((error) => {
      if (error.code !== 'EADDRINUSE') throw error;
      return startServer({ ...options, port: 0 });
    });
  }
  console.log(
    `Forest FPS is running at ${server.url}\nOpen that address in a browser. Press Ctrl+C to stop.`,
  );
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
