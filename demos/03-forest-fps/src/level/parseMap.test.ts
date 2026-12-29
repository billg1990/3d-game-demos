import { describe, expect, it } from 'vitest';
import type { AssetStore } from '../core/contracts';
import { parseHexColor } from './colors';
import { bilinearHeight } from './geometry';
import { decodeSplat, getNamedPoses, loadLevel } from './index';
import { type KitWaterDef, parseMap } from './parseMap';
// The sample belongs to the forest kit's contract. Vite reads the files at test time; `node:fs` would
// need Node's types in the browser project.
import heightUrl from '../../../../shared/forest-kit/sample/terrain_height.sample.bin?url&inline';
import splatUrl from '../../../../shared/forest-kit/sample/terrain_splat.sample.png?url&inline';
import text from '../../../../shared/forest-kit/sample/map.sample.json?raw';

const fromDataUrl = (url: string) =>
  Uint8Array.from(atob(url.slice(url.indexOf(',') + 1)), (c) => c.charCodeAt(0));
const heightBytes = fromDataUrl(heightUrl);
const splatBytes = fromDataUrl(splatUrl);

/* eslint-disable-next-line @typescript-eslint/no-explicit-any -- tests poke holes into raw JSON */
type Raw = any;
const raw = (): Raw => JSON.parse(text);
const parse = (json: unknown) => parseMap(json, { height: heightBytes, splat: decodeSplat(splatBytes) });

function broken(change: (json: Raw) => void): () => void {
  const json = raw();
  change(json);
  return () => parse(json);
}

describe('parseMap on the kit sample', () => {
  const { level, warnings } = parse(raw());

  it('parses without warnings', () => {
    expect(warnings).toEqual([]);
    expect(level.source).toBe('kit');
    expect(level.instances.map((g) => g.count)).toEqual([6, 6, 2, 3, 24, 1]);
  });

  it('decodes heights like an independent reading of the file', () => {
    const json = raw();
    const n = json.terrain.samples as number;
    const range = json.terrain.height_max_m - json.terrain.height_min_m;
    const at = (j: number, i: number) => {
      const o = 2 * (j * n + i);
      return json.terrain.height_min_m + ((heightBytes[o]! + 256 * heightBytes[o + 1]!) / 65535) * range;
    };
    const last = n - 1;
    const middle = last / 2;
    // [row, column, x, z]: row 0 is the north edge (-Z), column 0 the west edge (-X).
    const samples: Array<[number, number, number, number]> = [
      [0, 0, -100, -100],
      [0, last, 100, -100],
      [last, 0, -100, 100],
      [last, last, 100, 100],
      [middle, middle, 0, 0],
    ];
    for (const [j, i, x, z] of samples) {
      expect(level.heightfield.data[j * n + i]).toBeCloseTo(at(j, i), 5);
      expect(bilinearHeight(level.heightfield, x, z)).toBeCloseTo(at(j, i), 5);
    }
  });

  it('puts instances on the ground, except the bridge', () => {
    for (const group of level.instances) {
      if (group.model === 'bridge_a') continue;
      for (let i = 0; i < group.count; i++) {
        const [x, y, z] = group.data.subarray(i * 5, i * 5 + 3);
        expect(Math.abs(bilinearHeight(level.heightfield, x!, z!) - y!)).toBeLessThan(0.002);
      }
    }
  });

  it('converts the spawn facing yaw to a camera yaw', () => {
    // The sample's spawn faces north (yaw PI faces (sin PI, cos PI) = -Z); camera yaw 0 looks north.
    expect(level.spawn.yaw).toBeCloseTo(0, 4);
    const forward = { x: -Math.sin(level.spawn.yaw), z: -Math.cos(level.spawn.yaw) };
    expect(forward.z).toBeCloseTo(-1, 6);
  });

  it('converts names, URLs and colliders', () => {
    const oak = level.models.tree_oak_a!;
    expect(oak.url).toBe('forest/models/tree_oak.glb');
    expect(oak.surface).toBe('wood');
    expect(level.models.rock_a!.surface).toBe('rock');
    expect(level.models.bush_a!.surface).toBe('foliage');
    expect(level.models.bridge_a!.colliders).toHaveLength(3);
    expect(level.models.bridge_a!.colliders[0]).toMatchObject({ type: 'box', walkable: true, yaw: 0 });
    expect(level.models.bridge_a!.colliders[1]).toMatchObject({ walkable: false });
    expect(level.terrain.channelLayers.map((l) => l.surface)).toEqual(['dirt', 'rock', 'sand']);
    expect(level.terrain.baseLayer.albedoUrl).toBe('forest/textures/ground_grass_albedo.jpg');
    expect(level.targets.map((t) => t.id)).toEqual(['target_0', 'target_1', 'target_2']);
    expect(level.water?.surfaceMesh).toBeNull();
    expect(level.terrain.tintUrl).toBeNull();
  });

  it('keeps the water ripple map the shared contract has no field for', () => {
    const json = raw();
    json.water.appearance.normal_map = 'textures/water_normal.jpg';
    json.water.surface = { file: 'models/water_surface.glb', node: 'water_surface' };
    const water = parse(json).level.water as KitWaterDef;
    expect(water.normalMapUrl).toBe('forest/textures/water_normal.jpg');
    expect(water.normalTileSize).toBe(3);
    expect(water.surfaceMesh).toEqual({ url: 'forest/models/water_surface.glb', node: 'water_surface' });
  });

  it('names poses for every view, landmark and standard shot', () => {
    const poses = getNamedPoses(level);
    for (const name of ['spawn', 'targets', 'river', 'overview', 'forest', 'grass_close', 'spawn_eye']) {
      expect(poses, name).toHaveProperty(name);
    }
    expect(poses).toHaveProperty('landmark_bridge');
    // The sample's own top-down `overview` keeps its name, ours moves aside.
    expect(poses.overview!.y).toBe(160);
    expect(poses.std_overview!.y).toBeCloseTo(level.spawn.position.y + 20, 5);
    for (const pose of Object.values(poses)) {
      for (const v of Object.values(pose)) expect(Number.isFinite(v)).toBe(true);
    }
  });
});

