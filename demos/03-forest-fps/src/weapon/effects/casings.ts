/**
 * Things that fall out of the rifle: spent brass, thrown out of the ejection port, and the old magazine
 * when there is a model of one. They tumble, bounce and lie around for a few seconds.
 * The flight is simulated in fixed steps against the same shapes bullets are tested against, so a
 * casing also lands on the bridge deck or bounces off a trunk. One instanced mesh for all of a kind.
 */
import {
  type BufferGeometry,
  DynamicDrawUsage,
  InstancedMesh,
  LatheGeometry,
  type Material,
  Matrix4,
  MeshStandardMaterial,
  Quaternion,
  Vector2,
  Vector3,
} from 'three';
import type { CollisionWorld, Rng, SurfaceKind, Vec3Like } from '../../core/contracts';
import { createRayHit, raycastInto } from '../../sim';
import { clamp } from '../poseMath';
import { Ring } from '../ring';

export interface LitterTuning {
  /** Number of them that can exist at once; the oldest makes room. */
  readonly pool: number;
  /** Launch speed in m/s along the eject direction, and its random part. */
  readonly speed: number;
  readonly scatter: number;
  /** Radians per second it tumbles, from and to. */
  readonly spin: readonly [number, number];
  readonly gravity: number;
  /** Share of the speed kept in a bounce: away from the surface, and along it. */
  readonly bounce: number;
  readonly slide: number;
  /** Seconds one lies there, and the last part of that in which it shrinks away. */
  readonly rest: number;
  readonly vanish: number;
  /** Safety net for one that never lands. */
  readonly maxFlight: number;
  /** Metres from its middle to the ground when it lies there. */
  readonly thickness: number;
  /** True: it lies on its broad side (its X axis points up or down); false: it is round. */
  readonly flat: boolean;
}

export const CASING_TUNING: LitterTuning = {
  pool: 48,
  speed: 2.6,
  scatter: 0.55,
  spin: [18, 34],
  gravity: 9.81,
  bounce: 0.32,
  slide: 0.55,
  rest: 6,
  vanish: 0.4,
  maxFlight: 5,
  thickness: 0.0052,
  flat: false,
};

/** The magazine just drops, turning slowly. */
export const MAGAZINE_TUNING: LitterTuning = {
  pool: 3,
  speed: 1.1,
  scatter: 0.12,
  spin: [2.5, 5],
  gravity: 9.81,
  bounce: 0.2,
  slide: 0.5,
  rest: 12,
  vanish: 0.5,
  maxFlight: 5,
  thickness: 0.015,
  flat: true,
};

/** Seconds in which it tips over onto its side after coming to rest. */
const TIP = 0.12;
const RADIUS = 0.0052;

/** Empty: no casing. The others in the order a casing goes through them. */
const Phase = { None: 0, Flying: 1, Bounced: 2, Resting: 3 } as const;

/** A rifle casing, 43 mm long, axis along +Y, centred: rim, groove, body, shoulder, open neck. */
export function createCasingGeometry(): BufferGeometry {
  const half = 0.0215;
  const profile: Array<[radius: number, height: number]> = [
    [0, -half],
    [RADIUS, -half],
    [RADIUS, -half + 0.0014],
    [RADIUS * 0.84, -half + 0.0019],
    [RADIUS * 0.97, -half + 0.0032],
    [RADIUS * 0.93, half - 0.0125],
    [RADIUS * 0.62, half - 0.0085],
    [RADIUS * 0.62, half],
    [RADIUS * 0.5, half],
    [RADIUS * 0.48, half - 0.008],
    [0, half - 0.008],
  ];
  return new LatheGeometry(
    profile.map(([radius, height]) => new Vector2(radius, height)),
    9,
  );
}

export interface CasingModel {
  geometry: BufferGeometry;
  material: Material | Material[];
}

export function createCasingModel(): CasingModel {
  const material = new MeshStandardMaterial({ color: 0xd9a648, metalness: 0.9, roughness: 0.32 });
  material.name = 'brass';
  return { geometry: createCasingGeometry(), material };
}

export type LandingListener = (point: Vec3Like, surface: SurfaceKind) => void;

