/** The benchmark's walk, simulated in Node with the game's own movement code. */
import { describe, expect, it } from 'vitest';
import type { LevelData, PlayerInput } from '../core/contracts';
import { createBuiltinLevel } from '../level/builtin';
import { parseMap } from '../level/parseMap';
import { MOVE_TUNING } from '../player/feel';
import { createCollisionWorld, createPlayerState, stepPlayer } from '../sim';
import { fileExists, readBytes, readJson } from '../sim/testing/node-files';
import { burstTimes, Pilot, reloadTime, WALK_SPEED, wrapAngle } from './pilot';
import { buildTour, type Leg, resample, SPACING, stretch } from './route';

const DT = 1 / 60;
const LEG_SECONDS = 5;
const builtin = createBuiltinLevel();

const inside = ({ bounds }: LevelData, x: number, z: number) =>
  x >= bounds.playableMin.x &&
  x <= bounds.playableMax.x &&
  z >= bounds.playableMin.z &&
  z <= bounds.playableMax.z;

/** Walks one leg; returns how far it got and the worst things that happened. */
function walk(level: LevelData, leg: Leg) {
  const world = createCollisionWorld(level);
  const player = createPlayerState(level.spawn);
  const pilot = new Pilot(LEG_SECONDS);
  const start = Pilot.start(leg);
  Object.assign(player.position, { x: start.x, y: world.heightAt(start.x, start.z), z: start.z });
  player.yaw = start.yaw;
  pilot.startLeg(leg);
  let left = 0;
  let below = 0;
  let outside = 0;
  let turn = 0;
  for (let i = 0; i < LEG_SECONDS / DT; i++) {
    const { held, turnYaw, turnPitch } = pilot.step(player, i * DT, DT);
    const axis = (plus: boolean, minus: boolean) => Number(plus) - Number(minus);
    const input: PlayerInput = {
      moveX: axis(held.has('right'), held.has('left')),
      moveZ: axis(held.has('forward'), held.has('back')),
      sprint: false,
      jump: held.has('jump'),
      yaw: player.yaw + turnYaw,
      pitch: player.pitch + turnPitch,
    };
    turn = Math.max(turn, Math.abs(turnYaw) / DT);
    stepPlayer(player, input, world, DT, [], MOVE_TUNING);
    const { x, y, z } = player.position;
    const gap = Math.min(...leg.points.map((p) => Math.hypot(p.x - x, p.z - z)));
    left = Math.max(left, gap);
    below = Math.max(below, world.heightAt(x, z) - y);
    if (!inside(level, x, z)) outside++;
  }
  return { progress: pilot.progress, left, below, outside, turn };
}

describe('the tour over the built-in level', () => {
  const tour = buildTour(builtin, createCollisionWorld(builtin), LEG_SECONDS * WALK_SPEED);

  it('shows the clearing, the forest and the river', () => {
    expect(tour.map(({ name }) => name)).toEqual(['clearing', 'forest', 'river']);
    const [clearing, , river] = tour;
    const spawn = builtin.spawn.position;
    expect(clearing!.points[0]).toMatchObject({ x: spawn.x, z: spawn.z });
    const depths = river!.points.map(({ x, z }) => createCollisionWorld(builtin).waterDepthAt(x, z));
    expect(Math.max(...depths)).toBeGreaterThan(0.05); // the ford is walked through
    expect(depths[0]).toBe(0); // and seen from the bank first
  });

  it('stays inside the playable area, above the ground and close to the trail', () => {
    for (const leg of tour) {
      for (const { x, z } of leg.points) expect(inside(builtin, x, z), leg.name).toBe(true);
      const result = walk(builtin, leg);
      expect(result.outside, leg.name).toBe(0);
      expect(result.below, leg.name).toBeLessThan(1e-6);
      expect(result.left, leg.name).toBeLessThan(2.5);
      // Wading is slower; 60 % of the way still reaches the far bank.
      expect(result.progress, leg.name).toBeGreaterThan(LEG_SECONDS * WALK_SPEED * 0.6);
      expect(result.turn, leg.name).toBeLessThan(1.81);
    }
  });

  it('is the same every time', () => {
    const again = buildTour(builtin, createCollisionWorld(builtin), LEG_SECONDS * WALK_SPEED);
    expect(again).toEqual(tour);
  });

  it('copes with maps that lack trails, landmarks, trees or water', () => {
    const bare: LevelData = { ...builtin, paths: [], landmarks: [], instances: [], water: null };
    const world = createCollisionWorld(bare);
    const legs = buildTour(bare, world, 20);
    expect(legs.map(({ name }) => name)).toEqual(['clearing']);
    expect(walk(bare, legs[0]!).progress).toBeGreaterThan(12);
    const noTrails: LevelData = { ...builtin, paths: [] };
    expect(buildTour(noTrails, createCollisionWorld(noTrails), 20)).toHaveLength(3);
  });
});

