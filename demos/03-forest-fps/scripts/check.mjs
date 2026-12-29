/**
 * The project's single gate: runs every check in order and stops at the first failure.
 * `npm run check`, or `node scripts/check.mjs --help`.
 */
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readOptions, runStages, testEnvironment, USAGE } from './lib/check-core.mjs';

const PROJECT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const AUDIT = path.join(PROJECT, 'scripts/asset-audit.mjs');

/** Runs a program; returns null when it succeeded, else its output. */
function run(command, args, { env = {}, shell = false } = {}) {
  const result = spawnSync(command, args, {
    cwd: PROJECT,
    encoding: 'utf8',
    env: { ...process.env, ...env },
    maxBuffer: 64 * 1024 * 1024,
    shell,
  });
  if (result.error) return `${command} could not be started: ${result.error.message}`;
  return result.status === 0 ? null : `${result.stdout}${result.stderr}`;
}

/** Runs a tool from node_modules. */
const tool = (name, args, env) =>
  run(path.join(PROJECT, 'node_modules/.bin', name), args, { env, shell: process.platform === 'win32' });

/** The build must run from any folder, so its page may not contain root-absolute addresses. */
function checkRelativeUrls(dist) {
  const html = readFileSync(path.join(dist, 'index.html'), 'utf8');
  const absolute = [...html.matchAll(/(?:src|href)\s*=\s*["'](\/[^"']*)/g)].map((match) => match[1]);
  if (html.includes('/src/')) absolute.push('/src/ (the page was not bundled)');
  return absolute.length ? `${dist}/index.html has absolute URLs: ${absolute.join(', ')}` : null;
}

const stagesFor = (options) => ({
  eslint: () => tool('eslint', ['.']),
  prettier: () => tool('prettier', ['--check', '.']),
  typecheck: () =>
    tool('tsc', ['-p', 'tsconfig.json', '--noEmit']) ?? tool('tsc', ['-p', 'tsconfig.node.json', '--noEmit']),
  unit: () => tool('vitest', ['run']),
  build: () => tool('vite', ['build', '--outDir', options.dist, '--emptyOutDir']),
  urls: () => checkRelativeUrls(options.dist),
  assets: () =>
    existsSync(AUDIT)
      ? run(process.execPath, [AUDIT, '--dist', options.dist])
      : { skipped: 'scripts/asset-audit.mjs does not exist' },
  e2e: () =>
    tool(
      'playwright',
      ['test', ...(options.results ? [`--output=${options.results}`] : [])],
      testEnvironment(options),
    ),
});

function main() {
  let options;
  try {
    options = readOptions(process.argv.slice(2), { project: PROJECT });
  } catch (error) {
    console.error(error.message);
    return 2;
  }
  if (options.help) {
    console.log(USAGE);
    return 0;
  }
  return runStages(options.stages, stagesFor(options)) ? 0 : 1;
}

process.exitCode = main();
