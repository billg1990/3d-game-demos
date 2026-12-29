/** The checks of `scripts/asset-audit.mjs` on small made-up files (unit tests live in src). */
import { encode } from 'fast-png';
import { describe, expect, it } from 'vitest';
import {
  auditForest,
  auditWeapons,
  compareFolders,
  imageSize,
  kindOf,
  pageFiles,
  readGlb,
} from '../../scripts/lib/asset-audit-core.mjs';
import { writeGlb } from '../../scripts/lib/glb-writer.mjs';
import { parseRifleMeta } from '../weapon/manifest';
import { loadLevel } from './index';
import heightUrl from '../../../../shared/forest-kit/sample/terrain_height.sample.bin?url&inline';
import mapText from '../../../../shared/forest-kit/sample/map.sample.json?raw';

const bytesOf = (text: string) => new TextEncoder().encode(text);
const png = (width: number, height = width) =>
  encode({ width, height, channels: 3, data: new Uint8Array(width * height * 3).fill(80) });
/** `count` triangles. */
const triangles = (count: number) => ({
  position: [0, 0, 0, 1, 0, 0, 0, 1, 0],
  normal: [0, 0, 1, 0, 0, 1, 0, 0, 1],
  index: Array.from({ length: count }, () => [0, 1, 2]).flat(),
  material: 'wood',
});
const materials = [{ name: 'wood' }];

type Files = Map<string, Uint8Array>;
interface RawMap {
  terrain: Record<string, unknown>;
  environment: { sky: Record<string, unknown> };
  models: Record<string, { file: string; lods: Array<{ node: string; triangles: number }> }>;
}

/** The kit's sample map with every file it names. */
function makeKit(change: (map: RawMap) => void = () => {}): Files {
  const map = JSON.parse(mapText) as RawMap;
  const files: Files = new Map();
  for (const { file } of Object.values(map.models)) {
    const lods = Object.values(map.models)
      .filter((model) => model.file === file)
      .flatMap((model) => model.lods);
    for (const lod of lods) lod.triangles = 2;
    files.set(
      file,
      writeGlb({ nodes: lods.map(({ node }) => ({ name: node, primitives: [triangles(2)] })), materials }),
    );
  }
  for (const [, path] of mapText.matchAll(/"(textures\/[^"]+)"/g)) files.set(path!, png(4));
  change(map);
  files.set('map.json', bytesOf(JSON.stringify(map)));
  files.set(
    String(map.terrain.height_file),
    Uint8Array.from(atob(heightUrl.split(',')[1]!), (c) => c.charCodeAt(0)),
  );
  files.set(String(map.terrain.splat_file), png(8));
  return files;
}
const forest = async (files: Files) => (await auditForest(files, { loadLevel })).found;

describe('forest kit', () => {
  it('has nothing to say about a complete kit', async () => {
    const { found, needed, models } = await auditForest(makeKit(), { loadLevel });
    expect(found.errors).toEqual([]);
    expect(found.warnings).toEqual([]);
    expect(needed).toContain('map.json');
    expect(models.find((m) => m.node === 'tree_oak_a_lod0')).toMatchObject({ triangles: 2 });
  });

  it('reports what is missing, empty or half copied', async () => {
    const files = makeKit();
    files.delete('models/tree_oak.glb');
    files.set('textures/ground_dirt_normal.jpg', new Uint8Array());
    files.set('models/rocks.glb.part', new Uint8Array(5));
    const { errors } = await forest(files);
    expect(errors).toEqual([
      expect.stringMatching(/ground_dirt_normal\.jpg: empty file/),
      expect.stringMatching(/rocks\.glb\.part: left over/),
      'forest/models/tree_oak.glb: named by map.json, but missing',
    ]);
  });

  // Slow because the game's loader answers a broken map with its built-in level, and builds it.
  it('refuses a map the game cannot use, in the words of the game', { timeout: 30_000 }, async () => {
    const short = makeKit();
    const [name] = [...short.keys()].filter((path) => path.endsWith('.bin'));
    short.set(name!, short.get(name!)!.slice(0, -2));
    short.delete('models/tree_oak.glb');
    const { errors } = await forest(short);
    expect(errors[0]).toMatch(/height_file: expected 3362 bytes .* got 3360/);
    expect(errors[1]).toBe('forest/models/tree_oak.glb: named by map.json, but missing');
    expect((await forest(new Map())).errors[0]).toMatch(/map\.json: missing/);
  });

  it('finds damaged models and models without the promised node', async () => {
    const files = makeKit((map) => (map.models.rock_a!.lods[0]!.node = 'rock_z'));
    const oak = files.get('models/tree_oak.glb')!;
    files.set('models/tree_oak.glb', oak.slice(0, oak.length - 40));
    const { errors } = await forest(files);
    expect(errors).toHaveLength(2);
    expect(errors[0]).toMatch(/tree_oak\.glb: cut off/);
    expect(errors[1]).toMatch(/no node "rock_z" \(model "rock_a"\)/);
  });

  it('only warns about odd sizes, wrong triangle counts and files nobody asked for', async () => {
    const files = makeKit((map) => (map.models.tree_oak_a!.lods[0]!.triangles = 999));
    files.set('textures/ground_grass_albedo.jpg', png(5, 8));
    files.set('old.png', png(4));
    files.set('MANIFEST.md', bytesOf('# hello'));
    const { errors, warnings } = await forest(files);
    expect(errors).toEqual([]);
    expect(warnings).toEqual([
      expect.stringMatching(/ground_grass_albedo\.jpg is 5 x 8/),
      expect.stringMatching(/1 nodes: tree_oak_a_lod0 999\/2$/),
      'forest/old.png: nothing refers to this file',
    ]);
  });
});

