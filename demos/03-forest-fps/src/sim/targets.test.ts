import { describe, expect, it } from 'vitest';
import type { TargetDef, Vec3Like } from '../core/contracts';
import { heightAt } from './heightfield';
import {
  TARGET_SHAPES,
  TARGET_SIZE,
  createTargets,
  hitTarget,
  raycastAll,
  raycastTargets,
  stepTargets,
  targetScale,
  type TargetHit,
  type TargetSim,
} from './targets';
import { DT, flatWorld, playerAt, run, FORWARD, trunk } from './testing/fixtures';

const v = (x: number, y: number, z: number): Vec3Like => ({ x, y, z });
const NORTH = v(0, 0, -1);

/**
 * Four targets, 5 m apart along X, all facing +Z (towards the shooter at z = 10). The spawn point is near,
 * so they have their plain size, unless `spawn` is far away.
 */
function range(yaw = 0, spawn = v(7.5, 0, 10)) {
  const world = flatWorld();
  const defs: TargetDef[] = [0, 1, 2, 3].map((i) => ({ id: `t${i}`, position: v(i * 5, 0, 0), yaw }));
  const targets = createTargets(defs, world, spawn);
  const [gong, plate, , spinner] = targets;
  return { world, targets, gong, plate, spinner };
}

/** Fires straight north at (x, y) and applies the hit. */
function shoot(targets: readonly TargetSim[], x: number, y: number, energy = 1): TargetHit | null {
  const hit = raycastTargets(targets, v(x, y, 10), NORTH, 100);
  if (hit) hitTarget(hit.target, hit, NORTH, energy);
  return hit;
}

const step = (targets: readonly TargetSim[], seconds: number, each?: () => void): void => {
  for (let i = 0; i < Math.round(seconds / DT); i += 1) {
    stepTargets(targets, DT);
    each?.();
  }
};

describe('createTargets', () => {
  it('cycles the kinds and puts metal stands into the world', () => {
    const { world, targets } = range();
    expect(targets.map((t) => t.kind)).toEqual(['gong', 'plate', 'gong', 'spinner']);
    expect(world.colliders).toHaveLength(3 + 2 + 3 + 2);
    expect(world.colliders.every((c) => c.surface === 'metal')).toBe(true);
    // The left post of the first gong is hit; the open frame beside the disc is not.
    expect(world.raycast(v(-0.45, 1, 10), NORTH, 50)?.kind).toBe('collider');
    expect(world.raycast(v(-0.3, 1, 10), NORTH, 50)).toBeNull();
  });

  it('turns the stand with the facing yaw', () => {
    const { world } = range(Math.PI / 2); // facing +X: the frame runs along Z
    expect(world.raycast(v(20, 1, 0.45), v(-1, 0, 0), 50)?.kind).toBe('collider');
    expect(world.raycast(v(0.2, 1, 5), NORTH, 4)).toBeNull();
  });

  it('gives the sizes asked for', () => {
    const { gong, plate, spinner } = TARGET_SHAPES;
    expect(gong.pivotHeight + gong.plate.offsetY).toBeCloseTo(1.35, 9);
    expect(gong.plate).toMatchObject({ shape: 'disc', radius: 0.25 });
    expect(plate.pivotHeight + plate.plate.offsetY).toBeCloseTo(0.5 + 0.375, 9);
    expect(spinner.pivotHeight + spinner.plate.offsetY).toBeCloseTo(1.2, 9);
  });

  it('stops the player at the posts', () => {
    const { world } = range();
    const p = playerAt(world, -0.45, 3);
    run(p, world, FORWARD, 120);
    expect(p.position.z).toBeGreaterThan(0.3);
  });
});

