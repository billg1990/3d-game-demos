/**
 * STAND-IN by brief 01: shows the rifle (or a grey box when there is no file) and plays its idle
 * clip, so that the second render pass and glTF loading are exercised. No firing, no reload.
 * Round 2 replaces this file.
 */
import {
  AnimationClip,
  AnimationMixer,
  BoxGeometry,
  DirectionalLight,
  HemisphereLight,
  Light,
  MathUtils,
  Mesh,
  MeshStandardMaterial,
} from 'three';
import type { GameContext, GameSystem } from '../core/contracts';

/** The part of rifle.meta.json this stand-in needs. */
interface RifleMeta {
  nodes: { root: string };
  viewModel: { position: number[]; rotationEulerXYZDeg: number[]; fovDeg: number; near: number };
}

export function createWeaponSystem(ctx: GameContext): GameSystem {
  const { assets, viewCamera, viewScene } = ctx;
  let mixer: AnimationMixer | null = null;
  let source = 'none';

  async function loadRifle(): Promise<void> {
    const [meta, gltf] = await Promise.all([
      assets.json<RifleMeta>('weapons/rifle.meta.json'),
      assets.gltf('weapons/rifle.glb'),
    ]);
    const rifle = gltf.scene.getObjectByName(meta.nodes.root);
    if (!rifle) throw new Error(`rifle.glb has no node "${meta.nodes.root}"`);
    const { position, rotationEulerXYZDeg, fovDeg, near } = meta.viewModel;
    const [rx = 0, ry = 0, rz = 0] = rotationEulerXYZDeg.map(MathUtils.degToRad);
    rifle.position.fromArray(position);
    rifle.rotation.set(rx, ry, rz, 'XYZ');
    viewCamera.add(rifle);
    viewCamera.fov = fovDeg;
    viewCamera.near = near;
    viewCamera.updateProjectionMatrix();
    // It hangs on the camera, so it is always in view; its bounds only cost time.
    rifle.traverse((node) => (node.frustumCulled = false));

    const idle = AnimationClip.findByName(gltf.animations, 'idle');
    if (idle) {
      mixer = new AnimationMixer(rifle);
      mixer.clipAction(idle).play();
    }
    source = 'rifle.glb';
  }

  function addPlaceholder(): void {
    const box = new Mesh(new BoxGeometry(0.05, 0.08, 0.5), new MeshStandardMaterial({ color: 0x777777 }));
    box.position.set(0.08, -0.19, -0.35);
    viewCamera.add(box);
    source = 'grey box';
  }

  return {
    name: 'weapon',
    async init() {
      await loadRifle().catch(addPlaceholder); // the asset store has already reported why
      // The world system lights this pass. Only while it does not, keep the rifle visible.
      const lit = viewScene.environment !== null || viewScene.children.some((o) => o instanceof Light);
      if (!lit) {
        const sun = new DirectionalLight(0xfff2dd, 2.5);
        sun.position.set(1, 2, 1.5);
        viewScene.add(new HemisphereLight(0xcfe4ff, 0x4a4a35, 1.5), sun);
      }
    },
    frameUpdate(dt) {
      mixer?.update(dt);
    },
    debugInfo: () => ({ model: source, fire: 'not yet (round 2)' }),
  };
}
