/**
 * The built-in level: a small forest generated in code, used when the forest kit is missing or
 * broken. It has the same content a kit map has (river, trail, ford, clearing, targets, trees,
 * views), so every other system works the same way with or without the art team's files.
 *
 * Deterministic: the same seed gives the same level, byte for byte.
 */
import type {
  GroundLayer,
  Heightfield,
  InstanceGroup,
  Landmark,
  LevelData,
  LevelView,
  ModelDef,
  SplatMap,
  TargetDef,
  TrailPath,
} from '../core/contracts';
import { hex, LAYER_COLORS } from './colors';
import { bilinearHeight, closestOnPolyline, distanceToSegment, lineOfSight } from './geometry';
import { clamp, fbm, lerp, seededRandom, smoothstep } from './noise';

const SEED = 20261229;
const SIZE = 200;
const RESOLUTION = 257;
const HALF = SIZE / 2;
const PLAYABLE = 86;
const CHUNK = 25;
const WATER_LEVEL = 0;
const MAX_DEPTH = 1.1;
const FORD_DEPTH = 0.22;
const SPAWN = { x: 0, z: 40 };
const FORD_X = 30;
/** Target bearings (degrees right of north) and distances from the spawn. */
const TARGET_LAYOUT = [
  { bearing: -20, distance: 16 },
  { bearing: 14, distance: 24 },
  { bearing: -6, distance: 33 },
  { bearing: 24, distance: 41 },
  { bearing: 3, distance: 60 },
] as const;

type RiverPoint = { x: number; z: number; halfWidth: number };

function riverZ(x: number): number {
  return -6 + 9 * Math.sin(x * 0.043 + 0.9) + 3.5 * Math.sin(x * 0.105 + 0.3);
}

/** Like max(|x|, |z|) with rounded corners: how far out towards the edge of the level a point is. */
function edgeDistance(x: number, z: number): number {
  return Math.pow(Math.abs(x) ** 6 + Math.abs(z) ** 6, 1 / 6);
}

function buildRiver(): RiverPoint[] {
  const points: RiverPoint[] = [];
  for (let x = -HALF; x <= HALF; x += 4) {
    const ford = Math.exp(-(((x - FORD_X) / 9) ** 2));
    points.push({ x, z: riverZ(x), halfWidth: 3.3 + 0.5 * Math.sin(x * 0.07) + 2 * ford });
  }
  return points;
}

/** A value sampled on the height grid and read back bilinearly (distances, densities). */
class Grid {
  readonly field: Heightfield;
  constructor(fill: (x: number, z: number) => number) {
    const data = new Float32Array(RESOLUTION * RESOLUTION);
    const cell = SIZE / (RESOLUTION - 1);
    let min = Infinity;
    let max = -Infinity;
    for (let iz = 0; iz < RESOLUTION; iz++) {
      for (let ix = 0; ix < RESOLUTION; ix++) {
        const v = fill(-HALF + ix * cell, -HALF + iz * cell);
        data[iz * RESOLUTION + ix] = v;
        if (v < min) min = v;
        if (v > max) max = v;
      }
    }
    this.field = { size: SIZE, resolution: RESOLUTION, data, minHeight: min, maxHeight: max };
  }
  at(x: number, z: number): number {
    return bilinearHeight(this.field, x, z);
  }
}

function slopeAt(field: Heightfield, x: number, z: number): number {
  const e = 0.6;
  const dx = bilinearHeight(field, x + e, z) - bilinearHeight(field, x - e, z);
  const dz = bilinearHeight(field, x, z + e) - bilinearHeight(field, x, z - e);
  return Math.hypot(dx, dz) / (2 * e);
}

function layer(name: 'grass' | 'dirt' | 'rock' | 'sand', tileSize: number, roughness: number): GroundLayer {
  return {
    name,
    surface: name,
    albedoUrl: null,
    normalUrl: null,
    color: LAYER_COLORS[name]!,
    tileSize,
    roughness,
  };
}

