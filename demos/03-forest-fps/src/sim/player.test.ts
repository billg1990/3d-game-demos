import { describe, expect, it } from 'vitest';
import type { PlayerEvent, PlayerInput, SplatMap } from '../core/contracts';
import { createCollisionWorld } from './collision-world';
import { PLAYER_TUNING, createPlayerState, placePlayer, stepPlayer, type PlayerSimState } from './player';
import { createRng } from './rng';
import {
  DT,
  FORWARD,
  IDLE,
  SPRINT,
  box,
  flatWorld,
  makeHeightfield,
  makeLevel,
  playerAt,
  run,
  slopeWorld,
  trunk,
  waterWorld,
} from './testing/fixtures';

const T = PLAYER_TUNING;
const ofType = <K extends PlayerEvent['type']>(events: readonly PlayerEvent[], type: K) =>
  events.filter((e): e is Extract<PlayerEvent, { type: K }> => e.type === type);

/** Steps until `done` returns true; fails after `limit` steps. */
function stepsUntil(
  state: PlayerSimState,
  world: ReturnType<typeof flatWorld>,
  input: PlayerInput,
  done: () => boolean,
  limit = 600,
): number {
  for (let i = 1; i <= limit; i += 1) {
    run(state, world, input, 1);
    if (done()) return i;
  }
  throw new Error('condition never became true');
}

describe('walking on flat ground', () => {
  it('reaches walk and sprint speed quickly and stops crisply', () => {
    const world = flatWorld();
    const walker = playerAt(world, 0, 0);
    const start = stepsUntil(walker, world, FORWARD, () => walker.speed > 0.99 * T.walkSpeed);
    expect(start * DT).toBeLessThanOrEqual(0.12);
    run(walker, world, FORWARD, 60);
    expect(walker.speed).toBeCloseTo(4.3, 6);
    expect(walker.sprinting).toBe(false);
    expect(walker.position.z).toBeLessThan(-4);
    expect(walker.position.x).toBeCloseTo(0, 9);
    const stop = stepsUntil(walker, world, IDLE, () => walker.speed === 0);
    expect(stop * DT).toBeGreaterThan(0.08);
    expect(stop * DT).toBeLessThanOrEqual(0.15);

    const sprinter = playerAt(world, 0, 0);
    stepsUntil(sprinter, world, SPRINT, () => sprinter.speed > 0.99 * T.sprintSpeed);
    run(sprinter, world, SPRINT, 60);
    expect(sprinter.speed).toBeCloseTo(6.8, 6);
    expect(sprinter.sprinting).toBe(true);
    expect(stepsUntil(sprinter, world, IDLE, () => sprinter.speed === 0) * DT).toBeLessThanOrEqual(0.2);
  });

  it('moves along the camera yaw', () => {
    const world = flatWorld();
    const cases: Array<[Partial<PlayerInput>, number, number]> = [
      [{ moveZ: 1, yaw: 0 }, 0, -1],
      [{ moveX: 1, yaw: 0 }, 1, 0],
      [{ moveZ: 1, yaw: Math.PI / 2 }, -1, 0],
      [{ moveX: 1, yaw: Math.PI / 2 }, 0, -1],
      [{ moveZ: -1, yaw: Math.PI }, 0, -1],
    ];
    for (const [input, dx, dz] of cases) {
      const p = playerAt(world, 0, 0);
      run(p, world, { ...IDLE, ...input }, 60);
      const distance = Math.hypot(p.position.x, p.position.z);
      expect(p.position.x / distance).toBeCloseTo(dx, 6);
      expect(p.position.z / distance).toBeCloseTo(dz, 6);
    }
  });

  it('uses the same speed diagonally, less sideways and backwards, and no sprint there', () => {
    const world = flatWorld();
    const speedOf = (moveX: number, moveZ: number, sprint = false): number => {
      const p = playerAt(world, 0, 0);
      run(p, world, { ...IDLE, moveX, moveZ, sprint }, 60);
      return p.speed;
    };
    expect(speedOf(1, 1)).toBeCloseTo(4.3, 6);
    expect(speedOf(-1, 1, true)).toBeCloseTo(6.8, 6);
    expect(speedOf(1, 0)).toBeCloseTo(4.3 * 0.9, 6);
    expect(speedOf(0, -1)).toBeCloseTo(4.3 * 0.75, 6);
    expect(speedOf(0, -1, true)).toBeCloseTo(4.3 * 0.75, 6);
    expect(speedOf(1, 0, true)).toBeCloseTo(4.3 * 0.9, 6);
    expect(speedOf(0, 0.5)).toBeCloseTo(4.3 * 0.5, 6);
  });

  it('copies the look angles and clamps the pitch', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    run(p, world, { ...IDLE, yaw: 12.5, pitch: 3 }, 1);
    expect(p.yaw).toBe(12.5);
    expect(p.pitch).toBe(1.55);
    run(p, world, { ...IDLE, pitch: -3 }, 1);
    expect(p.pitch).toBe(-1.55);
  });

  it('stays inside the playable rectangle and slides along its edge', () => {
    const world = createCollisionWorld(makeLevel({ playable: 5 }));
    const p = playerAt(world, 0, 0);
    run(p, world, { ...SPRINT, moveX: 1 }, 240);
    expect(p.position.x).toBe(5 - 0.35);
    expect(p.position.z).toBe(-5 + 0.35);
    expect(p.speed).toBe(0);
    const q = playerAt(world, 0, -4.6);
    run(q, world, { ...FORWARD, moveX: 1 }, 30);
    expect(q.position.z).toBe(-5 + 0.35);
    expect(q.position.x).toBeGreaterThan(1.2);
  });
});

