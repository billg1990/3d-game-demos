/**
 * The checks of `scripts/asset-audit.mjs`. They work on files in memory (a Map from path to bytes), so they are
 * unit-tested with small made-up files (src/level/assetAudit.test.ts).
 *
 * What the map and the rifle's description must look like is NOT repeated here: the caller passes the
 * game's own readers (`loadLevel`, `parseRifleMeta`), and their complaints become findings.
 */
/* global TextDecoder */
import { createHash } from 'node:crypto';

/** Budgets in megabytes (10^6 bytes, as in the kit's own tools). Above them is a warning. */
export const BUDGET_MB = { forest: 15, weapons: 6, dist: 25 };

const FOREST = 'forest/';
/** Kept beside the files the game reads; no reference is expected. */
const DOCUMENTS = /(^|\/)(\.kit-files|\.gitkeep|LICEN[CS]E[^/]*|textures\.json|[^/]+\.(md|txt))$/i;
/** Not copied into the game by `tools/forest-kit/sync_kit.py`. */
const NOT_COPIED = /^sample\//;
const FORBIDDEN_EXTENSIONS = /draco|meshopt|quantization|basisu/i;
const RIFLE_NODES = ['body', 'magazine', 'bolt', 'charging_handle', 'trigger', 'selector'];
const RIFLE_EMPTIES = ['muzzle', 'eject', 'aim'];
const RIFLE_CLIPS = ['idle', 'fire', 'reload', 'draw', 'inspect'];

/** Collects what is wrong. An error means the game would show a stand-in or break; a warning is worth a look. */
export class Findings {
  errors = [];
  warnings = [];
  error(text) {
    if (!this.errors.includes(text)) this.errors.push(text);
  }
  warn(text) {
    if (!this.warnings.includes(text)) this.warnings.push(text);
  }
}

/* ---- Reading files ------------------------------------------------------------------------------ */

const view = (bytes) => new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
const latin = (bytes, from, to) => String.fromCharCode(...bytes.subarray(from, to));

/** Width and height from the header of a PNG or JPEG file; null for anything else. */
export function imageSize(bytes) {
  if (bytes.length > 24 && bytes[0] === 0x89 && latin(bytes, 1, 4) === 'PNG') {
    return { type: 'png', width: view(bytes).getUint32(16), height: view(bytes).getUint32(20) };
  }
  if (bytes[0] !== 0xff || bytes[1] !== 0xd8) return null;
  for (let at = 2; at + 9 < bytes.length;) {
    if (bytes[at] !== 0xff) return null;
    const marker = bytes[at + 1];
    if (marker === 0xff) {
      at += 1; // fill byte
      continue;
    }
    const startOfFrame = marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker);
    if (startOfFrame) {
      return { type: 'jpeg', height: view(bytes).getUint16(at + 5), width: view(bytes).getUint16(at + 7) };
    }
    at += 2 + view(bytes).getUint16(at + 2);
  }
  return null;
}

const powerOfTwo = (n) => n > 0 && (n & (n - 1)) === 0;

/**
 * Reads the parts of a .glb the audit needs. Throws with a readable reason when the file is damaged.
 * Triangles are counted from the accessors, not taken from anybody's word.
 */
