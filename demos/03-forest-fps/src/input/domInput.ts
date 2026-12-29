/** Connects browser events to an `InputCore`. Holds no game logic. */
import { KEY_BINDINGS, mouseAction, MOUSE_BINDINGS, SHELL_ACTIONS } from './bindings';
import type { InputCore } from './inputCore';

/** Starts listening; returns a function that stops. */
export function attachDomInput(core: InputCore): () => void {
  const abort = new AbortController();
  const options = { signal: abort.signal };
  const mac = /mac/i.test(navigator.platform);

  document.addEventListener(
    'keydown',
    (event) => {
      // Leave browser shortcuts (Cmd+R, Cmd+W, Ctrl+Shift+I, ...) alone.
      const shortcut = event.metaKey || event.ctrlKey || event.altKey;
      const action = KEY_BINDINGS[event.code];
      const forGame = action !== undefined && (core.isActive() || SHELL_ACTIONS.has(action));
      if (!shortcut && (forGame || (core.isActive() && event.code === 'Tab'))) event.preventDefault();
      if (action === undefined || event.repeat || event.metaKey) return;
      if (shortcut && SHELL_ACTIONS.has(action)) return;
      core.press(action, event.code);
    },
    options,
  );

  document.addEventListener(
    'keyup',
    (event) => {
      // macOS sends no keyup for keys released while Cmd is held; without this the player would
      // keep walking after Cmd+something.
      if (event.key === 'Meta') {
        core.releaseAll();
        return;
      }
      const action = KEY_BINDINGS[event.code];
      if (action) core.release(action, event.code);
    },
    options,
  );

  document.addEventListener(
    'mousedown',
    (event) => {
      const action = mouseAction(event.button, event.ctrlKey, mac);
      if (action && core.pointerLocked) core.press(action, `mouse${event.button}`);
    },
    options,
  );
  document.addEventListener(
    'mouseup',
    (event) => {
      // Ctrl may have been pressed or let go since the button went down: release whatever it holds.
      for (const action of Object.values(MOUSE_BINDINGS)) core.release(action, `mouse${event.button}`);
    },
    options,
  );
  document.addEventListener(
    'mousemove',
    (event) => core.addMouseMove(event.movementX, event.movementY),
    options,
  );
  // The right button aims, so its menu must not open over the game (or over the panels: a
  // player who right-clicks a moment too early should not get a browser menu either).
  document.addEventListener('contextmenu', (event) => event.preventDefault(), options);
  window.addEventListener('blur', () => core.releaseAll(), options);

  return () => abort.abort();
}
