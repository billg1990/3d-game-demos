import { describe, expect, it } from 'vitest';
import { NOTICE_SECONDS, NoticeQueue } from './notices';

describe('NoticeQueue', () => {
  it('shows one message at a time, each for its full time', () => {
    const queue = new NoticeQueue();
    queue.push('a', 'first', 0);
    queue.push('b', 'second', 0);
    expect(queue.current(1)).toBe('first');
    expect(queue.current(1 + NOTICE_SECONDS - 0.01)).toBe('first');
    expect(queue.current(1 + NOTICE_SECONDS)).toBe('second');
    expect(queue.current(1 + 2 * NOTICE_SECONDS)).toBeNull();
  });

  it('replaces a message of the same kind and starts its time again', () => {
    const queue = new NoticeQueue();
    queue.push('quality', 'low', 0);
    expect(queue.current(0)).toBe('low');
    queue.push('quality', 'medium', 2);
    expect(queue.current(3)).toBe('medium');
    expect(queue.current(2 + NOTICE_SECONDS)).toBeNull();

    queue.push('other', 'x', 10);
    queue.current(10);
    queue.push('quality', 'high', 10);
    queue.push('quality', 'low', 10);
    expect(queue.current(20)).toBe('low');
    expect(queue.current(30)).toBeNull();
  });

  it('shows an important message for longer', () => {
    const queue = new NoticeQueue();
    queue.push('slow', 'read me', 0, 8);
    queue.push('next', 'later', 0);
    expect(queue.current(0)).toBe('read me');
    expect(queue.current(7.9)).toBe('read me');
    expect(queue.current(8)).toBe('later');
    expect(queue.current(8 + NOTICE_SECONDS)).toBeNull();
  });

  it('can take a message back', () => {
    const queue = new NoticeQueue();
    queue.push('a', 'shown', 0);
    queue.current(0);
    queue.push('b', 'waiting', 0);
    queue.remove('b');
    queue.remove('a');
    expect(queue.current(0)).toBeNull();
  });
});
