/**
 * Level loading: turns the forest kit's map.json (shared/forest-kit/map.schema.md) into `LevelData`.
 * This folder is the only code that knows the JSON layout.
 */
import { decode } from 'fast-png';
import type { AssetStore, LevelData, SplatMap } from '../core/contracts';
import { createBuiltinLevel } from './builtin';
import { KIT_FOLDER, mapFileNames, parseMap } from './parseMap';

export { getNamedPoses } from './poses';
export { createBuiltinLevel } from './builtin';
export type { KitWaterDef } from './parseMap';

export interface LoadLevelResult {
  level: LevelData;
  /** Human-readable notes about anything that was missing or replaced by a fallback. */
  warnings: string[];
}

const MAP_URL = `${KIT_FOLDER}map.json`;

function describe(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/** Decodes an 8-bit RGB or RGBA PNG without going through a canvas, so every byte arrives as stored. */
export function decodeSplat(bytes: Uint8Array): SplatMap {
  const image = decode(bytes);
  if (image.depth !== 8 || (image.channels !== 3 && image.channels !== 4)) {
    throw new Error(`expected 8-bit RGB, got ${image.depth}-bit with ${image.channels} channels`);
  }
  return {
    width: image.width,
    height: image.height,
    stride: image.channels,
    data: new Uint8Array(image.data.buffer, image.data.byteOffset, image.data.byteLength),
  };
}

/**
 * Loads `forest/map.json` and the files it names through `assets`. When the map itself is missing
 * or invalid it returns the built-in fallback level (`level.source === 'builtin'`) and says why in
 * `warnings`. It never throws for missing files.
 */
export async function loadLevel(assets: AssetStore): Promise<LoadLevelResult> {
  if (!(await assets.exists(MAP_URL).catch(() => false))) {
    return { level: createBuiltinLevel(), warnings: [`${MAP_URL} not found: using the built-in level`] };
  }
  try {
    const warnings: string[] = [];
    const json = await assets.json(MAP_URL);
    const names = mapFileNames(json);
    const [height, splat] = await Promise.all([
      assets.bytes(names.height),
      names.splat === null
        ? null
        : assets
            .bytes(names.splat)
            .then(decodeSplat)
            .catch((error: unknown) => {
              warnings.push(`${names.splat}: ${describe(error)}`);
              return null;
            }),
    ]);
    const parsed = parseMap(json, { height, splat });
    return { level: parsed.level, warnings: [...warnings, ...parsed.warnings] };
  } catch (error) {
    return {
      level: createBuiltinLevel(),
      warnings: [`${MAP_URL} cannot be used (${describe(error)}): using the built-in level`],
    };
  }
}