describe('larger targets far away', () => {
  /** Far enough from everything that all four targets have the largest size. */
  const FAR = v(7.5, 0, 200);
  const S = TARGET_SIZE.largest;

  it('grow with the distance from the spawn point, within limits', () => {
    expect(targetScale(0)).toBe(1);
    expect(targetScale(32)).toBe(1);
    expect(targetScale(38)).toBeCloseTo(1.1875, 9);
    expect(targetScale(56.8)).toBeCloseTo(1.775, 9);
    expect(targetScale(500)).toBe(1.8);
    expect(targetScale(NaN)).toBe(1);
    const world = flatWorld();
    const defs = [10, 48].map((z, i) => ({ id: `t${i}`, position: v(0, 3, z), yaw: 0 }));
    // Measured on the map: the difference in height does not count.
    expect(createTargets(defs, world, v(0, 90, 0)).map((t) => t.scale)).toEqual([1, 1.5]);
  });

  it('keep the plate off the ground and inside its larger stand', () => {
    const { world, targets } = range(0, FAR);
    expect(targets.map((t) => t.scale)).toEqual([S, S, S, S]);
    // The gong's posts have moved outwards, the bar upwards, and both are still found by a bullet.
    expect(world.raycast(v(-0.45 * S, 1, 10), NORTH, 50)?.kind).toBe('collider');
    expect(world.raycast(v(-0.45, 1, 10), NORTH, 50)).toBeNull();
    expect(world.raycast(v(0.1, 1.9 * S, 10), NORTH, 50)?.kind).toBe('collider');
    for (const { kind } of targets) {
      const { pivotHeight, plate } = TARGET_SHAPES[kind];
      const half = plate.shape === 'disc' ? plate.radius : plate.height / 2;
      expect((pivotHeight + plate.offsetY - half) * S).toBeGreaterThan(0.45);
    }
  });

  it.each([
    // kind, x of the target, height of the plate's centre, half width and half height at scale 1
    ['gong', 0, 1.35, 0.25, 0.25],
    ['plate', 5, 0.875, 0.225, 0.375],
    ['spinner', 15, 1.2, 0.1, 0.3],
  ] as const)('%s: hit just inside the scaled rim, missed just outside', (kind, x, height, halfX, halfY) => {
    const { targets } = range(0, FAR);
    const at = (dx: number, dy: number) =>
      raycastTargets(targets, v(x + dx * halfX * S, (height + dy * halfY) * S, 10), NORTH, 100);
    for (const [dx, dy] of [
      [1, 0],
      [-1, 0],
      [0, 1],
      [0, -1],
    ] as const) {
      const hit = at(dx * 0.98, dy * 0.98);
      expect(hit?.target.kind).toBe(kind);
      expect(at(dx * 1.02, dy * 1.02)).toBeNull();
      // The place on the plate comes back in plain units, for marks and for the reaction.
      expect(hit?.local.x).toBeCloseTo(dx * 0.98 * halfX, 9);
      expect(hit?.local.y).toBeCloseTo(TARGET_SHAPES[kind].plate.offsetY + dy * 0.98 * halfY, 9);
      expect(hit?.point.x).toBeCloseTo(x + dx * 0.98 * halfX * S, 9);
      expect(hit?.distance).toBeCloseTo(10 - (TARGET_SHAPES[kind].plate.thickness / 2) * S, 9);
    }
    // The range limit is in metres, not in the target's units.
    expect(raycastTargets(targets, v(x, height * S, 10), NORTH, 9.9)).toBeNull();
    expect(raycastTargets(targets, v(x, height * S, 10), NORTH, 10)?.target.kind).toBe(kind);
  });

  it('move like the plain ones when they are hit in the same place', () => {
    const motion = (spawn: Vec3Like, scale: number): number[][] => {
      const { targets } = range(0, spawn);
      shoot(targets, 0, 1.3 * scale);
      shoot(targets, 5, 0.9 * scale);
      shoot(targets, 15, 1.4 * scale);
      const angles: number[][] = [];
      step(targets, 3, () => angles.push(targets.map((t) => t.angle)));
      return angles;
    };
    const plain = motion(v(7.5, 0, 10), 1);
    const large = motion(FAR, S);
    expect(plain.at(20)!.filter((angle) => angle !== 0)).toHaveLength(3);
    plain.forEach((angles, i) => angles.forEach((a, k) => expect(large[i]![k]).toBeCloseTo(a, 9)));
  });
});

