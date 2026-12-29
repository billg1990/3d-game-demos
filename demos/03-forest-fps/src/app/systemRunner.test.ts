import { describe, expect, it } from 'vitest';
import { SystemRunner } from './systemRunner';

describe('SystemRunner', () => {
  it('runs systems in order with their arguments', () => {
    const calls: string[] = [];
    const runner = new SystemRunner(
      [
        { name: 'a', fixedUpdate: (dt) => calls.push(`a ${dt}`) },
        { name: 'b' },
        {
          name: 'c',
          fixedUpdate: () => calls.push('c'),
          frameUpdate: (dt, alpha) => calls.push(`c ${dt} ${alpha}`),
        },
      ],
      () => {},
    );
    runner.fixedUpdate(1);
    runner.frameUpdate(2, 0.5);
    expect(calls).toEqual(['a 1', 'c', 'c 2 0.5']);
  });

  it('reports a failing system once and keeps the others running', () => {
    const errors: string[] = [];
    let good = 0;
    const runner = new SystemRunner(
      [
        {
          name: 'bad',
          fixedUpdate: () => {
            throw new Error('x');
          },
          frameUpdate: () => errors.push('must not run any more'),
        },
        { name: 'good', fixedUpdate: () => good++, debugInfo: () => ({ good }) },
      ],
      (context, error) => errors.push(`${context}: ${(error as Error).message}`),
    );
    runner.fixedUpdate(1);
    runner.fixedUpdate(1);
    runner.frameUpdate(1, 0);
    expect(good).toBe(2);
    expect(errors).toEqual(['system "bad" stopped in fixedUpdate: x']);
    expect(runner.debugInfo()).toEqual([
      { system: 'bad', info: { status: 'stopped after an error' } },
      { system: 'good', info: { good: 2 } },
    ]);
  });
});
