/**
 * Parser for the forest kit's `map.json` (shared/forest-kit/map.schema.md, version 1).
 *
 * Pure: it gets the parsed JSON and the decoded binary files and returns `LevelData`. Problems that
 * make the map unusable throw a `MapError` whose message names the field; everything a stand-in can
 * replace becomes a warning. Unknown fields are ignored, as the schema asks.
 */
import type {
  GroundLayer,
  Heightfield,
  InstanceGroup,
  LevelData,
  ModelCategory,
  ModelCollider,
  ModelDef,
  Rgb,
  SplatMap,
  SurfaceKind,
  TerrainDef,
  Vec3Like,
  WaterDef,
} from '../core/contracts';
import { LAYER_COLORS, parseHexColor } from './colors';

/** Water details the kit offers beyond the shared contract. See `waterDetail`. */
export interface KitWaterDef extends WaterDef {
  /** Asset-relative URL of a tiling ripple normal map, or null. */
  readonly normalMapUrl: string | null;
  /** World metres covered by one repeat of that map. */
  readonly normalTileSize: number;
}

export interface MapFiles {
  /** Raw content of `terrain.height_file`. */
  height: Uint8Array;
  /** Decoded pixels of `terrain.splat_file`, or null when it is missing. */
  splat: SplatMap | null;
}

export interface ParsedMap {
  level: LevelData;
  warnings: string[];
}

export class MapError extends Error {
  override readonly name = 'MapError';
}

type Json = Record<string, unknown>;

function fail(path: string, expected: string, value: unknown): never {
  const got = value === undefined ? 'nothing' : JSON.stringify(value)?.slice(0, 60);
  throw new MapError(`${path}: expected ${expected}, got ${got}`);
}

function object(value: unknown, path: string): Json {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) fail(path, 'an object', value);
  return value as Json;
}

function array(value: unknown, path: string): unknown[] {
  if (!Array.isArray(value)) fail(path, 'an array', value);
  return value;
}

function number(value: unknown, path: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) fail(path, 'a finite number', value);
  return value;
}

function positive(value: unknown, path: string): number {
  const v = number(value, path);
  if (v <= 0) fail(path, 'a positive number', value);
  return v;
}

function text(value: unknown, path: string): string {
  if (typeof value !== 'string' || value === '') fail(path, 'a non-empty string', value);
  return value;
}

function color(value: unknown, path: string): Rgb {
  const rgb = typeof value === 'string' ? parseHexColor(value) : null;
  return rgb ?? fail(path, 'a colour like "#a0b1c2"', value);
}

function tuple(value: unknown, path: string, length: number): number[] {
  const list = array(value, path);
  if (list.length !== length) fail(path, `${length} numbers`, value);
  return list.map((v, i) => number(v, `${path}[${i}]`));
}

function vec3(value: unknown, path: string): Vec3Like {
  const [x, y, z] = tuple(value, path, 3);
  return { x: x!, y: y!, z: z! };
}

function triple(value: unknown, path: string): readonly [number, number, number] {
  return tuple(value, path, 3) as [number, number, number];
}

/** Uses `fallback` when the field is absent (or null); a present but wrong value is still an error. */
function optional<T>(value: unknown, fallback: T, read: (value: unknown) => T): T {
  return value === undefined || value === null ? fallback : read(value);
}

/** Kit paths are relative to the folder of map.json; asset URLs are relative to `assets/`. */
export const KIT_FOLDER = 'forest/';

function fileUrl(value: unknown, path: string): string {
  const file = text(value, path);
  if (file.startsWith('/') || file.includes('..') || file.includes('\\') || file.includes(':')) {
    fail(path, 'a path inside the kit folder', value);
  }
  return KIT_FOLDER + file;
}

const optionalUrl = (value: unknown, path: string) =>
  optional<string | null>(value, null, (v) => fileUrl(v, path));

/** The names of the binary files a map needs, so the loader can fetch them before parsing. */
export function mapFileNames(json: unknown): { height: string; splat: string | null } {
  const terrain = object(object(json, 'map').terrain, 'map.terrain');
  return {
    height: fileUrl(terrain.height_file, 'map.terrain.height_file'),
    splat: optionalUrl(terrain.splat_file, 'map.terrain.splat_file'),
  };
}