describe('jumping', () => {
  const JUMP: PlayerInput = { ...IDLE, jump: true };

  it('reaches the designed apex and lands with an event and an eye dip', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    let apex = 0;
    let lowestEye = Infinity;
    const events = run(
      p,
      world,
      (i) => (i === 0 ? JUMP : IDLE),
      90,
      () => {
        apex = Math.max(apex, p.position.y);
        lowestEye = Math.min(lowestEye, p.eyeHeight);
      },
    );
    expect(Math.abs(apex - 1.1)).toBeLessThan(0.05);
    expect(events.map((e) => e.type)).toEqual(['jump', 'land']);
    const [land] = ofType(events, 'land');
    expect(land.speed).toBeGreaterThan(6.4);
    expect(land.speed).toBeLessThan(7.4);
    expect(land.surface).toBe('grass');
    expect(lowestEye).toBeLessThan(1.68);
    expect(lowestEye).toBeGreaterThanOrEqual(1.7 - 0.12);
    expect(p.eyeHeight).toBeCloseTo(1.7, 3);
    expect(p.grounded).toBe(true);
    expect(p.airTime).toBe(0);
  });

  it('dips deeper after a hard landing and recovers smoothly', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0, 5);
    const eyes: number[] = [];
    const events = run(p, world, IDLE, 90, () => eyes.push(p.eyeHeight));
    expect(ofType(events, 'land')[0].speed).toBeCloseTo(Math.sqrt(2 * 22 * 5), 0);
    const low = Math.min(...eyes);
    expect(low).toBeLessThan(1.6);
    expect(low).toBeGreaterThanOrEqual(1.7 - 0.12 - 1e-9);
    const first = eyes.findIndex((eye) => eye < 1.69);
    const recovered = eyes.findIndex((eye, i) => i > eyes.indexOf(low) && eye > 1.7 - 0.12 * 0.35);
    expect((recovered - first) * DT).toBeLessThan(0.2);
    // On the way down the eyes may move fast (they were falling at 15 m/s); the way back is gentle.
    for (let i = eyes.indexOf(low) + 1; i < eyes.length; i += 1) {
      expect(eyes[i]).toBeGreaterThanOrEqual(eyes[i - 1]);
      expect(eyes[i] - eyes[i - 1]).toBeLessThan(0.025);
    }
  });

  it('jumps once per press, however long the key is held', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    expect(ofType(run(p, world, JUMP, 180), 'jump')).toHaveLength(1);
    run(p, world, IDLE, 1);
    expect(ofType(run(p, world, JUMP, 60), 'jump')).toHaveLength(1);
  });

  it('accepts a press shortly before landing, but not an early one', () => {
    const world = flatWorld();
    const landing = (() => {
      const p = playerAt(world, 0, 0);
      let step = -1;
      run(
        p,
        world,
        (i) => (i === 0 ? JUMP : IDLE),
        60,
        (i, events) => {
          if (events.some((e) => e.type === 'land')) step = i;
        },
      );
      return step;
    })();
    expect(landing).toBeGreaterThan(30);
    const jumpsWithPress = (before: number): number => {
      const p = playerAt(world, 0, 0);
      const input = (i: number): PlayerInput => (i === 0 || i === landing - before ? JUMP : IDLE);
      return ofType(run(p, world, input, landing + 20), 'jump').length;
    };
    expect(jumpsWithPress(3)).toBe(2);
    expect(jumpsWithPress(6)).toBe(2); // 0.10 s before
    expect(jumpsWithPress(12)).toBe(1); // 0.20 s before
  });

  it('allows a jump just after walking off an edge, but no second jump in the air', () => {
    const cliff = (): ReturnType<typeof flatWorld> => flatWorld([box(0, 1.5, 0, 2, 1.5, 2)]);
    const jumpAfter = (delay: number): number => {
      const world = cliff();
      const p = playerAt(world, 0, 0, 3);
      let left = -1;
      const events = run(
        p,
        world,
        (i) => (left >= 0 && i === left + delay ? { ...FORWARD, jump: true } : FORWARD),
        80,
        (i) => {
          if (left < 0 && !p.grounded) left = i;
        },
      );
      expect(left).toBeGreaterThan(0);
      return ofType(events, 'jump').length;
    };
    expect(jumpAfter(1)).toBe(1);
    expect(jumpAfter(5)).toBe(1);
    expect(jumpAfter(10)).toBe(0);

    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    const events = run(p, world, (i) => (i === 0 || i === 4 ? JUMP : IDLE), 20);
    expect(ofType(events, 'jump')).toHaveLength(1);
  });

  it('keeps momentum, and steering in the air never exceeds sprint speed', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 20);
    run(p, world, SPRINT, 40);
    let fastest = 0;
    run(
      p,
      world,
      (i) => ({ ...SPRINT, jump: i === 0, moveX: 1, yaw: i * 0.04 }),
      30,
      () => {
        expect(p.grounded).toBe(false);
        fastest = Math.max(fastest, p.speed);
      },
    );
    expect(fastest).toBeLessThanOrEqual(T.sprintSpeed + 1e-9);
    expect(fastest).toBeGreaterThan(6);
    // Without input the horizontal speed is kept.
    const q = playerAt(world, 0, 20);
    run(q, world, SPRINT, 40);
    run(q, world, (i) => ({ ...IDLE, jump: i === 0 }), 1);
    const speed = q.speed;
    run(q, world, IDLE, 20);
    expect(q.speed).toBeCloseTo(speed, 9);
  });

  it('cannot start a sprint in the air', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    run(p, world, JUMP, 5);
    run(p, world, SPRINT, 20);
    expect(p.sprinting).toBe(false);
    expect(p.speed).toBeLessThanOrEqual(T.walkSpeed + 1e-9);
  });

  it('limits the falling speed', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0, 200);
    p.grounded = false;
    run(p, world, IDLE, 200);
    expect(p.velocity.y).toBe(-40);
    run(p, world, IDLE, 200);
    expect(p.position.y).toBe(0);
  });
});

