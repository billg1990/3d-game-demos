// Drives EZ-Tree (https://github.com/dgreenheck/ez-tree, MIT) without a browser and writes plain GLB files.
//
//   cd <scratch dir>      npm i --ignore-scripts three@0.188.0 esbuild@0.25.12      (<DL> = folder filled by fetch.py)
//   npx esbuild <DL>/ez-tree/src/lib/index.js --bundle --format=esm --platform=node --external:three --outfile=ez-tree.mjs
//   node <repo>/tools/forest-kit/alternatives/try_ez_tree.mjs --lib ./ez-tree.mjs \
//        --textures <DL>/ez-tree/src/app/public/textures --out ./gen --preset "Oak Medium" --height 11 [--seed 7]
//        [--set leaves.count=12 --set branch.children.0=9 ...] [--name oak_a] [--scan 12]
//
// The published npm package 1.1.0 is NOT usable in Node: it loads its textures at import time and stops with "document is not
// defined". The library in the git repository (same version number, newer code) no longer touches the page, hence the bundle.
// Three.js' own GLTFExporter needs a canvas for textures, so the GLB is written here by hand (about 60 lines). That also
// lets us follow the kit's rules directly: metres, named nodes at the origin, alphaMode MASK, original JPEG/PNG bytes
// embedded once, no extensions, wind weights in TEXCOORD_1 (computed here, EZ-Tree has none in its geometry).
// --scan N prints triangles, height and crown width for seeds 0..N-1 and writes nothing.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const args = { set: [] };
for (let i = 2; i < process.argv.length; i += 2) {
  const key = process.argv[i].replace(/^--/, '');
  if (key === 'set') args.set.push(process.argv[i + 1]);
  else args[key] = process.argv[i + 1];
}
const { Tree } = await import(pathToFileURL(resolve(args.lib ?? 'ez-tree.mjs')));

// Detail settings of EZ-Tree's own level-of-detail mesher. LOD1 is far below its default, to come near our 700 triangles.
const LODS = [{}, { sectionStride: 4, segmentFactor: 0.5, leafStride: Number(args.stride1 ?? 6), leafScale: Number(args.scale1 ?? 2.3), billboard: 'single' }];

function build(seed) {
  const tree = new Tree();
  tree.loadPreset(args.preset);
  if (seed !== undefined) tree.options.seed = Number(seed);
  for (const s of args.set) {
    const [path, value] = s.split('=');
    const keys = path.split('.');
    let o = tree.options;
    for (const k of keys.slice(0, -1)) o = o[k];
    if (!(keys.at(-1) in o)) throw new Error(`no such option: ${path}`);
    o[keys.at(-1)] = isNaN(Number(value)) ? value : Number(value);
  }
  tree.generate();
  return tree;
}

function measure(geometries) {
  let top = 0, wide = 0, tris = 0;
  for (const g of geometries) {
    const p = g.attributes.position.array;
    for (let i = 0; i < p.length; i += 3) {
      top = Math.max(top, p[i + 1]);
      wide = Math.max(wide, Math.hypot(p[i], p[i + 2]));
    }
    tris += g.index.count / 3;
  }
  return { top, wide, tris };
}

if (args.scan) {
  for (let s = 0; s < Number(args.scan); s++) {
    const t0 = performance.now();
    const g = build(s).createGeometry({});
    const m = measure([g.branches, g.leaves]);
    console.log(`${args.preset} seed ${s}: wood ${g.branches.index.count / 3} + leaves ${g.leaves.index.count / 3} tris, ` +
      `height ${m.top.toFixed(1)}, crown radius ${m.wide.toFixed(1)} units, ${(performance.now() - t0).toFixed(0)} ms`);
  }
  process.exit(0);
}

const tree = build(args.seed);
const o = tree.options;
const name = args.name ?? args.preset.toLowerCase().replaceAll(' ', '_');
const full = tree.createGeometry({});
const size = measure([full.branches, full.leaves]);
const k = Number(args.height) / size.top;

// ---------------------------------------------------------------------------------------------------------- GLB writer
const chunks = [];
let length = 0;
const js = { asset: { version: '2.0', generator: 'try_ez_tree.mjs' }, scene: 0, scenes: [{ nodes: [] }], nodes: [], meshes: [],
  materials: [], textures: [], images: [], samplers: [{ wrapS: 10497, wrapT: 10497, magFilter: 9729, minFilter: 9987 }],
  accessors: [], bufferViews: [], buffers: [] };
function view(bytes, target) {
  const pad = (4 - (length % 4)) % 4;
  if (pad) { chunks.push(Buffer.alloc(pad)); length += pad; }
  const b = Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  js.bufferViews.push({ buffer: 0, byteOffset: length, byteLength: b.length, ...(target ? { target } : {}) });
  chunks.push(b);
  length += b.length;
  return js.bufferViews.length - 1;
}
function accessor(array, type, target, bounds) {
  const width = { SCALAR: 1, VEC2: 2, VEC3: 3 }[type];
  const a = { bufferView: view(array, target), componentType: array instanceof Uint32Array ? 5125 : 5126, count: array.length / width, type };
  if (bounds) {
    a.min = [Infinity, Infinity, Infinity]; a.max = [-Infinity, -Infinity, -Infinity];
    array.forEach((v, i) => { a.min[i % 3] = Math.min(a.min[i % 3], v); a.max[i % 3] = Math.max(a.max[i % 3], v); });
  }
  js.accessors.push(a);
  return js.accessors.length - 1;
}
function texture(file, mimeType) {
  js.images.push({ bufferView: view(readFileSync(file)), mimeType, name: file.split('/').at(-1) });
  js.textures.push({ source: js.images.length - 1, sampler: 0 });
  return { index: js.textures.length - 1 };
}
const tint = (hex) => [16, 8, 0].map((s) => ((hex >> s) & 255) / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));