const TRUNK = (radius: number) =>
  [{ type: 'cylinder', center: [0, 2, 0], radius, height: 4 }] as const satisfies ModelDef['colliders'];

function buildModels(): Record<string, ModelDef> {
  const base = { url: null, castShadow: true, cullDistance: null } as const;
  const lods = (near: number, far?: number): Pick<ModelDef, 'lods' | 'lodDistances'> =>
    far === undefined
      ? { lods: [{ node: '', triangles: near }], lodDistances: [] }
      : {
          lods: [
            { node: '', triangles: near },
            { node: '', triangles: far },
          ],
          lodDistances: [34],
        };
  const list: ModelDef[] = [
    {
      ...base,
      ...lods(1700, 420),
      id: 'tree_oak',
      category: 'tree',
      bounds: { radius: 4, height: 10 },
      colliders: TRUNK(0.32),
      wind: 'tree',
      surface: 'wood',
    },
    {
      ...base,
      ...lods(1500, 380),
      id: 'tree_pine',
      category: 'tree',
      bounds: { radius: 2.4, height: 13.5 },
      colliders: TRUNK(0.27),
      wind: 'tree',
      surface: 'wood',
    },
    {
      ...base,
      ...lods(320),
      id: 'rock_large',
      category: 'rock',
      bounds: { radius: 1.3, height: 1.4 },
      colliders: [{ type: 'cylinder', center: [0, 0.6, 0], radius: 1.05, height: 1.4 }],
      wind: 'none',
      surface: 'rock',
    },
    {
      ...base,
      ...lods(80),
      id: 'rock_small',
      category: 'rock',
      cullDistance: 100,
      bounds: { radius: 0.4, height: 0.35 },
      colliders: [],
      wind: 'none',
      surface: 'rock',
    },
    {
      ...base,
      ...lods(360),
      id: 'bush',
      category: 'bush',
      cullDistance: 110,
      bounds: { radius: 0.9, height: 1.2 },
      colliders: [],
      wind: 'plant',
      surface: 'foliage',
    },
    {
      ...base,
      ...lods(24),
      id: 'grass_tuft',
      category: 'groundcover',
      cullDistance: 50,
      castShadow: false,
      bounds: { radius: 0.38, height: 0.42 },
      colliders: [],
      wind: 'plant',
      surface: 'foliage',
    },
    {
      ...base,
      ...lods(24),
      id: 'grass_tall',
      category: 'groundcover',
      cullDistance: 50,
      castShadow: false,
      bounds: { radius: 0.34, height: 0.75 },
      colliders: [],
      wind: 'plant',
      surface: 'foliage',
    },
  ];
  return Object.fromEntries(list.map((m) => [m.id, m]));
}

