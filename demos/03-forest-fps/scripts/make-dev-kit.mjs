/**
 * Builds a development copy of the forest kit under out/dev-kit/forest/ from the kit's sample map.
 *
 *   node scripts/make-dev-kit.mjs [--out out/dev-kit/forest] [--textures]
 *
 * The sample map names model files that do not exist. This script writes simple ones that exercise
 * the loader the way the real kit does: several named nodes per file, two materials per tree, cut-out
 * leaves, wind weights in TEXCOORD_1, two levels of detail. Ground textures are left out on purpose
 * (that is a case to test, too); `--textures` adds plain ones, a sky and water ripples that show
 * their orientation: letters N, E, S, W and a grid.
 * The output is the same on every run.
 */
import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { encode } from 'fast-png';
import { writeGlb } from './lib/glb-writer.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SAMPLE = path.resolve(HERE, '../../../shared/forest-kit/sample');

const { values: options } = parseArgs({
  options: {
    out: { type: 'string', default: path.resolve(HERE, '../out/dev-kit/forest') },
    textures: { type: 'boolean', default: false },
  },
});

let seed = 1;
/** mulberry32 */
function random() {
  seed = (seed + 0x6d2b79f5) >>> 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

/** Grows one primitive (one material) of a mesh. */
class Shape {
  constructor(material, height) {
    this.height = height;
    this.data = { position: [], normal: [], uv: [], uv1: [], color: [], index: [], material };
  }
  vertex(p, n, uv, weight, color) {
    const length = Math.hypot(...n) || 1;
    this.data.position.push(...p);
    this.data.normal.push(...n.map((v) => v / length));
    this.data.uv.push(...uv);
    this.data.uv1.push(...weight);
    this.data.color.push(...color);
    return this.data.position.length / 3 - 1;
  }
  quad(a, b, c, d) {
    this.data.index.push(a, b, c, a, c, d);
  }
  bend(y) {
    return Math.min(1, Math.max(0, y / this.height)) ** 1.5;
  }
  /** Tapered vertical tube. */
  tube(r0, r1, y0, y1, sides, color) {
    const ring = (y, r, v) =>
      Array.from({ length: sides + 1 }, (_, k) => {
        const a = (k / sides) * Math.PI * 2;
        const n = [Math.cos(a), 0.1, Math.sin(a)];
        return this.vertex([n[0] * r, y, n[2] * r], n, [k / sides, v], [this.bend(y), 0], color);
      });
    const low = ring(y0, r0, 0);
    const high = ring(y1, r1, 1);
    for (let k = 0; k < sides; k++) this.quad(low[k], high[k], high[k + 1], low[k + 1]);
  }
  /** Ellipsoid from the unit sphere, optionally roughened. */
  ball(center, radius, rings, sides, color, rough = 0) {
    const rows = [];
    for (let j = 0; j <= rings; j++) {
      const t = (j / rings) * Math.PI;
      const row = [];
      for (let k = 0; k <= sides; k++) {
        const a = ((k % sides) / sides) * Math.PI * 2;
        const n = [Math.sin(t) * Math.cos(a), Math.cos(t), Math.sin(t) * Math.sin(a)];
        const bump = 1 + rough * Math.sin(n[0] * 5 + 1) * Math.cos(n[2] * 4 + n[1] * 3);
        const p = n.map((v, i) => center[i] + v * radius[i] * bump);
        row.push(this.vertex(p, n, [k / sides, 1 - j / rings], [this.bend(p[1]), 0], color));
      }
      rows.push(row);
    }
    for (let j = 0; j < rings; j++) {
      for (let k = 0; k < sides; k++) {
        this.quad(rows[j][k], rows[j][k + 1], rows[j + 1][k + 1], rows[j + 1][k]);
      }
    }
  }
  /** Leaf cards scattered over an ellipsoid, normals pointing out of its middle. */
  cards(center, radius, wanted, size, color) {
    const count = Math.round(wanted);
    for (let k = 0; k < count; k++) {
      const y = 1 - (2 * (k + 0.5)) / count;
      const a = k * 2.399963;
      const r = Math.sqrt(1 - y * y);
      const n = [Math.cos(a) * r, y, Math.sin(a) * r];
      const p = n.map((v, i) => center[i] + v * radius[i] * (0.85 + 0.2 * random()));
      const turn = random() * Math.PI * 2;
      const side = [Math.cos(turn), (random() - 0.5) * 0.8, Math.sin(turn)];
      const up = [(random() - 0.5) * 0.8, 1, (random() - 0.5) * 0.8];
      const shade = 0.75 + random() * 0.4;
      const corner = (s, t) =>
        this.vertex(
          p.map((v, i) => v + side[i] * s * size + up[i] * t * size),
          n,
          [s * 0.5 + 0.5, 0.5 - t * 0.5],
          [this.bend(p[1]), 1],
          color.map((c) => Math.min(1, c * shade)),
        );
      this.quad(corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1));
    }
  }
  box([cx, cy, cz], [w, h, d], color) {
    const faces = [
      [1, 0, 0],
      [-1, 0, 0],
      [0, 1, 0],
      [0, -1, 0],
      [0, 0, 1],
      [0, 0, -1],
    ];
    for (const n of faces) {
      const u = n[1] !== 0 ? [1, 0, 0] : [0, 1, 0];
      const v = [n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]];
      const corner = (s, t) =>
        this.vertex(
          [0, 1, 2].map((i) => [cx, cy, cz][i] + ((n[i] + u[i] * s + v[i] * t) * [w, h, d][i]) / 2),
          n,
          [s * 0.5 + 0.5, t * 0.5 + 0.5],
          [0, 0],
          color,
        );
      this.quad(corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1));
    }
  }
}

