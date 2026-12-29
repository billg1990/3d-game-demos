/** The pictures on particles, bullet marks and the muzzle flash, computed once at the start. */
import type { DataTexture } from 'three';
import { mix, noise, paintCells, type Pixel, ramp, rough } from '../bitmap';

export const SPRITE_COLUMNS = 4;
export const SPRITE_ROWS = 2;
/** Cells of the particle texture. */
export const SPRITE = {
  puff: 0,
  puff2: 1,
  chip: 2,
  spark: 3,
  ring: 4,
  drop: 5,
  leaf: 6,
  splinter: 7,
} as const;

export function createSpriteTexture(): DataTexture {
  return paintCells(SPRITE_COLUMNS, SPRITE_ROWS, 64, (cell, x, y): Pixel => {
    const r = Math.hypot(x, y);
    const angle = Math.atan2(y, x);
    switch (cell) {
      case SPRITE.puff:
      case SPRITE.puff2: {
        const cloud = rough(x * 2.2 + 5, y * 2.2 + 5, 11 + cell * 7);
        const body = ramp(0.95, 0.1, r + (cloud - 0.5) * 0.9);
        const shade = 0.78 + 0.3 * cloud + 0.1 * y;
        return [shade, shade, shade, body * ramp(1, 0.75, r)];
      }
      case SPRITE.chip: {
        // An uneven five-sided flake, lighter towards the top.
        const edge = 0.62 + 0.16 * Math.sin(angle * 2 + 1) + 0.12 * Math.sin(angle * 5);
        const shade = 0.8 + 0.2 * noise(x * 3, y * 3, 5) + 0.12 * y;
        return [shade, shade, shade, ramp(edge + 0.06, edge - 0.06, r)];
      }
      case SPRITE.spark: {
        const heart = Math.exp(-r * r * 14) + 0.35 * Math.exp(-r * r * 4);
        return [1, 1, 1, heart * ramp(1, 0.7, r)];
      }
      case SPRITE.ring: {
        const wobble = 0.05 * noise(Math.cos(angle) * 3 + 9, Math.sin(angle) * 3 + 9, 3);
        const outer = Math.exp(-(((r - 0.78 - wobble) / 0.09) ** 2));
        const inner = 0.45 * Math.exp(-(((r - 0.45 - wobble) / 0.08) ** 2));
        return [1, 1, 1, (outer + inner) * ramp(1, 0.94, r)];
      }
      case SPRITE.drop:
        return [1, 1, 1, ramp(0.7, 0.35, r)];
      case SPRITE.leaf: {
        const width = 0.42 * Math.sqrt(Math.max(1 - y * y, 0)) * (1 - 0.25 * y);
        const vein = Math.exp(-((x / 0.05) ** 2)) * 0.25;
        const shade = 0.85 + vein + 0.1 * noise(x * 4, y * 4, 8);
        return [
          shade,
          shade,
          shade,
          ramp(width + 0.05, width - 0.05, Math.abs(x)) * ramp(0.98, 0.9, Math.abs(y)),
        ];
      }
      default: {
        // A long splinter of wood.
        const width = 0.16 * (1 - Math.abs(y) ** 1.5) + 0.03 * noise(y * 6, 2, 4);
        const shade = 0.75 + 0.35 * noise(x * 18, y * 2, 6);
        return [
          shade,
          shade,
          shade,
          ramp(width + 0.05, width - 0.03, Math.abs(x)) * ramp(0.98, 0.9, Math.abs(y)),
        ];
      }
    }
  });
}

export const MARK_COLUMNS = 4;
export const MARK_ROWS = 2;
/** Columns of the mark texture; every kind has two variants, one per row. */
export const MARK = { wood: 0, rock: 1, ground: 2, metal: 3 } as const;
export type MarkKind = (typeof MARK)[keyof typeof MARK];

/** Jagged edge around a hole: how far out it reaches in this direction. */
function jagged(x: number, y: number, angle: number, base: number, amount: number, seed: number): number {
  const around = noise(Math.cos(angle) * 4 + 20, Math.sin(angle) * 4 + 20, seed);
  const fine = noise(Math.cos(angle) * 11 + 40, Math.sin(angle) * 11 + 40, seed + 1);
  return base + amount * (around - 0.5) + amount * 0.5 * (fine - 0.5) + 0.02 * noise(x * 9, y * 9, seed);
}