export function readGlb(bytes) {
  if (bytes.length < 20 || latin(bytes, 0, 4) !== 'glTF') throw new Error('not a binary glTF file');
  const data = view(bytes);
  if (data.getUint32(4, true) !== 2) throw new Error(`glTF version ${data.getUint32(4, true)}, expected 2`);
  const declared = data.getUint32(8, true);
  if (declared !== bytes.length) throw new Error(`cut off: ${bytes.length} of ${declared} bytes`);
  let json = null;
  let binary = null;
  for (let at = 12; at + 8 <= bytes.length;) {
    const length = data.getUint32(at, true);
    const type = data.getUint32(at + 4, true);
    if (at + 8 + length > bytes.length) throw new Error('a chunk is longer than the file');
    const body = bytes.subarray(at + 8, at + 8 + length);
    if (type === 0x4e4f534a) json = JSON.parse(new TextDecoder().decode(body));
    else if (type === 0x004e4942) binary = body;
    at += 8 + length;
  }
  if (!json) throw new Error('no JSON chunk');
  const list = (name) => (Array.isArray(json[name]) ? json[name] : []);
  const views = list('bufferViews');
  for (const [i, v] of views.entries()) {
    if ((v.byteOffset ?? 0) + v.byteLength > (binary?.length ?? 0)) {
      throw new Error(`bufferView ${i} points past the end of the data`);
    }
  }
  const accessors = list('accessors');
  const trianglesOf = (mesh) =>
    (list('meshes')[mesh]?.primitives ?? []).reduce((sum, primitive) => {
      if ((primitive.mode ?? 4) !== 4) return sum;
      const count = accessors[primitive.indices ?? primitive.attributes?.POSITION]?.count ?? 0;
      return sum + Math.floor(count / 3);
    }, 0);
  const nodes = list('nodes');
  /** A node with everything below it. */
  const total = (index, seen = new Set()) => {
    if (seen.has(index) || !nodes[index]) return 0;
    seen.add(index);
    const own = nodes[index].mesh === undefined ? 0 : trianglesOf(nodes[index].mesh);
    return (nodes[index].children ?? []).reduce((sum, child) => sum + total(child, seen), own);
  };
  return {
    /** Name -> triangles of the node and its children. */
    nodes: new Map(nodes.flatMap((node, i) => (node.name ? [[node.name, total(i)]] : []))),
    triangles: nodes.reduce((sum, n) => sum + (n.mesh === undefined ? 0 : trianglesOf(n.mesh)), 0),
    materials: list('materials').map((material) => material.name ?? 'unnamed'),
    clips: new Map(
      list('animations').map((clip) => [
        clip.name ?? 'unnamed',
        Math.max(0, ...(clip.samplers ?? []).map((s) => accessors[s.input]?.max?.[0] ?? 0)),
      ]),
    ),
    images: list('images').map((image) => {
      if (image.bufferView === undefined) return { name: image.uri?.slice(0, 40), external: true };
      const v = views[image.bufferView];
      const from = v?.byteOffset ?? 0;
      return { name: image.name, size: v && imageSize(binary.subarray(from, from + v.byteLength)) };
    }),
    extensions: list('extensionsUsed'),
  };
}

function auditGlb(path, bytes, found, models) {
  let glb;
  try {
    glb = readGlb(bytes);
  } catch (error) {
    found.error(`${path}: ${error.message}`);
    return null;
  }
  for (const name of glb.extensions) {
    if (FORBIDDEN_EXTENSIONS.test(name)) found.error(`${path}: uses ${name}, which the game cannot read`);
  }
  for (const [i, image] of glb.images.entries()) {
    const label = `${path}: picture ${image.name ?? i}`;
    if (image.external) found.error(`${label} is not embedded`);
    else if (!image.size) found.error(`${label} is neither PNG nor JPEG`);
    else checkPowerOfTwo(label, image.size, found);
  }
  models.push({ file: path, node: '(whole file)', triangles: glb.triangles });
  return glb;
}

function checkPowerOfTwo(label, { width, height }, found) {
  if (powerOfTwo(width) && powerOfTwo(height)) return;
  found.warn(`${label} is ${width} x ${height}; sizes should be powers of two (1024, 2048, ...)`);
}

/** Problems of files as files: empty ones and what an interrupted copy leaves behind. */
function auditFolder(files, prefix, found) {
  for (const [path, bytes] of files) {
    if (path.endsWith('.part')) found.error(`${prefix}${path}: left over from an interrupted copy`);
    else if (bytes.length === 0 && !path.endsWith('.gitkeep')) found.error(`${prefix}${path}: empty file`);
  }
}

function warnUnreferenced(files, used, prefix, found) {
  for (const path of files.keys()) {
    if (used.has(path) || DOCUMENTS.test(path) || NOT_COPIED.test(path) || path.endsWith('.part')) continue;
    found.warn(`${prefix}${path}: nothing refers to this file`);
  }
}

/* ---- Forest ------------------------------------------------------------------------------------- */

/** Every string in the map that names a file, also in fields the game does not know yet. */
function namedFiles(value, out = new Set()) {
  if (typeof value === 'string') {
    if (/^[\w./-]+\.(bin|png|jpe?g|webp|glb|gltf|json|hdr|exr)$/i.test(value)) out.add(value);
  } else if (typeof value === 'object' && value !== null) {
    for (const child of Object.values(value)) namedFiles(child, out);
  }
  return out;
}

/** What can still be said when the game refuses the map: which of the files it names are missing or damaged. */
function checkNamedOnly(files, found, needed, models) {
  let map;
  try {
    map = JSON.parse(new TextDecoder().decode(files.get('map.json')));
  } catch {
    return;
  }
  for (const path of namedFiles(map)) {
    needed.add(path);
    const bytes = files.get(path);
    if (!bytes) found.error(`forest/${path}: named by map.json, but missing`);
    else if (path.endsWith('.glb') && bytes.length) auditGlb(`forest/${path}`, bytes, found, models);
  }
}

/**
 * @param {Map<string, Uint8Array>} files paths relative to the kit folder
 * @param {{ loadLevel: Function }} game the game's own loader (src/level/index.ts)
 */