export function createBuiltinLevel(): LevelData {
  const river = buildRiver();
  const riverDistance = new Grid((x, z) => {
    const hit = closestOnPolyline(river, x, z);
    const a = river[hit.segment]!;
    const b = river[hit.segment + 1]!;
    // Signed distance to the water's edge: negative inside the channel.
    return hit.distance - lerp(a.halfWidth, b.halfWidth, hit.t);
  });

  const trails: TrailPath[] = [
    {
      name: 'main',
      width: 1.6,
      points: [
        { x: SPAWN.x, z: SPAWN.z },
        { x: 6, z: 31 },
        { x: 17, z: 24 },
        { x: 25, z: 14 },
        { x: FORD_X, z: riverZ(FORD_X) + 7 },
        { x: FORD_X, z: riverZ(FORD_X) - 7 },
        { x: 25, z: -24 },
        { x: 10, z: -34 },
        { x: -8, z: -38 },
        { x: -24, z: -46 },
      ],
    },
  ];
  const trailDistance = new Grid((x, z) => closestOnPolyline(trails[0]!.points, x, z).distance);

  /* Terrain ------------------------------------------------------------------------------- */
  const heights = new Grid((x, z) => {
    let ground = 1.9 + 2 * fbm(x / 46, z / 46, SEED, 3) + 0.22 * fbm(x / 7, z / 7, SEED + 5, 2);
    ground += 5 * Math.exp(-((x + 48) ** 2 + (z + 52) ** 2) / (2 * 15 * 15));
    // Calm ground in front of the spawn, so the targets can be seen from it.
    const fromSpawn = Math.hypot(x - SPAWN.x, z - SPAWN.z);
    const bearing = Math.abs(Math.atan2(x - SPAWN.x, SPAWN.z - z));
    const inFan = (1 - smoothstep(0.5, 0.95, bearing)) * (1 - smoothstep(58, 78, fromSpawn));
    ground = lerp(ground, 1.3 + (ground - 1.9) * 0.2, inFan);
    ground = lerp(1.75, ground, smoothstep(9, 24, fromSpawn));
    // A wall of hills around the playable area, open where the river passes.
    const edge = edgeDistance(x, z);
    const crest = 10 + 4 * fbm(x / 22, z / 22, SEED + 9, 2);
    const d = riverDistance.at(x, z);
    ground += smoothstep(82, 104, edge) * crest * smoothstep(1, 16, d);
    ground = Math.max(ground, 0.5);
    // The river valley: shoulders, bank, bed.
    ground = lerp(0.5, ground, smoothstep(0.5, 17, d));
    if (d < 1.6) ground = Math.min(ground, lerp(0, 0.5, smoothstep(0, 1.6, d)));
    if (d < 0) {
      const halfWidth = 3.4;
      const across = clamp(1 + d / halfWidth, 0, 1);
      const ford = Math.exp(-(((x - FORD_X) / 5) ** 2));
      const depth = lerp(MAX_DEPTH, FORD_DEPTH, ford);
      ground = -depth * (1 - across * across) + 0.05 * fbm(x / 1.6, z / 1.6, SEED + 3, 2) * (1 - across);
    }
    const trail = 1 - smoothstep(0.5, 1.4, trailDistance.at(x, z));
    return ground - (d > 1.6 ? 0.04 * trail : 0);
  });
  const field = heights.field;

  /* Where trees like to grow, 0..1. */
  const density = (x: number, z: number): number => {
    const patches = smoothstep(-0.35, 0.35, fbm(x / 24, z / 24, SEED + 21, 2));
    const edge = edgeDistance(x, z);
    const r = Math.hypot(x, z - SPAWN.z);
    // Trees stand around the spawn clearing like the walls of a room.
    const ring = 0.75 * Math.exp(-(((r - 18) / 5) ** 2));
    return Math.max(patches, ring, smoothstep(76, 88, edge)) * smoothstep(10, 15, r);
  };
  const densityGrid = new Grid(density);

  /* Splat map: R dirt, G rock, B sand, rest grass ------------------------------------------- */
  const splatSize = 512;
  const splatData = new Uint8Array(splatSize * splatSize * 3);
  for (let j = 0; j < splatSize; j++) {
    for (let i = 0; i < splatSize; i++) {
      const x = ((i + 0.5) / splatSize - 0.5) * SIZE;
      const z = ((j + 0.5) / splatSize - 0.5) * SIZE;
      const rough = fbm(x / 1.7, z / 1.7, SEED + 31, 3);
      const broad = fbm(x / 9, z / 9, SEED + 33, 2);
      const h = heights.at(x, z);
      const nearRiver = 1 - smoothstep(1.2, 3, riverDistance.at(x, z) + rough * 0.8);
      const sand = nearRiver * (1 - smoothstep(0.12, 0.42, h + rough * 0.12));
      const rock = smoothstep(0.75, 1.1, slopeAt(field, x, z) + rough * 0.15);
      const trail = 1 - smoothstep(0.55, 1.35, trailDistance.at(x, z) + rough * 0.55);
      const litter = smoothstep(0.35, 0.95, densityGrid.at(x, z) + rough * 0.35 + broad * 0.3) * 0.85;
      let r = Math.max(trail, litter);
      let g = rock;
      let b = sand;
      r *= 1 - Math.max(g, b);
      g *= 1 - b;
      const total = r + g + b;
      if (total > 1) {
        r /= total;
        g /= total;
        b /= total;
      }
      const o = (j * splatSize + i) * 3;
      splatData[o] = Math.floor(r * 255);
      splatData[o + 1] = Math.floor(g * 255);
      splatData[o + 2] = Math.floor(b * 255);
    }
  }
  const splat: SplatMap = { width: splatSize, height: splatSize, stride: 3, data: splatData };
  const grassWeight = (x: number, z: number): number => {
    const i = clamp(Math.floor((x / SIZE + 0.5) * splatSize), 0, splatSize - 1);
    const j = clamp(Math.floor((z / SIZE + 0.5) * splatSize), 0, splatSize - 1);
    const o = (j * splatSize + i) * 3;
    return 1 - (splatData[o]! + splatData[o + 1]! + splatData[o + 2]!) / 255;
  };

  /* Targets ---------------------------------------------------------------------------------- */
  const spawnY = heights.at(SPAWN.x, SPAWN.z);
  const targets: TargetDef[] = TARGET_LAYOUT.map(({ bearing, distance }, index) => {
    const a = (bearing * Math.PI) / 180;
    let best: number = distance;
    // Slide along the bearing until the spot is dry and visible from the spawn.
    for (let k = 0; k < 40; k++) {
      const d = distance + (k % 2 === 0 ? 1 : -1) * Math.ceil(k / 2) * 0.5;
      const x = SPAWN.x + Math.sin(a) * d;
      const z = SPAWN.z - Math.cos(a) * d;
      const y = heights.at(x, z);
      if (d < 15 || d > 62 || riverDistance.at(x, z) < 1.5) continue;
      if (lineOfSight(field, SPAWN.x, spawnY + 1.7, SPAWN.z, x, y + 0.9, z)) {
        best = d;
        break;
      }
    }
    const x = SPAWN.x + Math.sin(a) * best;
    const z = SPAWN.z - Math.cos(a) * best;
    // Facing yaw: towards the spawn.
    const yaw = Math.atan2(SPAWN.x - x, SPAWN.z - z);
    return { id: `target_${index}`, position: { x, y: heights.at(x, z), z }, yaw };
  });

  /* Instances -------------------------------------------------------------------------------- */
  const models = buildModels();
  const rows = new Map<string, number[]>();
  const place = (model: string, x: number, z: number, yaw: number, scale: number) => {
    let list = rows.get(model);
    if (!list) rows.set(model, (list = []));
    // Round first, then look the height up, so that y matches the stored x and z exactly.
    const px = Math.fround(x);
    const pz = Math.fround(z);
    list.push(px, heights.at(px, pz), pz, yaw, scale);
  };
  const sightline = (x: number, z: number): number => {
    let best = Infinity;
    for (const t of targets) {
      best = Math.min(
        best,
        distanceToSegment(x, z, SPAWN.x, SPAWN.z, t.position.x, t.position.z).distance,
        Math.hypot(x - t.position.x, z - t.position.z) - 0.8,
      );
    }
    return best;
  };
  const free = (x: number, z: number, margins: { water: number; trail: number; sight: number }) =>
    riverDistance.at(x, z) > margins.water &&
    trailDistance.at(x, z) > margins.trail &&
    sightline(x, z) > margins.sight;

  const random = seededRandom(SEED);
  const around = (limit: number) => (random() * 2 - 1) * limit;
  const trunks: Array<{ x: number; z: number }> = [];
  const farFromTrunks = (x: number, z: number, spacing: number) =>
    trunks.every((t) => (t.x - x) ** 2 + (t.z - z) ** 2 > spacing * spacing);

  for (let i = 0; i < 5200 && trunks.length < 720; i++) {
    const x = around(HALF - 1.5);
    const z = around(HALF - 1.5);
    const yaw = random() * Math.PI * 2;
    const scale = 0.82 + random() * 0.4;
    const kind = random();
    const accept = random();
    if (accept > density(x, z)) continue;
    if (Math.hypot(x - SPAWN.x, z - SPAWN.z) < 12.5) continue;
    if (!free(x, z, { water: 2.2, trail: 2, sight: 2.6 }) || slopeAt(field, x, z) > 0.75) continue;
    if (!farFromTrunks(x, z, 3.4)) continue;
    trunks.push({ x, z });
    const northness = smoothstep(35, -35, z) * 0.55 + smoothstep(80, 92, Math.max(Math.abs(x), Math.abs(z)));
    place(kind < 0.18 + northness ? 'tree_pine' : 'tree_oak', x, z, yaw, scale);
  }
  for (let i = 0, n = 0; i < 900 && n < 46; i++) {
    const nearHill = random() < 0.4;
    const x = nearHill ? -48 + around(18) : around(PLAYABLE);
    const z = nearHill ? -52 + around(18) : around(PLAYABLE);
    const yaw = random() * Math.PI * 2;
    const scale = 0.6 + random() * 0.8;
    if (Math.hypot(x - SPAWN.x, z - SPAWN.z) < 9) continue;
    if (!free(x, z, { water: 1, trail: 2.2, sight: 2.4 }) || !farFromTrunks(x, z, 1.9)) continue;
    place('rock_large', x, z, yaw, scale);
    n++;
  }
  for (let i = 0, n = 0; i < 2500 && n < 160; i++) {
    const inRiver = random() < 0.6;
    const x = around(PLAYABLE);
    const z = inRiver ? riverZ(x) + around(6.5) : around(PLAYABLE);
    const yaw = random() * Math.PI * 2;
    const scale = 0.5 + random();
    if (!free(x, z, { water: -3, trail: 1.1, sight: 0.9 })) continue;
    // The built-in rule "nothing stands in the water" keeps this level easy to reason about.
    if (heights.at(x, z) < WATER_LEVEL + 0.03) continue;
    place('rock_small', x, z, yaw, scale);
    n++;
  }
  for (let i = 0, n = 0; i < 4000 && n < 230; i++) {
    const x = around(PLAYABLE + 4);
    const z = around(PLAYABLE + 4);
    const yaw = random() * Math.PI * 2;
    const scale = 0.65 + random() * 0.6;
    // Bushes like the rims between dense forest and open ground.
    const rim = 1 - Math.abs(densityGrid.at(x, z) - 0.5) * 2;
    if (random() > 0.15 + rim) continue;
    if (Math.hypot(x - SPAWN.x, z - SPAWN.z) < 9.5) continue;
    if (!free(x, z, { water: 1.4, trail: 1.7, sight: 2 }) || !farFromTrunks(x, z, 1.1)) continue;
    place('bush', x, z, yaw, scale);
    n++;
  }
  for (let i = 0, n = 0; i < 60000 && n < 9000; i++) {
    // Half of the candidates near the spawn and the river, where the player spends the time.
    const local = random() < 0.45;
    const x = local ? SPAWN.x + around(34) : around(PLAYABLE + 4);
    const z = local ? SPAWN.z - 12 + around(34) : around(PLAYABLE + 4);
    const yaw = random() * Math.PI * 2;
    const scale = 0.75 + random() * 0.6;
    const tall = random();
    if (Math.abs(x) > 98 || Math.abs(z) > 98) continue;
    if (random() > grassWeight(x, z) ** 1.5) continue;
    if (riverDistance.at(x, z) < 0.9 || trailDistance.at(x, z) < 0.75) continue;
    const meadow = smoothstep(0.05, 0.4, fbm(x / 8, z / 8, SEED + 41, 2));
    place(tall < 0.08 + 0.35 * meadow ? 'grass_tall' : 'grass_tuft', x, z, yaw, scale);
    n++;
  }
  const instances: InstanceGroup[] = Object.keys(models)
    .filter((id) => rows.has(id))
    .map((id) => {
      const data = Float32Array.from(rows.get(id)!);
      return { model: id, count: data.length / 5, data };
    });

  /* Landmarks and camera shots --------------------------------------------------------------- */
  const ground = (x: number, z: number) => Math.max(heights.at(x, z), WATER_LEVEL);
  const landmark = (name: string, type: string, x: number, z: number, radius: number): Landmark => ({
    name,
    type,
    position: { x, y: heights.at(x, z), z },
    radius,
  });
  const view = (name: string, from: [number, number, number], to: [number, number, number]): LevelView => ({
    name,
    position: { x: from[0], y: ground(from[0], from[2]) + from[1], z: from[2] },
    target: { x: to[0], y: ground(to[0], to[2]) + to[1], z: to[2] },
    fovDeg: 65,
  });

  return {
    name: 'builtin_forest',
    source: 'builtin',
    bounds: {
      size: SIZE,
      playableMin: { x: -PLAYABLE, z: -PLAYABLE },
      playableMax: { x: PLAYABLE, z: PLAYABLE },
      chunkSize: CHUNK,
    },
    heightfield: field,
    terrain: {
      splat,
      splatUrl: null,
      tintUrl: null,
      baseLayer: layer('grass', 4, 0.95),
      channelLayers: [layer('dirt', 4, 0.9), layer('rock', 5, 0.8), layer('sand', 3, 0.85)],
    },
    water: {
      level: WATER_LEVEL,
      surfaceMesh: null,
      riverPath: river,
      maxDepth: MAX_DEPTH,
      flowSpeed: 0.6,
      shallowColor: hex('#5fa39a'),
      deepColor: hex('#1f4d55'),
      depthFade: 1,
      opacityShallow: 0.35,
      opacityDeep: 0.9,
      roughness: 0.08,
      foamColor: hex('#eef6f2'),
      foamShoreWidth: 0.35,
      waveHeight: 0.03,
      waveLength: 1.6,
    },
    models,
    instances,
    // The camera looks along (-sin yaw, 0, -cos yaw): yaw 0 is north.
    spawn: { position: { x: SPAWN.x, y: spawnY, z: SPAWN.z }, yaw: 0 },
    targets,
    maxWadeDepth: 1.2,
    landmarks: [
      landmark('clearing_spawn', 'clearing', SPAWN.x, SPAWN.z, 12),
      landmark('ford', 'ford', FORD_X, riverZ(FORD_X), 5),
      landmark('hill', 'viewpoint', -48, -52, 12),
    ],
    paths: trails,
    sun: { direction: { x: 0.4205, y: 0.6709, z: 0.6108 }, color: hex('#fff1d6'), intensity: 1 },
    ambient: { skyColor: hex('#9db8d6'), groundColor: hex('#4a5a3a'), intensity: 0.5 },
    sky: {
      zenithColor: hex('#3f78c8'),
      horizonColor: hex('#bcd6ea'),
      groundColor: hex('#3c4a34'),
      textureUrl: null,
      sunDiscDeg: 1.2,
    },
    // Plain exponential fog: 28 % at 50 m, 48 % at 100 m, as in the kit's map.
    fog: { color: hex('#b9cfdc'), density: 0.0065, start: 35, end: 260 },
    wind: { direction: { x: 0.8, z: 0.6 }, strength: 1 },
    exposure: 1,
    views: [
      view('trail', [6, 1.7, 31], [FORD_X, 0.8, riverZ(FORD_X)]),
      view('from_hill', [-46, 1.7, -47], [10, 0, 10]),
      view('river_bend', [-20, 1.7, riverZ(-20) + 5.5], [10, 0, riverZ(10)]),
    ],
  };
}
