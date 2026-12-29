import { Matrix4, PerspectiveCamera, Vector3 } from 'three';
import { describe, expect, it } from 'vitest';
import { createPlayerState, createRng } from '../sim';
import { createBoxRifle } from './boxRifle';
import { FALLBACK_MANIFEST } from './manifest';
import type { RifleModel } from './model';
import { loadRifle, partOffset } from './model';
import { RifleAnimator } from './animator';
import { RifleRig } from './rig';
import type { AssetStore } from '../core/contracts';

const DT = 1 / 60;
const noFiles = { json: () => Promise.reject(new Error('no files')) } as unknown as AssetStore;

async function setup() {
  const model: RifleModel = await loadRifle(noFiles, () => {});
  const player = createPlayerState({ position: { x: 0, y: 0, z: 0 }, yaw: 0 });
  player.grounded = true;
  const rig = new RifleRig(model, player);
  const camera = new PerspectiveCamera(50, 16 / 9, 0.01, 10);
  camera.add(rig.top);
  const aimInCamera = () => {
    rig.apply(1);
    camera.updateMatrixWorld(true);
    return model.parts.aim!.matrixWorld;
  };
  return { model, player, rig, aimInCamera };
}

describe('box rifle', () => {
  it('has every node and clip of the contract', async () => {
    const { model } = await setup();
    const { selector, ...required } = model.parts;
    expect(selector).toBeNull();
    for (const [name, node] of Object.entries(required)) expect(node, name).not.toBeNull();
    expect(createBoxRifle().clips.map((clip) => clip.name)).toEqual(['idle', 'fire', 'reload']);
  });
});

describe('RifleRig', () => {
  it('brings the sight in front of the eye when aiming, and back', async () => {
    const { rig, aimInCamera } = await setup();
    for (let i = 0; i < 12; i += 1) rig.step(DT, true, false);
    expect(rig.aimed).toBe(1);
    const at = new Vector3().setFromMatrixPosition(aimInCamera());
    expect(Math.hypot(at.x, at.y)).toBeLessThan(1e-9);
    expect(at.z).toBeLessThan(0);
    const forward = new Vector3(0, 0, -1).transformDirection(aimInCamera());
    expect(forward.z).toBeCloseTo(-1, 12);
    for (let i = 0; i < 12; i += 1) rig.step(DT, false, false);
    expect(rig.aimed).toBe(0);
    const rest = rig.restPose(new Matrix4());
    expect(new Vector3().setFromMatrixPosition(rest).toArray()).toEqual([
      ...FALLBACK_MANIFEST.view.hipPosition,
    ]);
  });

  it('lags behind a turn, leans into it and settles again', async () => {
    const { player, rig } = await setup();
    rig.apply(1);
    const before = rig.top.children[0]!.position.clone();
    for (let i = 0; i < 20; i += 1) {
      player.yaw += 0.05; // turning left
      rig.step(DT, false, false);
    }
    rig.apply(1);
    const carry = rig.top.children[0]!;
    const sway = carry.children[0]!.children[0]!;
    expect(sway.rotation.y).toBeLessThan(-0.02); // the muzzle trails to the right
    expect(sway.rotation.y).toBeGreaterThan(-0.06);
    expect(sway.rotation.z).toBeGreaterThan(0.01);
    expect(carry.position.x).toBeGreaterThan(before.x);
    for (let i = 0; i < 90; i += 1) rig.step(DT, false, false);
    rig.apply(1);
    expect(Math.abs(sway.rotation.y)).toBeLessThan(1e-3);
  });

  it('kicks, recovers, and barely turns the sight when aimed', async () => {
    const { rig, aimInCamera } = await setup();
    const rng = createRng(3);
    rig.shot(rng);
    rig.apply(1);
    const kick = rig.top.children[0]!.children[0]!.children[0]!.children[0]!;
    expect(kick.position.z).toBeGreaterThan(0.01);
    const hipTurn = kick.rotation.x;
    expect(hipTurn).toBeGreaterThan(0.01);
    for (let i = 0; i < 60; i += 1) rig.step(DT, true, false);
    rig.apply(1);
    expect(kick.position.z).toBeLessThan(1e-4);
    rig.shot(rng);
    aimInCamera();
    expect(kick.rotation.x).toBeLessThan(hipTurn * 0.2);
  });

  it('dips after a landing and comes back', async () => {
    const { rig } = await setup();
    rig.land(7);
    let lowest = 0;
    for (let i = 0; i < 60; i += 1) {
      rig.step(DT, false, false);
      rig.apply(1);
      lowest = Math.min(lowest, rig.top.children[0]!.position.y);
    }
    expect(lowest).toBeLessThan(-0.02);
    expect(lowest).toBeGreaterThan(-0.06);
    expect(rig.top.children[0]!.position.y).toBeGreaterThan(-0.001);
  });
});

describe('RifleAnimator', () => {
  it('seats the magazine at mag_in and has it out before', async () => {
    const { model } = await setup();
    const { reloadEvents, clipDurations } = model.manifest;
    const animator = new RifleAnimator(model.root, model.clips, 'idle');
    const { magazine, bolt } = model.parts;
    const at = (time: number) => {
      animator.update(10 + time, 0, 0);
      return partOffset(model, magazine!);
    };
    animator.play('reload', 10);
    expect(at(0)).toBeLessThan(1e-9);
    expect(at((reloadEvents.magOut + reloadEvents.magIn) / 2)).toBeGreaterThan(0.2);
    expect(at(reloadEvents.magIn)).toBeLessThan(1e-6);
    at(reloadEvents.charge);
    expect(partOffset(model, bolt!)).toBeGreaterThan(0.05);
    expect(at(clipDurations.reload + 1)).toBeLessThan(1e-9);
    expect(animator.isPlaying('reload', 10 + clipDurations.reload + 1)).toBe(false);
  });

  it('returns to rest when a clip is cut short, and restarts fire at full strength', async () => {
    const { model } = await setup();
    const animator = new RifleAnimator(model.root, model.clips, 'idle');
    animator.play('reload', 0);
    animator.update(0.9, 0, 1);
    expect(partOffset(model, model.parts.magazine!)).toBeGreaterThan(0.2);
    animator.cut('reload', 0.9);
    animator.play('fire', 0.9);
    expect(animator.weightAt('fire', 0.9)).toBe(1);
    expect(animator.current(0.92).clip).toBe('fire');
    animator.update(1.0, 0, 1);
    expect(partOffset(model, model.parts.magazine!)).toBeLessThan(1e-9);
    animator.update(3, 0, 1);
    expect(partOffset(model, model.parts.body!)).toBeLessThan(1e-9);
    expect(animator.current(3).clip).toBe('idle');
  });
});
