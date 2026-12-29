/** Small levels and helpers for the unit tests of the simulation. Not used by the game. */
import type {
  CollisionWorld,
  GroundLayer,
  Heightfield,
  InstanceGroup,
  LevelData,
  ModelCollider,
  ModelDef,
  PlayerEvent,
  PlayerInput,
  Rgb,
  SplatMap,
  StaticCollider,
  SurfaceKind,
  WeaponTimings,
} from '../../core/contracts';
import { createCollisionWorld, type SimCollisionWorld } from '../collision-world';
import { createPlayerState, stepPlayer, type PlayerSimState, type PlayerTuning } from '../player';

export const DT = 1 / 60;
const GREY: Rgb = [0.5, 0.5, 0.5];

export function makeHeightfield(
  size: number,
  resolution: number,
  height: (x: number, z: number) => number,
): Heightfield {
  const data = new Float32Array(resolution * resolution);
  const cell = size / (resolution - 1);
  let minHeight = Infinity;
  let maxHeight = -Infinity;
  for (let iz = 0; iz < resolution; iz += 1) {
    for (let ix = 0; ix < resolution; ix += 1) {
      const h = height(-size / 2 + ix * cell, -size / 2 + iz * cell);
      data[iz * resolution + ix] = h;
      minHeight = Math.min(minHeight, h);
      maxHeight = Math.max(maxHeight, h);
    }
  }
  return { size, resolution, data, minHeight, maxHeight };
}

function layer(name: string, surface: SurfaceKind): GroundLayer {
  return { name, surface, albedoUrl: null, normalUrl: null, color: GREY, tileSize: 4, roughness: 1 };
}

export function makeModel(id: string, surface: SurfaceKind, colliders: readonly ModelCollider[]): ModelDef {
  return {
    id,
    category: 'prop',
    url: null,
    lods: [{ node: id, triangles: 0 }],
    lodDistances: [],
    cullDistance: null,
    bounds: { radius: 1, height: 1 },
    colliders,
    wind: 'none',
    castShadow: false,
    surface,
  };
}

export interface LevelOptions {
  heightfield?: Heightfield;
  waterLevel?: number | null;
  splat?: SplatMap | null;
  models?: readonly ModelDef[];
  instances?: readonly InstanceGroup[];
  /** Half side of the playable square. Default: half the level minus 5 m. */
  playable?: number;
}

export function makeLevel(options: LevelOptions = {}): LevelData {
  const heightfield = options.heightfield ?? makeHeightfield(100, 101, () => 0);
  const playable = options.playable ?? heightfield.size / 2 - 5;
  const waterLevel = options.waterLevel ?? null;
  return {
    name: 'test',
    source: 'builtin',
    bounds: {
      size: heightfield.size,
      playableMin: { x: -playable, z: -playable },
      playableMax: { x: playable, z: playable },
      chunkSize: 25,
    },
    heightfield,
    terrain: {
      splat: options.splat ?? null,
      splatUrl: null,
      tintUrl: null,
      baseLayer: layer('grass', 'grass'),
      channelLayers: [layer('dirt', 'dirt'), layer('rock', 'rock'), layer('sand', 'sand')],
    },
    water:
      waterLevel === null
        ? null
        : {
            level: waterLevel,
            surfaceMesh: null,
            riverPath: [],
            maxDepth: 1.4,
            flowSpeed: 0,
            shallowColor: GREY,
            deepColor: GREY,
            depthFade: 1,
            opacityShallow: 0,
            opacityDeep: 1,
            roughness: 0,
            foamColor: GREY,
            foamShoreWidth: 0,
            waveHeight: 0,
            waveLength: 1,
          },
    models: Object.fromEntries((options.models ?? []).map((model) => [model.id, model])),
    instances: options.instances ?? [],
    spawn: { position: { x: 0, y: 0, z: 0 }, yaw: 0 },
    targets: [],
    maxWadeDepth: 0.4,
    landmarks: [],
    paths: [],
    sun: { direction: { x: 0, y: 1, z: 0 }, color: GREY, intensity: 1 },
    ambient: { skyColor: GREY, groundColor: GREY, intensity: 1 },
    sky: { zenithColor: GREY, horizonColor: GREY, groundColor: GREY, textureUrl: null, sunDiscDeg: 1 },
    fog: { color: GREY, density: 0, start: 0, end: 1 },
    wind: { direction: { x: 1, z: 0 }, strength: 0 },
    exposure: 1,
    views: [],
  };
}

/** Flat ground at y = 0 with the given colliders on it. */
export function flatWorld(colliders: readonly StaticCollider[] = []): SimCollisionWorld {
  const world = createCollisionWorld(makeLevel());
  for (const collider of colliders) world.addCollider(collider);
  return world;
}

/** Ground that rises towards the north (-Z) at the given angle, starting at z = 0. */
export function slopeWorld(degrees: number): SimCollisionWorld {
  const rise = Math.tan((degrees * Math.PI) / 180);
  return createCollisionWorld(
    makeLevel({ heightfield: makeHeightfield(100, 201, (_x, z) => Math.max(0, -z) * rise) }),
  );
}

/** A flat basin of the given depth under a water surface at y = 0. */
export function waterWorld(depth: number): SimCollisionWorld {
  return createCollisionWorld(
    makeLevel({ heightfield: makeHeightfield(100, 101, () => -depth), waterLevel: 0 }),
  );
}

export function trunk(x: number, z: number, radius: number, height = 4): StaticCollider {
  return { shape: 'cylinder', x, z, y0: 0, y1: height, radius, surface: 'wood', walkable: false };
}

export function box(
  x: number,
  y: number,
  z: number,
  hx: number,
  hy: number,
  hz: number,
  extra: { yaw?: number; walkable?: boolean; surface?: SurfaceKind } = {},
): StaticCollider {
  const { yaw = 0, walkable = false, surface = 'wood' } = extra;
  return { shape: 'box', x, y, z, hx, hy, hz, yaw, surface, walkable };
}

export const IDLE: PlayerInput = { moveX: 0, moveZ: 0, sprint: false, jump: false, yaw: 0, pitch: 0 };
export const FORWARD: PlayerInput = { ...IDLE, moveZ: 1 };
export const SPRINT: PlayerInput = { ...FORWARD, sprint: true };

export function playerAt(
  world: CollisionWorld,
  x: number,
  z: number,
  y = world.heightAt(x, z),
): PlayerSimState {
  return createPlayerState({ position: { x, y, z }, yaw: 0 });
}

/** Runs `steps` fixed steps and returns all events. `each` is called after every step. */
export function run(
  state: PlayerSimState,
  world: CollisionWorld,
  input: PlayerInput | ((step: number) => PlayerInput),
  steps: number,
  each?: (step: number, events: readonly PlayerEvent[]) => void,
  tuning?: PlayerTuning,
): PlayerEvent[] {
  const all: PlayerEvent[] = [];
  for (let i = 0; i < steps; i += 1) {
    const events: PlayerEvent[] = [];
    stepPlayer(state, typeof input === 'function' ? input(i) : input, world, DT, events, tuning);
    all.push(...events);
    each?.(i, events);
  }
  return all;
}

export const TIMINGS: WeaponTimings = {
  magazineSize: 30,
  fireInterval: 0.1,
  automatic: true,
  reloadMagOut: 0.45,
  reloadMagIn: 1.35,
  reloadCharge: 1.8,
  reloadDuration: 2.2,
};