export async function auditForest(files, { loadLevel }) {
  const found = new Findings();
  const used = new Set(['map.json']);
  const needed = new Set(['map.json']);
  const models = [];
  const result = () => ({ found, needed, models });
  auditFolder(files, FOREST, found);
  if (!files.has('map.json')) {
    found.error('forest/map.json: missing; the game shows its built-in level');
    return result();
  }

  const local = (url) => (url.startsWith(FOREST) ? url.slice(FOREST.length) : url);
  const get = async (url) => {
    const bytes = files.get(local(url));
    if (!bytes) throw new Error('the file is missing');
    return bytes;
  };
  // The game's loader, reading from memory: it checks every field and the size of the height grid.
  const { level, warnings } = await loadLevel({
    exists: async (url) => files.has(local(url)),
    bytes: get,
    json: async (url) => JSON.parse(new TextDecoder().decode(await get(url))),
  });
  if (level.source !== 'kit') {
    for (const text of warnings) found.error(text);
    checkNamedOnly(files, found, needed, models);
    return result();
  }
  for (const text of warnings) found.warn(`game: ${text}`);

  const map = JSON.parse(new TextDecoder().decode(files.get('map.json')));
  const { terrain, water, sky } = level;
  const pictures = [terrain.tintUrl, map.terrain.splat_file];
  for (const layer of [terrain.baseLayer, ...terrain.channelLayers]) {
    pictures.push(layer.albedoUrl, layer.normalUrl);
  }
  pictures.push(water?.normalMapUrl);
  const need = (url) => needed.add(local(url));
  for (const url of [map.terrain.height_file, ...pictures, sky.textureUrl, water?.surfaceMesh?.url]) {
    if (url) need(url);
  }
  for (const def of Object.values(level.models)) if (def.url) need(def.url);
  for (const path of needed) {
    used.add(path);
    if (!files.has(path)) found.error(`forest/${path}: named by map.json, but missing`);
  }
  for (const path of namedFiles(map)) {
    used.add(path);
    if (!files.has(path) && !needed.has(path)) {
      found.warn(`forest/${path}: named by map.json, but missing (the game does not need it)`);
    }
  }

  // Pictures the game repeats or mipmaps. The sky is neither.
  for (const url of [
    ...new Set(pictures.filter(Boolean).map(local)),
    sky.textureUrl && local(sky.textureUrl),
  ]) {
    const bytes = url && files.get(url);
    if (!bytes?.length) continue;
    const size = imageSize(bytes);
    if (!size) found.error(`forest/${url}: neither PNG nor JPEG`);
    else if (url !== (sky.textureUrl && local(sky.textureUrl))) checkPowerOfTwo(`forest/${url}`, size, found);
  }

  const read = new Map();
  for (const path of needed) {
    if (path.endsWith('.glb') && files.get(path)?.length) {
      read.set(path, auditGlb(`forest/${path}`, files.get(path), found, models));
    }
  }
  const drifted = [];
  const checkNode = (path, node, owner) => {
    const glb = read.get(path);
    if (!glb) return null; // reported already
    const triangles = glb.nodes.get(node);
    if (triangles === undefined) found.error(`forest/${path}: no node "${node}" (${owner})`);
    else if (triangles === 0) found.error(`forest/${path}: node "${node}" has no triangles (${owner})`);
    return triangles ?? null;
  };
  const instances = new Map();
  for (const { model, count } of level.instances) instances.set(model, (instances.get(model) ?? 0) + count);
  for (const def of Object.values(level.models)) {
    if (!def.url) {
      found.warn(`map.json: model "${def.id}" has no file`);
      continue;
    }
    for (const lod of def.lods) {
      const triangles = checkNode(local(def.url), lod.node, `model "${def.id}"`);
      if (triangles === null) continue;
      models.push({
        file: `forest/${local(def.url)}`,
        node: lod.node,
        triangles,
        instances: instances.get(def.id) ?? 0,
      });
      if (lod.triangles && lod.triangles !== triangles)
        drifted.push(`${lod.node} ${lod.triangles}/${triangles}`);
    }
  }
  if (water?.surfaceMesh) checkNode(local(water.surfaceMesh.url), water.surfaceMesh.node, 'the water');
  if (drifted.length) {
    found.warn(
      `map.json states other triangle counts than the models have (stated/real), ${drifted.length} nodes: ` +
        `${drifted.slice(0, 4).join(', ')}${drifted.length > 4 ? ', ...' : ''}`,
    );
  }
  warnUnreferenced(files, used, FOREST, found);
  return result();
}

/* ---- Rifle -------------------------------------------------------------------------------------- */

/**
 * @param {Map<string, Uint8Array>} files paths relative to the weapons folder
 * @param {{ parseRifleMeta: Function }} game the game's own reader (src/weapon/manifest.ts)
 */
