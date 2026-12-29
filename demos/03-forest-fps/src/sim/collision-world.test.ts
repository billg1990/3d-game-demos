import { describe, expect, it } from 'vitest';
import type { CollisionWorld, SplatMap, StaticCollider, Vec3Like } from '../core/contracts';
import { createCollisionWorld, createRayHit, placeCollider, raycastInto } from './collision-world';
import { createRng } from './rng';
import { box, flatWorld, makeHeightfield, makeLevel, makeModel, trunk, waterWorld } from './testing/fixtures';

const v = (x: number, y: number, z: number): Vec3Like => ({ x, y, z });
const unit = (x: number, y: number, z: number): Vec3Like => {
  const l = Math.hypot(x, y, z);
  return v(x / l, y / l, z / l);
};
const DOWN = v(0, -1, 0);

describe('colliders from the level', () => {
  const model = makeModel('shed', 'rock', [
    { type: 'cylinder', center: [0, 1, 0], radius: 0.5, height: 2 },
    { type: 'box', center: [2, 0.5, 0], size: [1, 1, 3], yaw: 0, walkable: true },
  ]);

  it('scales, turns and moves them', () => {
    const world = createCollisionWorld(
      makeLevel({
        models: [model],
        instances: [{ model: 'shed', count: 1, data: new Float32Array([10, 5, 20, Math.PI / 2, 2]) }],
      }),
    );
    expect(world.colliders).toHaveLength(2);
    const [post, crate] = world.colliders;
    expect(post).toMatchObject({ shape: 'cylinder', x: 10, z: 20, y0: 5, y1: 9, radius: 1, surface: 'rock' });
    if (crate.shape !== 'box') throw new Error('expected a box');
    // Model +X (offset 2, scaled to 4) turned by +90 degrees points to world -Z.
    expect(crate.x).toBeCloseTo(10, 5);
    expect(crate.z).toBeCloseTo(16, 5);
    expect(crate.y).toBeCloseTo(6, 5);
    expect([crate.hx, crate.hy, crate.hz]).toEqual([1, 1, 3]);
    expect(crate.walkable).toBe(true);
    // Its long side (model Z) lies along world X now: a ray at the far end hits it.
    expect(world.raycast(v(12.5, 20, 16), DOWN, 50)?.point.y).toBeCloseTo(7, 5);
    expect(world.raycast(v(10, 20, 18.5), DOWN, 50)?.kind).toBe('terrain');
  });

  it('adds the box yaw of the model to the instance yaw', () => {
    const placed = placeCollider(
      { type: 'box', center: [0, 0, 0], size: [2, 2, 2], yaw: 0.25, walkable: false },
      'wood',
      0,
      0,
      0,
      0.5,
      1,
    );
    expect(placed.shape === 'box' && placed.yaw).toBeCloseTo(0.75, 12);
  });

  it('skips models without colliders and unknown models', () => {
    const world = createCollisionWorld(
      makeLevel({
        models: [makeModel('grass', 'foliage', [])],
        instances: [
          { model: 'grass', count: 1, data: new Float32Array([0, 0, 0, 0, 1]) },
          { model: 'missing', count: 1, data: new Float32Array([0, 0, 0, 0, 1]) },
        ],
      }),
    );
    expect(world.colliders).toHaveLength(0);
  });
});

function randomColliders(count: number, seed: number, spread = 48): StaticCollider[] {
  const rng = createRng(seed);
  return Array.from({ length: count }, () => {
    const x = rng.range(-spread, spread);
    const z = rng.range(-spread, spread);
    if (rng.next() < 0.6) return trunk(x, z, rng.range(0.1, 1.5), rng.range(0.5, 6));
    const yaw = rng.range(-4, 4);
    return box(x, 1, z, rng.range(0.1, 6), rng.range(0.2, 2), rng.range(0.1, 6), { yaw });
  });
}