const CATEGORIES: Readonly<Record<ModelCategory, SurfaceKind>> = {
  tree: 'wood',
  prop: 'wood',
  rock: 'rock',
  bush: 'foliage',
  groundcover: 'foliage',
};

export function parseMap(json: unknown, files: MapFiles): ParsedMap {
  const warnings: string[] = [];
  const map = object(json, 'map');
  if (map.version !== 1) fail('map.version', '1', map.version);

  const world = object(map.world, 'map.world');
  const size = positive(world.size_m, 'map.world.size_m');
  const min = tuple(world.playable_min, 'map.world.playable_min', 2);
  const max = tuple(world.playable_max, 'map.world.playable_max', 2);
  if (min[0]! >= max[0]! || min[1]! >= max[1]!) {
    fail('map.world.playable_max', 'values above playable_min', world.playable_max);
  }

  const terrainJson = object(map.terrain, 'map.terrain');
  const heightfield = parseHeights(terrainJson, size, files.height);
  const water = optional<KitWaterDef | null>(map.water, null, (v) => parseWater(object(v, 'map.water')));
  const models = parseModels(object(map.models, 'map.models'));
  const instances = parseInstances(array(map.instances, 'map.instances'), models);

  const gameplay = object(map.gameplay, 'map.gameplay');
  const spawn = object(gameplay.spawn, 'map.gameplay.spawn');
  const environment = object(map.environment, 'map.environment');
  const sun = object(environment.sun, 'map.environment.sun');
  const direction = vec3(sun.direction, 'map.environment.sun.direction');
  const length = Math.hypot(direction.x, direction.y, direction.z);
  if (length < 1e-6) fail('map.environment.sun.direction', 'a non-zero vector', sun.direction);
  const ambient = object(environment.ambient, 'map.environment.ambient');
  const sky = object(environment.sky, 'map.environment.sky');
  const fog = object(environment.fog, 'map.environment.fog');

  const level: LevelData = {
    name: optional(map.name, 'forest', (v) => text(v, 'map.name')),
    source: 'kit',
    bounds: {
      size,
      playableMin: { x: min[0]!, z: min[1]! },
      playableMax: { x: max[0]!, z: max[1]! },
      chunkSize: optional(world.chunk_size_m, 25, (v) => positive(v, 'map.world.chunk_size_m')),
    },
    heightfield,
    terrain: parseTerrain(terrainJson, files.splat, warnings),
    water,
    models,
    instances,
    spawn: {
      position: vec3(spawn.position, 'map.gameplay.spawn.position'),
      // Facing yaw (+Z forward) to camera yaw (-Z forward), kept within -PI..PI.
      yaw: wrapAngle(number(spawn.yaw, 'map.gameplay.spawn.yaw') + Math.PI),
    },
    targets: optional(gameplay.targets, [], (v) => array(v, 'map.gameplay.targets')).map((entry, i) => {
      const path = `map.gameplay.targets[${i}]`;
      const target = object(entry, path);
      return {
        id: `target_${i}`,
        position: vec3(target.position, `${path}.position`),
        yaw: number(target.yaw, `${path}.yaw`),
      };
    }),
    maxWadeDepth: optional(gameplay.max_wade_depth_m, 0.4, (v) => number(v, 'map.gameplay.max_wade_depth_m')),
    landmarks: optional(gameplay.landmarks, [], (v) => array(v, 'map.gameplay.landmarks')).map((entry, i) => {
      const path = `map.gameplay.landmarks[${i}]`;
      const mark = object(entry, path);
      return {
        name: text(mark.name, `${path}.name`),
        type: text(mark.type, `${path}.type`),
        position: vec3(mark.position, `${path}.position`),
        radius: optional(mark.radius_m, 5, (v) => positive(v, `${path}.radius_m`)),
      };
    }),
    paths: optional(gameplay.paths, [], (v) => array(v, 'map.gameplay.paths')).map((entry, i) => {
      const path = `map.gameplay.paths[${i}]`;
      const trail = object(entry, path);
      return {
        name: optional(trail.name, `path_${i}`, (v) => text(v, `${path}.name`)),
        width: optional(trail.width_m, 1.6, (v) => positive(v, `${path}.width_m`)),
        points: array(trail.points, `${path}.points`).map((point, k) => {
          const [x, z] = tuple(point, `${path}.points[${k}]`, 2);
          return { x: x!, z: z! };
        }),
      };
    }),
    sun: {
      direction: { x: direction.x / length, y: direction.y / length, z: direction.z / length },
      color: color(sun.color, 'map.environment.sun.color'),
      intensity: optional(sun.intensity, 1, (v) => number(v, 'map.environment.sun.intensity')),
    },
    ambient: {
      skyColor: color(ambient.sky_color, 'map.environment.ambient.sky_color'),
      groundColor: color(ambient.ground_color, 'map.environment.ambient.ground_color'),
      intensity: optional(ambient.intensity, 0.5, (v) => number(v, 'map.environment.ambient.intensity')),
    },
    sky: {
      zenithColor: color(sky.zenith_color, 'map.environment.sky.zenith_color'),
      horizonColor: color(sky.horizon_color, 'map.environment.sky.horizon_color'),
      groundColor: color(sky.ground_color, 'map.environment.sky.ground_color'),
      textureUrl: optionalUrl(sky.texture, 'map.environment.sky.texture'),
      sunDiscDeg: optional(sky.sun_disc_deg, 1.2, (v) => number(v, 'map.environment.sky.sun_disc_deg')),
    },
    fog: {
      color: color(fog.color, 'map.environment.fog.color'),
      density: optional(fog.density, 0, (v) => number(v, 'map.environment.fog.density')),
      start: optional(fog.start_m, 30, (v) => number(v, 'map.environment.fog.start_m')),
      end: optional(fog.end_m, size, (v) => number(v, 'map.environment.fog.end_m')),
    },
    wind: optional(environment.wind, { direction: { x: 1, z: 0 }, strength: 0 }, (v) => {
      const wind = object(v, 'map.environment.wind');
      const d = vec3(wind.direction, 'map.environment.wind.direction');
      const flat = Math.hypot(d.x, d.z);
      return {
        direction: flat > 1e-6 ? { x: d.x / flat, z: d.z / flat } : { x: 1, z: 0 },
        strength: optional(wind.strength, 1, (s) => number(s, 'map.environment.wind.strength')),
      };
    }),
    exposure: optional(environment.exposure, 1, (v) => positive(v, 'map.environment.exposure')),
    views: optional(map.views, [], (v) => array(v, 'map.views')).map((entry, i) => {
      const path = `map.views[${i}]`;
      const view = object(entry, path);
      return {
        name: text(view.name, `${path}.name`),
        position: vec3(view.position, `${path}.position`),
        target: vec3(view.target, `${path}.target`),
        fovDeg: optional(view.fov_deg, 65, (v) => positive(v, `${path}.fov_deg`)),
      };
    }),
  };
  return { level, warnings };
}