export class Casings {
  readonly mesh: InstancedMesh;
  private readonly size: number;
  private readonly ring: Ring;
  private readonly phase: Uint8Array;
  private readonly time: Float32Array;
  private readonly growth: Float32Array;
  private readonly spin: Float32Array;
  private readonly position: Vector3[];
  private readonly before: Vector3[];
  private readonly velocity: Vector3[];
  private readonly spinAxis: Vector3[];
  private readonly turn: Quaternion[];
  private readonly turnBefore: Quaternion[];
  /** How it will lie, and how it touched down. */
  private readonly lying: Quaternion[];
  private readonly landed: Quaternion[];
  private readonly hit = createRayHit();

  constructor(
    model: CasingModel,
    private readonly world: CollisionWorld,
    private readonly onLand: LandingListener,
    private readonly tuning: LitterTuning = CASING_TUNING,
  ) {
    const size = tuning.pool;
    const vectors = () => Array.from({ length: size }, () => new Vector3());
    const turns = () => Array.from({ length: size }, () => new Quaternion());
    this.size = size;
    this.ring = new Ring(size);
    this.phase = new Uint8Array(size);
    this.time = new Float32Array(size);
    this.growth = new Float32Array(size);
    this.spin = new Float32Array(size);
    this.position = vectors();
    this.before = vectors();
    this.velocity = vectors();
    this.spinAxis = vectors();
    this.turn = turns();
    this.turnBefore = turns();
    this.lying = turns();
    this.landed = turns();
    this.mesh = new InstancedMesh(model.geometry, model.material, size);
    this.mesh.instanceMatrix.setUsage(DynamicDrawUsage);
    this.mesh.name = 'casings';
    this.mesh.count = 0;
    this.mesh.frustumCulled = false;
    this.mesh.receiveShadow = true;
  }

  get alive(): number {
    let n = 0;
    for (let i = 0; i < this.size; i += 1) if (this.phase[i] !== Phase.None) n += 1;
    return n;
  }

  /**
   * Throws one out. `turn` is how it is turned at the start, `carried` the shooter's own velocity,
   * `apparentSize` how much larger the rifle's camera shows things here than
   * the world's (it fades to 1 as the casing flies away).
   */
  eject(
    from: Vector3,
    direction: Vector3,
    turn: Quaternion,
    carried: Vec3Like,
    apparentSize: number,
    rng: Rng,
  ): void {
    const t = this.tuning;
    const slot = this.ring.next();
    this.phase[slot] = Phase.Flying;
    this.time[slot] = 0;
    this.growth[slot] = apparentSize;
    this.position[slot]!.copy(from);
    this.before[slot]!.copy(from);
    const velocity = this.velocity[slot]!;
    velocity.copy(direction).multiplyScalar(t.speed * rng.range(0.85, 1.2));
    velocity.x += rng.range(-t.scatter, t.scatter) + carried.x;
    velocity.y += rng.range(-t.scatter, t.scatter) + carried.y;
    velocity.z += rng.range(-t.scatter, t.scatter) + carried.z;
    this.turn[slot]!.copy(turn);
    this.turnBefore[slot]!.copy(turn);
    // End over end, about an axis across it.
    const spinAxis = this.spinAxis[slot]!;
    axis.copy(UP).applyQuaternion(turn);
    spinAxis.set(rng.range(-1, 1), rng.range(-1, 1), rng.range(-1, 1)).cross(axis).normalize();
    if (spinAxis.lengthSq() < 0.5) spinAxis.set(1, 0, 0);
    this.spin[slot] = rng.range(t.spin[0], t.spin[1]);
  }

  step(dt: number): void {
    const t = this.tuning;
    for (let i = 0; i < this.size; i += 1) {
      const phase = this.phase[i]!;
      if (phase === Phase.None) continue;
      const position = this.position[i]!;
      const turn = this.turn[i]!;
      this.before[i]!.copy(position);
      this.turnBefore[i]!.copy(turn);
      this.time[i]! += dt;
      if (phase === Phase.Resting) {
        const tipped = clamp(this.time[i]! / TIP, 0, 1);
        turn.slerpQuaternions(this.landed[i]!, this.lying[i]!, tipped);
        if (this.time[i]! >= t.rest) this.phase[i] = Phase.None;
        continue;
      }
      if (this.time[i]! >= t.maxFlight) {
        this.phase[i] = Phase.None;
        continue;
      }
      const velocity = this.velocity[i]!;
      velocity.y -= t.gravity * dt;
      turn.premultiply(rotation.setFromAxisAngle(this.spinAxis[i]!, this.spin[i]! * dt)).normalize();
      const speed = velocity.length();
      direction.copy(velocity).divideScalar(Math.max(speed, 1e-6));
      // A little further than one step, so that it stops with its side on the surface, not its axis.
      if (!raycastInto(this.world, position, direction, speed * dt + t.thickness, true, this.hit)) {
        position.addScaledVector(velocity, dt);
        continue;
      }
      this.touch(i, phase);
    }
  }