describe('raycastTargets', () => {
  it('hits every kind in the middle and reports the place on the plate', () => {
    const { targets } = range();
    const heights = { gong: 1.35, plate: 0.875, spinner: 1.2 };
    targets.forEach((target, i) => {
      const hit = raycastTargets(targets, v(i * 5 + 0.05, heights[target.kind], 10), NORTH, 100);
      expect(hit?.target).toBe(target);
      expect(hit?.distance).toBeCloseTo(10, 1);
      expect(hit?.distance).toBeLessThan(10);
      expect(hit?.normal.z).toBeCloseTo(1, 9);
      expect(hit?.local.x).toBeCloseTo(0.05, 9);
      expect(hit?.local.y).toBeCloseTo(TARGET_SHAPES[target.kind].plate.offsetY, 9);
      expect(hit?.point.y).toBeCloseTo(heights[target.kind], 9);
    });
  });

  it('misses beside the plate and beyond the range', () => {
    const { targets } = range();
    expect(raycastTargets(targets, v(0.2, 1.55, 10), NORTH, 100)).toBeNull(); // corner of the disc's square
    expect(raycastTargets(targets, v(0.3, 1.35, 10), NORTH, 100)).toBeNull();
    expect(raycastTargets(targets, v(0, 1.35, 10), NORTH, 9)).toBeNull();
    expect(raycastTargets(targets, v(0, 1.35, 10), NORTH, Infinity)?.target.id).toBe('t0');
    expect(raycastTargets([], v(0, 1.35, 10), NORTH, Infinity)).toBeNull();
  });

  it('works for turned targets, with the local x to the right of the painted face', () => {
    const { targets } = range(Math.PI / 2); // facing +X
    const hit = raycastTargets(targets.slice(0, 1), v(10, 1.35, 0.1), v(-1, 0, 0), 100);
    expect(hit?.normal.x).toBeCloseTo(1, 9);
    expect(hit?.local.x).toBeCloseTo(-0.1, 9);
    expect(hit?.local.z).toBeGreaterThan(0);
  });
});

