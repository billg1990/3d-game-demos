/**
 * The shooting range: draws the targets of the level and keeps the simulation of their moving steel
 * going. All stands are one mesh, the plates one instanced mesh per kind.
 */
import type { Vector3 } from 'three';
import { Group, InstancedMesh, Matrix4, Mesh, MeshStandardMaterial, type Texture } from 'three';
import type { CollisionWorld, TargetDef } from '../../core/contracts';
import { createTargets, stepTargets, TARGET_SHAPES, type TargetKind, type TargetSim } from '../../sim';
import { createTargetTextures } from './paint';
import { createPlateGeometry, createStandsGeometry } from './shapes';

/** Turns by less than half a turn, so a spinner that passes 180 degrees is not drawn turning back. */
export function mixAngles(from: number, to: number, t: number): number {
  const turn = 2 * Math.PI;
  let difference = (to - from) % turn;
  if (difference > Math.PI) difference -= turn;
  else if (difference < -Math.PI) difference += turn;
  return from + difference * t;
}

/** Pivot space of a target to world space, with the moving part at `angle`. */
export function pivotMatrix(target: TargetSim, angle: number, out: Matrix4): Matrix4 {
  const { x, y, z } = target.position;
  out.makeRotationY(target.yaw).setPosition(x, y + TARGET_SHAPES[target.kind].pivotHeight, z);
  return out.multiply(tilt.makeRotationX(angle));
}
const tilt = new Matrix4();

export class Range {
  readonly group = new Group();
  readonly targets: readonly TargetSim[];
  /** Current place of every moving part, for marks that stick to it. */
  readonly pivots: readonly Matrix4[];
  private readonly angleBefore: Float64Array;
  private readonly angleDrawn: Float64Array;
  /** Which instanced mesh and which slot in it draws target i. */
  private readonly slots: ReadonlyArray<{ mesh: InstancedMesh; index: number }>;
  private readonly material: MeshStandardMaterial;
  private readonly textures: Texture[];

  constructor(defs: readonly TargetDef[], world: CollisionWorld, anisotropy: number) {
    this.targets = createTargets(defs, world);
    this.pivots = this.targets.map((target) => pivotMatrix(target, 0, new Matrix4()));
    this.angleBefore = new Float64Array(this.targets.length);
    this.angleDrawn = new Float64Array(this.targets.length);
    const { color, surface } = createTargetTextures();
    color.anisotropy = anisotropy;
    this.textures = [color, surface];
    this.material = new MeshStandardMaterial({
      map: color,
      roughnessMap: surface,
      metalnessMap: surface,
      roughness: 1,
      metalness: 1,
    });
    this.material.name = 'target-steel';

    this.group.name = 'targets';
    const stands = createStandsGeometry(this.targets);
    if (stands) this.addMesh(new Mesh(stands, this.material), 'target-stands');
    const slots: Array<{ mesh: InstancedMesh; index: number }> = [];
    for (const kind of new Set<TargetKind>(this.targets.map((target) => target.kind))) {
      const members = this.targets.flatMap((target, i) => (target.kind === kind ? [i] : []));
      const mesh = new InstancedMesh(createPlateGeometry(kind), this.material, members.length);
      members.forEach((target, index) => {
        slots[target] = { mesh, index };
        mesh.setMatrixAt(index, this.pivots[target]!);
      });
      mesh.computeBoundingSphere();
      mesh.boundingSphere!.radius += 1; // room to swing
      this.addMesh(mesh, `target-${kind}s`);
    }
    this.slots = slots;
  }

  private addMesh(mesh: Mesh, name: string): void {
    mesh.name = name;
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    this.group.add(mesh);
  }

  step(dt: number): void {
    this.targets.forEach((target, i) => (this.angleBefore[i] = target.angle));
    stepTargets(this.targets, dt);
  }

  /** Poses the plates between the two latest steps and reports every one that moved. */
  draw(alpha: number, onMoved: (index: number, pivot: Matrix4) => void): void {
    for (let i = 0; i < this.targets.length; i += 1) {
      const target = this.targets[i]!;
      const angle = mixAngles(this.angleBefore[i]!, target.angle, alpha);
      if (angle === this.angleDrawn[i]) continue;
      this.angleDrawn[i] = angle;
      const pivot = pivotMatrix(target, angle, this.pivots[i]!);
      const { mesh, index } = this.slots[i]!;
      mesh.setMatrixAt(index, pivot);
      mesh.instanceMatrix.needsUpdate = true;
      onMoved(i, pivot);
    }
  }

  /** Centre of a target's plate in the world, in its simulated pose. */
  plateCentre(index: number, out: Vector3): Vector3 {
    const target = this.targets[index]!;
    return out
      .set(0, TARGET_SHAPES[target.kind].plate.offsetY, 0)
      .applyMatrix4(pivotMatrix(target, target.angle, centre));
  }

  dispose(): void {
    this.group.traverse((object) => {
      if (object instanceof Mesh) object.geometry.dispose();
      if (object instanceof InstancedMesh) object.dispose();
    });
    this.material.dispose();
    for (const texture of this.textures) texture.dispose();
  }
}

const centre = new Matrix4();
