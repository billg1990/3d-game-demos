/**
 * The optional files that can come with a rifle: a spent casing, a loose magazine, pictures of the
 * muzzle flash. Whatever is missing or unusable costs a warning and leaves the game's own stand-in.
 *
 * They are read as plain bytes and decoded here: the asset store would report a file that exists but
 * cannot be read as an error, and nothing about an extra is worth an error.
 */
import {
  BufferAttribute,
  type BufferGeometry,
  Mesh,
  type Object3D,
  SRGBColorSpace,
  type Texture,
  TextureLoader,
} from 'three';
import { type GLTF, GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import type { AssetStore } from '../core/contracts';
import { type CasingModel, createCasingModel } from './effects/casings';
import type { FlashSheet, RifleManifest } from './manifest';

export interface LoadedFlash {
  readonly texture: Texture;
  readonly sheet: FlashSheet;
  readonly rows: number;
}

export interface Extras {
  readonly casing: CasingModel;
  readonly magazine: CasingModel | null;
  readonly flash: LoadedFlash | null;
}

/** All meshes below `root` as one geometry with one material per part, in the root's space. */
export function mergeModel(root: Object3D, without: string | null): CasingModel {
  root.updateMatrixWorld(true);
  const parts: BufferGeometry[] = [];
  const materials: CasingModel['material'][] = [];
  const visit = (node: Object3D): void => {
    if (without !== null && node.name === without) return;
    if (node instanceof Mesh && !Array.isArray(node.material)) {
      const geometry = (node.geometry as BufferGeometry).clone().applyMatrix4(node.matrixWorld);
      if (!geometry.index) {
        const count = geometry.getAttribute('position').count;
        geometry.setIndex(
          new BufferAttribute(
            Uint32Array.from({ length: count }, (_, i) => i),
            1,
          ),
        );
      }
      parts.push(geometry);
      materials.push(node.material);
    }
    node.children.forEach(visit);
  };
  visit(root);
  if (parts.length === 0) throw new Error('it holds no mesh');
  if (parts.length === 1) return { geometry: parts[0]!, material: materials[0]! };
  // Only what all parts have can be merged.
  const [first, ...others] = parts;
  const common = Object.keys(first!.attributes).filter((name) => others.every((g) => g.hasAttribute(name)));
  for (const geometry of parts) {
    for (const name of Object.keys(geometry.attributes)) {
      if (!common.includes(name)) geometry.deleteAttribute(name);
    }
  }
  const geometry = mergeGeometries(parts, true) as BufferGeometry | null;
  if (!geometry) throw new Error('its parts cannot be joined');
  return { geometry, material: materials.flat() };
}

/** Rows of square cells that fit under each other in a picture of two columns. */
export function rowsOf(width: number, height: number): number {
  return Math.max(1, Math.round(height / (width / 2)));
}

export async function loadExtras(
  assets: AssetStore,
  { casing, spareMagazine, muzzleFlash }: RifleManifest['extras'],
  warn: (text: string) => void,
): Promise<Extras> {
  async function attempt<T>(url: string, use: string, load: () => Promise<T>): Promise<T | null> {
    try {
      return await load();
    } catch (error) {
      warn(`${url} cannot be used, ${use} (${error instanceof Error ? error.message : String(error)})`);
      return null;
    }
  }
  const model = async (url: string): Promise<GLTF> => {
    const bytes = await assets.bytes(url);
    const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
    return new GLTFLoader().parseAsync(buffer, '');
  };
  const [ownCasing, magazine, flash] = await Promise.all([
    casing &&
      attempt(casing, 'the simple casing is used', async () => mergeModel((await model(casing)).scene, null)),
    spareMagazine &&
      attempt(spareMagazine.url, 'no magazine drops', async () =>
        mergeModel((await model(spareMagazine.url)).scene, spareMagazine.roundNode),
      ),
    muzzleFlash &&
      attempt(muzzleFlash.url, 'the painted flash is used', async () => {
        const texture = await picture(await assets.bytes(muzzleFlash.url));
        const { width, height } = texture.image as { width: number; height: number };
        const rows = muzzleFlash.rows ?? rowsOf(width, height);
        texture.name = muzzleFlash.url;
        return { texture, sheet: muzzleFlash, rows };
      }),
  ]);
  return { casing: ownCasing || createCasingModel(), magazine: magazine || null, flash: flash || null };
}

async function picture(bytes: Uint8Array): Promise<Texture> {
  const url = URL.createObjectURL(new Blob([bytes as Uint8Array<ArrayBuffer>]));
  try {
    const texture = await new TextureLoader().loadAsync(url);
    texture.colorSpace = SRGBColorSpace;
    return texture;
  } catch {
    throw new Error('not a readable image');
  } finally {
    URL.revokeObjectURL(url);
  }
}
