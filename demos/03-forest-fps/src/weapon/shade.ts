/**
 * How much sun reaches a point, worked out from where the trees stand: every crown is a soft ellipsoid
 * between the point and the sun. It is an estimate (the drawn shadows come from the real leaves), meant
 * for things that cannot read the shadow map: dust, and the rifle, which is drawn in a pass of its own.
 * Pure; a few microseconds per question.
 */
import type { LevelData, Vec3Like } from '../core/contracts';
import { clamp, smooth } from './poseMath';

/** The crown inside a tree's bounds: its width, where its middle is, how high it is. */
const CROWN = { width: 0.9, middle: 0.62, half: 0.4 };
/** Seen from the sun a crown is dense up to `core` of its radius and thins out towards `edge`. */
const CORE = 0.7;
const EDGE = 1.05;
/** Light that finds its way through one crown. */
const LEAK = 0.12;

/** Numbers per tree: middle x, y, z; one over the half width; one over the half height. */
const STRIDE = 5;

export class Shade {
  private readonly crowns: Float32Array;
  private readonly sun: Vec3Like;

  constructor(level: Pick<LevelData, 'instances' | 'models' | 'sun'>) {
    this.sun = level.sun.direction;
    const crowns: number[] = [];
    for (const { model, count, data } of level.instances) {
      const tree = level.models[model];
      if (tree?.category !== 'tree') continue;
      const { radius, height } = tree.bounds;
      for (let i = 0; i < count; i += 1) {
        const scale = data[i * 5 + 4]!;
        crowns.push(
          data[i * 5]!,
          data[i * 5 + 1]! + height * scale * CROWN.middle,
          data[i * 5 + 2]!,
          1 / Math.max(radius * scale * CROWN.width, 0.01),
          1 / Math.max(height * scale * CROWN.half, 0.01),
        );
      }
    }
    this.crowns = Float32Array.from(crowns);
  }

  /** 1 in the open, near 0 under several crowns. */
  sunAt(x: number, y: number, z: number): number {
    const { crowns, sun } = this;
    let light = 1;
    for (let i = 0; i < crowns.length; i += STRIDE) {
      const wide = crowns[i + 3]!;
      const high = crowns[i + 4]!;
      // In a space in which the crown is a ball of radius 1 around the origin.
      const px = (x - crowns[i]!) * wide;
      const py = (y - crowns[i + 1]!) * high;
      const pz = (z - crowns[i + 2]!) * wide;
      const dx = sun.x * wide;
      const dy = sun.y * high;
      const dz = sun.z * wide;
      const towards = -(px * dx + py * dy + pz * dz) / (dx * dx + dy * dy + dz * dz);
      if (towards <= 0) continue; // behind us, seen towards the sun
      const nx = px + dx * towards;
      const ny = py + dy * towards;
      const nz = pz + dz * towards;
      const near = nx * nx + ny * ny + nz * nz;
      if (near >= EDGE * EDGE) continue;
      const cover = smooth(clamp((EDGE - Math.sqrt(near)) / (EDGE - CORE), 0, 1));
      light *= 1 - (1 - LEAK) * cover;
      if (light < 0.01) return 0;
    }
    return light;
  }
}