describe('slopes', () => {
  it('follows a 20 degree slope up and down without leaving the ground', () => {
    const world = slopeWorld(20);
    const p = playerAt(world, 0, 2);
    const airborne: number[] = [];
    const up = run(p, world, SPRINT, 150, (i) => {
      if (!p.grounded) airborne.push(i);
      expect(p.position.y).toBeCloseTo(world.heightAt(p.position.x, p.position.z), 9);
    });
    expect(p.position.y).toBeGreaterThan(4);
    const down = run(p, world, { ...SPRINT, yaw: Math.PI }, 180, (i) => {
      if (!p.grounded) airborne.push(i);
    });
    expect(p.position.y).toBe(0);
    expect(airborne).toEqual([]);
    expect(ofType([...up, ...down], 'land')).toEqual([]);
    expect(p.eyeHeight).toBeCloseTo(1.7, 6);
  });

  it('still walks up 45 degrees', () => {
    const world = slopeWorld(45);
    const p = playerAt(world, 0, 1);
    run(p, world, FORWARD, 120);
    expect(p.position.y).toBeGreaterThan(5);
  });

  it('cannot walk or jump up a 60 degree slope', () => {
    const world = slopeWorld(60);
    const p = playerAt(world, 0, 3);
    let highest = 0;
    run(
      p,
      world,
      (i) => ({ ...SPRINT, jump: i % 40 < 5 }),
      600,
      () => {
        if (p.grounded) highest = Math.max(highest, p.position.y);
      },
    );
    expect(highest).toBeLessThan(0.6);
    expect(p.position.z).toBeGreaterThan(-1.5);
  });

  it('slides down a 60 degree slope, also against the movement keys', () => {
    for (const input of [IDLE, FORWARD]) {
      const world = slopeWorld(60);
      const p = playerAt(world, 0, -5);
      const top = p.position.y;
      run(p, world, input, 30);
      expect(p.position.y).toBeLessThan(top - 0.7);
      expect(p.grounded).toBe(false);
      expect(p.position.y).toBeCloseTo(world.heightAt(p.position.x, p.position.z), 6);
      run(p, world, input, 240);
      // Pressing against the foot of the slope, the player may stand on its first, rounded half metre.
      expect(p.position.y).toBeLessThan(input === IDLE ? 0.01 : 0.5);
      if (input === IDLE) expect(p.grounded).toBe(true);
    }
  });

  it('can walk along the foot of a steep slope', () => {
    const world = slopeWorld(60);
    const p = playerAt(world, 0, 0.5);
    run(p, world, { ...FORWARD, moveX: 1 }, 120);
    expect(p.position.x).toBeGreaterThan(5);
    expect(p.position.y).toBeLessThan(0.5);
  });
});