function wrapAngle(a: number): number {
  return Math.atan2(Math.sin(a), Math.cos(a));
}

function parseHeights(terrain: Json, size: number, bytes: Uint8Array): Heightfield {
  const n = number(terrain.samples, 'map.terrain.samples');
  if (!Number.isInteger(n) || n < 2) fail('map.terrain.samples', 'an integer of at least 2', terrain.samples);
  const lo = number(terrain.height_min_m, 'map.terrain.height_min_m');
  const hi = number(terrain.height_max_m, 'map.terrain.height_max_m');
  if (hi <= lo) fail('map.terrain.height_max_m', 'a value above height_min_m', hi);
  if (bytes.byteLength !== n * n * 2) {
    throw new MapError(
      `map.terrain.height_file: expected ${n * n * 2} bytes for ${n} x ${n} samples, got ${bytes.byteLength}`,
    );
  }
  // DataView, because the file is little-endian whatever the machine is.
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const data = new Float32Array(n * n);
  let minHeight = Infinity;
  let maxHeight = -Infinity;
  for (let i = 0; i < data.length; i++) {
    const h = lo + (view.getUint16(i * 2, true) / 65535) * (hi - lo);
    data[i] = h;
    if (h < minHeight) minHeight = h;
    if (h > maxHeight) maxHeight = h;
  }
  return { size, resolution: n, data, minHeight, maxHeight };
}

