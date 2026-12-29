/**
 * Writes minimal binary glTF 2.0 files (.glb): static meshes with several named nodes, one primitive
 * per material, embedded PNG textures. Nodes without primitives and one-channel animation clips exist for
 * the tests of `asset-audit.mjs`. Only what those two need. No dependencies.
 */

const FLOAT = 5126;
const UNSIGNED_INT = 5125;
const ARRAY_BUFFER = 34962;
const ELEMENT_ARRAY_BUFFER = 34963;

/** Attribute name in a primitive -> [glTF semantic, components]. */
const ATTRIBUTES = {
  position: ['POSITION', 3],
  normal: ['NORMAL', 3],
  uv: ['TEXCOORD_0', 2],
  uv1: ['TEXCOORD_1', 2],
  color: ['COLOR_0', 3],
};

/**
 * @typedef {{ position: number[], normal: number[], uv?: number[], uv1?: number[], color?: number[],
 *             index: number[], material: string }} Primitive
 * @typedef {{ name: string, color?: number[], roughness?: number, png?: Uint8Array,
 *             alphaCutoff?: number, doubleSided?: boolean }} MaterialSpec
 * @param {{ nodes: Array<{ name: string, primitives?: Primitive[] }>, materials: MaterialSpec[],
 *           animations?: Array<{ name: string, duration: number }> }} scene  A clip turns the first node.
 * @returns {Uint8Array}
 */
export function writeGlb({ nodes, materials, animations = [] }) {
  const chunks = [];
  let byteLength = 0;
  const json = {
    asset: { version: '2.0', generator: 'forest-fps glb-writer' },
    scene: 0,
    scenes: [{ nodes: nodes.map((_, i) => i) }],
    nodes: [],
    meshes: [],
    materials: [],
    accessors: [],
    bufferViews: [],
    buffers: [],
  };

  /** Appends bytes on a 4-byte boundary and returns the buffer view's index. */
  function addView(bytes, target) {
    const padding = (4 - (byteLength % 4)) % 4;
    if (padding) chunks.push(new Uint8Array(padding));
    byteLength += padding;
    json.bufferViews.push({
      buffer: 0,
      byteOffset: byteLength,
      byteLength: bytes.byteLength,
      ...(target ? { target } : {}),
    });
    chunks.push(bytes);
    byteLength += bytes.byteLength;
    return json.bufferViews.length - 1;
  }

  const bytesOf = (typed) => new Uint8Array(typed.buffer, typed.byteOffset, typed.byteLength);

  function addAttribute(values, components, withBounds) {
    const data = new Float32Array(values);
    const accessor = {
      bufferView: addView(bytesOf(data), ARRAY_BUFFER),
      componentType: FLOAT,
      count: data.length / components,
      type: components === 3 ? 'VEC3' : 'VEC2',
    };
    if (withBounds) {
      accessor.min = Array(components).fill(Infinity);
      accessor.max = Array(components).fill(-Infinity);
      data.forEach((v, i) => {
        const c = i % components;
        accessor.min[c] = Math.min(accessor.min[c], v);
        accessor.max[c] = Math.max(accessor.max[c], v);
      });
    }
    json.accessors.push(accessor);
    return json.accessors.length - 1;
  }

  for (const material of materials) {
    const pbr = {
      baseColorFactor: [...(material.color ?? [1, 1, 1]), 1],
      metallicFactor: 0,
      roughnessFactor: material.roughness ?? 0.9,
    };
    if (material.png) {
      json.images ??= [];
      json.textures ??= [];
      json.samplers ??= [{ magFilter: 9729, minFilter: 9987, wrapS: 33071, wrapT: 33071 }];
      json.images.push({ bufferView: addView(material.png), mimeType: 'image/png' });
      json.textures.push({ source: json.images.length - 1, sampler: 0 });
      pbr.baseColorTexture = { index: json.textures.length - 1 };
    }
    json.materials.push({
      name: material.name,
      pbrMetallicRoughness: pbr,
      ...(material.alphaCutoff ? { alphaMode: 'MASK', alphaCutoff: material.alphaCutoff } : {}),
      ...(material.doubleSided ? { doubleSided: true } : {}),
    });
  }

  for (const { name, primitives } of nodes) {
    if (!primitives) {
      json.nodes.push({ name });
      continue;
    }
    json.nodes.push({ name, mesh: json.meshes.length });
    json.meshes.push({
      name,
      primitives: primitives.map((primitive) => {
        const attributes = {};
        for (const [key, [semantic, components]] of Object.entries(ATTRIBUTES)) {
          if (primitive[key]) {
            attributes[semantic] = addAttribute(primitive[key], components, key === 'position');
          }
        }
        const index = new Uint32Array(primitive.index);
        json.accessors.push({
          bufferView: addView(bytesOf(index), ELEMENT_ARRAY_BUFFER),
          componentType: UNSIGNED_INT,
          count: index.length,
          type: 'SCALAR',
        });
        const material = materials.findIndex((m) => m.name === primitive.material);
        if (material < 0) throw new Error(`${name}: no material "${primitive.material}"`);
        return { attributes, indices: json.accessors.length - 1, material };
      }),
    });
  }
  for (const { name, duration } of animations) {
    const input = json.accessors.length;
    json.accessors.push({
      bufferView: addView(bytesOf(new Float32Array([0, duration]))),
      componentType: FLOAT,
      count: 2,
      type: 'SCALAR',
      min: [0],
      max: [duration],
    });
    json.accessors.push({
      bufferView: addView(bytesOf(new Float32Array([0, 0, 0, 1, 0, 0, 0, 1]))),
      componentType: FLOAT,
      count: 2,
      type: 'VEC4',
    });
    json.animations ??= [];
    json.animations.push({
      name,
      samplers: [{ input, output: input + 1 }],
      channels: [{ sampler: 0, target: { node: 0, path: 'rotation' } }],
    });
  }
  json.buffers.push({ byteLength });

  // JSON is padded with spaces, the binary chunk with zeros; both to 4 bytes.
  let text = JSON.stringify(json);
  text += ' '.repeat((4 - (Buffer.byteLength(text) % 4)) % 4);
  const jsonBytes = Buffer.from(text, 'utf8');
  const binary = Buffer.concat([...chunks, new Uint8Array((4 - (byteLength % 4)) % 4)]);
  const header = Buffer.alloc(12);
  header.write('glTF', 0, 'latin1');
  header.writeUInt32LE(2, 4);
  header.writeUInt32LE(12 + 8 + jsonBytes.length + 8 + binary.length, 8);
  const chunkHeader = (length, type) => {
    const head = Buffer.alloc(8);
    head.writeUInt32LE(length, 0);
    head.write(type, 4, 'latin1');
    return head;
  };
  return Buffer.concat([
    header,
    chunkHeader(jsonBytes.length, 'JSON'),
    jsonBytes,
    chunkHeader(binary.length, 'BIN\0'),
    binary,
  ]);
}
