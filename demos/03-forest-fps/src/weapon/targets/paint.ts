/** Paint and steel of the shooting targets, computed once: one colour and one surface texture. */
import type { DataTexture } from 'three';
import { mix, noise, paintCells, type Pixel, ramp, rough } from '../bitmap';

export const PAINT_COLUMNS = 4;
/** Cells of the textures: the painted faces, and weathered steel for everything else. */
export const PAINT = { gong: 0, plate: 1, spinner: 2, steel: 3 } as const;

const WHITE: Pixel = [0.9, 0.89, 0.85, 1];
const ORANGE: Pixel = [0.93, 0.4, 0.08, 1];
const STEEL: Pixel = [0.3, 0.29, 0.285, 1];
const RUST: Pixel = [0.4, 0.24, 0.15, 1];

const CELL = 256;
const PIXEL = 2 / CELL;

/** Smooth step from 0 to 1 about two pixels wide where `distance` passes 0. */
const edge = (distance: number): number => ramp(-1.2 * PIXEL, 1.2 * PIXEL, distance);

/** The painted motif: `x` and `y` run from -1 to 1 over the face. */
function motif(cell: number, x: number, y: number): Pixel {
  if (cell === PAINT.gong) {
    // White with a broad orange ring; the middle stays white so that the sight's red dot shows on it.
    const r = Math.hypot(x, y);
    return mix(WHITE, ORANGE, edge(r - 0.4) * edge(0.74 - r));
  }
  if (cell === PAINT.plate) {
    // 0.45 x 0.75 m, orange; a white disc over a white bar, "head and shoulders" without a person.
    const metres = { x: x * 0.225, y: y * 0.375 };
    const head = 0.085 - Math.hypot(metres.x, metres.y - 0.17);
    const bar = Math.min(0.15 - Math.abs(metres.x), 0.13 - Math.abs(metres.y + 0.11));
    return mix(ORANGE, WHITE, edge(Math.max(head, bar) * 4));
  }
  // The spinner: white below, orange above, so that its turning shows.
  return mix(WHITE, ORANGE, edge(y));
}

/** How much paint is left (0..1). It is worn at the rim of the plate and in a few old spots. */
function paintLeft(cell: number, x: number, y: number): number {
  const rim = cell === PAINT.gong ? 1 - Math.hypot(x, y) : Math.min(1 - Math.abs(x), 1 - Math.abs(y));
  const wear = rough(x * 5 + 7, y * 5 + 7, 60 + cell * 9);
  const spots = noise(x * 9 + 3, y * 9 + 3, 80 + cell);
  return ramp(0.02, 0.07, rim - (wear - 0.45) * 0.07) * (1 - ramp(0.93, 0.98, spots));
}

function steel(x: number, y: number): Pixel {
  const blotch = rough(x * 3 + 11, y * 3 + 11, 5);
  const streak = noise(x * 24, y * 3, 6);
  const base = mix(STEEL, RUST, ramp(0.52, 0.78, blotch) * 0.8);
  const shade = 0.8 + 0.4 * streak * blotch + 0.1 * noise(x * 40, y * 40, 7);
  return [base[0] * shade, base[1] * shade, base[2] * shade, 1];
}

export function createTargetTextures(): { color: DataTexture; surface: DataTexture } {
  const color = paintCells(PAINT_COLUMNS, 1, CELL, (cell, x, y) => {
    if (cell === PAINT.steel) return steel(x, y);
    const paint = motif(cell, x, y);
    const dirt = 0.86 + 0.18 * rough(x * 4, y * 4, 40 + cell);
    const painted: Pixel = [paint[0] * dirt, paint[1] * dirt, paint[2] * dirt, 1];
    return mix(steel(x, y), painted, paintLeft(cell, x, y));
  });
  // three.js reads roughness from green and metalness from blue.
  const surface = paintCells(
    PAINT_COLUMNS,
    1,
    CELL,
    (cell, x, y) => {
      const blotch = rough(x * 3 + 11, y * 3 + 11, 5);
      const rusty = ramp(0.52, 0.78, blotch);
      const bare: Pixel = [0, 0.5 + 0.35 * rusty, 0.75 - 0.6 * rusty, 1];
      if (cell === PAINT.steel) return bare;
      const painted: Pixel = [0, 0.42 + 0.25 * rough(x * 6, y * 6, 50 + cell), 0.05, 1];
      return mix(bare, painted, paintLeft(cell, x, y));
    },
    false,
  );
  return { color, surface };
}