describe('obstacles', () => {
  const gapTo = (p: PlayerSimState, x: number, z: number, r: number): number =>
    Math.hypot(p.position.x - x, p.position.z - z) - r - T.radius;

  it('cannot pass through a trunk from any direction, and slides around it', () => {
    for (let k = 0; k < 16; k += 1) {
      const yaw = (k / 16) * Math.PI * 2;
      const dx = -Math.sin(yaw);
      const dz = -Math.cos(yaw);
      const world = flatWorld([trunk(0, 0, 0.3)]);
      // Aim 10 cm beside the centre.
      const p = playerAt(world, -dx * 3 + dz * 0.1, -dz * 3 - dx * 0.1);
      run(p, world, { ...SPRINT, yaw }, 120, () => {
        expect(gapTo(p, 0, 0, 0.3)).toBeGreaterThan(-1e-6);
      });
      expect(p.position.x * dx + p.position.z * dz).toBeGreaterThan(3);
    }
  });

  it('stops dead in front of a trunk that is hit in the middle', () => {
    const world = flatWorld([trunk(0, 0, 0.3)]);
    const p = playerAt(world, 0, 3);
    const events = run(p, world, SPRINT, 120);
    expect(p.position.z).toBeCloseTo(0.65, 6);
    expect(p.speed).toBeCloseTo(0, 6);
    const before = { ...p.position };
    expect(run(p, world, SPRINT, 120)).toEqual([]);
    expect(p.position).toEqual(before);
    expect(ofType(events, 'footstep').length).toBeGreaterThan(1);
  });

  it('does not tunnel even when thrown at 60 m/s or with long steps', () => {
    for (const dt of [DT, 0.1]) {
      for (const obstacle of [trunk(0, 0, 0.1), box(0, 1, 0, 3, 1, 0.03)]) {
        const world = flatWorld([obstacle]);
        const p = playerAt(world, 0, 5, 1);
        p.grounded = false;
        p.velocity.z = -60;
        for (let i = 0; i < 30; i += 1) stepPlayer(p, IDLE, world, dt, []);
        expect(p.position.z).toBeGreaterThan(0.3);
      }
    }
  });

  it('settles in a gap that is too narrow, without jitter', () => {
    // Two trunks with 0.6 m between them; the body is 0.7 m wide.
    const world = flatWorld([trunk(-0.6, 0, 0.3), trunk(0.6, 0, 0.3)]);
    for (const x of [0, 0.05, -0.2]) {
      const p = playerAt(world, x, 3);
      run(p, world, SPRINT, 120);
      expect(p.position.z).toBeGreaterThan(0.2);
      const settled = { ...p.position };
      let largest = 0;
      let last = { ...p.position };
      run(p, world, SPRINT, 120, () => {
        largest = Math.max(largest, Math.hypot(p.position.x - last.x, p.position.z - last.z));
        last = { ...p.position };
        expect(gapTo(p, -0.6, 0, 0.3)).toBeGreaterThan(-0.002);
        expect(gapTo(p, 0.6, 0, 0.3)).toBeGreaterThan(-0.002);
      });
      expect(largest).toBeLessThan(1e-4);
      expect(Math.hypot(p.position.x - settled.x, p.position.z - settled.z)).toBeLessThan(1e-3);
      expect(p.speed).toBeLessThan(0.05);
      // And it is not stuck there.
      run(p, world, { ...FORWARD, yaw: Math.PI }, 60);
      expect(p.position.z).toBeGreaterThan(2);
    }
  });

  it('slides along a rotated wall and holds in an inner corner', () => {
    const wall = flatWorld([box(0, 1, 0, 5, 1, 0.1, { yaw: Math.PI / 6 })]);
    const p = playerAt(wall, 0, 2);
    run(p, wall, FORWARD, 90);
    expect(Math.abs(p.position.x)).toBeGreaterThan(1);
    const corner = flatWorld([box(0, 1, -2, 3, 1, 0.1), box(2, 1, 0, 0.1, 1, 3)]);
    const q = playerAt(corner, 0, 0);
    run(q, corner, { ...SPRINT, moveX: 1 }, 120);
    expect(q.position.x).toBeCloseTo(2 - 0.1 - 0.35, 4);
    expect(q.position.z).toBeCloseTo(-2 + 0.1 + 0.35, 4);
  });

  it('jumps onto a stump, stands on it and falls when walking off', () => {
    const world = flatWorld([trunk(0, 0, 0.6, 0.8)]);
    const p = playerAt(world, 0, 1.6);
    run(p, world, (i) => ({ ...(p.position.z > 0.1 ? FORWARD : IDLE), jump: i < 5 }), 90);
    expect(p.grounded).toBe(true);
    expect(p.position.y).toBe(0.8);
    run(p, world, IDLE, 60);
    expect(p.position.y).toBe(0.8);
    const events = run(p, world, FORWARD, 60);
    expect(p.position.y).toBe(0);
    expect(ofType(events, 'land')).toHaveLength(1);
    expect(ofType(events, 'jump')).toHaveLength(0);
  });

  it('does not step up onto a stump without jumping', () => {
    const world = flatWorld([trunk(0, 0, 0.6, 0.3)]);
    const p = playerAt(world, 0, 2);
    run(p, world, FORWARD, 90);
    expect(p.position.z).toBeCloseTo(0.95, 6);
    expect(p.position.y).toBe(0);
  });

  it('steps up onto a walkable bridge and crosses the trench', () => {
    // A 2 m deep trench along X between z = -3 and z = +3, bridged by a 0.3 m high deck.
    const heightfield = makeHeightfield(100, 201, (_x, z) => (Math.abs(z) < 3 ? -2 : 0));
    const world = createCollisionWorld(makeLevel({ heightfield }));
    world.addCollider(box(0, 0.15, 0, 1.2, 0.15, 5, { walkable: true }));
    world.addCollider(box(-1.15, 0.8, 0, 0.06, 0.5, 5));
    world.addCollider(box(1.15, 0.8, 0, 0.06, 0.5, 5));
    const p = playerAt(world, 0, 8);
    let onDeck = 0;
    let largestEyeStep = 0;
    let eye = p.position.y + p.eyeHeight;
    const events = run(p, world, FORWARD, 240, () => {
      if (p.position.y === 0.3) onDeck += 1;
      else expect(p.position.y).toBe(0);
      expect(p.grounded).toBe(true);
      const now = p.position.y + p.eyeHeight;
      largestEyeStep = Math.max(largestEyeStep, Math.abs(now - eye));
      eye = now;
    });
    expect(p.position.z).toBeLessThan(-8);
    expect(onDeck).toBeGreaterThan(100);
    expect(largestEyeStep).toBeLessThan(0.08); // the 0.3 m step is smoothed for the eyes
    const surfaces = ofType(events, 'footstep').map((e) => e.surface);
    expect(surfaces[0]).toBe('grass');
    expect(surfaces.filter((s) => s === 'wood').length).toBeGreaterThan(10);
    // Landing reports the same surface: the deck, not the ground below it.
    const jumper = playerAt(world, 0, 0, 0.3);
    const jump = run(jumper, world, (i) => (i === 0 ? { ...IDLE, jump: true } : IDLE), 60);
    expect(ofType(jump, 'land').map((e) => e.surface)).toEqual(['wood']);
    // The rails hold.
    const q = playerAt(world, 0, 0, 0.3);
    run(q, world, { ...IDLE, moveX: 1 }, 60);
    expect(q.position.x).toBeCloseTo(1.09 - 0.35, 6);
    // Without the deck the trench is real.
    const r = playerAt(world, 3, 5);
    run(r, world, FORWARD, 60);
    expect(r.position.y).toBe(-2);
  });

  it('bumps its head under a box and walks under it when there is room', () => {
    const world = flatWorld([box(0, 2.25, 0, 2, 0.25, 2)]); // underside at 2.0 m
    const p = playerAt(world, 0, 4);
    run(p, world, FORWARD, 56);
    expect(Math.abs(p.position.z)).toBeLessThan(0.5);
    let highest = 0;
    const events = run(
      p,
      world,
      (i) => ({ ...IDLE, jump: i === 0 }),
      60,
      () => {
        highest = Math.max(highest, p.position.y);
      },
    );
    expect(highest).toBeCloseTo(0.2, 6);
    expect(p.position.y).toBe(0);
    expect(events[0].type).toBe('jump');
    // Too low to pass: it is a wall.
    const low = flatWorld([box(0, 1.75, 0, 2, 0.25, 2)]);
    const q = playerAt(low, 0, 4);
    run(q, low, FORWARD, 120);
    expect(q.position.z).toBeCloseTo(2.35, 6);
  });

  it('stops, without being thrown aside, where rising ground leaves no headroom', () => {
    const heightfield = makeHeightfield(100, 201, (_x, z) => Math.max(0, -z) * 0.4);
    const world = createCollisionWorld(makeLevel({ heightfield }));
    world.addCollider(box(0, 2.7, -4, 6, 0.2, 8)); // underside at 2.5 m, far over both sides
    const p = playerAt(world, 0, 3);
    let last = { ...p.position };
    run(p, world, FORWARD, 200, () => {
      const moved = Math.hypot(p.position.x - last.x, p.position.z - last.z);
      expect(moved).toBeLessThan(0.08);
      last = { ...p.position };
    });
    expect(p.position.y + T.height).toBeLessThanOrEqual(2.5 + 1e-3);
    expect(p.position.z).toBeCloseTo(-0.7 / 0.4, 0);
    run(p, world, { ...FORWARD, yaw: Math.PI }, 60);
    expect(p.position.z).toBeGreaterThan(1);
  });

  it('pushes the player out of a solid that appears around him', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    world.addCollider(trunk(0.2, 0, 0.5));
    run(p, world, IDLE, 5);
    expect(gapTo(p, 0.2, 0, 0.5)).toBeGreaterThan(-1e-6);
  });
});

