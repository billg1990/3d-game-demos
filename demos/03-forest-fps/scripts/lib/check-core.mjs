/** The parts of `check.mjs` that need no tools: reading the options and running stages in order. */
import path from 'node:path';
import { parseArgs } from 'node:util';

/** In the order in which they run. */
export const STAGE_NAMES = ['eslint', 'prettier', 'typecheck', 'unit', 'build', 'urls', 'assets', 'e2e'];

export const USAGE = `Runs every check in order and stops at the first failure.

  node scripts/check.mjs [options]

  --only <stage>    run only this stage; may be given several times
  --skip-e2e        leave out the browser tests
  --dist <dir>      build into this folder and test that build (default: dist)
  --port <n>        port for the browser tests (default: 8031)
  --kit <dir>       browser tests use this folder as assets/forest/
  --weapons <dir>   browser tests use this folder as assets/weapons/
  --assembled       browser tests accept no missing art: forest, rifle and sounds must be complete
  --help

Stages: ${STAGE_NAMES.join(', ')}`;

/**
 * Reads the command line; throws an Error with a readable text when it makes no sense.
 * Folders are given relative to `cwd`; `dist` defaults to the project's own folder.
 */
export function readOptions(args, { project, cwd = process.cwd() }) {
  const { values } = parseArgs({
    args,
    options: {
      only: { type: 'string', multiple: true },
      'skip-e2e': { type: 'boolean', default: false },
      dist: { type: 'string' },
      port: { type: 'string' },
      kit: { type: 'string' },
      weapons: { type: 'string' },
      assembled: { type: 'boolean', default: false },
      help: { type: 'boolean', short: 'h', default: false },
    },
  });
  const unknown = (values.only ?? []).filter((name) => !STAGE_NAMES.includes(name));
  if (unknown.length)
    throw new Error(`unknown stage ${unknown.join(', ')}; stages: ${STAGE_NAMES.join(', ')}`);
  const port = values.port === undefined ? null : Number(values.port);
  if (port !== null && !(Number.isInteger(port) && port > 0 && port < 65536)) {
    throw new Error(`--port must be a port number, got "${values.port}"`);
  }
  const dist = values.dist === undefined ? path.join(project, 'dist') : path.resolve(cwd, values.dist);
  // The build empties the folder first: never point it at the sources.
  if (dist === project || !path.relative(dist, project).startsWith('..')) {
    throw new Error(`--dist must not contain the project, got "${values.dist}"`);
  }
  const folder = (dir) => (dir === undefined ? null : path.resolve(cwd, dir));
  return {
    help: values.help,
    stages: STAGE_NAMES.filter(
      (name) => (values.only?.includes(name) ?? true) && !(values['skip-e2e'] && name === 'e2e'),
    ),
    dist,
    /** Test pictures and traces; a second check in another folder must not touch the first one's. */
    results: values.dist === undefined ? null : `${dist}-results`,
    port,
    kit: folder(values.kit),
    weapons: folder(values.weapons),
    assembled: values.assembled,
  };
}

/** What `playwright.config.ts` and the tests read. */
export function testEnvironment({ dist, port, kit, weapons, assembled }) {
  return {
    E2E_DIST: dist,
    ...(port !== null && { E2E_PORT: String(port) }),
    ...(kit && { E2E_KIT: kit }),
    ...(weapons && { E2E_WEAPONS: weapons }),
    ...(assembled && { E2E_ASSEMBLED: '1' }),
  };
}

/**
 * Runs `stages[name]()` for each name until one fails. A stage returns null when all is well,
 * `{ skipped: reason }` when there was nothing to do, or a text with the problem.
 * @returns {boolean} whether all passed
 */
export function runStages(names, stages, log = console.log, now = Date.now) {
  const seconds = (since) => ((now() - since) / 1000).toFixed(1);
  const started = now();
  for (const name of names) {
    const stageStart = now();
    let outcome;
    try {
      outcome = stages[name]();
    } catch (error) {
      outcome = String(error);
    }
    const skipped = outcome?.skipped;
    const failed = outcome !== null && skipped === undefined;
    const time = `${name.padEnd(10)} ${seconds(stageStart).padStart(6)} s`;
    log(`${failed ? 'FAIL' : skipped ? 'skip' : 'ok  '}  ${time}${skipped ? `  skipped: ${skipped}` : ''}`);
    if (failed) {
      log(`\n${outcome.trim()}\n\nCheck FAILED at "${name}" after ${seconds(started)} s.`);
      return false;
    }
  }
  const left = STAGE_NAMES.filter((name) => !names.includes(name));
  log(
    `\nCheck passed: ${names.length} stage(s) in ${seconds(started)} s` +
      (left.length ? ` (not run: ${left.join(', ')})` : ''),
  );
  return true;
}
