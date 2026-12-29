import { BoxGeometry, MeshBasicMaterial, Quaternion, Vector3 } from 'three';
import { describe, expect, it } from 'vitest';
import type { SurfaceKind } from '../../core/contracts';
import { createRng } from '../../sim';
import { flatWorld, waterWorld } from '../../sim/testing/fixtures';
import { CASING_TUNING, Casings, createCasingModel, MAGAZINE_TUNING } from './casings';

const DT = 1 / 60;

function eject(world = flatWorld(), height = 1.5) {
  const landed: Array<{ y: number; surface: SurfaceKind; step: number }> = [];
  let step = 0;
  const casings = new Casings(createCasingModel(), world, (point, surface) =>
    landed.push({ y: point.y, surface, step }),
  );
  const rng = createRng(4);
  const throwOne = () =>
    casings.eject(
      new Vector3(0, height, 0),
      new Vector3(0.86, 0.43, 0.26),
      new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), new Vector3(0, 0, -1)),
      { x: 0, y: 0, z: 0 },
      1.3,
      rng,
    );
  const run = (steps: number) => {
    for (let i = 0; i < steps; i += 1) {
      casings.step(DT);
      step += 1;
    }
  };
  return { casings, landed, throwOne, run };
}

describe('Casings', () => {
  it('lands once, lies for a few seconds and disappears', () => {
    const { casings, landed, throwOne, run } = eject();
    throwOne();
    run(150);
    expect(landed).toHaveLength(1); // the second touch makes no event
    expect(landed[0]).toMatchObject({ surface: 'grass' });
    expect(landed[0]!.y).toBeCloseTo(0, 6);
    expect(landed[0]!.step).toBeGreaterThan(20);
    expect(landed[0]!.step).toBeLessThan(70);
    expect(casings.alive).toBe(1);
    casings.draw(1);
    const { array } = casings.mesh.instanceMatrix;
    expect(Array.from(array.slice(0, 16)).every(Number.isFinite)).toBe(true);
    expect(array[13]).toBeGreaterThan(0.004); // lying on the ground, not in it
    expect(array[13]).toBeLessThan(0.02);
    expect(Math.abs(array[5]!)).toBeLessThan(0.05); // on its side
    run(CASING_TUNING.rest * 60);
    expect(casings.alive).toBe(0);
  });

  it('sinks in water', () => {
    const { casings, landed, throwOne, run } = eject(waterWorld(1));
    throwOne();
    run(120);
    expect(landed.map((l) => l.surface)).toEqual(['water']);
    expect(casings.alive).toBe(0);
  });

  it('never has more than its pool, however long the burst', () => {
    const { casings, throwOne, run } = eject();
    for (let i = 0; i < 100; i += 1) {
      throwOne();
      run(3);
    }
    expect(casings.alive).toBeLessThanOrEqual(48);
    casings.draw(0.5);
    expect(casings.mesh.count).toBe(casings.alive);
  });

  it('a magazine drops, comes to lie on its broad side and stays longer', () => {
    const landed: number[] = [];
    let step = 0;
    const model = { geometry: new BoxGeometry(0.03, 0.19, 0.08), material: new MeshBasicMaterial() };
    const magazines = new Casings(model, flatWorld(), () => landed.push(step), MAGAZINE_TUNING);
    const upright = new Quaternion();
    const down = new Vector3(0, -1, 0);
    for (let i = 0; i < 5; i += 1) {
      magazines.eject(new Vector3(i, 1.4, 0), down, upright, { x: 1, y: 0, z: 0 }, 1.3, createRng(i));
    }
    expect(magazines.alive).toBe(MAGAZINE_TUNING.pool);
    for (; step < 120; step += 1) magazines.step(DT);
    expect(landed).toHaveLength(MAGAZINE_TUNING.pool);
    magazines.draw(1);
    const { array } = magazines.mesh.instanceMatrix;
    for (let i = 0; i < 3; i += 1) {
      expect(Math.abs(array[i * 16 + 1]!)).toBeGreaterThan(0.99); // its X axis is vertical
      expect(array[i * 16 + 13]).toBeCloseTo(MAGAZINE_TUNING.thickness, 3);
    }
  });
});
