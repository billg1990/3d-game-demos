/**
 * Loads the rifle and finds its parts by name. A part that is missing is reported and leaves a null;
 * the features that need it are then skipped. When the files are missing or unusable, the box rifle
 * from `boxRifle.ts` steps in.
 */
import type { Object3D } from 'three';
import { type AnimationClip, Matrix4, Vector3 } from 'three';
import type { AssetStore } from '../core/contracts';
import { createBoxRifle } from './boxRifle';
import { FALLBACK_MANIFEST, parseRifleMeta, RIFLE_META_URL, type RifleManifest } from './manifest';

export type PartName =
  'body' | 'magazine' | 'bolt' | 'chargingHandle' | 'trigger' | 'selector' | 'muzzle' | 'eject' | 'aim';

const REQUIRED: readonly PartName[] = [
  'body',
  'magazine',
  'bolt',
  'chargingHandle',
  'trigger',
  'muzzle',
  'eject',
  'aim',
];

export interface RifleModel {
  readonly manifest: RifleManifest;
  readonly root: Object3D;
  readonly parts: Readonly<Record<PartName, Object3D | null>>;
  /** The pane of the sight, when the model has one. */
  readonly glass: Object3D | null;
  readonly clips: ReadonlyMap<string, AnimationClip>;
  /** Rest transform of every part relative to the root. */
  readonly restInRoot: ReadonlyMap<Object3D, Matrix4>;
  /** Rest transform of every part relative to its parent, for "how far has it moved". */
  readonly restLocal: ReadonlyMap<Object3D, Matrix4>;
  readonly source: string;
}

function assemble(
  manifest: RifleManifest,
  root: Object3D,
  clips: readonly AnimationClip[],
  source: string,
  warn: (text: string) => void,
): RifleModel {
  root.removeFromParent();
  root.position.set(0, 0, 0);
  root.quaternion.identity();
  root.updateMatrixWorld(true);
  const { nodes } = manifest;
  const names: Record<PartName, string> = {
    body: nodes.body,
    magazine: nodes.magazine,
    bolt: nodes.bolt,
    chargingHandle: nodes.chargingHandle,
    trigger: nodes.trigger,
    selector: 'selector',
    muzzle: nodes.muzzle,
    eject: nodes.eject,
    aim: nodes.aim,
  };
  const parts = {} as Record<PartName, Object3D | null>;
  const restInRoot = new Map<Object3D, Matrix4>();
  const restLocal = new Map<Object3D, Matrix4>();
  const toRoot = root.matrixWorld.clone().invert();
  for (const part of Object.keys(names) as PartName[]) {
    const node = root.getObjectByName(names[part]) ?? null;
    parts[part] = node;
    if (node) {
      restInRoot.set(node, new Matrix4().multiplyMatrices(toRoot, node.matrixWorld));
      restLocal.set(node, node.matrix.clone());
    } else if (REQUIRED.includes(part)) {
      warn(`${source} has no node "${names[part]}"; what needs it is skipped`);
    }
  }
  const byName = new Map(clips.map((clip) => [clip.name, clip]));
  for (const name of Object.values(manifest.clips)) {
    if (!byName.has(name)) warn(`${source} has no clip "${name}"`);
  }
  // It hangs on the camera, so it is always in view; its bounds would only cost time.
  root.traverse((node) => (node.frustumCulled = false));
  const glass = root.getObjectByName('optic_glass') ?? null;
  return { manifest, root, parts, glass, clips: byName, restInRoot, restLocal, source };
}

export async function loadRifle(assets: AssetStore, warn: (text: string) => void): Promise<RifleModel> {
  try {
    const manifest = parseRifleMeta(await assets.json(RIFLE_META_URL));
    const gltf = await assets.gltf(manifest.modelUrl!);
    const root = gltf.scene.getObjectByName(manifest.nodes.root);
    if (!root) throw new Error(`${manifest.modelUrl} has no node "${manifest.nodes.root}"`);
    return assemble(manifest, root, gltf.animations, manifest.modelUrl!, warn);
  } catch (error) {
    // The asset store has already reported missing files; this also covers unusable ones.
    warn(`a box rifle is used (${error instanceof Error ? error.message : String(error)})`);
    const { root, clips } = createBoxRifle();
    return assemble(FALLBACK_MANIFEST, root, clips, 'box rifle', warn);
  }
}

const now = new Vector3();
const rest = new Vector3();

/** Metres between a part's place and its rest place, in its parent's space. */
export function partOffset(model: RifleModel, part: Object3D): number {
  const matrix = model.restLocal.get(part);
  return matrix ? now.copy(part.position).distanceTo(rest.setFromMatrixPosition(matrix)) : 0;
}
