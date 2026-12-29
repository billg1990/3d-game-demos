/**
 * The project's single gate: runs every check in order and stops at the first failure.
 * `npm run check`, or `node scripts/check.mjs --help`.
 */
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const PROJECT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

/** Runs a tool from node_modules; returns null when it succeeded, else its output. */
function tool(name, ...args) {
  const result = spawnSync(path.join(PROJECT, 'node_modules/.bin', name), args, {
    cwd: PROJECT,
    encoding: 'utf8',
    maxBuffer: 64 * 1024 * 1024,
    shell: process.platform === 'win32',
  });
  if (result.error) return `${name} could not be started: ${result.error.message}`;
  return result.status === 0 ? null : `${result.stdout}${result.stderr}`;
}

/** The build must run from any folder, so its page may not contain root-absolute addresses. */
function checkRelativeUrls() {
  const html = readFileSync(path.join(PROJECT, 'dist/index.html'), 'utf8');
  const absolute = [...html.matchAll(/(?:src|href)\s*=\s*["'](\/[^"']*)/g)].map((match) => match[1]);
  if (html.includes('/src/')) absolute.push('/src/ (the page was not bundled)');
  return absolute.length ? `dist/index.html has absolute URLs: ${absolute.join(', ')}` : null;
}

const STAGES = [
  ['eslint', () => tool('eslint', '.')],
  ['prettier', () => tool('prettier', '--check', '.')],
  [
    'typecheck',
    () =>
      tool('tsc', '-p', 'tsconfig.json', '--noEmit') ?? tool('tsc', '-p', 'tsconfig.node.json', '--noEmit'),
  ],
  ['unit', () => tool('vitest', 'run')],
  ['build', () => tool('vite', 'build')],
  ['urls', checkRelativeUrls],
  ['e2e', () => tool('playwright', 'test')],
];

const names = STAGES.map(([name]) => name);
const { values } = parseArgs({
  options: {
    only: { type: 'string', multiple: true },
    'skip-e2e': { type: 'boolean', default: false },
    help: { type: 'boolean', short: 'h', default: false },
  },
});

function main() {
  if (values.help) {
    console.log(`node scripts/check.mjs [--skip-e2e] [--only <stage>]...\nStages: ${names.join(', ')}`);
    return 0;
  }
  const unknown = (values.only ?? []).filter((name) => !names.includes(name));
  if (unknown.length) {
    console.error(`unknown stage ${unknown.join(', ')}; stages: ${names.join(', ')}`);
    return 2;
  }
  const selected = STAGES.filter(
    ([name]) => (values.only?.includes(name) ?? true) && !(values['skip-e2e'] && name === 'e2e'),
  );
  const started = Date.now();
  for (const [name, run] of selected) {
    const stageStart = Date.now();
    let problem;
    try {
      problem = run();
    } catch (error) {
      problem = String(error);
    }
    const seconds = ((Date.now() - stageStart) / 1000).toFixed(1);
    console.log(`${problem === null ? 'ok  ' : 'FAIL'}  ${name.padEnd(10)} ${seconds.padStart(6)} s`);
    if (problem !== null) {
      console.log(`\n${problem.trim()}\n\nCheck FAILED at "${name}".`);
      return 1;
    }
  }
  const skipped = names.filter((name) => !selected.some(([other]) => other === name));
  console.log(
    `\nCheck passed: ${selected.length} stage(s) in ${((Date.now() - started) / 1000).toFixed(1)} s` +
      (skipped.length ? ` (not run: ${skipped.join(', ')})` : ''),
  );
  return 0;
}

process.exitCode = main();
