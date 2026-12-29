/** What a bullet does to what it hits: which mark it leaves and what flies off, per surface. */
import type { Color } from 'three';
import type { CollisionWorld, Rng, RayHit, SurfaceKind, Vec3Like } from '../../core/contracts';
import type { MarkStyle } from './marks';
import { createParticleSpec, type Particles, type ParticleSpec } from './particles';
import { MARK, SPRITE } from './sprites';

const ANY = Math.PI;

const BARK: MarkStyle = { kind: MARK.wood, size: 0.075, lift: 0.012, reach: 0.14, turn: 0.25 };
const STONE: MarkStyle = { kind: MARK.rock, size: 0.085, lift: 0.012, reach: 0.2, turn: ANY };
const SOIL: MarkStyle = { kind: MARK.ground, size: 0.13, lift: 0.015, reach: 0.06, turn: ANY };
/** On the stands; on the plates themselves see `PLATE_MARK`. */
const STEEL: MarkStyle = { kind: MARK.metal, size: 0.05, lift: 0.002, reach: 0.02, turn: ANY };

export const MARK_STYLES: Readonly<Record<SurfaceKind, MarkStyle | null>> = {
  wood: BARK,
  rock: STONE,
  grass: SOIL,
  dirt: SOIL,
  sand: { ...SOIL, size: 0.12 },
  metal: STEEL,
  water: null,
  foliage: null,
};

/** The painted plates are flat and drawn exactly where they are tested. */
export const PLATE_MARK: MarkStyle = { kind: MARK.metal, size: 0.065, lift: 0.0015, reach: 0.006, turn: ANY };

type Range = readonly [number, number];

/** One group of particles thrown out of the hit. */
interface Burst {
  readonly count: Range;
  readonly sprites: readonly number[];
  /** Metres per second along the normal, and at random in all directions. */
  readonly out: Range;
  readonly scatter: number;
  readonly drag: number;
  readonly gravity: number;
  readonly life: Range;
  readonly size: Range;
  /** Final size as a multiple of the first. */
  readonly grow: number;
  /** sRGB-free linear colours; one is picked per particle. */
  readonly colors: ReadonlyArray<readonly [number, number, number]>;
  readonly alpha: number;
  readonly glow?: number;
  readonly spin?: number;
  readonly stretch?: number;
  readonly flat?: boolean;
}

const dust = (r: number, g: number, b: number, extra: Partial<Burst> = {}): Burst => ({
  count: [4, 6],
  sprites: [SPRITE.puff, SPRITE.puff2],
  out: [0.4, 1.3],
  scatter: 0.4,
  drag: 4.5,
  gravity: -0.02,
  life: [0.5, 1.1],
  size: [0.09, 0.16],
  grow: 4,
  colors: [[r, g, b]],
  alpha: 0.55,
  spin: 0.8,
  ...extra,
});

const chips = (colors: Burst['colors'], extra: Partial<Burst> = {}): Burst => ({
  count: [7, 11],
  sprites: [SPRITE.chip],
  out: [1.4, 3.4],
  scatter: 1.3,
  drag: 0.8,
  gravity: 1,
  life: [0.45, 0.9],
  size: [0.016, 0.034],
  grow: 1,
  colors,
  alpha: 1,
  spin: 16,
  ...extra,
});

const sparks = (count: Range, size: Range = [0.006, 0.012]): Burst => ({
  count,
  sprites: [SPRITE.spark],
  out: [2, 6],
  scatter: 3.2,
  drag: 2.2,
  gravity: 1,
  life: [0.12, 0.34],
  size,
  grow: 0.6,
  colors: [
    [6, 3.4, 1.1],
    [6, 4.6, 2.4],
  ],
  alpha: 1,
  glow: 1,
  stretch: 0.02,
});

const SOIL_COLORS = [
  [0.09, 0.055, 0.03],
  [0.13, 0.085, 0.045],
] as const;

