/** Creates the WebGL renderer and keeps its size in step with the window. */
import { ACESFilmicToneMapping, SRGBColorSpace, WebGLRenderer } from 'three';

/** The browser cannot run the game at all. The message is shown to the player as it is. */
export class UnsupportedBrowserError extends Error {
  override readonly name = 'UnsupportedBrowserError';
}

export function createRenderer(canvas: HTMLCanvasElement, antialias: boolean): WebGLRenderer {
  let renderer: WebGLRenderer;
  try {
    // Refuses WebGL 1 by itself: three.js only asks for 'webgl2'.
    renderer = new WebGLRenderer({ canvas, antialias, powerPreference: 'high-performance' });
  } catch (cause) {
    throw new UnsupportedBrowserError(
      'This game needs WebGL 2, and this browser could not start it. ' +
        'Try a current version of Chrome, Safari, Firefox or Edge, and check that hardware acceleration is on.',
      { cause },
    );
  }
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = ACESFilmicToneMapping;
  // One frame is two passes; the shell resets the counters itself so that they cover both.
  renderer.info.autoReset = false;
  return renderer;
}

/** Calls `onChange` when the window changes size or moves to a screen with another pixel ratio. */
export function watchViewport(onChange: () => void): void {
  window.addEventListener('resize', onChange);
  const watchPixelRatio = () => {
    // The query matches only the current ratio, so it has to be set up again after every change.
    window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`).addEventListener(
      'change',
      () => {
        onChange();
        watchPixelRatio();
      },
      { once: true },
    );
  };
  watchPixelRatio();
}