function parseTerrain(terrain: Json, splat: SplatMap | null, warnings: string[]): TerrainDef {
  const layers = object(terrain.layers, 'map.terrain.layers');
  const readLayer = (name: string): GroundLayer => {
    const path = `map.terrain.layers.${name}`;
    const json = object(layers[name], path);
    const known = name === 'grass' || name === 'dirt' || name === 'rock' || name === 'sand';
    if (!known) warnings.push(`${path}: unknown ground type, treated as dirt`);
    return {
      name,
      surface: known ? name : 'dirt',
      albedoUrl: optionalUrl(json.albedo, `${path}.albedo`),
      normalUrl: optionalUrl(json.normal, `${path}.normal`),
      color: optional(json.color, LAYER_COLORS[known ? name : 'dirt']!, (v) => color(v, `${path}.color`)),
      tileSize: optional(json.tile_m, 4, (v) => positive(v, `${path}.tile_m`)),
      roughness: optional(json.roughness, 0.9, (v) => number(v, `${path}.roughness`)),
    };
  };
  const channels = array(terrain.splat_channels, 'map.terrain.splat_channels');
  if (channels.length !== 3) {
    fail('map.terrain.splat_channels', 'three layer names (R, G, B)', terrain.splat_channels);
  }
  const names = channels.map((name, i) => text(name, `map.terrain.splat_channels[${i}]`));
  const splatUrl = optionalUrl(terrain.splat_file, 'map.terrain.splat_file');
  if (!splat) warnings.push(`no splat map (${splatUrl ?? 'not named in the map'}): base layer everywhere`);
  return {
    splat,
    splatUrl: splat ? splatUrl : null,
    tintUrl: optionalUrl(terrain.tint_file, 'map.terrain.tint_file'),
    baseLayer: readLayer(text(terrain.base_layer, 'map.terrain.base_layer')),
    channelLayers: [readLayer(names[0]!), readLayer(names[1]!), readLayer(names[2]!)],
  };
}

function parseWater(water: Json): KitWaterDef {
  const river = optional<Json>(water.river, {}, (v) => object(v, 'map.water.river'));
  const look = optional<Json>(water.appearance, {}, (v) => object(v, 'map.water.appearance'));
  const at = 'map.water.appearance';
  const lookNumber = (key: string, fallback: number) =>
    optional(look[key], fallback, (v) => number(v, `${at}.${key}`));
  const lookColor = (key: string, fallback: string) =>
    optional(look[key], parseHexColor(fallback)!, (v) => color(v, `${at}.${key}`));
  return {
    level: number(water.level_m, 'map.water.level_m'),
    surfaceMesh: optional<WaterDef['surfaceMesh']>(water.surface, null, (v) => {
      const surface = object(v, 'map.water.surface');
      return {
        url: fileUrl(surface.file, 'map.water.surface.file'),
        node: text(surface.node, 'map.water.surface.node'),
      };
    }),
    riverPath: optional(river.points, [], (v) => array(v, 'map.water.river.points')).map((point, i) => {
      const [x, z, halfWidth] = tuple(point, `map.water.river.points[${i}]`, 3);
      return { x: x!, z: z!, halfWidth: halfWidth! };
    }),
    maxDepth: optional(river.max_depth_m, 1, (v) => positive(v, 'map.water.river.max_depth_m')),
    flowSpeed: optional(river.flow_speed_mps, 0.5, (v) => number(v, 'map.water.river.flow_speed_mps')),
    shallowColor: lookColor('shallow_color', '#5fa39a'),
    deepColor: lookColor('deep_color', '#1f4d55'),
    depthFade: optional(look.depth_fade_m, 1, (v) => positive(v, `${at}.depth_fade_m`)),
    opacityShallow: lookNumber('opacity_shallow', 0.35),
    opacityDeep: lookNumber('opacity_deep', 0.9),
    roughness: lookNumber('roughness', 0.08),
    foamColor: lookColor('foam_color', '#eef6f2'),
    foamShoreWidth: lookNumber('foam_shore_width_m', 0.35),
    waveHeight: lookNumber('wave_height_m', 0.03),
    waveLength: optional(look.wave_length_m, 1.6, (v) => positive(v, `${at}.wave_length_m`)),
    normalMapUrl: optionalUrl(look.normal_map, `${at}.normal_map`),
    normalTileSize: optional(look.normal_tile_m, 3, (v) => positive(v, `${at}.normal_tile_m`)),
  };
}