describe('water', () => {
  it('slows the player with depth and forbids sprinting', () => {
    const expected: Array<[number, number]> = [
      [0.2, 1 - 0.55 * 0.2],
      [0.5, 1 - 0.55 * 0.5],
      [1.0, 0.45],
      [1.3, 0.45],
    ];
    for (const [depth, factor] of expected) {
      const world = waterWorld(depth);
      const p = playerAt(world, 0, 0);
      const events = run(p, world, FORWARD, 90);
      expect(p.waterDepth).toBeCloseTo(depth, 6);
      expect(p.speed).toBeCloseTo(4.3 * factor, 4);
      expect(ofType(events, 'footstep').every((e) => e.wading)).toBe(true);
      const s = playerAt(world, 0, 0);
      run(s, world, SPRINT, 90);
      expect(s.sprinting).toBe(depth <= 0.5);
      expect(s.position.y + s.eyeHeight).toBeGreaterThan(0.3); // eyes above the surface
    }
  });

  it('weakens the jump with depth', () => {
    const apex = (depth: number): number => {
      const world = waterWorld(depth);
      const p = playerAt(world, 0, 0);
      let highest = 0;
      run(p, world, { ...IDLE, jump: true }, 60, () => {
        highest = Math.max(highest, p.position.y + depth);
      });
      return highest;
    };
    expect(apex(0.3)).toBeGreaterThan(0.4);
    expect(apex(0.3)).toBeLessThan(0.7);
    expect(apex(1.1)).toBeCloseTo(0, 6);
  });

  const riverBank = makeHeightfield(100, 201, (_x, z) => Math.max(-1.4, Math.min(0.5, z * 0.3)));

  it('lets the player wade across a river', () => {
    const world = createCollisionWorld(makeLevel({ heightfield: riverBank, waterLevel: 0 }));
    const p = playerAt(world, 0, 3);
    run(p, world, FORWARD, 400);
    expect(p.waterDepth).toBeCloseTo(1.4, 5);
    expect(p.position.z).toBeLessThan(-8);
  });

  it('can block deep water instead (tuning flag)', () => {
    const world = createCollisionWorld(makeLevel({ heightfield: riverBank, waterLevel: 0 }));
    const tuning = { ...T, blockDeepWater: true };
    const p = playerAt(world, 0, 3);
    run(p, world, FORWARD, 400, undefined, tuning);
    expect(p.waterDepth).toBeLessThanOrEqual(0.4 + 1e-6);
    expect(p.waterDepth).toBeGreaterThan(0.3);
    run(p, world, { ...FORWARD, moveX: 1 }, 60, undefined, tuning);
    expect(p.position.x).toBeGreaterThan(1); // slides along the shore
    run(p, world, { ...FORWARD, yaw: Math.PI }, 60, undefined, tuning);
    expect(p.waterDepth).toBe(0);
  });
});