/** Paths as `node-files` wants them: relative to src/sim/testing. */
const KITS = ['../../../public/assets/forest/', '../../../../../shared/forest-kit/'];

describe('the tour over the forest kit', () => {
  for (const folder of KITS) {
    it.runIf(fileExists(`${folder}map.json`))(`gets along every leg in ${folder}`, () => {
      const json = readJson(`${folder}map.json`) as { terrain: { height_file: string } };
      const height = readBytes(`${folder}${json.terrain.height_file}`);
      const { level } = parseMap(json, { height, splat: null });
      const world = createCollisionWorld(level);
      const tour = buildTour(level, world, LEG_SECONDS * WALK_SPEED);
      expect(tour.map(({ name }) => name)).toEqual(['clearing', 'forest', 'river']);
      const bridge = level.landmarks.find(({ type }) => type === 'bridge')?.position;
      if (bridge) {
        const gaps = tour[2]!.points.map((p) => Math.hypot(p.x - bridge.x, p.z - bridge.z));
        expect(Math.min(...gaps)).toBeLessThan(3);
      }
      for (const leg of tour) {
        const result = walk(level, leg);
        expect(result.outside, leg.name).toBe(0);
        expect(result.below, leg.name).toBeLessThan(1e-6);
        expect(result.left, leg.name).toBeLessThan(2.5);
        expect(result.progress, leg.name).toBeGreaterThan(LEG_SECONDS * WALK_SPEED * 0.6);
      }
    });
  }
});

describe('helpers of the tour', () => {
  it('resamples a line evenly', () => {
    const line = resample([
      { x: 0, z: 0 },
      { x: 2.5, z: 0 },
      { x: 2.5, z: 2.5 },
    ]);
    expect(line).toHaveLength(6);
    expect(line[3]).toMatchObject({ x: 2.5, z: 0.5 });
    expect(SPACING).toBe(1);
    expect(resample([])).toEqual([]);
  });

  it('turns round at the end of a trail', () => {
    const line = [0, 1, 2, 3].map((x) => ({ x, z: 0 }));
    expect(stretch(line, 2, 6).map(({ x }) => x)).toEqual([2, 3, 2, 1, 0, 1]);
  });

  it('wraps angles', () => {
    expect(wrapAngle(Math.PI * 1.5)).toBeCloseTo(-Math.PI / 2, 9);
  });

  it('fires every few seconds, aims every second time and reloads once in the middle', () => {
    const bursts = burstTimes(15);
    expect(bursts.map(({ from }) => from)).toEqual([1, 4, 7, 10, 13]);
    expect(bursts.map(({ aimed }) => aimed)).toEqual([false, true, false, true, false]);
    expect(reloadTime(15)).toBeCloseTo(7.7, 9);
    // Also in the shortest benchmark there is a burst and a reload.
    expect(burstTimes(1)).toHaveLength(1);
    expect(reloadTime(1)).toBeLessThan(0.9);
  });
});
