import { Euler, Matrix4, PerspectiveCamera, Quaternion, Vector3 } from 'three';
import { describe, expect, it } from 'vitest';
import {
  aimedRootPose,
  lookDirection,
  steadyPose,
  surfaceMatrix,
  viewPointToWorld,
  viewToWorldFactor,
} from './poseMath';

const ONE = new Vector3(1, 1, 1);

function matrix(position: Vector3, euler: Euler): Matrix4 {
  return new Matrix4().compose(position, new Quaternion().setFromEuler(euler), ONE);
}

describe('aimedRootPose', () => {
  const aim = matrix(new Vector3(0.012, 0.14, 0.09), new Euler(0.03, -0.08, 0.02));

  it('puts the aim empty at the camera, looking along its axis', () => {
    const position = new Vector3();
    const quaternion = new Quaternion();
    aimedRootPose(aim, 0, position, quaternion);
    const inCamera = new Matrix4().compose(position, quaternion, ONE).multiply(aim);
    const at = new Vector3().setFromMatrixPosition(inCamera);
    expect(at.length()).toBeLessThan(1e-12);
    const forward = new Vector3(0, 0, -1).transformDirection(inCamera);
    expect(forward.distanceTo(new Vector3(0, 0, -1))).toBeLessThan(1e-12);
  });

  it('keeps it on the line of sight when moved away from the eye', () => {
    const position = new Vector3();
    const quaternion = new Quaternion();
    aimedRootPose(aim, 0.05, position, quaternion);
    const inCamera = new Matrix4().compose(position, quaternion, ONE).multiply(aim);
    const at = new Vector3().setFromMatrixPosition(inCamera);
    expect(at.x).toBeCloseTo(0, 12);
    expect(at.y).toBeCloseTo(0, 12);
    expect(at.z).toBeCloseTo(-0.05, 12);
  });
});

describe('from the rifle camera to the world camera', () => {
  it.each([
    [50, 65],
    [50, 46.8],
    [35, 90],
  ])('keeps the screen position and the depth (%d deg to %d deg)', (viewFov, worldFov) => {
    const view = new PerspectiveCamera(viewFov, 16 / 9, 0.01, 10);
    const world = new PerspectiveCamera(worldFov, 16 / 9, 0.1, 600);
    for (const camera of [view, world]) {
      camera.position.set(12, 3, -7);
      camera.rotation.set(-0.3, 2.1, 0, 'YXZ');
      camera.updateMatrixWorld();
    }
    const muzzle = new Vector3(0.05, -0.08, -0.78);
    const screen = view.localToWorld(muzzle.clone()).project(view);
    const point = viewPointToWorld(
      muzzle,
      viewToWorldFactor(viewFov, worldFov),
      world.position,
      world.quaternion,
      new Vector3(),
    );
    const again = point.clone().project(world);
    expect(again.x).toBeCloseTo(screen.x, 10);
    expect(again.y).toBeCloseTo(screen.y, 10);
    expect(world.worldToLocal(point).z).toBeCloseTo(muzzle.z, 10);
  });

  it('looks where the camera looks', () => {
    const camera = new PerspectiveCamera();
    camera.rotation.set(0.4, -1.9, 0, 'YXZ');
    camera.updateMatrixWorld();
    const expected = camera.getWorldDirection(new Vector3());
    const out = lookDirection(-1.9, 0.4, { x: 0, y: 0, z: 0 });
    expect(expected.distanceTo(new Vector3(out.x, out.y, out.z))).toBeLessThan(1e-12);
  });
});

describe('surfaceMatrix', () => {
  const normals = [
    new Vector3(0, 1, 0),
    new Vector3(0, -1, 0),
    new Vector3(1, 0, 0),
    new Vector3(0, 0, -1),
    new Vector3(0.3, 0.95, -0.1).normalize(),
    new Vector3(-0.5, 0.2, 0.7).normalize(),
  ];
  it.each(normals.map((n) => [n]))('faces along %j without NaN, at the right size and place', (normal) => {
    const point = new Vector3(4, 5, 6);
    const m = surfaceMatrix(point, normal, 1.1, 0.07, 0.02, new Matrix4());
    expect(m.elements.every(Number.isFinite)).toBe(true);
    const x = new Vector3();
    const y = new Vector3();
    const z = new Vector3();
    m.extractBasis(x, y, z);
    for (const axis of [x, y, z]) expect(axis.length()).toBeCloseTo(0.07, 12);
    expect(z.clone().normalize().distanceTo(normal)).toBeLessThan(1e-12);
    expect(m.determinant()).toBeGreaterThan(0); // not mirrored
    const centre = new Vector3().setFromMatrixPosition(m);
    expect(centre.distanceTo(point.clone().addScaledVector(normal, 0.02))).toBeLessThan(1e-12);
  });

  it('survives a zero normal', () => {
    const m = surfaceMatrix({ x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: 0 }, 0, 1, 0, new Matrix4());
    expect(m.elements.every(Number.isFinite)).toBe(true);
  });
});

describe('steadyPose', () => {
  const restPosition = new Vector3(0.01, 0, 0.02);
  const restQuaternion = new Quaternion().setFromEuler(new Euler(0, 0.1, 0));
  const aim = new Vector3(0, 0.13, 0.13);
  const kick = new Quaternion().setFromEuler(new Euler(0.02, 0.01, -0.015));
  const bodyQuaternion = kick.clone().multiply(restQuaternion);
  const bodyPosition = restPosition.clone().add(new Vector3(0, 0.003, 0.01));

  it('removes the whole turn at share 1 and keeps the sight where the clip put it', () => {
    const position = new Vector3();
    const quaternion = new Quaternion();
    const args = [bodyPosition, bodyQuaternion, restPosition, restQuaternion, aim] as const;
    steadyPose(...args, 1, position, quaternion);
    const total = quaternion.clone().multiply(bodyQuaternion);
    expect(total.angleTo(restQuaternion)).toBeLessThan(1e-7);
    const sight = aim.clone().sub(restPosition).applyQuaternion(kick).add(bodyPosition);
    expect(sight.clone().applyQuaternion(quaternion).add(position).distanceTo(sight)).toBeLessThan(1e-12);

    steadyPose(...args, 0, position, quaternion);
    expect(position.length()).toBeLessThan(1e-12);
    expect(quaternion.angleTo(new Quaternion())).toBeLessThan(1e-7);
  });
});