/** Exact test: does the collider's footprint come within `radius` of (x, z)? */
function footprintNear(c: StaticCollider, x: number, z: number, radius: number): boolean {
  if (c.shape === 'cylinder') return Math.hypot(x - c.x, z - c.z) <= c.radius + radius;
  const dx = x - c.x;
  const dz = z - c.z;
  const lx = dx * Math.cos(c.yaw) - dz * Math.sin(c.yaw);
  const lz = dx * Math.sin(c.yaw) + dz * Math.cos(c.yaw);
  return Math.hypot(Math.max(Math.abs(lx) - c.hx, 0), Math.max(Math.abs(lz) - c.hz, 0)) <= radius;
}

describe('queryCircle', () => {
  it('finds everything a brute-force search finds, without duplicates', () => {
    const world = flatWorld(randomColliders(400, 2));
    const rng = createRng(3);
    let found = 0;
    for (let i = 0; i < 500; i += 1) {
      const x = rng.range(-55, 55);
      const z = rng.range(-55, 55);
      const radius = rng.range(0.1, 12);
      const result = world.queryCircle(x, z, radius, []);
      expect(new Set(result).size).toBe(result.length);
      const set = new Set(result);
      world.colliders.forEach((c, index) => {
        if (!footprintNear(c, x, z, radius)) return;
        found += 1;
        expect(set.has(index)).toBe(true);
      });
    }
    expect(found).toBeGreaterThan(500);
  });

  it('looks at a small part of the colliders and appends to `out`', () => {
    const world = flatWorld(randomColliders(400, 2));
    const result = world.queryCircle(0, 0, 0.5, [-7]);
    expect(result[0]).toBe(-7);
    expect(result.length).toBeLessThan(80);
  });

  it('sees colliders added later', () => {
    const world = flatWorld();
    expect(world.queryCircle(3, 3, 1, [])).toEqual([]);
    const index = world.addCollider(trunk(3, 3, 0.5));
    expect(index).toBe(0);
    expect(world.queryCircle(3, 3, 1, [])).toEqual([0]);
    expect(world.raycast(v(3, 1, 10), v(0, 0, -1), 50)?.colliderIndex).toBe(0);
  });
});

describe('ground queries', () => {
  it('reads the dominant layer from the splat map', () => {
    // 2 x 2 pixels: grass | dirt / rock | sand-beats-the-rest
    const data = new Uint8Array([10, 20, 30, 200, 20, 0, 0, 255, 0, 60, 60, 90]);
    const splat: SplatMap = { width: 2, height: 2, stride: 3, data };
    const world = createCollisionWorld(makeLevel({ splat }));
    expect(world.surfaceAt(-10, -10)).toBe('grass');
    expect(world.surfaceAt(10, -10)).toBe('dirt');
    expect(world.surfaceAt(-10, 10)).toBe('rock');
    expect(world.surfaceAt(10, 10)).toBe('sand');
    expect(world.surfaceAt(500, 500)).toBe('sand');
  });

  it('accepts RGBA splat maps and falls back to the base layer', () => {
    const data = new Uint8Array([0, 255, 0, 255]);
    const world = createCollisionWorld(makeLevel({ splat: { width: 1, height: 1, stride: 4, data } }));
    expect(world.surfaceAt(0, 0)).toBe('rock');
    expect(flatWorld().surfaceAt(0, 0)).toBe('grass');
  });

  it('measures water depth', () => {
    expect(waterWorld(1.2).waterDepthAt(0, 0)).toBeCloseTo(1.2, 6);
    expect(waterWorld(-0.5).waterDepthAt(0, 0)).toBe(0);
    expect(flatWorld().waterDepthAt(0, 0)).toBe(0);
  });
});

