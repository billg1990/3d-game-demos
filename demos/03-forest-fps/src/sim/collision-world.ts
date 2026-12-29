/**
 * The static collision world: terrain, water level and the simple solids (cylinders and boxes) of
 * all placed models, with a uniform grid over X/Z so that queries look at a handful of colliders
 * instead of thousands.
 */
import type {
  CollisionWorld,
  InstanceGroup,
  LevelData,
  ModelCollider,
  ModelDef,
  RayHit,
  RaycastOptions,
  SplatMap,
  StaticCollider,
  SurfaceKind,
  TerrainDef,
  Vec3Like,
} from '../core/contracts';
import { heightAt, normalAt } from './heightfield';
import { rayVsBox, rayVsCylinder } from './rays';
import { clipToSlab, rayVsTerrain } from './terrain-ray';

/** Side of a lookup cell in metres. */
const CELL_SIZE = 8;

/** The collision world built by this module, with the allocation-free ray test. */
export interface SimCollisionWorld extends CollisionWorld {
  /** Like `raycast`, but writes into `out`. Returns false (and leaves `out` alone) on a miss. */
  raycastInto(
    origin: Vec3Like,
    direction: Vec3Like,
    maxDistance: number,
    stopAtWater: boolean,
    out: RayHit,
  ): boolean;
}

/** An empty hit to pass to `raycastInto`. */
export function createRayHit(): RayHit {
  return {
    distance: 0,
    point: { x: 0, y: 0, z: 0 },
    normal: { x: 0, y: 1, z: 0 },
    surface: 'grass',
    kind: 'terrain',
    colliderIndex: -1,
  };
}

/**
 * Allocation-free ray test for hot paths. Works with any `CollisionWorld`; worlds made by
 * `createCollisionWorld` take the fast path.
 */
export function raycastInto(
  world: CollisionWorld,
  origin: Vec3Like,
  direction: Vec3Like,
  maxDistance: number,
  stopAtWater: boolean,
  out: RayHit,
): boolean {
  if ('raycastInto' in world) {
    return (world as SimCollisionWorld).raycastInto(origin, direction, maxDistance, stopAtWater, out);
  }
  const hit = world.raycast(origin, direction, maxDistance, { stopAtWater });
  if (!hit) return false;
  Object.assign(out, hit);
  return true;
}

/** Puts one model collider into the world: scale, rotate by the instance yaw, move. */
export function placeCollider(
  collider: ModelCollider,
  surface: SurfaceKind,
  x: number,
  y: number,
  z: number,
  yaw: number,
  scale: number,
): StaticCollider {
  const cos = Math.cos(yaw);
  const sin = Math.sin(yaw);
  const cx = collider.center[0] * scale;
  const cy = collider.center[1] * scale;
  const cz = collider.center[2] * scale;
  const worldX = x + cx * cos + cz * sin;
  const worldZ = z - cx * sin + cz * cos;
  if (collider.type === 'cylinder') {
    const halfHeight = (collider.height * scale) / 2;
    return {
      shape: 'cylinder',
      x: worldX,
      z: worldZ,
      y0: y + cy - halfHeight,
      y1: y + cy + halfHeight,
      radius: collider.radius * scale,
      surface,
      walkable: false,
    };
  }
  return {
    shape: 'box',
    x: worldX,
    y: y + cy,
    z: worldZ,
    hx: (collider.size[0] * scale) / 2,
    hy: (collider.size[1] * scale) / 2,
    hz: (collider.size[2] * scale) / 2,
    yaw: yaw + collider.yaw,
    surface,
    walkable: collider.walkable,
  };
}

/** World-space colliders of every instance of every model, in map order. */
export function buildColliders(
  models: Readonly<Record<string, ModelDef>>,
  instances: readonly InstanceGroup[],
): StaticCollider[] {
  const colliders: StaticCollider[] = [];
  for (const group of instances) {
    const model = models[group.model] as ModelDef | undefined;
    if (!model || model.colliders.length === 0) continue;
    for (let i = 0; i < group.count; i += 1) {
      const [x, y, z, yaw, scale] = group.data.subarray(i * 5, i * 5 + 5);
      for (const collider of model.colliders) {
        colliders.push(placeCollider(collider, model.surface, x, y, z, yaw, scale));
      }
    }
  }
  return colliders;
}