describe('footsteps', () => {
  it('come every half stride with alternating feet', () => {
    const world = flatWorld();
    for (const [input, stride] of [
      [FORWARD, 1.5],
      [SPRINT, 2.1],
    ] as const) {
      const p = playerAt(world, 0, 30);
      const at: number[] = [];
      const feet: number[] = [];
      run(p, world, input, 400, (_i, events) => {
        for (const step of ofType(events, 'footstep')) {
          at.push(p.position.z);
          feet.push(step.foot);
          expect(step.surface).toBe('grass');
          expect(step.wading).toBe(false);
        }
      });
      expect(at.length).toBeGreaterThan(20);
      for (let i = 2; i < at.length; i += 1) {
        expect(Math.abs(at[i - 1] - at[i] - stride / 2)).toBeLessThan(0.12);
        expect(feet[i]).toBe(1 - feet[i - 1]);
      }
      expect((at[1] - at[at.length - 1]) / (at.length - 2)).toBeCloseTo(stride / 2, 1);
    }
  });

  it('report the ground layer', () => {
    // West half dirt, east half sand.
    const splat: SplatMap = { width: 2, height: 1, stride: 3, data: new Uint8Array([255, 0, 0, 0, 0, 255]) };
    const world = createCollisionWorld(makeLevel({ splat }));
    const p = playerAt(world, -4, 0);
    const surfaces = ofType(run(p, world, { ...IDLE, moveX: 1 }, 150), 'footstep').map((e) => e.surface);
    expect(surfaces[0]).toBe('dirt');
    expect(surfaces[surfaces.length - 1]).toBe('sand');
  });

  it('are silent in the air', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    run(p, world, SPRINT, 30);
    run(
      p,
      world,
      (i) => ({ ...SPRINT, jump: i === 0 }),
      30,
      (_i, events) => {
        expect(p.grounded).toBe(false);
        expect(ofType(events, 'footstep')).toEqual([]);
      },
    );
  });
});

