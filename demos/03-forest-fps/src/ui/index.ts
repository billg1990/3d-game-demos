/**
 * Everything drawn as HTML over the picture: crosshair, ammunition, hints, notices, the debug
 * overlay, and the start and pause panels. It reads shared state and listens to events; it never
 * changes the game except through `ctx.settings` and `ctx.requestPlay`.
 *
 * Loading and fatal error messages are not here: the shell writes them into #boot, because they
 * must work before or without any system.
 */
import './hud.css';
import './panels.css';
import type { GameContext, GameEvents, GameSystem } from '../core/contracts';
import { createAmmoDisplay } from './ammo';
import { FIRST_STEPS } from './controls';
import { createCrosshair } from './crosshair';
import { createDebugOverlay } from './debug';
import { add, classOf, textOf } from './dom';
import { NoticeQueue } from './notices';
import { createPanels } from './panels';

/** Seconds of play during which the controls stay on screen: at first, and after a pause. */
const HINT_FIRST = 12;
const HINT_AGAIN = 4;
/** The hint about slow drawing stays this long: whoever needs it plays at a few frames per second. */
const SLOW_NOTICE_SECONDS = 8;

export function createUiSystem(ctx: GameContext): GameSystem {
  const { diagnostics, events, overlay, settings, time } = ctx;

  const hud = add(overlay, 'div', 'hud');
  const crosshair = createCrosshair(ctx, hud);
  const ammo = createAmmoDisplay(ctx, hud);
  const hints = add(hud, 'div', 'hints');
  for (const [keys, action] of FIRST_STEPS) {
    add(hints, 'kbd', '', keys);
    add(hints, 'span', '', action);
  }
  const notice = add(hud, 'div', 'notice');
  notice.setAttribute('role', 'status');
  const panels = createPanels(ctx, overlay);
  const debug = createDebugOverlay(ctx, overlay);

  const showNoticeText = textOf(notice);
  const showNotice = classOf(notice, 'visible');
  const showHints = classOf(hints, 'visible');
  const notices = new NoticeQueue();

  // Everything on the HUD runs on simulated time and remembers moments, not durations: it rests
  // with the game, and a picture taken after `step(n)` is right however many frames were drawn.
  let hintUntil = HINT_FIRST;
  let needsReload = false;

  function update(): void {
    crosshair.update();
    ammo.update();
    // The debug overlay grows down the left side, where the hints are.
    showHints(time.sim < hintUntil && !settings.get().showDebug);
    const text = notices.current(time.sim);
    if (text !== null) showNoticeText(text); // a fading notice keeps its text
    showNotice(text !== null);
  }

  function onSettings({ settings: now, changed }: GameEvents['settings']): void {
    // The panels show all of this themselves.
    if (ctx.state === 'playing') {
      if (changed.quality) notices.remove('slow');
      if (changed.quality) notices.push('quality', `Graphics: ${now.quality}`, time.sim);
      if (changed.muted !== undefined) notices.push('sound', now.muted ? 'Sound off' : 'Sound on', time.sim);
    }
    const reload = diagnostics?.antialiasNeedsReload ?? false;
    if (reload && !needsReload) {
      notices.push('antialias', 'Reload the page to change antialiasing', time.sim);
    } else if (!reload) notices.remove('antialias');
    needsReload = reload;
    panels.refresh();
  }

  function refresh(): void {
    hud.hidden = ctx.state !== 'playing';
    panels.refresh();
  }

  ctx.registerTestExtension('ui', {
    /** Plays any game event, so that the HUD can be tested without the system that sends it. */
    emit: <K extends keyof GameEvents>(name: K, payload: GameEvents[K]) => events.emit(name, payload),
    /** The visible texts, up to date also when no frame was drawn since the last step. */
    texts: () => {
      update();
      const playing = ctx.state === 'playing';
      return {
        ...ammo.texts(),
        notice: playing && notice.classList.contains('visible') ? notice.textContent : '',
        hints: playing && hints.classList.contains('visible') ? hints.textContent : '',
        debug: debug.text(),
        ...panels.texts(),
      };
    },
    crosshairGapPx: () => {
      update();
      return crosshair.gapPx();
    },
    hitMarkerVisible: () => {
      update();
      return crosshair.hitVisible();
    },
    reloadBar: () => {
      update();
      return ammo.reloadBar();
    },
    /** Shared weapon state, for tests without a weapon system that writes it. */
    setWeapon: (patch: Partial<GameContext['weapon']>) => void Object.assign(ctx.weapon, patch),
    /** Brings the debug overlay up to date without drawing a frame. */
    refreshDebug: () => debug.update(1),
  });

  return {
    name: 'ui',
    async init() {
      events.on('state', ({ from, to }) => {
        if (to === 'playing') {
          const seconds = from === 'paused' ? HINT_AGAIN : HINT_FIRST;
          hintUntil = Math.max(hintUntil, time.sim + seconds);
        }
        refresh();
      });
      events.on('settings', onSettings);
      events.on('play:refused', refresh);
      events.on('performance:slow', () =>
        notices.push('slow', 'Running slowly? Press G for lower graphics.', time.sim, SLOW_NOTICE_SECONDS),
      );
      events.on('target:hit', () => crosshair.hit());
      refresh();
      await ammo.load();
    },
    frameUpdate(dt) {
      update();
      debug.update(dt);
    },
  };
}
