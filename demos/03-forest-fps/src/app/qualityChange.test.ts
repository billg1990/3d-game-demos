import { describe, expect, it } from 'vitest';
import type { QualityName } from '../core/contracts';
import { QualityChange } from './qualityChange';

/** A page that draws every 16 ms and writes down what the player would see. */
function page(loopRuns = true) {
  let level: QualityName = 'medium';
  let notice = false;
  let now = 1000;
  const change = new QualityChange({
    loopRuns,
    current: () => level,
    showNotice: (visible) => (notice = visible),
  });
  const to = (quality: QualityName) => change.request(quality, () => (level = quality));
  /** One frame: what is on the page when the browser paints it. */
  const frame = (ms = 16): string => {
    change.beginFrame((now += ms));
    return `${level}${notice ? ' + notice' : ''}`;
  };
  return { change, frame, to, seen: () => `${level}${notice ? ' + notice' : ''}` };
}

describe('QualityChange', () => {
  it('paints the notice twice before the change and removes it after the slow frame', () => {
    const { frame, to, seen } = page();
    expect(frame()).toBe('medium');
    to('high');
    expect(seen()).toBe('medium + notice');
    expect([frame(), frame(), frame(), frame(4000)]).toEqual([
      'medium + notice',
      'medium + notice',
      'high + notice', // the slow frame
      'high',
    ]);
  });

  it('keeps the notice for half a second when the change was quick', () => {
    const { frame, to } = page();
    to('low');
    const pictures = Array.from({ length: 60 }, () => frame());
    expect(pictures.filter((picture) => picture === 'medium + notice')).toHaveLength(2);
    expect(pictures.filter((picture) => picture === 'low + notice')).toHaveLength(30);
    expect(pictures.at(-1)).toBe('low');
  });

  it('is immediate and silent without a loop, and for the level in use', () => {
    const still = page(false);
    still.to('low');
    expect(still.seen()).toBe('low');
    const { frame, to, seen } = page();
    to('medium');
    expect(seen()).toBe('medium');
    expect(frame()).toBe('medium');
  });

  it('the latest request wins', () => {
    const { change, frame, to } = page();
    to('high');
    frame();
    expect(change.target).toBe('high');
    to('low'); // does not start the waiting again
    expect(change.target).toBe('low');
    expect([frame(), frame()]).toEqual(['medium + notice', 'low + notice']);
  });

  it('going back to the level in use calls the change off', () => {
    const { frame, to } = page();
    to('high');
    to('medium');
    const pictures = Array.from({ length: 60 }, () => frame());
    expect(pictures.some((picture) => picture.startsWith('high'))).toBe(false);
    expect(pictures.at(-1)).toBe('medium');
  });
});