/** Cut-out leaves (or blades): colour everywhere, alpha only inside the shapes. */
function leafPng(blades) {
  const size = 64;
  const data = new Uint8Array(size * size * 4);
  for (let i = 0; i < size * size; i++) data.set([96, 142, 58, 0], i * 4);
  const put = (x, y, shade) => {
    if (x < 0 || y < 0 || x >= size || y >= size) return;
    data.set([96 * shade, 142 * shade, 58 * shade, 255], (Math.floor(y) * size + Math.floor(x)) * 4);
  };
  for (let k = 0; k < (blades ? 14 : 34); k++) {
    const shade = 0.75 + random() * 0.5;
    if (blades) {
      const foot = 32 + (random() - 0.5) * 34;
      const lean = (random() - 0.5) * 24;
      for (let t = 0; t < 1; t += 0.01) {
        for (let s = -2 * (1 - t); s <= 2 * (1 - t); s += 0.5) {
          put(foot + lean * t * t + s, 63 - t * 58, shade);
        }
      }
    } else {
      const cx = 32 + (random() - 0.5) * 46;
      const cy = 32 + (random() - 0.5) * 46;
      const turn = random() * Math.PI;
      for (let y = -6; y <= 6; y += 0.5) {
        for (let x = -6; x <= 6; x += 0.5) {
          const a = (x * Math.cos(turn) + y * Math.sin(turn)) / 6;
          const b = (y * Math.cos(turn) - x * Math.sin(turn)) / 3;
          if (a * a + b * b < 1) put(cx + x, cy + y, shade);
        }
      }
    }
  }
  return encode({ width: size, height: size, data, channels: 4, depth: 8 });
}

const BARK = [0.16, 0.11, 0.07];
const WHITE = [1, 1, 1];