describe('robustness', () => {
  it('does nothing for a dt of zero, negative or NaN', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    run(p, world, SPRINT, 10);
    const before = structuredClone(p);
    const events: PlayerEvent[] = [];
    for (const dt of [0, -1, NaN]) stepPlayer(p, { ...SPRINT, jump: true, yaw: 1 }, world, dt, events);
    expect(p).toEqual(before);
    expect(events).toEqual([]);
  });

  it('treats NaN input as zero', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    run(p, world, { ...IDLE, moveX: NaN, moveZ: NaN, yaw: NaN, pitch: NaN }, 10);
    expect(p.position).toEqual({ x: 0, y: 0, z: 0 });
    expect(p.yaw).toBe(0);
    expect(p.pitch).toBe(0);
  });

  it('works with a plain PlayerState that has no internals', () => {
    const world = flatWorld();
    const { sim, ...plain } = playerAt(world, 0, 0);
    expect(sim.jumpHeld).toBe(false);
    stepPlayer(plain, FORWARD, world, DT, []);
    expect(plain.speed).toBeGreaterThan(0);
  });

  it('placePlayer teleports and resets the motion', () => {
    const world = flatWorld();
    const p = playerAt(world, 0, 0);
    run(p, world, { ...SPRINT, jump: true }, 10);
    placePlayer(p, 4, 0, 5, 1);
    const fresh = createPlayerState({ position: { x: 4, y: 0, z: 5 }, yaw: 1 });
    expect({ ...p, stepPhase: 0 }).toEqual(fresh);
  });

  /** Hills, a river, 120 obstacles, and a level that is steep in places. */
  function wildWorld(): ReturnType<typeof flatWorld> {
    const heightfield = makeHeightfield(
      80,
      161,
      (x, z) =>
        2.5 * Math.sin(x * 0.35) * Math.cos(z * 0.3) +
        0.4 * Math.sin(x * 2.1 + z) +
        (x > 25 ? (x - 25) * 2 : 0),
    );
    const world = createCollisionWorld(makeLevel({ heightfield, waterLevel: -1, playable: 34 }));
    const rng = createRng(77);
    for (let i = 0; i < 120; i += 1) {
      const x = rng.range(-34, 34);
      const z = rng.range(-34, 34);
      const y = world.heightAt(x, z);
      if (i % 3 === 0) {
        const extra = { yaw: rng.range(0, 3), walkable: i % 2 === 0 };
        world.addCollider(
          box(x, y + 0.2, z, rng.range(0.2, 2), rng.range(0.1, 0.6), rng.range(0.2, 2), extra),
        );
      } else {
        const radius = rng.range(0.1, 1);
        world.addCollider({ ...trunk(x, z, radius), y0: y - 0.5, y1: y + rng.range(0.1, 4) } as never);
      }
    }
    return world;
  }

  function wildRun(seed: number, steps: number, check?: (p: PlayerSimState) => void): PlayerSimState {
    const world = wildWorld();
    const rng = createRng(seed);
    const p = playerAt(world, 0, 0);
    let input: PlayerInput = IDLE;
    const events: PlayerEvent[] = [];
    for (let i = 0; i < steps; i += 1) {
      if (i % 20 === 0) {
        input = {
          moveX: Math.round(rng.range(-1.5, 1.5)),
          moveZ: Math.round(rng.range(-0.8, 1.5)),
          sprint: rng.next() < 0.6,
          jump: rng.next() < 0.3,
          yaw: input.yaw + rng.range(-1.5, 1.5),
          pitch: rng.range(-2, 2),
        };
      }
      stepPlayer(p, input, world, DT, events);
      check?.(p);
    }
    return p;
  }

  it('survives 10,000 random steps: finite, in bounds, never under the ground', () => {
    const world = wildWorld();
    let largestMove = 0;
    let travelled = 0;
    let last = { x: 0, z: 0 };
    wildRun(5, 10000, (p) => {
      const { x, y, z } = p.position;
      const numbers = [x, y, z, p.velocity.x, p.velocity.y, p.velocity.z, p.eyeHeight, p.speed, p.stepPhase];
      if (!numbers.every(Number.isFinite)) throw new Error(`not finite: ${JSON.stringify(p)}`);
      if (Math.abs(x) > 33.65 || Math.abs(z) > 33.65) throw new Error(`out of bounds: ${x}, ${z}`);
      if (y < world.heightAt(x, z) - 0.01) throw new Error(`under the ground at ${x}, ${z}`);
      if (p.eyeHeight < 1.7 - 0.12 - 0.35 - 1e-9 || p.eyeHeight > 1.7 + 0.35) throw new Error('eye height');
      const moved = Math.hypot(x - last.x, z - last.z);
      largestMove = Math.max(largestMove, moved);
      travelled += moved;
      last = { x, z };
    });
    expect(travelled).toBeGreaterThan(200);
    expect(largestMove).toBeLessThan(0.5); // no teleports out of obstacles
  });

  it('gives bit-identical results for identical inputs', () => {
    expect(wildRun(8, 3000)).toEqual(wildRun(8, 3000));
  });
});
