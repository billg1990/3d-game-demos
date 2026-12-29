import { createReadStream, readFileSync, statSync } from 'node:fs';
import { defineConfig, type Plugin } from 'vite';
import { mimeType, resolveInside } from './scripts/lib/safe-path.mjs';

/**
 * Lets the dev server use asset folders from elsewhere without copying them into `public/`:
 *   FOREST_KIT_DIR=out/dev-kit/forest WEAPONS_DIR=/some/folder npm run dev
 * A replaced folder is replaced completely: files missing from it are 404.
 */
function assetFolderOverrides(): Plugin {
  const mounts = [
    { at: '/assets/forest/', dir: process.env.FOREST_KIT_DIR },
    { at: '/assets/weapons/', dir: process.env.WEAPONS_DIR },
  ];
  return {
    name: 'asset-folder-overrides',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const urlPath = (request.url ?? '/').split(/[?#]/, 1)[0] ?? '/';
        const mount = mounts.find(({ at, dir }) => dir && urlPath.startsWith(at));
        if (!mount?.dir) return next();
        const file = resolveInside(mount.dir, urlPath.slice(mount.at.length));
        const info = file ? statSync(file, { throwIfNoEntry: false }) : undefined;
        if (!file || !info?.isFile()) {
          response.writeHead(404).end();
          return;
        }
        response.writeHead(200, { 'content-type': mimeType(file), 'content-length': info.size });
        if (request.method === 'HEAD') response.end();
        else createReadStream(file).pipe(response);
      });
    },
  };
}

const { version } = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')) as {
  version: string;
};

// `base: './'` keeps every URL in the build relative, so `dist/` works from any static server
// and from any sub-path. `appType: 'mpa'` makes the dev server answer 404 for missing files
// instead of serving index.html, which the asset fallbacks rely on.
export default defineConfig({
  base: './',
  appType: 'mpa',
  plugins: [assetFolderOverrides()],
  // Read in src/app/buildInfo.ts; the benchmark reports them.
  define: {
    __APP_VERSION__: JSON.stringify(version),
    __BUILD_TIME__: JSON.stringify(new Date().toISOString()),
  },
  build: {
    target: 'es2022',
    // Only developer tools read source maps, and they are a fifth of the build. For a build with them:
    // `npm run build:maps`. The dev server always has them.
    sourcemap: false,
    chunkSizeWarningLimit: 1500,
  },
  server: { host: '127.0.0.1', port: 5173, strictPort: false },
  preview: { host: '127.0.0.1', port: 4173, strictPort: false },
});