/** The quads are about three times as wide as the hole itself. */
export function createMarkTexture(): DataTexture {
  return paintCells(MARK_COLUMNS, MARK_ROWS, 128, (cell, x, y): Pixel => {
    const kind = cell % MARK_COLUMNS;
    const seed = 100 + cell * 13;
    const r = Math.hypot(x, y);
    const angle = Math.atan2(y, x);
    if (kind === MARK.wood) {
      // Dark hole, torn pale fibres that run with the grain (up and down), a little scorch.
      const hole = jagged(x, y, angle, 0.26, 0.12, seed);
      const torn = jagged(x, y * 0.62, angle, 0.5, 0.42, seed + 3);
      const fibre = noise(x * 16, y * 2.5, seed + 5);
      const wood: Pixel = [0.72 + 0.16 * fibre, 0.55 + 0.15 * fibre, 0.36 + 0.12 * fibre, 1];
      const dark: Pixel = [0.07, 0.05, 0.035, 1];
      const reach = Math.hypot(x, y * 0.62);
      const pixel = mix(wood, dark, ramp(hole + 0.1, hole - 0.06, r));
      return [pixel[0], pixel[1], pixel[2], ramp(torn + 0.05, torn - 0.05, reach) * ramp(1, 0.86, r)];
    }
    if (kind === MARK.rock) {
      // A light crushed spot with a small dent and a thin dusting around it.
      const chip = jagged(x, y, angle, 0.42, 0.3, seed);
      const grain = rough(x * 7, y * 7, seed + 2);
      const light: Pixel = [0.8 + 0.14 * grain, 0.79 + 0.14 * grain, 0.76 + 0.14 * grain, 1];
      const dent: Pixel = [0.4, 0.39, 0.37, 1];
      const pixel = mix(light, dent, ramp(0.22, 0.06, Math.hypot(x - 0.03, y + 0.02)) * (0.5 + 0.5 * grain));
      const dust = 0.3 * ramp(0.9, 0.35, r) * grain;
      const alpha = Math.max(ramp(chip + 0.06, chip - 0.06, r) * 0.95, dust);
      return [pixel[0], pixel[1], pixel[2], alpha * ramp(1, 0.85, r)];
    }
    if (kind === MARK.ground) {
      // Dug-up soil: dark crumbs, thicker in the middle, no clear edge.
      const crumbs = rough(x * 6, y * 6, seed, 3);
      const cover = ramp(0.98, 0.15, r + (crumbs - 0.5) * 1.1);
      const shade = 0.5 + 0.8 * noise(x * 14, y * 14, seed + 4);
      const deep = ramp(0.3, 0.05, r);
      const pixel: Pixel = [0.3 * shade, 0.215 * shade, 0.135 * shade, 1];
      return [
        pixel[0] * (1 - deep * 0.6),
        pixel[1] * (1 - deep * 0.6),
        pixel[2] * (1 - deep * 0.6),
        cover * 0.92,
      ];
    }
    // Steel: the paint is gone around a flattened bright splash of lead with a grey rim and rays.
    const rays = jagged(x, y, angle, 0.55, 0.55, seed);
    const splat = jagged(x, y, angle, 0.33, 0.14, seed + 7);
    const brushed = noise(Math.cos(angle) * 12 + 30, Math.sin(angle) * 12 + 30, seed + 9);
    const bright: Pixel = [0.78 + 0.18 * brushed, 0.78 + 0.18 * brushed, 0.8 + 0.18 * brushed, 1];
    const bare: Pixel = [0.24, 0.235, 0.235, 1];
    const pixel = mix(bare, bright, ramp(splat + 0.05, splat - 0.05, r) * (0.8 + 0.2 * brushed));
    const centre = ramp(0.1, 0.02, r) * 0.35;
    const alpha = ramp(rays + 0.05, rays - 0.05, r) * ramp(1, 0.86, r);
    return [pixel[0] * (1 - centre), pixel[1] * (1 - centre), pixel[2] * (1 - centre), alpha];
  });
}

/** Cell 0: the star seen from behind the rifle. Cell 1: a tongue of flame that shoots towards +x. */
export function createFlashTexture(): DataTexture {
  return paintCells(2, 1, 128, (cell, x, y): Pixel => {
    const r = Math.hypot(x, y);
    let heat: number;
    if (cell === 0) {
      const angle = Math.atan2(y, x);
      const spikes =
        Math.abs(Math.cos(angle * 2.5 + 0.4)) ** 7 * 0.62 + 0.26 + 0.18 * noise(angle * 3 + 9, 1, 2);
      heat = ramp(spikes, 0, r) ** 1.3 * 1.2 + Math.exp(-r * r * 22);
    } else {
      const along = (x + 1) / 2;
      const width = 0.42 * Math.sqrt(along + 0.02) * (1 - along) ** 0.8 + 0.02;
      const flicker = 0.75 + 0.5 * noise(x * 5 + 4, y * 4 + 4, 6);
      heat = Math.exp(-((y / width) ** 2)) * ramp(1, 0.55, along) * flicker * ramp(0, 0.05, along);
    }
    heat *= ramp(1, 0.8, r > 1 ? 1 : Math.max(Math.abs(x), Math.abs(y)));
    // White-hot inside, orange at the rim. Additive, so black is "nothing".
    return [ramp(0, 0.35, heat), ramp(0.05, 0.75, heat) * 0.93, ramp(0.35, 1.15, heat) * 0.8, 1];
  });
}
