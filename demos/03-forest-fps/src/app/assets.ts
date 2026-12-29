/**
 * Loads files below `<page>/assets/`. Every file is loaded once; later and concurrent requests
 * share the result. A missing file is a warning (the caller has a stand-in), a file that exists
 * but cannot be used is an error.
 */
import {
  LinearMipmapLinearFilter,
  NoColorSpace,
  RepeatWrapping,
  SRGBColorSpace,
  type Texture,
  TextureLoader,
} from 'three';
import { type GLTF, GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import type { AssetStore } from '../core/contracts';
import { isUsableResponse, resolveAssetUrl } from './assetPaths';

export class MissingAssetError extends Error {
  override readonly name = 'MissingAssetError';
}

export interface AssetStoreOptions {
  /** URL of the asset root, ending in '/'. */
  baseUrl: string;
  /** Pretend every file is missing (`?noassets=1`). */
  disabled: boolean;
  maxAnisotropy: number;
  onWarning(message: string): void;
  onError(context: string, error: unknown): void;
}

export function createAssetStore(options: AssetStoreOptions): AssetStore {
  const cache = new Map<string, Promise<unknown>>();
  const textures = new TextureLoader();
  const gltfs = new GLTFLoader(); // no Draco, meshopt or KTX2: the art contract forbids them
  const url = (path: string) => resolveAssetUrl(options.baseUrl, path);

  /** One entry per kind and path. Failures are remembered too, so a missing file is asked for
   *  and reported once. */
  function once<T>(kind: string, path: string, load: () => Promise<T>): Promise<T> {
    const key = `${kind}|${path}`;
    let entry = cache.get(key) as Promise<T> | undefined;
    if (!entry) {
      entry = options.disabled
        ? Promise.reject(new MissingAssetError(`${path} (assets are switched off by ?noassets=1)`))
        : load();
      entry.catch((error: unknown) => {
        if (options.disabled) return;
        if (error instanceof MissingAssetError) options.onWarning(`missing asset: ${path}`);
        else options.onError(`asset ${path}`, error);
      });
      cache.set(key, entry);
    }
    return entry;
  }

  async function fetchFile(path: string): Promise<Response> {
    const response = await fetch(url(path));
    if (!isUsableResponse(path, response.ok, response.headers.get('content-type'))) {
      throw new MissingAssetError(`${path} (HTTP ${response.status})`);
    }
    return response;
  }

  const store: AssetStore = {
    url,
    async exists(path) {
      if (options.disabled) return false;
      const key = `exists|${path}`;
      let entry = cache.get(key) as Promise<boolean> | undefined;
      if (!entry) {
        entry = fetch(url(path), { method: 'HEAD' }).then(
          (response) => isUsableResponse(path, response.ok, response.headers.get('content-type')),
          () => false,
        );
        cache.set(key, entry);
      }
      return entry;
    },
    json<T>(path: string) {
      return once('json', path, async () => (await (await fetchFile(path)).json()) as T);
    },
    bytes(path) {
      return once('bytes', path, async () => new Uint8Array(await (await fetchFile(path)).arrayBuffer()));
    },
    texture(path, { srgb = true, repeat = false } = {}) {
      return once(`texture ${srgb} ${repeat}`, path, async () => {
        let texture: Texture;
        try {
          texture = await textures.loadAsync(url(path));
        } catch {
          // An <img> does not say why it failed.
          if (await store.exists(path)) throw new Error('not a readable image');
          throw new MissingAssetError(path);
        }
        texture.name = path;
        texture.colorSpace = srgb ? SRGBColorSpace : NoColorSpace;
        if (repeat) texture.wrapS = texture.wrapT = RepeatWrapping;
        texture.minFilter = LinearMipmapLinearFilter;
        texture.anisotropy = Math.min(8, options.maxAnisotropy);
        return texture;
      });
    },
    gltf(path) {
      return once<GLTF>('gltf', path, async () => {
        const data = await (await fetchFile(path)).arrayBuffer();
        return gltfs.parseAsync(data, url(path).replace(/[^/]*$/, ''));
      });
    },
  };
  return store;
}