describe('rifle', () => {
  const NODES = ['rifle', 'body', 'magazine', 'bolt', 'charging_handle', 'trigger', 'selector'];
  const EMPTIES = ['muzzle', 'eject', 'aim'];
  const CLIPS = { idle: 4, fire: 0.25, reload: 2.4, draw: 0.6, inspect: 3 };
  const meta = {
    nodes: { root: 'rifle', animated: NODES.slice(1), empties: EMPTIES },
    clips: {
      idle: { duration: 4 },
      fire: { duration: 0.25, events: { shot: 0, eject: 0.03 } },
      reload: { duration: 2.4, events: { mag_out: 0.4, mag_in: 1.4, charge: 1.8, ready: 2.2 } },
      draw: { duration: 0.6 },
      inspect: { duration: 3 },
    },
    viewModel: { position: [0, 0, 0], rotationEulerXYZDeg: [0, 0, 0], fovDeg: 50, near: 0.01 },
    ejectDirection: [1, 0, 0],
    extras: { casing: null, spareMagazine: null, muzzleFlash: null } as Record<string, unknown>,
  };
  const makeRifle = (skip = '', extras: Record<string, unknown> = {}): Files =>
    new Map([
      ['rifle.meta.json', bytesOf(JSON.stringify({ ...meta, extras: { ...meta.extras, ...extras } }))],
      [
        'rifle.glb',
        writeGlb({
          nodes: [
            ...NODES.map((name) => ({ name, primitives: [triangles(3)] })),
            ...EMPTIES.map((name) => ({ name })),
          ].filter(({ name }) => name !== skip),
          materials,
          animations: Object.entries(CLIPS)
            .map(([name, duration]) => ({ name, duration }))
            .filter(({ name }) => name !== skip),
        }),
      ],
    ]);
  const audit = (files: Files) => auditWeapons(files, { parseRifleMeta }).found;

  it('has nothing to say about a complete rifle', () => {
    expect(audit(makeRifle())).toMatchObject({ errors: [], warnings: [] });
  });

  it('misses nodes and clips by name', () => {
    expect(audit(makeRifle('muzzle')).errors).toEqual(['weapons/rifle.glb: no node "muzzle"']);
    expect(audit(makeRifle('reload')).errors).toEqual(['weapons/rifle.glb: no clip "reload"']);
  });

  it('follows extras given as a name or as an object with a file', () => {
    const files = makeRifle('', { casing: 'casing.glb', muzzleFlash: { file: 'muzzle_flash.png', rows: 4 } });
    expect(audit(files).errors).toHaveLength(2);
    files.set('casing.glb', writeGlb({ nodes: [{ name: 'casing', primitives: [triangles(1)] }], materials }));
    files.set('muzzle_flash.png', png(8, 16));
    expect(audit(files)).toMatchObject({ errors: [], warnings: [] });
  });

  it('repeats what the game says about a broken description', () => {
    const files = makeRifle();
    files.set('rifle.meta.json', bytesOf('{"clips": {}}'));
    expect(audit(files).errors[0]).toMatch(/rifle\.meta\.json: .*nodes must be an object/);
  });
});

describe('small parts', () => {
  it('reads sizes from picture headers', () => {
    expect(imageSize(png(6, 3))).toEqual({ type: 'png', width: 6, height: 3 });
    // SOI, an APP0 segment, then a baseline frame header: 0x0140 high, 0x0200 wide.
    const jpeg = [0xff, 0xd8, 0xff, 0xe0, 0, 4, 1, 2, 0xff, 0xc0, 0, 11, 8, 1, 0x40, 2, 0, 1, 1, 0x11, 0];
    expect(imageSize(Uint8Array.from(jpeg))).toEqual({ type: 'jpeg', width: 512, height: 320 });
    expect(imageSize(bytesOf('not a picture'))).toBeNull();
  });

  it('counts triangles and reads clip lengths from the accessors', () => {
    const glb = readGlb(
      writeGlb({
        nodes: [{ name: 'a', primitives: [triangles(3), triangles(4)] }, { name: 'empty' }],
        materials: [{ name: 'wood', png: png(4) }],
        animations: [{ name: 'spin', duration: 1.5 }],
      }),
    );
    expect(Object.fromEntries(glb.nodes)).toEqual({ a: 7, empty: 0 });
    expect(glb.clips.get('spin')).toBe(1.5);
    expect(glb.images).toEqual([{ name: undefined, size: { type: 'png', width: 4, height: 4 } }]);
  });

  it('compares a copy with its source', () => {
    const source: Files = new Map([
      ['a.bin', bytesOf('one')],
      ['b.bin', bytesOf('two')],
      ['c.bin', bytesOf('three')],
      ['notes.md', bytesOf('text')],
      ['sample/x.bin', bytesOf('never copied')],
    ]);
    const copy: Files = new Map([
      ['a.bin', bytesOf('one')],
      ['b.bin', bytesOf('TWO')],
      ['old.bin', bytesOf('old')],
      ['.kit-files', bytesOf('a.bin')],
    ]);
    expect(compareFolders(copy, source)).toEqual({
      equal: 1,
      missing: ['c.bin'],
      stale: ['b.bin'],
      extra: ['old.bin'],
    });
  });

  it('sorts files into kinds and finds what a page loads', () => {
    expect(['a/x.GLB', 'x.jpg', 'x.js.map', 'x.bin'].map(kindOf)).toEqual([
      'models',
      'pictures',
      expect.stringContaining('source maps'),
      'data',
    ]);
    expect(
      pageFiles('<link href="./assets/a.css"><script src="assets/b.js"></script><a href="https://x.y">'),
    ).toEqual(['index.html', 'assets/a.css', 'assets/b.js']);
  });
});
