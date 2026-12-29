import { describe, expect, it } from 'vitest';
import { createEventBus } from './events';

interface Events {
  ping: { n: number };
  pong: Record<string, never>;
}

describe('createEventBus', () => {
  it('calls listeners synchronously in registration order', () => {
    const bus = createEventBus<Events>(() => {});
    const seen: string[] = [];
    bus.on('ping', ({ n }) => seen.push(`a${n}`));
    bus.on('ping', ({ n }) => seen.push(`b${n}`));
    bus.emit('ping', { n: 1 });
    expect(seen).toEqual(['a1', 'b1']);
  });

  it('unsubscribes exactly the subscription it belongs to', () => {
    const bus = createEventBus<Events>(() => {});
    let count = 0;
    const listener = () => count++;
    const off = bus.on('ping', listener);
    bus.on('ping', listener);
    off();
    off(); // a second call must not remove the other subscription
    bus.emit('ping', { n: 0 });
    expect(count).toBe(1);
  });

  it('keeps going when a listener throws and reports the error', () => {
    const errors: string[] = [];
    const bus = createEventBus<Events>((error, name) => errors.push(`${name}: ${(error as Error).message}`));
    let reached = false;
    bus.on('ping', () => {
      throw new Error('boom');
    });
    bus.on('ping', () => (reached = true));
    bus.emit('ping', { n: 0 });
    expect(reached).toBe(true);
    expect(errors).toEqual(['ping: boom']);
  });

  it('is safe when listeners are added or removed during an emit', () => {
    const bus = createEventBus<Events>(() => {});
    const seen: string[] = [];
    const off = bus.on('ping', () => {
      seen.push('first');
      off();
      bus.on('ping', () => seen.push('late'));
    });
    bus.on('ping', () => seen.push('second'));
    bus.emit('ping', { n: 0 });
    expect(seen).toEqual(['first', 'second']);
    bus.emit('ping', { n: 0 });
    expect(seen).toEqual(['first', 'second', 'second', 'late']);
  });

  it('ignores events nobody listens to', () => {
    const bus = createEventBus<Events>(() => {});
    expect(() => bus.emit('pong', {})).not.toThrow();
  });
});