describe('raycast against terrain', () => {
  const height = (x: number, z: number): number =>
    2 * Math.sin(x * 0.15) + 1.5 * Math.cos(z * 0.2) + 0.02 * x;
  const hills = createCollisionWorld(makeLevel({ heightfield: makeHeightfield(100, 401, height) }));

  it('hits an analytic surface within 2 cm at many angles', () => {
    let worst = 0;
    for (const degrees of [90, 60, 35, 15, 6]) {
      for (let turn = 0; turn < 16; turn += 1) {
        const pitch = (degrees * Math.PI) / 180;
        const yaw = (turn / 16) * Math.PI * 2;
        const d = v(Math.cos(pitch) * Math.cos(yaw), -Math.sin(pitch), Math.cos(pitch) * Math.sin(yaw));
        const origin = v(3, 8, -4);
        const hit = hills.raycast(origin, d, 300);
        if (!hit) {
          expect(degrees).toBeLessThan(15); // only flat rays may leave the level
          continue;
        }
        // True intersection by fine marching on the analytic function.
        let t = 0;
        while (origin.y + d.y * t > height(origin.x + d.x * t, origin.z + d.z * t)) t += 0.0005;
        worst = Math.max(worst, Math.abs(hit.point.y - height(hit.point.x, hit.point.z)));
        expect(Math.abs(hit.distance - t) * Math.sin(pitch)).toBeLessThan(0.02);
        expect(hit.normal.x * d.x + hit.normal.y * d.y + hit.normal.z * d.z).toBeLessThan(0);
      }
    }
    expect(worst).toBeLessThan(0.02);
  });

  it('lands exactly on the surface heightAt describes', () => {
    const rng = createRng(9);
    let hits = 0;
    for (let i = 0; i < 2000; i += 1) {
      const origin = v(rng.range(-49, 49), rng.range(4, 9), rng.range(-49, 49));
      const d = unit(rng.range(-1, 1), rng.range(-1, 0.1), rng.range(-1, 1));
      const hit = hills.raycast(origin, d, 200);
      if (!hit) continue;
      hits += 1;
      expect(Math.abs(hit.point.y - hills.heightAt(hit.point.x, hit.point.z))).toBeLessThan(1e-6);
      // Nothing was skipped on the way: the ray is above ground up to the hit.
      for (let k = 1; k < 40; k += 1) {
        const t = (hit.distance * k) / 40;
        const above = origin.y + d.y * t - hills.heightAt(origin.x + d.x * t, origin.z + d.z * t);
        expect(above).toBeGreaterThan(-1e-6);
      }
    }
    expect(hits).toBeGreaterThan(1000);
  });

  it('does not tunnel through a thin ridge at grazing angles', () => {
    // One row of samples at z = 0 is 1 m high, everything else flat.
    const ridge = createCollisionWorld(
      makeLevel({ heightfield: makeHeightfield(100, 201, (_x, z) => (Math.abs(z) < 0.1 ? 1 : 0)) }),
    );
    for (const x of [-20.3, 0, 0.25, 13.7]) {
      const hit = ridge.raycast(v(x, 0.9, 40), v(0, 0, -1), 300);
      expect(hit?.kind).toBe('terrain');
      expect(hit?.point.z).toBeCloseTo(0.05, 6);
    }
    // Skimming along the crest: just above misses, just below hits at once.
    expect(ridge.raycast(v(-40, 1.0001, 0), v(1, 0, 0), 60)).toBeNull();
    const along = ridge.raycast(v(-40, 1.05, 0), unit(1, -0.005, 0), 60);
    expect(along?.point.x).toBeCloseTo(-30, 2);
    // Almost parallel to the crest line, crossing it slowly.
    expect(ridge.raycast(v(-45, 0.5, 2), unit(1, 0, -0.05), 90)?.point.z).toBeCloseTo(0.25, 3);
  });

  it('stops at the edge of the level', () => {
    expect(hills.raycast(v(0, 10, 0), unit(1, 0.1, 0.3), 1000)).toBeNull();
    expect(hills.raycast(v(0, 10, 0), v(0, 1, 0), 1000)).toBeNull();
    expect(hills.raycast(v(200, 10, 0), DOWN, 1000)).toBeNull();
    // From outside, looking in.
    expect(hills.raycast(v(80, 20, 0), unit(-1, -0.4, 0), 1000)?.kind).toBe('terrain');
  });

  it('respects maxDistance and accepts an unlimited one', () => {
    const world = flatWorld();
    expect(world.raycast(v(0, 5, 0), DOWN, 4.9)).toBeNull();
    expect(world.raycast(v(0, 5, 0), DOWN, 5)?.distance).toBeCloseTo(5, 9);
    expect(world.raycast(v(0, 5, 0), DOWN, Infinity)?.distance).toBeCloseTo(5, 9);
    expect(world.raycast(v(0, 5, 0), v(0, 1, 0), Infinity)).toBeNull();
  });

  it('treats the ground as a two-sided sheet for rays that start below it', () => {
    const world = flatWorld();
    const up = world.raycast(v(0, -2, 0), v(0, 1, 0), 100);
    expect(up?.distance).toBeCloseTo(2, 9);
    expect(up?.normal.y).toBeCloseTo(-1, 9);
    expect(world.raycast(v(0, -2, 0), DOWN, 100)).toBeNull();
    // Starting on the surface: down hits at once, up is free.
    expect(world.raycast(v(0, 0, 0), DOWN, 100)?.distance).toBe(0);
    expect(world.raycast(v(0, 0, 0), unit(1, 0.2, 0), 100)).toBeNull();
  });
});