describe('gong', () => {
  it('swings away from the shooter, back again, and comes to rest', () => {
    const { targets, gong } = range();
    expect(shoot(targets, 0, 1.35)?.target).toBe(gong);
    const swing: number[] = [];
    step(targets, 12, () => swing.push(gong.angle));
    // Positive rotation.x moves the hanging disc towards -Z, away from the shooter.
    expect(Math.max(...swing.slice(0, 40))).toBeGreaterThan(0.5);
    expect(Math.max(...swing)).toBeLessThan(1.4);
    expect(Math.min(...swing)).toBeLessThan(-0.2);
    const early = Math.max(...swing.slice(0, 120).map(Math.abs));
    const late = Math.max(...swing.slice(240, 360).map(Math.abs));
    expect(late).toBeLessThan(early * 0.25);
    expect(gong.angle).toBe(0);
    expect(gong.angularVelocity).toBe(0);
    expect(gong.hits).toBe(1);
  });

  it('swings less for weaker and higher hits, and the other way from behind', () => {
    const speedAfter = (y: number, energy: number): number => {
      const { targets, gong } = range();
      shoot(targets, 0, y, energy);
      return gong.angularVelocity;
    };
    expect(speedAfter(1.35, 0.5)).toBeCloseTo(speedAfter(1.35, 1) / 2, 9);
    expect(speedAfter(1.5, 1)).toBeLessThan(speedAfter(1.2, 1));
    const { targets, gong } = range();
    const south = v(0, 0, 1);
    const hit = raycastTargets(targets, v(0, 1.35, -10), south, 100);
    expect(hit && hitTarget(gong, hit, south, 1)).toBe(true);
    expect(hit?.normal.z).toBeCloseTo(-1, 9);
    expect(gong.angularVelocity).toBeLessThan(0);
  });

  it('is hit where it is now, not where it was', () => {
    const { targets, gong } = range();
    gong.angle = 0.6;
    const arm = 0.52;
    const y = 1.87 - arm * Math.cos(0.6);
    const hit = raycastTargets(targets, v(0, y, 10), NORTH, 100);
    expect(hit?.point.z).toBeCloseTo(-arm * Math.sin(0.6), 1);
    expect(hit?.local.y).toBeCloseTo(-arm, 2);
    expect(hit?.normal.y).toBeCloseTo(-Math.sin(0.6), 9);
    expect(hit?.normal.z).toBeCloseTo(Math.cos(0.6), 9);
    // Just above the old lower edge there is nothing any more.
    expect(raycastTargets(targets, v(0, 1.12, 10), NORTH, 100)).toBeNull();
  });

  it('stays within limits under automatic fire', () => {
    const { targets, gong } = range();
    let largest = 0;
    for (let shot = 0; shot < 60; shot += 1) {
      const y = 1.87 - 0.52 * Math.cos(gong.angle);
      shoot(targets, 0, y);
      step(targets, 0.1, () => (largest = Math.max(largest, Math.abs(gong.angle))));
    }
    expect(gong.hits).toBeGreaterThan(20);
    expect(largest).toBeLessThanOrEqual(1.45);
  });
});

describe('plate', () => {
  it('falls backwards, ignores hits while down, and stands up again', () => {
    const { world, targets, plate } = range();
    shoot(targets, 5, 0.875);
    expect(plate.down).toBe(true);
    const phases = new Map<string, number>();
    let lowest = 0;
    let ignored = 0;
    step(targets, 7, () => {
      phases.set(plate.phase, (phases.get(plate.phase) ?? 0) + DT);
      lowest = Math.min(lowest, plate.angle);
      if (plate.down && !raycastTargets(targets, v(5, 0.6, 10), NORTH, 100)) ignored += 1;
    });
    expect([...phases.keys()]).toEqual(['falling', 'down', 'rising', 'up']);
    expect(lowest).toBeCloseTo((-85 * Math.PI) / 180, 9);
    expect(phases.get('falling')).toBeGreaterThan(0.25);
    expect(phases.get('falling')).toBeLessThan(1);
    expect(phases.get('down')).toBeCloseTo(4, 1);
    expect(phases.get('rising')).toBeCloseTo(0.6, 1);
    expect(ignored * DT).toBeGreaterThan(4.6);
    expect(plate).toMatchObject({ down: false, phase: 'up', angle: 0, hits: 1 });
    expect(raycastAll(world, targets, v(5, 0.875, 10), NORTH, 100)?.target?.target).toBe(plate);
  });

  it('lets bullets through while it is down', () => {
    const { world, targets } = range();
    world.addCollider(trunk(5, -8, 0.5));
    shoot(targets, 5, 0.875);
    step(targets, 1.5);
    const shot = raycastAll(world, targets, v(5, 0.875, 10), NORTH, 100);
    expect(shot?.target).toBeNull();
    expect(shot?.hit).toMatchObject({ kind: 'collider', surface: 'wood' });
  });

  it('refuses a second hit and hits from behind', () => {
    const { targets, plate } = range();
    const hit = raycastTargets(targets, v(5, 0.875, 10), NORTH, 100);
    if (!hit) throw new Error('missed');
    expect(hitTarget(plate, hit, v(0, 0, 1), 1)).toBe(false);
    expect(plate.phase).toBe('up');
    expect(hitTarget(plate, hit, NORTH, 1)).toBe(true);
    expect(hitTarget(plate, hit, NORTH, 1)).toBe(false);
    expect(plate.hits).toBe(1);
  });
});