export function auditWeapons(files, { parseRifleMeta }) {
  const found = new Findings();
  const needed = new Set(['rifle.meta.json', 'rifle.glb']);
  const models = [];
  const result = () => ({ found, needed, models });
  auditFolder(files, 'weapons/', found);
  for (const path of needed) if (!files.has(path)) found.error(`weapons/${path}: missing`);

  let meta = null;
  const text = files.get('rifle.meta.json');
  if (text?.length) {
    try {
      meta = JSON.parse(new TextDecoder().decode(text));
      parseRifleMeta(meta);
    } catch (error) {
      found.error(`weapons/${error.message}`);
      if (typeof meta !== 'object') meta = null;
    }
  }
  for (const [name, entry] of Object.entries(meta?.extras ?? {})) {
    const file = typeof entry === 'object' && entry !== null ? (entry.file ?? entry.url) : entry;
    if (typeof file !== 'string' || file === '') {
      if (entry !== null) found.error(`weapons/rifle.meta.json: extras.${name} names no file`);
      continue;
    }
    needed.add(file);
    const bytes = files.get(file);
    if (!bytes) found.error(`weapons/${file}: named by extras.${name}, but missing`);
    else if (bytes.length === 0) continue;
    else if (file.endsWith('.glb')) auditGlb(`weapons/${file}`, bytes, found, models);
    else if (/\.(png|jpe?g)$/i.test(file)) {
      const size = imageSize(bytes);
      if (!size) found.error(`weapons/${file}: neither PNG nor JPEG`);
      else checkPowerOfTwo(`weapons/${file}`, size, found);
    }
  }

  const bytes = files.get('rifle.glb');
  const glb = bytes?.length ? auditGlb('weapons/rifle.glb', bytes, found, models) : null;
  if (glb) {
    const listed = (list) => (Array.isArray(list) ? list.filter((name) => typeof name === 'string') : []);
    const root = meta?.nodes?.root ?? 'rifle';
    const wanted = new Set([root, ...RIFLE_NODES, ...RIFLE_EMPTIES]);
    for (const name of [...listed(meta?.nodes?.animated), ...listed(meta?.nodes?.empties)]) wanted.add(name);
    for (const name of wanted) {
      if (!glb.nodes.has(name)) found.error(`weapons/rifle.glb: no node "${name}"`);
    }
    for (const name of new Set([...RIFLE_CLIPS, ...Object.keys(meta?.clips ?? {})])) {
      const length = glb.clips.get(name);
      const stated = meta?.clips?.[name]?.duration;
      if (length === undefined) found.error(`weapons/rifle.glb: no clip "${name}"`);
      else if (stated === undefined)
        found.error(`weapons/rifle.meta.json: says nothing about clip "${name}"`);
      else if (Math.abs(length - stated) > 0.05) {
        found.warn(`weapons: clip "${name}" lasts ${length.toFixed(2)} s, rifle.meta.json says ${stated} s`);
      }
    }
  }
  if (meta?.placeholder === true)
    found.warn('weapons: this is still the grey-box rifle ("placeholder": true)');
  warnUnreferenced(files, needed, 'weapons/', found);
  return result();
}

/* ---- Copies and sizes --------------------------------------------------------------------------- */

const digest = (bytes) => createHash('sha256').update(bytes).digest('hex');

/** Is `copy` what `source` is now? Documents may be missing; everything else must be there and be equal. */
export function compareFolders(copy, source) {
  const missing = [];
  const stale = [];
  const extra = [];
  let equal = 0;
  for (const [path, bytes] of source) {
    if (NOT_COPIED.test(path)) continue;
    const other = copy.get(path);
    if (!other) {
      if (!DOCUMENTS.test(path)) missing.push(path);
    } else if (other.length === bytes.length && digest(other) === digest(bytes)) equal += 1;
    else stale.push(path);
  }
  for (const path of copy.keys()) {
    if (!source.has(path) && !path.endsWith('.part') && path !== '.kit-files') extra.push(path);
  }
  return { equal, missing, stale, extra };
}

export function kindOf(path) {
  const ending = path.toLowerCase().split('.').pop();
  if (ending === 'glb') return 'models';
  if (['png', 'jpg', 'jpeg', 'webp'].includes(ending)) return 'pictures';
  if (['js', 'mjs', 'css', 'html'].includes(ending)) return 'program';
  if (ending === 'map') return 'source maps (only read by developer tools)';
  if (['bin', 'json'].includes(ending)) return 'data';
  return 'other';
}

/** Files of the page itself: index.html and what its tags load. */
export function pageFiles(html) {
  const out = ['index.html'];
  for (const [, url] of html.matchAll(/(?:src|href)\s*=\s*["']([^"'#?]+)/g)) {
    if (!/^(?:[a-z]+:|\/\/|data:)/i.test(url)) out.push(url.replace(/^\.?\//, ''));
  }
  return out;
}
