/**
 * The crosshair: a centre dot and four ticks. The gap between them is the real spread cone of the
 * next shot, converted to pixels. It makes room for the rifle's red dot when aiming, and an X pops
 * up over it when a target is hit.
 */
import type { GameContext } from '../core/contracts';
import { spreadRadius } from '../sim';
import { add, onChange } from './dom';
import { fadeOut, spreadToPixels } from './format';

/** Room for the centre dot, CSS pixels. Added to the spread, so that every change shows. */
const DOT_ROOM = 3;
/** How quickly the gap follows the spread, 1/s. */
const GAP_EASE = 22;
const HIT_SECONDS = 0.25;

export interface Crosshair {
  update(): void;
  hit(): void;
  gapPx(): number;
  hitVisible(): boolean;
}

export function createCrosshair(ctx: GameContext, parent: HTMLElement): Crosshair {
  const { camera, canvas, player, time, view, weapon } = ctx;
  const root = add(parent, 'div', 'crosshair');
  add(root, 'i', 'dot');
  for (const side of ['up', 'right', 'down', 'left']) add(root, 'i', `tick ${side}`);
  const marker = add(parent, 'div', 'hit-marker');
  for (let i = 0; i < 4; i++) add(marker, 'i');

  const calm = window.matchMedia('(prefers-reduced-motion: reduce)');
  const showGap = onChange<number>((px) => root.style.setProperty('--gap', `${px}px`));
  const showOpacity = onChange<number>((value) => (root.style.opacity = String(value)));
  const showMarker = onChange<number>((left) => {
    marker.style.opacity = String(Math.min(1, left * 1.6));
    // Starts big and snaps to its size within the first third.
    marker.style.transform = `scale(${calm.matches ? 1 : 1 + 0.5 * Math.max(0, left * 3 - 2)})`;
  });

  let gap = -1;
  let updatedAt = time.sim;
  let hitUntil = 0;

  function targetGap(): number {
    // The spread code knows only "aimed" or "from the hip"; the ticks have faded half-way anyway.
    const spread = spreadRadius(weapon.burst, view.aim > 0.5, player);
    return DOT_ROOM + spreadToPixels(spread, camera.fov, canvas.clientHeight);
  }

  return {
    update() {
      const now = time.sim;
      const target = targetGap();
      gap = gap < 0 ? target : target + (gap - target) * Math.exp(-GAP_EASE * (now - updatedAt));
      updatedAt = now;
      showGap(Math.round(gap * 4) / 4);
      const reloading = weapon.phase === 'reloading' ? 0.35 : 1;
      showOpacity(Math.round(fadeOut(view.aim, 0.15, 0.7) * reloading * 50) / 50);
      showMarker(Math.max(0, (hitUntil - now) / HIT_SECONDS));
    },
    hit() {
      hitUntil = time.sim + HIT_SECONDS;
    },
    gapPx: () => gap,
    hitVisible: () => time.sim < hitUntil,
  };
}