describe('spinner', () => {
  it('turns top-away for hits above the axle and top-towards for hits below', () => {
    const above = range();
    shoot(above.targets, 15, 1.4);
    expect(above.spinner.angularVelocity).toBeLessThan(-5);
    const below = range();
    shoot(below.targets, 15, 1.0);
    expect(below.spinner.angularVelocity).toBeCloseTo(-above.spinner.angularVelocity, 6);
    // Check the sign in space: after a moment the top is further from the shooter (smaller z).
    stepTargets(above.targets, DT);
    expect(0.3 * Math.sin(above.spinner.angle)).toBeLessThan(0);
  });

  it('spins several turns, slows down and rests upright', () => {
    const { targets, spinner } = range();
    shoot(targets, 15, 1.45);
    let turned = 0;
    let last = 0;
    step(targets, 3, () => {
      let delta = spinner.angle - last;
      if (delta > Math.PI) delta -= 2 * Math.PI;
      if (delta < -Math.PI) delta += 2 * Math.PI;
      turned += delta;
      last = spinner.angle;
      expect(Math.abs(spinner.angle)).toBeLessThanOrEqual(Math.PI);
    });
    expect(Math.abs(turned)).toBeGreaterThan(2 * Math.PI * 2);
    step(targets, 15);
    expect(spinner.angle).toBe(0);
    expect(spinner.angularVelocity).toBe(0);
  });

  it('reacts to a hit exactly on the axle and offers its thin edge when turned', () => {
    const { targets, spinner } = range();
    expect(shoot(targets, 15, 1.2)?.target).toBe(spinner);
    expect(Math.abs(spinner.angularVelocity)).toBeGreaterThan(1);
    spinner.angle = Math.PI / 2;
    expect(raycastTargets(targets, v(15, 1.3, 10), NORTH, 100)).toBeNull();
    expect(raycastTargets(targets, v(15, 1.2, 10), NORTH, 100)?.distance).toBeCloseTo(9.7, 6);
  });
});

describe('raycastAll', () => {
  it('returns the nearest of world and targets', () => {
    const { world, targets, gong } = range();
    const plain = raycastAll(world, targets, v(0, 1.35, 10), NORTH, 100);
    expect(plain?.target?.target).toBe(gong);
    expect(plain?.hit).toMatchObject({ kind: 'collider', surface: 'metal', colliderIndex: -1 });
    expect(plain?.hit.distance).toBe(plain?.target?.distance);
    world.addCollider(trunk(0, 5, 0.3));
    const blocked = raycastAll(world, targets, v(0, 1.35, 10), NORTH, 100);
    expect(blocked?.target).toBeNull();
    expect(blocked?.hit.surface).toBe('wood');
    expect(raycastAll(world, targets, v(2.5, 1, 10), NORTH, 100)).toBeNull();
    expect(heightAt(world.heightfield, 0, 0)).toBe(0);
  });

  it('returns results that later calls do not overwrite', () => {
    const { world, targets } = range();
    const down = v(0, -1, 0);
    const first = raycastAll(world, targets, v(-3, 2, 3), down, 100);
    const copy = structuredClone(first);
    raycastAll(world, targets, v(7, 5, 3), down, 100);
    expect(first).toEqual(copy);
  });
});

describe('stepTargets', () => {
  it('is deterministic and ignores bad time steps', () => {
    const simulate = (): TargetSim[] => {
      const { targets } = range();
      shoot(targets, 0, 1.3);
      shoot(targets, 5, 0.9);
      shoot(targets, 15, 1.41);
      step(targets, 2);
      for (const dt of [0, NaN, -1]) stepTargets(targets, dt);
      return targets;
    };
    expect(simulate()).toEqual(simulate());
  });
});
