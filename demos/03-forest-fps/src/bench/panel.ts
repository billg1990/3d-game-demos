/** What the benchmark shows: a line of text while it runs, and the table with the results. */
import './bench.css';
import { add } from '../ui/dom';
import { type BenchResult, isSmooth, type PassResult, showRate, titleOf } from './result';

export interface BenchView {
  /** The line at the bottom of the picture; null removes it. */
  status(text: string | null): void;
  showResult(result: BenchResult, onPlay: () => void): void;
  remove(): void;
}

/** Plain words for how a level did. */
function verdict(pass: PassResult, displayHz: number | null): string {
  if (pass.status === 'cut short') return 'much too slow, stopped early';
  const words = isSmooth(pass, displayHz) ? 'smooth' : pass.averageFps >= 30 ? 'not quite smooth' : 'slow';
  return pass.atDisplayLimit ? `${words}, as fast as the display` : words;
}

function rowOf(pass: PassResult, displayHz: number | null): string[] {
  if (pass.status === 'skipped: too slow') {
    return [titleOf(pass.quality), '-', '-', '-', '-', 'skipped: too slow'];
  }
  const { width, height } = pass.canvas;
  return [
    titleOf(pass.quality),
    showRate(pass.averageFps),
    showRate(pass.low1Fps),
    `${showRate(pass.longestMs)} ms`,
    `${width} x ${height}`,
    verdict(pass, displayHz),
  ];
}

/** Copies through the clipboard API; false when the browser refuses or has none (plain http). */
async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

function download(text: string, name: string): void {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

export function createBenchView(parent: HTMLElement): BenchView {
  const line = add(parent, 'div', 'bench-status');
  line.setAttribute('role', 'status');
  line.hidden = true;
  let panel: HTMLElement | null = null;

  function button(row: HTMLElement, label: string, onClick: () => void): HTMLButtonElement {
    const element = add(row, 'button', '', label);
    element.type = 'button';
    element.addEventListener('click', onClick);
    return element;
  }

  function showResult(result: BenchResult, onPlay: () => void): void {
    panel?.remove();
    panel = add(parent, 'div', 'bench-result interactive');
    const card = add(panel, 'section', 'card');
    add(card, 'h1', '', 'Benchmark');
    add(card, 'p', 'advice', result.advice.text);

    const table = add(card, 'table');
    const head = add(add(table, 'thead'), 'tr');
    for (const title of [
      'Graphics',
      'Frames per second',
      'In the slowest moments',
      'Longest frame',
      'Picture (pixels)',
      'Result',
    ]) {
      add(head, 'th', '', title).scope = 'col';
    }
    const body = add(table, 'tbody');
    for (const pass of result.passes) {
      const row = add(body, 'tr', pass.quality === result.advice.quality ? 'best' : '');
      rowOf(pass, result.displayHz).forEach((text, i) => add(row, i === 0 ? 'th' : 'td', '', text));
    }

    const about = [
      result.displayHz === null ? '' : `Display: ${result.displayHz} pictures per second.`,
      result.graphics.renderer ? `Graphics chip: ${result.graphics.renderer}.` : '',
      result.map === 'built-in' ? 'Forest art missing: the generated forest was measured.' : '',
      result.riflePlaceholder ? 'Rifle art missing: a stand-in was measured.' : '',
    ];
    add(card, 'p', 'note', about.filter(Boolean).join(' '));

    const text = JSON.stringify(result, null, 2);
    const buttons = add(card, 'div', 'buttons');
    const message = add(card, 'p', 'message');
    message.setAttribute('role', 'status');
    const source = add(card, 'textarea', 'source');
    source.readOnly = true;
    source.value = text;
    source.hidden = true;
    button(buttons, 'Copy results', () => {
      void copy(text).then((copied) => {
        message.textContent = copied
          ? 'Copied. Paste the results into a message or a file.'
          : 'The browser did not allow copying. The text below is selected: press Cmd+C or Ctrl+C.';
        source.hidden = copied;
        if (!copied) {
          source.focus();
          source.select();
        }
      });
    });
    button(buttons, 'Download results', () => {
      const name = `forest-fps-benchmark-${result.finishedAt.slice(0, 19).replace(/[:T]/g, '-')}.json`;
      download(text, name);
      message.textContent = `Saved as ${name} in the downloads folder.`;
    });
    const play = button(buttons, 'Play', onPlay);
    play.className = 'play';
    play.focus({ preventScroll: true });
  }

  return {
    status(text) {
      line.hidden = text === null;
      if (text !== null && line.textContent !== text) line.textContent = text;
    },
    showResult,
    remove() {
      line.remove();
      panel?.remove();
      panel = null;
    },
  };
}