const bark = join(args.textures, 'bark', `${o.bark.type}_1K-JPG`, `${o.bark.type}_1K-JPG_`);
js.materials.push(
  { name: `bark_${name}`, normalTexture: texture(`${bark}NormalGL.jpg`, 'image/jpeg'),
    pbrMetallicRoughness: { baseColorTexture: texture(`${bark}Color.jpg`, 'image/jpeg'), baseColorFactor: [...tint(o.bark.tint), 1], metallicFactor: 0, roughnessFactor: 0.95 } },
  { name: `foliage_${name}`, alphaMode: 'MASK', alphaCutoff: 0.5, doubleSided: true,
    pbrMetallicRoughness: { baseColorTexture: texture(args.leaf ?? join(args.textures, 'leaves', `${o.leaves.type}.png`), 'image/png'), baseColorFactor: [...tint(o.leaves.tint), 1], metallicFactor: 0, roughnessFactor: 0.9 } });

const crown = { y: size.top * 0.62 };                     // centre for the "puffy" leaf normals (EZ-Tree does this in its shader)
const report = [];
LODS.forEach((detail, lod) => {
  const g = lod ? tree.createGeometry(detail) : full;
  const primitives = [g.branches, g.leaves].map((geometry, part) => {
    const n = geometry.attributes.position.count;
    const pos = Float32Array.from(geometry.attributes.position.array, (v) => v * k);
    const normal = Float32Array.from(geometry.attributes.normal.array);
    const uv = Float32Array.from(geometry.attributes.uv.array);
    const wind = new Float32Array(n * 2);
    for (let i = 0; i < n; i++) {
      const [x, y, z] = geometry.attributes.position.array.subarray(i * 3, i * 3 + 3);
      if (part) {                                          // same mix as EZ-Tree's leaf shader idea: away from the crown centre
        const d = [x, (y - crown.y) * 0.8 + size.top * 0.1, z], l = Math.hypot(...d) || 1;
        for (let c = 0; c < 3; c++) normal[i * 3 + c] = d[c] / l;
      } else uv[i * 2 + 1] /= o.bark.textureScale.y;
      const leafV = uv[i * 2 + 1];
      uv[i * 2 + 1] = 1 - leafV;                           // Three.js loads textures bottom-up, glTF is top-down
      const l = Math.hypot(...normal.subarray(i * 3, i * 3 + 3)) || 1;
      for (let c = 0; c < 3; c++) normal[i * 3 + c] /= l;
      wind[i * 2] = Math.min(1, Math.max(0, y / size.top)) ** 2;
      wind[i * 2 + 1] = part ? Math.min(1, Math.max(0, leafV)) : 0;
    }
    const index = Uint32Array.from(geometry.index.array);
    return { material: part, indices: accessor(index, 'SCALAR', 34963), attributes: { POSITION: accessor(pos, 'VEC3', 34962, true),
      NORMAL: accessor(normal, 'VEC3', 34962), TEXCOORD_0: accessor(uv, 'VEC2', 34962), TEXCOORD_1: accessor(wind, 'VEC2', 34962) } };
  });
  const node = `tree_${name}_lod${lod}`;
  js.meshes.push({ name: node, primitives });
  js.nodes.push({ name: node, mesh: lod });
  report.push(`${node}: wood ${g.branches.index.count / 3} + leaves ${g.leaves.index.count / 3} tris`);
});

mkdirSync(args.out, { recursive: true });
const nodes = js.nodes;
function write(file, keep) {
  js.nodes = keep.map((i) => nodes[i]);              // importers load unreferenced nodes too, so leave them out
  js.scenes[0].nodes = keep.map((_, i) => i);
  js.buffers = [{ byteLength: length }];
  const body = Buffer.concat(chunks), bin = Buffer.concat([body, Buffer.alloc((4 - (body.length % 4)) % 4)]);
  let text = Buffer.from(JSON.stringify(js));
  text = Buffer.concat([text, Buffer.alloc((4 - (text.length % 4)) % 4, ' ')]);
  const head = Buffer.alloc(20), mid = Buffer.alloc(8);
  head.write('glTF'); head.writeUInt32LE(2, 4); head.writeUInt32LE(28 + text.length + bin.length, 8);
  head.writeUInt32LE(text.length, 12); head.write('JSON', 16);
  mid.writeUInt32LE(bin.length, 0); mid.write('BIN\0', 4);
  writeFileSync(file, Buffer.concat([head, text, mid, bin]));
}
const file = join(args.out, `${name}.glb`);
write(file, [0, 1]);
// one file per LOD as well, because render_sheet.py draws whole files
write(join(args.out, `${name}_lod0.glb`), [0]);
write(join(args.out, `${name}_lod1.glb`), [1]);
console.log(`${file}: scale ${k.toFixed(4)} m/unit, height ${args.height} m, crown radius ${(size.wide * k).toFixed(1)} m\n  ${report.join('\n  ')}`);
