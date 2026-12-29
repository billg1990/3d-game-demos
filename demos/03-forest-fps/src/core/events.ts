/**
 * The game's event bus: typed, synchronous, listeners run in the order they were registered.
 * A listener that throws does not stop the others; its error goes to `onError`.
 */
import type { EventBus } from './contracts';

type Listener = (payload: never) => void;

export function createEventBus<Events>(
  onError: (error: unknown, eventName: string) => void,
): EventBus<Events> {
  // Arrays are replaced, never mutated, so `emit` can walk one safely while listeners come and go
  // and needs no copy of its own.
  const listeners = new Map<keyof Events, readonly Listener[]>();

  return {
    on(name, listener) {
      const entry = listener as Listener;
      listeners.set(name, [...(listeners.get(name) ?? []), entry]);
      let active = true;
      return () => {
        if (!active) return;
        active = false;
        const current = listeners.get(name) ?? [];
        const index = current.indexOf(entry);
        listeners.set(
          name,
          current.filter((_, i) => i !== index),
        );
      };
    },
    emit(name, payload) {
      const current = listeners.get(name);
      if (!current) return;
      for (const listener of current) {
        try {
          listener(payload as never);
        } catch (error) {
          onError(error, String(name));
        }
      }
    },
  };
}
