/** Options and stage order of `scripts/check.mjs`, without running any tool. */
import { describe, expect, it } from 'vitest';
import { readOptions, runStages, STAGE_NAMES, testEnvironment } from '../../scripts/lib/check-core.mjs';

const read = (...args: string[]) => readOptions(args, { project: '/work/game', cwd: '/work' });

describe('check.mjs options', () => {
  it('runs everything in the project folder by default', () => {
    const options = read();
    expect(options).toMatchObject({
      stages: STAGE_NAMES,
      dist: '/work/game/dist',
      results: null,
      port: null,
    });
    expect(STAGE_NAMES.indexOf('assets')).toBe(STAGE_NAMES.indexOf('urls') + 1);
    expect(testEnvironment(options)).toEqual({ E2E_DIST: '/work/game/dist' });
  });

  it('passes folders, port and strictness on to the browser tests', () => {
    const options = read('--dist', 'a', '--port', '8099', '--kit', 'kit', '--weapons', '/w', '--assembled');
    expect(options.results).toBe('/work/a-results');
    expect(testEnvironment(options)).toEqual({
      E2E_DIST: '/work/a',
      E2E_PORT: '8099',
      E2E_KIT: '/work/kit',
      E2E_WEAPONS: '/w',
      E2E_ASSEMBLED: '1',
    });
  });

  it('selects stages and keeps their order', () => {
    expect(read('--only', 'urls', '--only', 'eslint').stages).toEqual(['eslint', 'urls']);
    expect(read('--skip-e2e').stages).not.toContain('e2e');
  });

  it('refuses nonsense', () => {
    expect(() => read('--only', 'lint')).toThrow(/unknown stage lint; stages: eslint/);
    expect(() => read('--port', 'x')).toThrow(/--port/);
    expect(() => read('--dist', 'game')).toThrow(/--dist/); // the build empties that folder
    expect(() => read('--dist', '/')).toThrow(/--dist/);
    expect(() => read('--what')).toThrow();
  });
});

describe('check.mjs stages', () => {
  const run = (outcomes: Record<string, string | null | { skipped: string }>) => {
    const ran: string[] = [];
    const lines: string[] = [];
    let clock = 0;
    const stages = Object.fromEntries(
      Object.entries(outcomes).map(([name, outcome]) => [
        name,
        () => {
          ran.push(name);
          clock += 1500;
          return outcome;
        },
      ]),
    );
    const passed = runStages(
      Object.keys(outcomes),
      stages,
      (line) => lines.push(line),
      () => clock,
    );
    return { passed, ran, text: lines.join('\n') };
  };

  it('prints the time of each stage and the total', () => {
    const { passed, text } = run({ urls: null, assets: { skipped: 'no script' } });
    expect(passed).toBe(true);
    expect(text).toMatch(/ok {4}urls {10}1\.5 s/);
    expect(text).toMatch(/skip {2}assets {8}1\.5 s {2}skipped: no script/);
    expect(text).toMatch(/2 stage\(s\) in 3\.0 s \(not run: eslint, /);
  });

  it('stops at the first failure and shows why', () => {
    const { passed, ran, text } = run({ eslint: null, unit: 'one test failed', build: null });
    expect(passed).toBe(false);
    expect(ran).toEqual(['eslint', 'unit']);
    expect(text).toMatch(/one test failed[\s\S]*FAILED at "unit" after 3\.0 s/);
  });
});