function parseCollider(value: unknown, path: string): ModelCollider {
  const json = object(value, path);
  const center = triple(json.center, `${path}.center`);
  if (json.type === 'cylinder') {
    return {
      type: 'cylinder',
      center,
      radius: positive(json.radius, `${path}.radius`),
      height: positive(json.height, `${path}.height`),
    };
  }
  if (json.type === 'box') {
    return {
      type: 'box',
      center,
      size: triple(json.size, `${path}.size`),
      yaw: optional(json.yaw, 0, (v) => number(v, `${path}.yaw`)),
      walkable: json.walkable === true,
    };
  }
  return fail(`${path}.type`, '"cylinder" or "box"', json.type);
}

function parseModels(models: Json): Record<string, ModelDef> {
  const out: Record<string, ModelDef> = {};
  for (const [id, value] of Object.entries(models)) {
    const path = `map.models.${id}`;
    const json = object(value, path);
    const category = text(json.category, `${path}.category`);
    if (!Object.hasOwn(CATEGORIES, category)) {
      fail(`${path}.category`, `one of ${Object.keys(CATEGORIES).join(', ')}`, json.category);
    }
    const lods = array(json.lods, `${path}.lods`).map((entry, i) => {
      const lod = object(entry, `${path}.lods[${i}]`);
      return {
        node: text(lod.node, `${path}.lods[${i}].node`),
        triangles: optional(lod.triangles, 0, (v) => number(v, `${path}.lods[${i}].triangles`)),
      };
    });
    if (lods.length === 0) fail(`${path}.lods`, 'at least one entry', json.lods);
    const distances = optional(json.lod_distances_m, [], (v) => array(v, `${path}.lod_distances_m`)).map(
      (v, i) => positive(v, `${path}.lod_distances_m[${i}]`),
    );
    if (distances.length !== lods.length - 1) {
      fail(`${path}.lod_distances_m`, `${lods.length - 1} numbers (lods - 1)`, json.lod_distances_m);
    }
    const bounds = object(json.bounds, `${path}.bounds`);
    const wind = json.wind ?? 'none';
    if (wind !== 'tree' && wind !== 'plant' && wind !== 'none') {
      fail(`${path}.wind`, '"tree", "plant" or "none"', wind);
    }
    out[id] = {
      id,
      category: category as ModelCategory,
      url: optionalUrl(json.file, `${path}.file`),
      lods,
      lodDistances: distances,
      cullDistance: optional<number | null>(json.cull_distance_m, null, (v) =>
        positive(v, `${path}.cull_distance_m`),
      ),
      bounds: {
        radius: positive(bounds.radius_m, `${path}.bounds.radius_m`),
        height: positive(bounds.height_m, `${path}.bounds.height_m`),
      },
      colliders: optional(json.colliders, [], (v) => array(v, `${path}.colliders`)).map((c, i) =>
        parseCollider(c, `${path}.colliders[${i}]`),
      ),
      wind,
      castShadow: json.cast_shadow === true,
      surface: CATEGORIES[category as ModelCategory],
    };
  }
  return out;
}

function parseInstances(list: unknown[], models: Record<string, ModelDef>): InstanceGroup[] {
  return list.map((entry, i) => {
    const path = `map.instances[${i}]`;
    const json = object(entry, path);
    const model = text(json.model, `${path}.model`);
    if (!Object.hasOwn(models, model)) fail(`${path}.model`, 'an id listed in map.models', model);
    const count = number(json.count, `${path}.count`);
    const values = array(json.data, `${path}.data`);
    if (!Number.isInteger(count) || count < 0) fail(`${path}.count`, 'a whole number', count);
    if (values.length !== count * 5) {
      throw new MapError(`${path}.data: expected ${count * 5} numbers (count * 5), got ${values.length}`);
    }
    const data = new Float32Array(values.length);
    for (let k = 0; k < values.length; k++) data[k] = number(values[k], `${path}.data[${k}]`);
    return { model, count, data };
  });
}
