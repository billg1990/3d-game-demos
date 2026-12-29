/** Full screen, with the older names Safari used before version 16.4. */

interface OlderDocument {
  readonly webkitFullscreenElement?: Element | null;
  webkitExitFullscreen?(): void;
}
interface OlderElement {
  webkitRequestFullscreen?(): void;
}

const page = () => document.documentElement as HTMLElement & OlderElement;
const older = () => document as Document & OlderDocument;

/** False where a page cannot fill the screen (iPhones, some embedded pages). */
export function canFullscreen(): boolean {
  return (
    typeof (page().requestFullscreen ?? page().webkitRequestFullscreen) === 'function' &&
    document.fullscreenEnabled !== false
  );
}

export const isFullscreen = (): boolean =>
  Boolean(document.fullscreenElement ?? older().webkitFullscreenElement);

/** Needs a click or key press. A refusal changes nothing, so there is nothing to report. */
export async function toggleFullscreen(): Promise<void> {
  try {
    if (isFullscreen()) {
      if (typeof document.exitFullscreen === 'function') await document.exitFullscreen();
      else older().webkitExitFullscreen?.();
    } else if (typeof page().requestFullscreen === 'function') await page().requestFullscreen();
    else page().webkitRequestFullscreen?.();
  } catch {
    // The browser said no.
  }
}

export function onFullscreenChange(listener: () => void): void {
  document.addEventListener('fullscreenchange', listener);
  document.addEventListener('webkitfullscreenchange', listener);
}
