import { describe, expect, it } from 'vitest';
import type { QualityName } from '../core/contracts';
import { advise, type PassResult, type PassStatus, rounded } from './result';
import { frameStats } from './stats';

function pass(quality: QualityName, low1Fps: number, status: PassStatus = 'ok'): PassResult {
  return {
    ...frameStats([1000 / (low1Fps * 1.2)]),
    low1Fps,
    quality,
    status,
    atDisplayLimit: false,
    codeMs: { average: 4, p95: 6, longest: 9 },
    gpuMs: null,
    drawCalls: { average: 90, most: 100 },
    triangles: { average: 5e5, most: 6e5 },
    canvas: { width: 1512, height: 982, pixelRatio: 1 },
    restarts: 0,
  };
}

describe('advise', () => {
  it('recommends the highest smooth level', () => {
    const all = advise([pass('low', 60), pass('medium', 58), pass('high', 52)], 60);
    expect(all).toEqual({ quality: 'high', text: 'This computer runs High smoothly.' });
    const medium = advise([pass('low', 60), pass('medium', 58), pass('high', 31)], 60);
    expect(medium.quality).toBe('medium');
    expect(medium.text).toMatch(/^Use Medium: .*High does not \(31 frames/);
  });

  it('asks less of a slow display, but no more than 50 of a fast one', () => {
    expect(advise([pass('low', 27)], 30).quality).toBe('low');
    expect(advise([pass('low', 51)], 120).quality).toBe('low');
    expect(advise([pass('low', 49)], 120).quality).toBeNull();
    expect(advise([pass('low', 49)], null).quality).toBeNull();
  });

  it('says plainly when nothing runs smoothly', () => {
    const slow = advise([pass('low', 4, 'cut short'), pass('medium', 0, 'skipped: too slow')], 60);
    expect(slow.quality).toBeNull();
    expect(slow.text).toMatch(/^Even Low is slow here: 4\.8 frames per second on average, 4\.0 in/);
    expect(advise([pass('high', 20)], 60).text).toMatch(/^High is slow here: .*Low was not measured/);
    expect(advise([], 60).text).toBe('Nothing was measured.');
  });

  it('does not hide that higher levels were not measured', () => {
    expect(advise([pass('low', 60)], 60).text).toBe(
      'This computer runs Low smoothly. Higher levels were not measured.',
    );
  });
});

describe('rounded', () => {
  it('rounds numbers everywhere and leaves the rest alone', () => {
    const value = { a: 1.23456, list: [0.1 + 0.2, 'x', null, true], deep: { b: 7 } };
    expect(rounded(value)).toEqual({ a: 1.23, list: [0.3, 'x', null, true], deep: { b: 7 } });
  });
});
