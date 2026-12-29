/**
 * Trees, rocks, bushes, props and grass.
 *
 * Every model becomes a few `InstancedMesh`es: one per level of detail and material. A
 * `ClusterPacker` fills them each time the set of visible plants changes. Shadows are cast by a
 * separate, invisible batch with the cheapest level of detail, because the shadow box needs other
 * plants than the camera does (those behind the player, too).
 */
import {
  DynamicDrawUsage,
  type Frustum,
  Group,
  InstancedBufferAttribute,
  InstancedMesh,
  type Material,
  type Mesh,
  type MeshStandardMaterial,
  type Object3D,
  type Texture,
  Vector2,
  type Vector3,
} from 'three';
import type {
  AssetStore,
  InstanceGroup,
  LevelData,
  ModelDef,
  QualityProfile,
  WindDef,
} from '../core/contracts';
import { buildClusters, ClusterPacker, type ClusterSet, type PackOptions } from './clusters';
import {
  createLeafMaterial,
  createShadowMaterial,
  createSimpleSolidMaterial,
  createSolidMaterial,
  createWindUniforms,
  type PlantOptions,
  setFade,
  type WindUniforms,
} from './foliage';
import { setAnisotropy } from './glsl';
import { environmentFill } from './lighting';
import { SHADOW_ONLY_LAYER, type ShadowRig } from './shadows';
import { type ModelPart, StandInLibrary } from './standins';

/** Instances packed into GPU buffers, drawn by one mesh per material. */
interface Batch {
  attribute: InstancedBufferAttribute;
  range: { start: number; count: number };
  meshes: InstancedMesh[];
  /** One pair per mesh; `surfaceDetail` chooses. Leaves use one material for both. */
  materials: Array<Readonly<Record<QualityProfile['surfaceDetail'], Material>>>;
}

interface PlantModel {
  def: ModelDef;
  set: ClusterSet;
  packer: ClusterPacker;
  lods: Batch[];
  shadow: { packer: ClusterPacker; batch: Batch } | null;
  fade: { value: Vector2 } | null;
}

export interface VegetationStats {
  drawCalls: number;
  instances: number;
  triangles: number;
  shadowInstances: number;
  standIns: string[];
}

export interface Vegetation {
  group: Group;
  applyProfile(profile: QualityProfile): void;
  setTime(seconds: number): void;
  /** Chooses what to draw for this camera. Call right before drawing. */
  update(position: Vector3, frustum: Frustum, shadows: ShadowRig): void;
  stats(): VegetationStats;
  dispose(): void;
}

/** Cut-out foliage by the schema's material names, or by what the file says. */
function isLeafMaterial(material: MeshStandardMaterial): boolean {
  return (
    material.alphaTest > 0 || material.transparent || /^(leaves|needles|plant|grass)/.test(material.name)
  );
}

function trianglesOf(mesh: InstancedMesh): number {
  const { index } = mesh.geometry;
  return (index ? index.count : mesh.geometry.getAttribute('position').count) / 3;
}

/** Collects the meshes of a named node, with their transforms baked into the geometry. */
export function partsOfNode(root: Object3D, name: string, owned: Array<{ dispose(): void }>): ModelPart[] {
  const node = root.getObjectByName(name);
  if (!node) return [];
  node.updateWorldMatrix(true, true);
  const parts: ModelPart[] = [];
  node.traverse((child) => {
    const mesh = child as Mesh;
    if (!mesh.isMesh) return;
    let geometry = mesh.geometry;
    const e = mesh.matrixWorld.elements;
    const identity = e.every((v, i) => Math.abs(v - (i % 5 === 0 ? 1 : 0)) < 1e-6);
    if (!identity) {
      geometry = geometry.clone().applyMatrix4(mesh.matrixWorld);
      owned.push(geometry);
    }
    const material = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
    if (material) parts.push({ geometry, material: material as MeshStandardMaterial });
  });
  return parts;
}