describe('optional parts', () => {
  it('accepts a map without water, wind, views, landmarks, paths and targets', () => {
    const json = raw();
    delete json.water;
    delete json.environment.wind;
    delete json.views;
    delete json.gameplay.landmarks;
    delete json.gameplay.paths;
    delete json.gameplay.targets;
    json.something_new = { a: 1 };
    const { level } = parse(json);
    expect(level.water).toBeNull();
    expect(level.wind.strength).toBe(0);
    expect(level.targets).toEqual([]);
    const poses = getNamedPoses(level);
    expect(poses.river).toEqual(poses.spawn);
  });

  it('warns about a missing splat map and about unknown ground layers', () => {
    const json = raw();
    json.terrain.splat_channels[0] = 'mud';
    json.terrain.layers.mud = { tile_m: 2 };
    const { level, warnings } = parseMap(json, { height: heightBytes, splat: null });
    expect(level.terrain.splat).toBeNull();
    expect(level.terrain.channelLayers[0]).toMatchObject({ name: 'mud', surface: 'dirt', albedoUrl: null });
    expect(warnings).toHaveLength(2);
  });
});

describe('hard errors', () => {
  const cases: Array<[string, (json: Raw) => void, RegExp]> = [
    ['wrong version', (j) => (j.version = 2), /map\.version: expected 1/],
    ['samples', (j) => (j.terrain.samples = 'many'), /map\.terrain\.samples/],
    ['height file length', (j) => (j.terrain.samples = 42), /height_file: expected 3528 bytes/],
    ['missing section', (j) => delete j.environment, /map\.environment: expected an object, got nothing/],
    ['colour', (j) => (j.environment.sun.color = 'red'), /map\.environment\.sun\.color/],
    ['instance data length', (j) => j.instances[0].data.pop(), /map\.instances\[0\]\.data: expected 30/],
    ['instance count', (j) => (j.instances[0].count = 5), /map\.instances\[0\]\.data: expected 25/],
    ['instance values', (j) => (j.instances[0].data[3] = null), /map\.instances\[0\]\.data\[3\]/],
    ['unknown model', (j) => (j.instances[0].model = 'x'), /map\.instances\[0\]\.model/],
    ['category', (j) => (j.models.rock_a.category = 'cloud'), /map\.models\.rock_a\.category/],
    ['lod distances', (j) => (j.models.rock_a.lod_distances_m = [3]), /rock_a\.lod_distances_m/],
    ['collider type', (j) => (j.models.rock_a.colliders[0].type = 'cone'), /colliders\[0\]\.type/],
    ['path outside the kit', (j) => (j.models.rock_a.file = '../x.glb'), /inside the kit folder/],
    ['spawn', (j) => (j.gameplay.spawn.position = [1, 2]), /map\.gameplay\.spawn\.position/],
  ];
  it.each(cases)('%s', (_name, change, message) => {
    expect(broken(change)).toThrow(message);
  });
});

describe('colours', () => {
  it('converts sRGB to linear', () => {
    expect(parseHexColor('#ffffff')).toEqual([1, 1, 1]);
    expect(parseHexColor('#000000')).toEqual([0, 0, 0]);
    expect(parseHexColor('#808080')![0]).toBeCloseTo(0.2159, 4);
    expect(parseHexColor('#fff')).toBeNull();
  });
});

describe('loadLevel', () => {
  function store(files: Record<string, unknown>): AssetStore {
    const get = (path: string) => {
      if (!(path in files)) return Promise.reject(new Error(`missing ${path}`));
      return Promise.resolve(files[path]);
    };
    return {
      url: (path) => path,
      exists: (path) => Promise.resolve(path in files),
      json: <T>(path: string) => get(path) as Promise<T>,
      bytes: (path) => get(path) as Promise<Uint8Array>,
      texture: () => Promise.reject(new Error('unused')),
      gltf: () => Promise.reject(new Error('unused')),
    };
  }
  const kit = () => ({
    'forest/map.json': raw(),
    'forest/terrain_height.sample.bin': heightBytes,
    'forest/terrain_splat.sample.png': splatBytes,
  });

  it('loads a kit', async () => {
    const { level, warnings } = await loadLevel(store(kit()));
    expect(level.source).toBe('kit');
    expect(level.terrain.splat?.stride).toBe(3);
    expect(warnings).toEqual([]);
  });

  it('falls back to the built-in level and says why', async () => {
    const none = await loadLevel(store({}));
    expect(none.level.source).toBe('builtin');
    expect(none.warnings[0]).toMatch(/not found/);

    const { 'forest/terrain_height.sample.bin': _, ...noHeight } = kit();
    const missing = await loadLevel(store(noHeight));
    expect(missing.level.source).toBe('builtin');
    expect(missing.warnings[0]).toMatch(/terrain_height\.sample\.bin/);

    const bad = await loadLevel(store({ ...kit(), 'forest/map.json': { version: 9 } }));
    expect(bad.level.source).toBe('builtin');
  }, 60_000);

  it('keeps going without the splat map', async () => {
    const { 'forest/terrain_splat.sample.png': _, ...files } = kit();
    const { level, warnings } = await loadLevel(store(files));
    expect(level.source).toBe('kit');
    expect(level.terrain.splat).toBeNull();
    expect(warnings.length).toBeGreaterThan(0);
  });
});