  private touch(i: number, phase: number): void {
    const t = this.tuning;
    const { hit } = this;
    const position = this.position[i]!;
    const velocity = this.velocity[i]!;
    const { point } = hit;
    normal.set(hit.normal.x, hit.normal.y, hit.normal.z);
    position.set(point.x, point.y, point.z).addScaledVector(normal, t.thickness);
    if (phase === Phase.Flying) this.onLand(point, hit.surface);
    if (hit.kind === 'water') {
      this.phase[i] = Phase.None;
      return;
    }
    const into = velocity.dot(normal);
    const flatEnough = normal.y > 0.6;
    if (phase === Phase.Bounced && flatEnough) {
      this.phase[i] = Phase.Resting;
      this.time[i] = 0;
      velocity.set(0, 0, 0);
      this.landed[i]!.copy(this.turn[i]!);
      this.layDown(this.turn[i]!, this.lying[i]!);
      return;
    }
    if (flatEnough) this.phase[i] = Phase.Bounced;
    velocity.addScaledVector(normal, -into); // what is left runs along the surface
    velocity.multiplyScalar(t.slide).addScaledVector(normal, -into * t.bounce);
    this.spin[i]! *= -0.6;
  }

  /** How it ends up lying on `normal`: on its side, in whatever direction it was pointing. */
  private layDown(from: Quaternion, out: Quaternion): void {
    axis.copy(UP).applyQuaternion(from).projectOnPlane(normal);
    if (axis.lengthSq() < 1e-4) axis.set(1, 0, 0).projectOnPlane(normal);
    if (!this.tuning.flat) {
      out.setFromUnitVectors(UP, axis.normalize());
      return;
    }
    // Y along the ground, X straight up or down, whichever is nearer.
    axis.normalize();
    across.set(1, 0, 0).applyQuaternion(from);
    across.copy(normal).multiplyScalar(across.dot(normal) < 0 ? -1 : 1);
    direction.crossVectors(across, axis);
    out.setFromRotationMatrix(matrix.makeBasis(across, axis, direction));
  }

  /** `alpha`: how far the drawn moment lies between the two latest steps. */
  draw(alpha: number): void {
    const t = this.tuning;
    let n = 0;
    for (let i = 0; i < this.size; i += 1) {
      const phase = this.phase[i]!;
      if (phase === Phase.None) continue;
      const age = this.time[i]!;
      const size =
        phase === Phase.Resting
          ? clamp((t.rest - age) / t.vanish, 0.01, 1)
          : 1 + (this.growth[i]! - 1) * clamp(1 - age / 0.35, 0, 1);
      place.lerpVectors(this.before[i]!, this.position[i]!, alpha);
      rotation.slerpQuaternions(this.turnBefore[i]!, this.turn[i]!, alpha);
      this.mesh.setMatrixAt(n, matrix.compose(place, rotation, scale.setScalar(size)));
      n += 1;
    }
    if (n > 0 || this.mesh.count > 0) this.mesh.instanceMatrix.needsUpdate = true;
    this.mesh.count = n;
    this.mesh.visible = n > 0;
  }

  clear(): void {
    this.phase.fill(Phase.None);
    this.ring.clear();
  }

  dispose(): void {
    this.mesh.geometry.dispose();
    this.mesh.dispose();
  }
}

const UP = new Vector3(0, 1, 0);
const direction = new Vector3();
const normal = new Vector3();
const axis = new Vector3();
const across = new Vector3();
const place = new Vector3();
const scale = new Vector3();
const rotation = new Quaternion();
const matrix = new Matrix4();