export async function createVegetation(
  level: LevelData,
  assets: AssetStore,
  alphaToCoverage: boolean,
  warn: (text: string) => void,
  mark: (name: string) => void,
): Promise<Vegetation> {
  const wind: WindUniforms = createWindUniforms(level.wind satisfies WindDef);
  const group = new Group();
  group.name = 'vegetation';
  const library = new StandInLibrary();
  const owned: Array<{ dispose(): void }> = [];
  const standIns: string[] = [];
  const textures = new Set<Texture>();
  const fill = environmentFill(level);

  const byModel = new Map<string, InstanceGroup[]>();
  for (const entry of level.instances) {
    if (entry.count === 0) continue;
    byModel.set(entry.model, [...(byModel.get(entry.model) ?? []), entry]);
  }

  // Load every file once, side by side; a file that fails is replaced by stand-ins.
  const urls = new Set<string>();
  for (const id of byModel.keys()) {
    const url = level.models[id]?.url;
    if (url) urls.add(url);
  }
  const files = new Map<string, Object3D>();
  await Promise.all(
    [...urls].map(async (url) => {
      try {
        files.set(url, (await assets.gltf(url)).scene);
      } catch {
        warn(`${url}: not available, generated stand-ins are used`);
      }
    }),
  );
  mark('plant files');

  function partsOf(def: ModelDef, lod: number): ModelPart[] {
    const root = def.url === null ? undefined : files.get(def.url);
    if (root) {
      const parts = partsOfNode(root, def.lods[lod]!.node, owned);
      if (parts.length > 0) return parts;
      warn(`${def.url}: node "${def.lods[lod]!.node}" not found, generated stand-in is used`);
    }
    if (!standIns.includes(def.id)) standIns.push(def.id);
    return library.build(def, lod);
  }

  function makeBatch(
    def: ModelDef,
    parts: ModelPart[],
    capacity: number,
    fade: { value: Vector2 } | null,
    shadowOnly: boolean,
  ): Batch {
    const attribute = new InstancedBufferAttribute(new Float32Array(capacity * 16), 16);
    attribute.setUsage(DynamicDrawUsage);
    const materials: Batch['materials'] = [];
    const meshes = parts.map(({ geometry, material }) => {
      const options: PlantOptions = {
        wind: def.wind,
        hasWeights: geometry.hasAttribute('uv1'),
        height: def.bounds.height,
        fade,
      };
      const leaf = isLeafMaterial(material);
      const own: Material = leaf
        ? createLeafMaterial(material, options, wind, alphaToCoverage)
        : createSolidMaterial(material, options, wind);
      owned.push(own);
      const simple = leaf || shadowOnly ? own : createSimpleSolidMaterial(material, options, wind, fill);
      if (simple !== own) owned.push(simple);
      materials.push({ full: own, simple });
      for (const map of [material.map, material.normalMap]) if (map) textures.add(map);
      const mesh = new InstancedMesh(geometry, own, 0);
      mesh.instanceMatrix = attribute;
      mesh.count = 0;
      mesh.name = `${def.id}${shadowOnly ? '_shadow' : ''}`;
      mesh.frustumCulled = false; // the packer has already done it, plant by plant
      mesh.matrixAutoUpdate = false;
      mesh.visible = false;
      if (shadowOnly) {
        mesh.layers.set(SHADOW_ONLY_LAYER);
        mesh.castShadow = true;
        const depth = createShadowMaterial(own, options, wind);
        owned.push(depth);
        mesh.customDepthMaterial = depth;
      } else {
        mesh.receiveShadow = true;
      }
      group.add(mesh);
      return mesh;
    });
    return { attribute, range: { start: 0, count: 0 }, meshes, materials };
  }

  const models: PlantModel[] = [];
  for (const [id, groups] of byModel) {
    const def = level.models[id];
    if (!def) continue;
    const cover = def.category === 'groundcover';
    const set = buildClusters(groups, {
      // Finer than the terrain chunks, so that the distance limit follows the player closely.
      cellSize: cover ? level.bounds.chunkSize / 2 : 0,
      worldSize: level.bounds.size,
      bounds: def.bounds,
    });
    const fade = def.cullDistance !== null ? { value: new Vector2(1e6, 2e6) } : null;
    const lods = def.lods.map((_, k) => makeBatch(def, partsOf(def, k), set.instanceCount, fade, false));
    const packer = new ClusterPacker(
      set,
      lods.map((b) => b.attribute.array as Float32Array),
    );
    let shadow: PlantModel['shadow'] = null;
    if (def.castShadow && !cover) {
      const batch = makeBatch(def, partsOf(def, def.lods.length - 1), set.instanceCount, null, true);
      shadow = { batch, packer: new ClusterPacker(set, [batch.attribute.array as Float32Array]) };
    }
    models.push({ def, set, packer, lods, shadow, fade });
  }

  function publish(batch: Batch, count: number): void {
    batch.range.count = count * 16;
    batch.attribute.updateRanges.length = 0;
    batch.attribute.updateRanges.push(batch.range);
    batch.attribute.needsUpdate = true;
    for (const mesh of batch.meshes) {
      mesh.count = count;
      mesh.visible = count > 0;
    }
  }

  mark('plant batches');

  let profile: QualityProfile | null = null;
  let shadowVersion = -1;
  const planes = new Float32Array(24);
  const options: PackOptions = {
    cameraX: 0,
    cameraY: 0,
    cameraZ: 0,
    planes,
    lodDistances: [],
    maxDistance: 0,
    density: 1,
  };

  function limitOf(def: ModelDef, p: QualityProfile): number {
    const own = def.cullDistance ?? Infinity;
    return Math.min(own, def.category === 'groundcover' ? p.grassDistance : p.vegetationDistance);
  }

  return {
    group,
    applyProfile(next) {
      profile = next;
      shadowVersion = -1;
      // Cards and bark seen at a flat angle smear without this; glTF files cannot ask for it.
      for (const texture of textures) setAnisotropy(texture, next.textureAnisotropy);
      for (const model of models) {
        for (const batch of model.lods) {
          batch.meshes.forEach((mesh, k) => (mesh.material = batch.materials[k]![next.surfaceDetail]));
        }
        if (model.fade) setFade(model.fade.value, limitOf(model.def, next));
        if (model.shadow && next.shadowMapSize === 0) {
          publish(model.shadow.batch, 0);
          model.shadow.packer.invalidate();
        }
      }
    },
    setTime(seconds) {
      wind.uWindTime.value = seconds;
    },
    update(position, frustum, shadows) {
      if (!profile) return;
      options.cameraX = position.x;
      options.cameraY = position.y;
      options.cameraZ = position.z;
      for (let k = 0; k < 6; k++) {
        const plane = frustum.planes[k]!;
        planes[k * 4] = plane.normal.x;
        planes[k * 4 + 1] = plane.normal.y;
        planes[k * 4 + 2] = plane.normal.z;
        planes[k * 4 + 3] = plane.constant;
      }
      for (const model of models) {
        options.lodDistances = model.def.lodDistances;
        options.maxDistance = limitOf(model.def, profile);
        options.density = model.def.category === 'groundcover' ? profile.grassDensity : 1;
        if (model.packer.pack(options)) {
          for (let k = 0; k < model.lods.length; k++) publish(model.lods[k]!, model.packer.counts[k]!);
        }
      }
      if (shadows.enabled && shadows.version !== shadowVersion) {
        shadowVersion = shadows.version;
        for (const { shadow } of models) {
          if (shadow?.packer.packWhere(shadows.touches)) publish(shadow.batch, shadow.packer.counts[0]!);
        }
      }
    },
    stats() {
      const out: VegetationStats = { drawCalls: 0, instances: 0, triangles: 0, shadowInstances: 0, standIns };
      for (const model of models) {
        for (const batch of model.lods) {
          for (const mesh of batch.meshes) {
            if (!mesh.visible) continue;
            out.drawCalls++;
            out.triangles += mesh.count * trianglesOf(mesh);
          }
          out.instances += batch.meshes[0]?.visible ? batch.meshes[0].count : 0;
        }
        out.shadowInstances += model.shadow?.batch.meshes[0]?.count ?? 0;
      }
      return out;
    },
    dispose() {
      group.traverse(
        (child) => (child as InstancedMesh).isInstancedMesh && (child as InstancedMesh).dispose(),
      );
      for (const thing of owned) thing.dispose();
      library.dispose();
    },
  };
}