function tree(name, height, radius, pine) {
  const lod = (suffix, sides, cards, size) => {
    const bark = new Shape('bark_dev', height);
    bark.tube(0.32, 0.12, -0.25, height * 0.8, sides, BARK);
    const leaves = new Shape(pine ? 'needles_dev' : 'leaves_dev', height);
    if (pine) {
      for (let t = 0; t < 5; t++) {
        const r = radius * (1 - t * 0.18);
        const y = height * (0.3 + t * 0.155);
        leaves.cards([0, y, 0], [r, height * 0.07, r], cards / 5, size, [0.55, 0.8, 0.6]);
      }
    } else {
      leaves.cards([0, height * 0.66, 0], [radius, height * 0.33, radius], cards, size, WHITE);
      leaves.cards(
        [0, height * 0.66, 0],
        [radius * 0.6, height * 0.2, radius * 0.6],
        cards / 3,
        size,
        [0.4, 0.45, 0.35],
      );
    }
    return { name: `${name}_${suffix}`, primitives: [bark.data, leaves.data] };
  };
  return [lod('lod0', 10, 360, radius * 0.24), lod('lod1', 5, 70, radius * 0.42)];
}

const leafMaterial = (name, blades = false) => ({
  name,
  png: leafPng(blades),
  alphaCutoff: 0.5,
  doubleSided: true,
});
const barkMaterial = { name: 'bark_dev', roughness: 0.95 };

function models() {
  const files = {};
  files['tree_oak.glb'] = {
    materials: [barkMaterial, leafMaterial('leaves_dev')],
    nodes: tree('tree_oak_a', 11, 4.2, false),
  };
  files['tree_pine.glb'] = {
    materials: [barkMaterial, leafMaterial('needles_dev')],
    nodes: tree('tree_pine_a', 15, 2.4, true),
  };
  const rock = new Shape('rock_dev', 1.6);
  rock.ball([0, 0.55, 0], [1.3, 1.05, 1.15], 14, 22, [0.3, 0.3, 0.27], 0.12);
  files['rocks.glb'] = {
    materials: [{ name: 'rock_dev', roughness: 0.85 }],
    nodes: [{ name: 'rock_a', primitives: [rock.data] }],
  };
  const bush = new Shape('plant_dev', 1.4);
  bush.cards([0, 0.65, 0], [0.75, 0.6, 0.75], 90, 0.24, WHITE);
  const tuft = new Shape('grass_dev', 0.35);
  for (let k = 0; k < 4; k++) {
    const a = (k / 4) * Math.PI;
    const corner = (s, t) =>
      tuft.vertex(
        [Math.cos(a) * s * 0.3, t * 0.35, Math.sin(a) * s * 0.3],
        [0, 1, 0],
        [s * 0.5 + 0.5, 1 - t],
        [t, t * 0.4],
        t > 0 ? WHITE : [0.45, 0.5, 0.4],
      );
    tuft.quad(corner(-1, 0), corner(1, 0), corner(1, 1), corner(-1, 1));
  }
  files['plants.glb'] = {
    materials: [leafMaterial('plant_dev'), leafMaterial('grass_dev', true)],
    nodes: [
      { name: 'bush_a', primitives: [bush.data] },
      { name: 'grass_tuft_a', primitives: [tuft.data] },
    ],
  };
  const bridge = new Shape('wood_dev', 1);
  for (let z = -5.75; z < 6; z += 0.5) {
    bridge.box([0, -0.05 - (z % 1 ? 0.01 : 0), z], [2.4, 0.1, 0.46], [0.24, 0.16, 0.1]);
  }
  for (const x of [-1.15, 1.15]) {
    bridge.box([x, 0.95, 0], [0.12, 0.1, 12], [0.2, 0.13, 0.08]);
    for (let z = -5.5; z <= 5.5; z += 2.75) bridge.box([x, -0.5, z], [0.14, 3, 0.14], [0.17, 0.11, 0.07]);
  }
  files['props.glb'] = {
    materials: [{ name: 'wood_dev', roughness: 0.9 }],
    nodes: [{ name: 'bridge_a', primitives: [bridge.data] }],
  };
  return files;
}

/* Orientation test images (--textures) ------------------------------------------------------- */

const LETTERS = {
  N: ['10001', '11001', '10101', '10011', '10001', '10001', '10001'],
  E: ['11111', '10000', '10000', '11110', '10000', '10000', '11111'],
  S: ['01111', '10000', '10000', '01110', '00001', '00001', '11110'],
  W: ['10001', '10001', '10001', '10101', '10101', '11011', '10001'],
};

