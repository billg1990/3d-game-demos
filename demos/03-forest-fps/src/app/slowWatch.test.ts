import { describe, expect, it } from 'vitest';
import { SlowWatch } from './slowWatch';

/** Feeds `seconds` of play at a steady rate; returns what the watch said and when. */
function feed(watch: SlowWatch, fps: number, seconds: number, quality: 'low' | 'medium' | 'high' = 'medium') {
  for (let i = 0; i < seconds * fps; i++) {
    const answer = watch.add(1 / fps, quality);
    if (answer !== null) return { fps: answer, after: (i + 1) / fps };
  }
  return null;
}

describe('SlowWatch', () => {
  it('speaks after five slow seconds, once', () => {
    const watch = new SlowWatch();
    const told = feed(watch, 20, 20);
    expect(told!.fps).toBeCloseTo(20, 6);
    expect(told!.after).toBeCloseTo(5, 1);
    expect(feed(watch, 20, 60)).toBeNull();
  });

  it('stays quiet at 30 frames per second and more, and on low', () => {
    expect(feed(new SlowWatch(), 31, 60)).toBeNull();
    expect(feed(new SlowWatch(), 120, 60)).toBeNull();
    expect(feed(new SlowWatch(), 10, 60, 'low')).toBeNull();
  });

  it('is not alarmed by one hitch', () => {
    const watch = new SlowWatch();
    expect(feed(watch, 60, 6)).toBeNull();
    expect(watch.add(1.5, 'medium')).toBeNull();
    expect(feed(watch, 60, 10)).toBeNull();
  });

  it('notices when a good rate turns bad', () => {
    const watch = new SlowWatch();
    expect(feed(watch, 60, 30)).toBeNull();
    const told = feed(watch, 15, 10);
    expect(told!.after).toBeGreaterThan(2);
    expect(told!.after).toBeLessThan(5.1);
  });

  it('starts over when it is told to', () => {
    const watch = new SlowWatch();
    feed(watch, 10, 4.5);
    watch.restart();
    expect(feed(watch, 10, 4.5)).toBeNull();
  });
});
