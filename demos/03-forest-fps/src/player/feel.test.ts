import { describe, expect, it } from 'vitest';
import type { PlayerState } from '../core/contracts';
import { createPlayerState } from '../sim';
import {
  CAMERA_TUNING,
  createCameraFeel,
  ease,
  landingNod,
  MOVE_TUNING,
  resetCameraFeel,
  stepCameraFeel,
} from './feel';

const DT = 1 / 60;

function standing(): PlayerState {
  return createPlayerState({ position: { x: 0, y: 0, z: 0 }, yaw: 0 });
}

/** Runs the effects while `drive` moves the player, and records the offsets after every step. */
function run(steps: number, drive: (player: PlayerState, step: number) => void, aim = 0) {
  const feel = createCameraFeel();
  const player = standing();
  const curve = [];
  for (let i = 0; i < steps; i++) {
    drive(player, i);
    const pace = Math.max(0, player.speed - 4.3) / 2.5;
    const stride = MOVE_TUNING.walkStride + pace * (MOVE_TUNING.sprintStride - MOVE_TUNING.walkStride);
    if (player.grounded) player.stepPhase += (player.speed * DT) / stride;
    stepCameraFeel(feel, player, aim, DT);
    curve.push({ ...feel.offsets });
  }
  return { feel, player, curve };
}

const walk = (speed: number) => (player: PlayerState) => {
  player.speed = speed;
  player.velocity.z = -speed;
  player.sprinting = speed > 5;
};
const peak = (values: number[]) => Math.max(...values.map(Math.abs));

describe('head bob', () => {
  it('has the size of the tuning table at walking and at sprint speed', () => {
    const walking = run(240, walk(4.3)).curve.slice(60);
    expect(peak(walking.map((o) => o.up))).toBeCloseTo(CAMERA_TUNING.bobWalk, 3);
    expect(peak(walking.map((o) => o.right))).toBeCloseTo(CAMERA_TUNING.swayWalk, 3);
    const sprinting = run(240, walk(6.8)).curve.slice(60);
    expect(peak(sprinting.map((o) => o.up))).toBeCloseTo(CAMERA_TUNING.bobSprint, 3);
  });

  it('starts and stops without a jump', () => {
    const { curve } = run(240, (player, i) => walk(i < 20 || i > 137 ? 0 : 4.3)(player));
    // The fastest the bob itself can move at 3.1 footfalls per second is 0.8 cm per step.
    for (let i = 1; i < curve.length; i++) {
      expect(Math.abs(curve[i]!.up - curve[i - 1]!.up)).toBeLessThan(0.0085);
      expect(Math.abs(curve[i]!.right - curve[i - 1]!.right)).toBeLessThan(0.003);
    }
    expect(Math.abs(curve[20]!.up)).toBeLessThan(0.002);
    expect(peak(curve.slice(180).map((o) => o.up))).toBeLessThan(0.0005);
  });

  it('fades out in the air, shrinks while aiming, grows in water', () => {
    const air = run(180, (player, i) => {
      walk(4.3)(player);
      player.grounded = i < 100;
    });
    expect(peak(air.curve.slice(140).map((o) => o.up))).toBeLessThan(0.0005);
    const aimed = run(240, walk(4.3), 1).curve.slice(60);
    expect(peak(aimed.map((o) => o.up))).toBeCloseTo(CAMERA_TUNING.bobWalk * 0.3, 3);
    const wading = run(480, (player) => {
      walk(2.2)(player);
      player.waterDepth = 0.9;
    }).curve.slice(60);
    expect(peak(wading.map((o) => o.up))).toBeCloseTo(CAMERA_TUNING.bobWalk * CAMERA_TUNING.wadeBob, 3);
  });

  it('keeps a natural step rate', () => {
    const footfalls = (speed: number, stride: number) => (speed / stride) * 2;
    expect(footfalls(MOVE_TUNING.walkSpeed, MOVE_TUNING.walkStride)).toBeCloseTo(3.07, 1);
    expect(footfalls(MOVE_TUNING.sprintSpeed, MOVE_TUNING.sprintStride)).toBeCloseTo(3.49, 1);
  });
});

describe('lean, nod and field of view', () => {
  it('tilts to the side it moves to, relative to where the player looks', () => {
    const strafe = (x: number, z: number, yaw: number) =>
      run(90, (player) => {
        player.yaw = yaw;
        player.velocity.x = x;
        player.velocity.z = z;
        player.speed = Math.hypot(x, z);
      }).curve.at(-1)!.roll;
    expect(strafe(4, 0, 0)).toBeCloseTo(-CAMERA_TUNING.lean, 3); // to the right: clockwise
    expect(strafe(-4, 0, 0)).toBeCloseTo(CAMERA_TUNING.lean, 3);
    expect(strafe(0, -4, 0)).toBeCloseTo(0, 6);
    // Looking west (yaw 90 degrees), north is to the right.
    expect(strafe(0, -4, Math.PI / 2)).toBeCloseTo(-CAMERA_TUNING.lean, 3);
  });

  it('nods down once on landing, below 1.5 degrees even after a deep fall, and springs back', () => {
    const nod = (speed: number, times = 1) => {
      const feel = createCameraFeel();
      const player = standing();
      for (let i = 0; i < times; i++) landingNod(feel, speed);
      const curve: number[] = [];
      for (let i = 0; i < 60; i++) {
        stepCameraFeel(feel, player, 0, DT);
        curve.push((feel.offsets.pitch * 180) / Math.PI);
      }
      return curve;
    };
    const jump = nod(6.9);
    expect(Math.min(...jump)).toBeCloseTo(-0.6, 1);
    expect(Math.max(...jump)).toBeLessThanOrEqual(0);
    expect(jump.at(-1)).toBeCloseTo(0, 2);
    expect(Math.min(...nod(30, 3))).toBeGreaterThan(-1.5);
    expect(peak(nod(2))).toBe(0);
  });

  it('widens the view within about a quarter of a second of sprinting', () => {
    const { curve } = run(120, walk(6.8));
    expect(curve[0]!.fov).toBeLessThan(0.3);
    expect(curve[15]!.fov).toBeGreaterThan(CAMERA_TUNING.sprintFov * 0.9);
    expect(curve.at(-1)!.fov).toBeCloseTo(CAMERA_TUNING.sprintFov, 2);
    expect(Math.max(...curve.map((o) => o.fov))).toBeLessThanOrEqual(CAMERA_TUNING.sprintFov + 1e-9);
  });

  it('is completely still while the player stands, and after a reset', () => {
    expect(peak(run(60, () => {}).curve.flatMap((o) => Object.values(o)))).toBe(0);
    const { feel, player } = run(60, walk(6.8));
    resetCameraFeel(feel);
    player.speed = 0;
    player.sprinting = false;
    player.velocity.z = 0;
    stepCameraFeel(feel, player, 0, DT);
    expect(peak(Object.values(feel.offsets))).toBe(0);
  });
});

describe('ease', () => {
  it('gives the same result for any step length', () => {
    const after = (dt: number) => {
      const spring = { value: 0, velocity: 0 };
      for (let t = 0; t < 0.2 - 1e-9; t += dt) ease(spring, 1, 12, dt);
      return spring.value;
    };
    expect(after(1 / 120)).toBeCloseTo(after(1 / 30), 6);
    expect(after(1 / 30)).toBeGreaterThan(0.5);
  });
});
