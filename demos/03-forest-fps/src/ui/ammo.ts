/** Bottom right: rounds left, magazine size, rifle name, fire mode, and the reload bar. */
import type { GameContext, ReloadStage } from '../core/contracts';
import { add, classOf, onChange, textOf } from './dom';
import { ammoLevel, RELOAD_STAGES, reloadSegments, type ReloadTimes } from './format';

/** The full bar stays this long after the reload. */
const DONE_SECONDS = 0.35;
/** A bar whose next stage never comes disappears after this long. */
const STUCK_SECONDS = 6;

export interface AmmoDisplay {
  /** Reads the rifle's metadata; without it the display learns the capacity from the counter. */
  load(): Promise<void>;
  update(): void;
  texts(): { ammo: string; capacity: string; mode: string; rifle: string; prompt: string };
  /** How full the reload bar is, per segment; null while it is hidden. */
  reloadBar(): number[] | null;
}

function numberAt(source: unknown, ...path: string[]): number | null {
  let value = source;
  for (const key of path) {
    if (typeof value !== 'object' || value === null) return null;
    value = (value as Record<string, unknown>)[key];
  }
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

export function createAmmoDisplay(ctx: GameContext, parent: HTMLElement): AmmoDisplay {
  const { events, time, weapon } = ctx;
  const root = add(parent, 'div', 'ammo');
  const prompt = add(root, 'div', 'ammo-prompt', 'R - reload');
  const bar = add(root, 'div', 'reload-bar');
  const fills = Array.from({ length: 4 }, () => add(add(bar, 'span'), 'i'));
  const line = add(root, 'div', 'ammo-count');
  const count = add(line, 'span', 'count');
  const size = add(line, 'span', 'size');
  add(line, 'span', 'reserve', '\u221e').title = 'unlimited spare magazines';
  const below = add(root, 'div', 'ammo-rifle');
  const rifle = add(below, 'span', 'rifle', 'Rifle');
  const mode = add(below, 'span', 'mode', 'AUTO');

  const showCount = textOf(count);
  const showSize = textOf(size);
  const showLow = classOf(root, 'low');
  const showPrompt = classOf(prompt, 'visible');
  const showBar = classOf(bar, 'visible');
  const showFill = fills.map((fill) =>
    onChange<number>((part) => (fill.style.transform = `scaleX(${part})`)),
  );

  let capacity: number | null = null;
  let times: ReloadTimes | null = null;
  let stage: ReloadStage | null = null;
  /** Simulated time at which the reload started, and at which the bar disappears. */
  let reloadStart = 0;
  let barUntil = 0;
  let segments = [0, 0, 0, 0];
  let mostSeen = 0;
  const barVisible = () => time.sim < barUntil;

  events.on('weapon:firemode', ({ automatic }) => (mode.textContent = automatic ? 'AUTO' : 'SEMI'));
  events.on('weapon:reload', (event) => {
    if (event.stage === 'start') reloadStart = time.sim;
    stage = event.stage;
    barUntil = time.sim + (stage === 'ready' ? DONE_SECONDS : STUCK_SECONDS);
  });

  return {
    async load() {
      const meta = await ctx.assets.json<unknown>('weapons/rifle.meta.json').catch(() => null);
      capacity = numberAt(meta, 'magazineCapacity');
      const name = typeof meta === 'object' && meta !== null && 'name' in meta ? meta.name : null;
      if (typeof name === 'string' && name) rifle.textContent = name;
      const stages = RELOAD_STAGES.map((name) => numberAt(meta, 'clips', 'reload', 'events', name) ?? NaN);
      const [magOut = NaN, magIn = NaN, charge = NaN, ready = NaN] = stages;
      if (!stages.some(Number.isNaN)) times = [magOut, magIn, charge, ready];
    },
    update() {
      const { ammo } = weapon;
      mostSeen = Math.max(mostSeen, ammo);
      const full = capacity ?? mostSeen;
      const level = ammoLevel(ammo, full);
      showCount(String(ammo));
      showSize(`/ ${full}`);
      showLow(level !== 'normal');

      const reloading = barVisible();
      showBar(reloading);
      showPrompt(level === 'empty' && !reloading);
      if (reloading) {
        segments = reloadSegments(stage, time.sim - reloadStart, times);
        segments.forEach((part, i) => showFill[i]!(Math.round(part * 100) / 100));
      }
    },
    texts: () => ({
      ammo: count.textContent,
      capacity: size.textContent,
      mode: mode.textContent,
      rifle: rifle.textContent,
      prompt: prompt.classList.contains('visible') ? prompt.textContent : '',
    }),
    reloadBar: () => (barVisible() ? segments : null),
  };
}