/** Surface of the dominant ground layer in the splat map (nearest pixel). */
function splatSurface(terrain: TerrainDef, splat: SplatMap, size: number, x: number, z: number): SurfaceKind {
  const column = Math.min(Math.max(Math.floor(((x + size / 2) / size) * splat.width), 0), splat.width - 1);
  const row = Math.min(Math.max(Math.floor(((z + size / 2) / size) * splat.height), 0), splat.height - 1);
  const offset = (row * splat.width + column) * splat.stride;
  const r = splat.data[offset];
  const g = splat.data[offset + 1];
  const b = splat.data[offset + 2];
  let best = 255 - (r + g + b);
  let surface = terrain.baseLayer.surface;
  if (r > best) {
    best = r;
    surface = terrain.channelLayers[0].surface;
  }
  if (g > best) {
    best = g;
    surface = terrain.channelLayers[1].surface;
  }
  if (b > best) surface = terrain.channelLayers[2].surface;
  return surface;
}

/** Builds the static collision world of a level: terrain, water level, colliders of all instances. */
export function createCollisionWorld(level: LevelData): SimCollisionWorld {
  const { heightfield, terrain, bounds } = level;
  const waterLevel = level.water ? level.water.level : null;
  const half = heightfield.size / 2;

  let minHeight = Infinity;
  let maxHeight = -Infinity;
  for (const h of heightfield.data) {
    if (h < minHeight) minHeight = h;
    if (h > maxHeight) maxHeight = h;
  }

  const colliders: StaticCollider[] = [];
  const gridSide = Math.max(1, Math.ceil(heightfield.size / CELL_SIZE));
  const cells: number[][] = Array.from({ length: gridSide * gridSide }, () => []);
  /** stamps[i] === stamp means: collider i was already looked at during the current query. */
  const stamps: number[] = [];
  let stamp = 0;

  const cellOf = (value: number): number =>
    Math.min(Math.max(Math.floor((value + half) / CELL_SIZE), 0), gridSide - 1);

  const addCollider = (collider: StaticCollider): number => {
    const index = colliders.length;
    colliders.push(collider);
    stamps.push(0);
    let ex: number;
    let ez: number;
    if (collider.shape === 'cylinder') {
      ex = collider.radius;
      ez = collider.radius;
    } else {
      const cos = Math.abs(Math.cos(collider.yaw));
      const sin = Math.abs(Math.sin(collider.yaw));
      ex = collider.hx * cos + collider.hz * sin;
      ez = collider.hx * sin + collider.hz * cos;
    }
    const x1 = cellOf(collider.x + ex);
    const z1 = cellOf(collider.z + ez);
    for (let cz = cellOf(collider.z - ez); cz <= z1; cz += 1) {
      for (let cx = cellOf(collider.x - ex); cx <= x1; cx += 1) cells[cz * gridSide + cx].push(index);
    }
    return index;
  };

  const queryCircle = (x: number, z: number, radius: number, out: number[]): number[] => {
    stamp += 1;
    const x1 = cellOf(x + radius);
    const z1 = cellOf(z + radius);
    for (let cz = cellOf(z - radius); cz <= z1; cz += 1) {
      for (let cx = cellOf(x - radius); cx <= x1; cx += 1) {
        for (const index of cells[cz * gridSide + cx]) {
          if (stamps[index] === stamp) continue;
          stamps[index] = stamp;
          out.push(index);
        }
      }
    }
    return out;
  };

  const scratchNormal: Vec3Like = { x: 0, y: 0, z: 0 };
  const bestNormal: Vec3Like = { x: 0, y: 0, z: 0 };
  const range = { t0: 0, t1: 0 };
  let bestCollider = -1;

  const keepNormal = (): void => {
    bestNormal.x = scratchNormal.x;
    bestNormal.y = scratchNormal.y;
    bestNormal.z = scratchNormal.z;
  };

  /** Walks the lookup grid along the ray; sets `bestCollider` and `bestNormal`. */
  const raycastColliders = (origin: Vec3Like, direction: Vec3Like, maxDistance: number): number => {
    bestCollider = -1;
    let best = maxDistance;
    range.t0 = 0;
    range.t1 = maxDistance;
    if (!clipToSlab(origin.x, direction.x, -half, half, range)) return Infinity;
    if (!clipToSlab(origin.z, direction.z, -half, half, range)) return Infinity;
    stamp += 1;
    let t = range.t0;
    let cx = cellOf(origin.x + direction.x * t);
    let cz = cellOf(origin.z + direction.z * t);
    for (;;) {
      for (const index of cells[cz * gridSide + cx]) {
        if (stamps[index] === stamp) continue;
        stamps[index] = stamp;
        const collider = colliders[index];
        const distance =
          collider.shape === 'cylinder'
            ? rayVsCylinder(origin, direction, collider, best, scratchNormal)
            : rayVsBox(origin, direction, collider, best, scratchNormal);
        if (distance === Infinity) continue;
        if (distance < best || bestCollider < 0) {
          best = distance;
          bestCollider = index;
          keepNormal();
        }
      }
      const nextX =
        direction.x === 0
          ? Infinity
          : ((cx + (direction.x > 0 ? 1 : 0)) * CELL_SIZE - half - origin.x) / direction.x;
      const nextZ =
        direction.z === 0
          ? Infinity
          : ((cz + (direction.z > 0 ? 1 : 0)) * CELL_SIZE - half - origin.z) / direction.z;
      t = Math.max(t, Math.min(nextX, nextZ));
      if (t >= range.t1 || t >= best) break;
      if (nextX <= nextZ) cx += direction.x > 0 ? 1 : -1;
      else cz += direction.z > 0 ? 1 : -1;
      if (cx < 0 || cz < 0 || cx >= gridSide || cz >= gridSide) break;
    }
    return bestCollider < 0 ? Infinity : best;
  };

  const surfaceAt = (x: number, z: number): SurfaceKind =>
    terrain.splat ? splatSurface(terrain, terrain.splat, heightfield.size, x, z) : terrain.baseLayer.surface;

  const waterDepthAt = (x: number, z: number): number =>
    waterLevel === null ? 0 : Math.max(0, waterLevel - heightAt(heightfield, x, z));

  const raycastWorld = (
    origin: Vec3Like,
    direction: Vec3Like,
    maxDistance: number,
    stopAtWater: boolean,
    out: RayHit,
  ): boolean => {
    let best = maxDistance;
    let kind: RayHit['kind'] | null = null;

    const terrainDistance = rayVsTerrain(
      heightfield,
      minHeight,
      maxHeight,
      origin,
      direction,
      best,
      scratchNormal,
    );
    if (terrainDistance !== Infinity && terrainDistance <= best) {
      best = terrainDistance;
      kind = 'terrain';
      out.normal.x = scratchNormal.x;
      out.normal.y = scratchNormal.y;
      out.normal.z = scratchNormal.z;
    }

    const colliderDistance = raycastColliders(origin, direction, best);
    if (colliderDistance !== Infinity && colliderDistance <= best) {
      best = colliderDistance;
      kind = 'collider';
      out.normal.x = bestNormal.x;
      out.normal.y = bestNormal.y;
      out.normal.z = bestNormal.z;
    }

    if (stopAtWater && waterLevel !== null && direction.y !== 0) {
      const t = (waterLevel - origin.y) / direction.y;
      if (t >= 0 && t < best) {
        const x = origin.x + direction.x * t;
        const z = origin.z + direction.z * t;
        if (Math.abs(x) <= half && Math.abs(z) <= half && waterDepthAt(x, z) > 0) {
          best = t;
          kind = 'water';
          out.normal.x = 0;
          out.normal.y = direction.y > 0 ? -1 : 1;
          out.normal.z = 0;
        }
      }
    }
    if (kind === null) return false;

    out.distance = best;
    out.point.x = origin.x + direction.x * best;
    out.point.y = origin.y + direction.y * best;
    out.point.z = origin.z + direction.z * best;
    out.kind = kind;
    out.colliderIndex = kind === 'collider' ? bestCollider : -1;
    out.surface =
      kind === 'water'
        ? 'water'
        : kind === 'collider'
          ? colliders[bestCollider].surface
          : surfaceAt(out.point.x, out.point.z);
    return true;
  };

  for (const collider of buildColliders(level.models, level.instances)) addCollider(collider);

  return {
    heightfield,
    waterLevel,
    bounds,
    colliders,
    heightAt: (x, z) => heightAt(heightfield, x, z),
    normalAt: (x, z, out) => normalAt(heightfield, x, z, out),
    surfaceAt,
    waterDepthAt,
    addCollider,
    queryCircle,
    raycast: (origin, direction, maxDistance, options?: RaycastOptions) => {
      const hit = createRayHit();
      return raycastWorld(origin, direction, maxDistance, options?.stopAtWater ?? false, hit) ? hit : null;
    },
    raycastInto: raycastWorld,
  };
}
