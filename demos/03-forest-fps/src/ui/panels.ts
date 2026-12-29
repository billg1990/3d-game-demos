/**
 * The start and pause panels: one element with three columns. The big button sits exactly in the
 * middle of the page; settings are on its left, the controls on its right. Only the button and the
 * dimmed background start or resume the game.
 */
import { DEFAULT_SETTINGS } from '../app/settings';
import type { GameContext, QualityName, Settings } from '../core/contracts';
import { CONTROLS } from './controls';
import { add } from './dom';
import { missingArt, percent, rifleStandIn, sensitivityFactor } from './format';
import { canFullscreen, isFullscreen, onFullscreenChange, toggleFullscreen } from './fullscreen';

const QUALITIES: readonly QualityName[] = ['low', 'medium', 'high'];

export interface Panels {
  /** Brings everything in line with the game state and the settings. */
  refresh(): void;
  texts(): { title: string; button: string; hint: string };
}

export function createPanels(ctx: GameContext, parent: HTMLElement): Panels {
  const { settings, diagnostics } = ctx;
  const panel = add(parent, 'div', 'panel interactive');

  // First in the document, so that Tab reaches the button first.
  const middle = add(panel, 'div', 'middle');
  const heading = add(middle, 'div', 'heading');
  const title = add(heading, 'h1');
  const subtitle = add(heading, 'p');
  const start = add(middle, 'button', 'start');
  start.type = 'button';
  const below = add(middle, 'div', 'below');
  const hint = add(below, 'p', 'hint');
  const extras = add(below, 'div', 'extras');
  const fullscreen = add(extras, 'button', '', 'Fullscreen');
  fullscreen.type = 'button';
  fullscreen.hidden = !canFullscreen();
  fullscreen.addEventListener('click', () => void toggleFullscreen());
  const showFullscreen = () => {
    const on = isFullscreen();
    fullscreen.textContent = on ? 'Leave fullscreen' : 'Fullscreen';
    fullscreen.setAttribute('aria-pressed', String(on));
  };
  showFullscreen();
  onFullscreenChange(showFullscreen);
  // A link, because it loads the page again: the benchmark wants a fresh start.
  const benchmark = add(extras, 'a', '', 'Benchmark');
  benchmark.title = 'Measures for about a minute how fast this computer runs the game';
  const benchUrl = new URL(window.location.href);
  benchUrl.searchParams.set('bench', '1');
  benchmark.href = benchUrl.href;

  const left = add(panel, 'section', 'card settings');
  add(left, 'h2', '', 'Settings');
  /** Shows the current values in the settings card. */
  const widgets: Array<(values: Readonly<Settings>) => void> = [];

  const quality = add(left, 'div', 'row');
  add(quality, 'span', 'label', 'Graphics');
  const choices = add(quality, 'div', 'choices');
  choices.setAttribute('role', 'group');
  choices.setAttribute('aria-label', 'Graphics quality');
  for (const name of QUALITIES) {
    const button = add(choices, 'button', '', name[0]!.toUpperCase() + name.slice(1));
    button.type = 'button';
    button.dataset.quality = name;
    button.addEventListener('click', () => settings.set({ quality: name }));
    widgets.push((values) => button.setAttribute('aria-pressed', String(values.quality === name)));
  }
  const reloadNote = add(left, 'p', 'note', 'Reload the page to change antialiasing.');

  const more = add(left, 'div', 'more');
  function slider(
    label: string,
    key: string,
    range: { min: number; max: number; step: number },
    read: (values: Readonly<Settings>) => number,
    write: (value: number) => Partial<Settings>,
    show: (value: number) => string,
  ): void {
    const row = add(more, 'label', 'row');
    add(row, 'span', 'label', label);
    const input = add(row, 'input');
    input.type = 'range';
    input.name = key;
    input.min = String(range.min);
    input.max = String(range.max);
    input.step = String(range.step);
    const output = add(row, 'span', 'value');
    input.addEventListener('input', () => settings.set(write(input.valueAsNumber)));
    widgets.push((values) => {
      const value = read(values);
      input.valueAsNumber = value;
      output.textContent = show(value);
    });
  }
  function checkbox(label: string, key: 'invertY' | 'headBob' | 'muted'): void {
    const row = add(more, 'label', 'row');
    add(row, 'span', 'label', label);
    const input = add(row, 'input');
    input.type = 'checkbox';
    input.name = key;
    input.addEventListener('change', () => settings.set({ [key]: input.checked }));
    widgets.push((values) => (input.checked = values[key]));
  }

  const normal = DEFAULT_SETTINGS.sensitivity;
  slider(
    'Sensitivity',
    'sensitivity',
    { min: 0.2, max: 3, step: 0.05 },
    (values) => sensitivityFactor(values.sensitivity, normal),
    (factor) => ({ sensitivity: factor * normal }),
    (factor) => `${factor.toFixed(factor * 10 === Math.round(factor * 10) ? 1 : 2)}x`,
  );
  slider(
    'Field of view',
    'fovDeg',
    { min: 60, max: 100, step: 1 },
    (values) => values.fovDeg,
    (fovDeg) => ({ fovDeg }),
    (value) => `${Math.round(value)}\u00b0`,
  );
  slider(
    'Volume',
    'volume',
    { min: 0, max: 1, step: 0.05 },
    (values) => values.volume,
    (volume) => ({ volume }),
    percent,
  );
  checkbox('Mute', 'muted');
  checkbox('Invert up / down', 'invertY');
  checkbox('Head bob', 'headBob');

  const about = add(left, 'div', 'about');
  add(about, 'p', 'note', 'Sounds are synthesized in code.');
  // One place for both panels: a packaging mistake must not be mistaken for the real game.
  const missing = add(left, 'p', 'note missing');

  const right = add(panel, 'section', 'card controls');
  add(right, 'h2', '', 'Controls');
  const table = add(right, 'table');
  for (const [keys, action] of CONTROLS) {
    const row = add(table, 'tr');
    add(row, 'th', '', keys).scope = 'row';
    add(row, 'td', '', action);
  }

  start.addEventListener('click', () => ctx.requestPlay());
  // A drag that starts on a slider and ends beside the card also makes a click on the background;
  // only a press that began on the background counts.
  const isBackground = (target: EventTarget | null) =>
    target instanceof Element && !target.closest('.card, .start, .extras');
  let pressedOutside = false;
  panel.addEventListener('pointerdown', (event) => (pressedOutside = isBackground(event.target)));
  panel.addEventListener('click', (event) => {
    if (pressedOutside && isBackground(event.target)) ctx.requestPlay();
    pressedOutside = false;
  });

  return {
    refresh() {
      const { state } = ctx;
      const paused = state === 'paused';
      const visible = paused || state === 'ready';
      const appears = visible && panel.hidden;
      panel.hidden = !visible;
      if (!visible) {
        start.blur(); // or a later Space, meant as a jump, could press it
        return;
      }
      panel.classList.toggle('paused', paused);
      title.textContent = paused ? 'Paused' : 'Forest FPS';
      subtitle.textContent = paused ? '' : 'A small first-person demo built entirely by AI agents - Three.js';
      const refused = diagnostics?.playRefused ?? false;
      start.textContent = refused ? 'Click again' : paused ? 'Resume' : 'Click to play';
      hint.textContent = refused
        ? 'The browser needs a second before it hands over the mouse again.'
        : paused
          ? 'or click beside the panels'
          : 'The game takes the mouse. Esc gives it back.';
      hint.classList.toggle('alert', refused);
      more.hidden = !paused;
      about.hidden = paused;
      reloadNote.hidden = !diagnostics?.antialiasNeedsReload;
      const rifle = rifleStandIn(diagnostics?.debugInfo() ?? []);
      const art = missingArt(ctx.level.source, rifle, diagnostics?.warnings ?? []);
      missing.hidden = art.length === 0;
      missing.textContent = art.map((line) => `${line}.`).join('\n');
      for (const show of widgets) show(settings.get());
      // Enter or Space starts the game. Not on the pause panel: whoever still holds Space from a
      // jump would resume at once.
      if (appears && !paused) start.focus({ preventScroll: true });
    },
    texts: () =>
      panel.hidden
        ? { title: '', button: '', hint: '' }
        : { title: title.textContent, button: start.textContent, hint: hint.textContent },
  };
}