export const BURSTS: Readonly<Record<SurfaceKind, readonly Burst[]>> = {
  wood: [
    chips(
      [
        [0.5, 0.33, 0.16],
        [0.62, 0.44, 0.24],
        [0.16, 0.1, 0.06],
      ],
      { sprites: [SPRITE.splinter, SPRITE.chip], size: [0.025, 0.06], count: [8, 12] },
    ),
    dust(0.42, 0.33, 0.22, { count: [3, 4], alpha: 0.55 }),
  ],
  rock: [
    chips([
      [0.4, 0.4, 0.38],
      [0.24, 0.24, 0.23],
    ]),
    dust(0.62, 0.61, 0.58),
    sparks([1, 3]),
  ],
  grass: [
    dust(0.2, 0.145, 0.09, { alpha: 0.5 }),
    chips(SOIL_COLORS, { out: [1.6, 3.6], count: [6, 9] }),
    chips(
      [
        [0.12, 0.25, 0.04],
        [0.2, 0.34, 0.07],
      ],
      { sprites: [SPRITE.splinter], count: [4, 7], size: [0.03, 0.06], out: [1.2, 2.8] },
    ),
  ],
  dirt: [dust(0.3, 0.22, 0.14, { count: [4, 6], alpha: 0.55 }), chips(SOIL_COLORS, { out: [1.6, 3.8] })],
  sand: [
    dust(0.6, 0.5, 0.35, { count: [4, 6], alpha: 0.55 }),
    chips([[0.5, 0.41, 0.27]], { size: [0.01, 0.022], count: [8, 13], out: [1.6, 3.6] }),
  ],
  water: [
    {
      count: [2, 2],
      sprites: [SPRITE.ring],
      out: [0, 0],
      scatter: 0,
      drag: 1,
      gravity: 0,
      life: [0.7, 1.1],
      size: [0.12, 0.24],
      grow: 7,
      colors: [[0.95, 1, 1]],
      alpha: 0.8,
      flat: true,
    },
    {
      count: [14, 20],
      sprites: [SPRITE.drop],
      out: [2.4, 6],
      scatter: 1,
      drag: 0.6,
      gravity: 1,
      life: [0.45, 0.8],
      size: [0.03, 0.07],
      grow: 0.8,
      colors: [[1, 1.05, 1.1]],
      alpha: 0.95,
      stretch: 0.012,
    },
    dust(1, 1.05, 1.1, {
      count: [4, 6],
      out: [1.6, 4.6],
      scatter: 0.25,
      life: [0.3, 0.6],
      size: [0.13, 0.24],
      grow: 2.6,
      gravity: 0.35,
      alpha: 0.6,
    }),
  ],
  foliage: [
    chips(
      [
        [0.1, 0.28, 0.03],
        [0.17, 0.38, 0.06],
        [0.07, 0.19, 0.03],
      ],
      {
        sprites: [SPRITE.leaf],
        count: [3, 6],
        size: [0.04, 0.075],
        out: [0.3, 1.2],
        drag: 3,
        life: [0.9, 1.7],
        spin: 6,
      },
    ),
  ],
  metal: [sparks([7, 11]), dust(0.5, 0.5, 0.5, { count: [1, 2], alpha: 0.22, life: [0.25, 0.5] })],
};

const spec: ParticleSpec = createParticleSpec();

function pick<T>(values: readonly T[], rng: Rng): T {
  return values[Math.min(Math.floor(rng.next() * values.length), values.length - 1)]!;
}

/**
 * Throws everything that flies off. `direction` is the bullet's flight direction, `world` tells where the
 * ground is for chips to come to rest on, `light` how bright a white thing looks at this place.
 */
export function burstAt(
  particles: Particles,
  hit: RayHit,
  direction: Vec3Like,
  at: number,
  rng: Rng,
  world: Pick<CollisionWorld, 'heightAt'>,
  light: Color,
): void {
  const { point, normal, surface } = hit;
  // Splashes go straight up; everything else leaves between the surface normal and the ricochet.
  const along = surface === 'water' ? 0 : 0.35;
  const into = direction.x * normal.x + direction.y * normal.y + direction.z * normal.z;
  const bx = normal.x + (direction.x - 2 * into * normal.x) * along;
  const by = normal.y + (direction.y - 2 * into * normal.y) * along;
  const bz = normal.z + (direction.z - 2 * into * normal.z) * along;
  for (const burst of BURSTS[surface]) {
    const count = Math.round(rng.range(burst.count[0], burst.count[1] + 0.001));
    for (let i = 0; i < count; i += 1) {
      const out = rng.range(burst.out[0], burst.out[1]);
      const { scatter } = burst;
      const lift = burst.flat ? 0.012 + i * 0.004 : 0.02;
      spec.x = point.x + normal.x * lift;
      spec.y = point.y + normal.y * lift;
      spec.z = point.z + normal.z * lift;
      spec.vx = bx * out + rng.range(-scatter, scatter);
      spec.vy = by * out + rng.range(-scatter, scatter);
      spec.vz = bz * out + rng.range(-scatter, scatter);
      spec.drag = burst.drag;
      spec.gravity = burst.gravity;
      spec.life = rng.range(burst.life[0], burst.life[1]);
      spec.size = rng.range(burst.size[0], burst.size[1]);
      spec.grow = spec.size * burst.grow;
      const shade = rng.range(0.85, 1.15);
      const color = pick(burst.colors, rng);
      const glow = burst.glow ?? 0; // what glows needs no light
      spec.r = color[0] * shade * (glow > 0 ? 1 : light.r);
      spec.g = color[1] * shade * (glow > 0 ? 1 : light.g);
      spec.b = color[2] * shade * (glow > 0 ? 1 : light.b);
      spec.alpha = burst.alpha;
      spec.glow = glow;
      spec.sprite = pick(burst.sprites, rng);
      spec.angle = rng.range(0, Math.PI * 2);
      const spin = burst.spin ?? 0;
      spec.spin = rng.range(-spin, spin);
      spec.stretch = burst.stretch ?? 0;
      spec.flat = burst.flat ?? false;
      spec.floor = burst.gravity > 0 ? world.heightAt(spec.x, spec.z) + 0.006 : -Infinity;
      particles.spawn(spec, at);
    }
  }
}