function image(width, height, paint) {
  const data = new Uint8Array(width * height * 3);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) data.set(paint(x, y), (y * width + x) * 3);
  }
  const stamp = (letter, cx, cy, scale, color) => {
    LETTERS[letter].forEach((row, j) =>
      [...row].forEach((bit, i) => {
        if (bit === '0') return;
        for (let y = 0; y < scale; y++) {
          for (let x = 0; x < scale; x++) {
            const px = (Math.round(cx + (i - 2.5) * scale + x) + width) % width;
            data.set(color, (Math.round(cy + (j - 3.5) * scale + y) * width + px) * 3);
          }
        }
      }),
    );
  };
  return { stamp, png: () => encode({ width, height, data, channels: 3, depth: 8 }) };
}

function testTextures() {
  const files = {};
  // Schema section 9: image centre = north, east at 3/4 of the width, top = up. Lines every 15 deg.
  const sky = image(1024, 512, (x, y) => {
    const line = x % (1024 / 24) < 1 || y % (512 / 12) < 1;
    return line ? [255, 255, 255] : [70 + (x >> 4), 120, 220 - (y >> 2)];
  });
  sky.stamp('N', 512, 190, 9, [255, 60, 60]);
  sky.stamp('E', 768, 190, 9, [255, 220, 60]);
  sky.stamp('S', 0, 190, 9, [60, 255, 60]);
  sky.stamp('W', 256, 190, 9, [255, 60, 255]);
  files['sky_equirect.png'] = sky.png();
  // Schema section 4.3: image up = north, image right = east.
  const ground = image(256, 256, (x, y) => (x % 64 < 2 || y % 64 < 2 ? [60, 60, 60] : [96, 128, 62]));
  ground.stamp('N', 128, 30, 5, [230, 60, 60]);
  ground.stamp('E', 226, 128, 5, [230, 200, 60]);
  files['ground_test_albedo.png'] = ground.png();
  // Round bumps: with sun from the south-east their south-east sides must be the bright ones.
  files['ground_test_normal.png'] = image(256, 256, (x, y) => {
    const u = ((x % 64) - 31.5) / 26;
    const v = (31.5 - (y % 64)) / 26;
    const d = u * u + v * v;
    if (d >= 1) return [128, 128, 255];
    return [128 + u * 90, 128 + v * 90, 128 + 127 * Math.sqrt(1 - d / 2)];
  }).png();
  return files;
}

async function main() {
  const out = path.resolve(options.out);
  await mkdir(path.join(out, 'models'), { recursive: true });
  for (const file of ['terrain_height.sample.bin', 'terrain_splat.sample.png']) {
    await copyFile(path.join(SAMPLE, file), path.join(out, file));
  }
  let map = await readFile(path.join(SAMPLE, 'map.sample.json'), 'utf8');
  for (const [name, scene] of Object.entries(models())) {
    const bytes = writeGlb(scene);
    await writeFile(path.join(out, 'models', name), bytes);
    const triangles = scene.nodes.map(
      (n) => `${n.name} ${n.primitives.reduce((sum, p) => sum + p.index.length / 3, 0)}`,
    );
    console.log(`models/${name}  ${(bytes.length / 1024).toFixed(0)} KB  triangles: ${triangles.join(', ')}`);
  }
  if (options.textures) {
    await mkdir(path.join(out, 'textures'), { recursive: true });
    for (const [name, bytes] of Object.entries(testTextures())) {
      await writeFile(path.join(out, 'textures', name), bytes);
    }
    const json = JSON.parse(map);
    json.environment.sky.texture = 'textures/sky_equirect.png';
    json.terrain.layers.grass.albedo = 'textures/ground_test_albedo.png';
    json.terrain.layers.grass.normal = 'textures/ground_test_normal.png';
    map = JSON.stringify(json, null, 1);
    console.log('textures/  orientation test images for sky and grass');
  }
  await writeFile(path.join(out, 'map.json'), map);
  console.log(`development kit written to ${out}`);
}

await main();
