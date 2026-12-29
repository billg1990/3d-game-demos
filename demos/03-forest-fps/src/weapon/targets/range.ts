/**
 * The shooting range: draws the targets of the level and keeps the simulation of their moving steel
 * going. All stands are one mesh, the plates one instanced mesh per kind.
 */
import { Group, InstancedMesh, Matrix4, Mesh, MeshStandardMaterial, type Texture, Vector3 } from 'three';
import type { CollisionWorld, TargetDef, Vec3Like } from '../../core/contracts';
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

/** Pivot space of a target to world space, with the moving part at `angle`. Includes the target's size. */
export function pivotMatrix(target: TargetSim, angle: number, out: Matrix4): Matrix4 {
  const { scale } = target;
  const { x, y, z } = target.position;
  out.makeRotationY(target.yaw).multiply(tilt.makeRotationX(angle)).scale(size.setScalar(scale));
  return out.setPosition(x, y + TARGET_SHAPES[target.kind].pivotHeight * scale, z);
}
const tilt = new Matrix4();
const size = new Vector3();

/**
 * Share of its own colour that the target gives off as light. Targets hang under trees, where white and
 * orange paint would sink to a dull grey and brown; a real range paints them in fluorescent colours for
 * the same reason. Chosen from pictures: at 0.2 white is still grey in the shade, and up to 0.45 a plate in
 * the sun does not look lit from inside.
 */
const PAINT_GLOW = 0.3;

export class Range {
  readonly group = new Group();
  readonly targets: readonly TargetSim[];
  /** Current place of every moving part, for marks that stick to it. */
  readonly pivots: readonly Matrix4[];
  private readonly angleBefore: Float64Array;
  private readonly angleDrawn: Float64Array;
  /** Which instanced mesh and which slot in it draws target i. */
  private readonly slots: ReadonlyArray<{ mesh: InstancedMesh; index: number }>;
  private readonly materials: readonly MeshStandardMaterial[];
  private readonly textures: Texture[];

  /** `spawn`: where the player starts; targets far from there are larger. */
  constructor(defs: readonly TargetDef[], world: CollisionWorld, spawn: Vec3Like, anisotropy: number) {
    this.targets = createTargets(defs, world, spawn);
    this.pivots = this.targets.map((target) => pivotMatrix(target, 0, new Matrix4()));
    this.angleBefore = new Float64Array(this.targets.length);
    this.angleDrawn = new Float64Array(this.targets.length);
    const { color, surface } = createTargetTextures();
    color.anisotropy = anisotropy;
    this.textures = [color, surface];
    const painted = new MeshStandardMaterial({
      map: color,
      roughnessMap: surface,
      metalnessMap: surface,
      roughness: 1,
      metalness: 1,
      emissive: 0xffffff,
      emissiveMap: color,
      emissiveIntensity: PAINT_GLOW,
    });
    painted.name = 'target-plates';
    // The stands are bare steel and stay dark; the same settings otherwise, so the same shader program.
    const steel = painted.clone();
    steel.name = 'target-stands';
    steel.emissiveIntensity = 0;
    this.materials = [painted, steel];

    this.group.name = 'targets';
    const stands = createStandsGeometry(this.targets);
    if (stands) this.addMesh(new Mesh(stands, steel), 'target-stands');
    const slots: Array<{ mesh: InstancedMesh; index: number }> = [];
    for (const kind of new Set<TargetKind>(this.targets.map((target) => target.kind))) {
      const members = this.targets.flatMap((target, i) => (target.kind === kind ? [i] : []));
      const mesh = new InstancedMesh(createPlateGeometry(kind), painted, members.length);
      members.forEach((target, index) => {
        slots[target] = { mesh, index };
        mesh.setMatrixAt(index, this.pivots[target]!);
      });
      mesh.computeBoundingSphere();
      mesh.boundingSphere!.radius += 2; // room to swing, also for the largest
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
    for (const material of this.materials) material.dispose();
    for (const texture of this.textures) texture.dispose();
  }
}

const centre = new Matrix4();