describe('raycast against colliders and water', () => {
  it('returns the nearest of terrain and colliders with the right surface', () => {
    const world = flatWorld([trunk(0, -10, 0.5), box(0, 1, -5, 1, 1, 0.1, { surface: 'metal' })]);
    const front = world.raycast(v(0, 1, 0), v(0, 0, -1), 100);
    expect(front).toMatchObject({ kind: 'collider', colliderIndex: 1, surface: 'metal' });
    expect(front?.distance).toBeCloseTo(4.9, 9);
    const beside = world.raycast(v(-3, 1, 0), unit(3, 0, -10), 100);
    expect(beside).toMatchObject({ kind: 'collider', surface: 'wood' });
    const floor = world.raycast(v(0, 1, 0), unit(0, -1, -1), 100);
    expect(floor).toMatchObject({ kind: 'terrain', colliderIndex: -1, surface: 'grass' });
  });

  it('equals a brute-force search over all colliders', () => {
    const colliders = randomColliders(300, 21);
    const world = flatWorld(colliders);
    const singles: CollisionWorld[] = colliders.map((c) => flatWorld([c]));
    const rng = createRng(22);
    for (let i = 0; i < 150; i += 1) {
      const origin = v(rng.range(-50, 50), rng.range(0.1, 7), rng.range(-50, 50));
      const d = unit(rng.range(-1, 1), rng.range(-0.3, 0.3), rng.range(-1, 1));
      let nearest = Infinity;
      for (const single of singles) {
        nearest = Math.min(nearest, single.raycast(origin, d, 120)?.distance ?? Infinity);
      }
      const hit = world.raycast(origin, d, 120);
      if (nearest === Infinity) expect(hit).toBeNull();
      else expect(hit?.distance).toBeCloseTo(nearest, 9);
    }
  });

  it('stops at the water only when asked', () => {
    const world = waterWorld(1.4);
    const d = unit(0, -1, -1);
    expect(world.raycast(v(0, 2, 0), d, 50)).toMatchObject({ kind: 'terrain' });
    const hit = world.raycast(v(0, 2, 0), d, 50, { stopAtWater: true });
    expect(hit).toMatchObject({ kind: 'water', surface: 'water', normal: { x: 0, y: 1, z: 0 } });
    expect(hit?.point.y).toBeCloseTo(0, 9);
    // The plane exists only where the ground is lower.
    const dry = createCollisionWorld(makeLevel({ waterLevel: -1 }));
    expect(dry.raycast(v(0, 2, 0), d, 50, { stopAtWater: true })?.kind).toBe('terrain');
    // A trunk standing in front of the water wins.
    world.addCollider(trunk(0, -1, 0.3));
    expect(world.raycast(v(0, 2, 0), d, 50, { stopAtWater: true })?.kind).toBe('collider');
  });

  it('raycastInto gives the same answers without allocating, also for foreign worlds', () => {
    const world = flatWorld([trunk(0, -10, 0.5)]);
    const foreign: CollisionWorld = { ...world };
    delete (foreign as { raycastInto?: unknown }).raycastInto;
    for (const w of [world, foreign]) {
      const out = createRayHit();
      const d = v(0, 0, -1);
      expect(raycastInto(w, v(0, 1, 0), d, 100, false, out)).toBe(true);
      expect(out).toEqual(world.raycast(v(0, 1, 0), d, 100));
      expect(raycastInto(w, v(0, 1, 0), v(0, 0, 1), 100, false, out)).toBe(false);
    }
  });
});
