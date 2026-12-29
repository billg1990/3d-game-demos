/**
 * The visible world: terrain, vegetation, water, sky, sun, fog and shadows.
 *
 * Everything is read from `ctx.level` and the quality profile. Animation runs on `ctx.time.visual`,
 * so the forest also moves behind the menus. Work that depends on the camera (level of detail,
 * culling, the shadow box) happens in `scene.onBeforeRender`: the world system's `frameUpdate` runs
 * before the player system places the camera, and would always be one frame late.
 */
import {
  Frustum,
  Group,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  PerspectiveCamera,
  SphereGeometry,
  Vector3,
  type FogExp2,
} from 'three';
import type { GameContext, GameSystem } from '../core/contracts';
import { createLighting, type Lighting } from './lighting';
import { createShadowRig, type ShadowRig } from './shadows';
import { createSky, type Sky } from './sky';
import { createTerrain, type Terrain } from './terrain';
import { createVegetation, type Vegetation } from './vegetation';
import { createWater, type Water } from './water';

export function createWorldSystem(ctx: GameContext): GameSystem {
  const { level, scene, renderer, assets } = ctx;
  const warnings: string[] = [];
  const warn = (text: string) => {
    warnings.push(text);
    console.warn(`world: ${text}`);
  };
  const root = new Group();
  root.name = 'world';
  const frustum = new Frustum();
  const viewProjection = new Matrix4();

  let sky: Sky | null = null;
  let lighting: Lighting | null = null;
  let shadows: ShadowRig | null = null;
  let terrain: Terrain | null = null;
  let vegetation: Vegetation | null = null;
  let water: Water | null = null;
  let markers: Group | null = null;
  const unsubscribe: Array<() => void> = [];

  function applyProfile(): void {
    const profile = ctx.settings.profile();
    shadows?.applyProfile(profile);
    terrain?.applyProfile(profile);
    vegetation?.applyProfile(profile);
    water?.applyProfile(profile);
  }

  function beforeRender(camera: PerspectiveCamera): void {
    if (!shadows || !vegetation) return;
    viewProjection.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    frustum.setFromProjectionMatrix(viewProjection, camera.coordinateSystem, camera.reversedDepth);
    shadows.follow(camera);
    vegetation.update(camera.position, frustum, shadows);
  }

  return {
    name: 'world',

    async init() {
      const { textureUrl } = level.sky;
      const antialias = renderer.getContext().getContextAttributes()?.antialias === true;
      const [panorama, ground, plants, river] = await Promise.all([
        textureUrl ? assets.texture(textureUrl).catch(() => null) : null,
        createTerrain(level, assets, warn),
        createVegetation(level, assets, antialias, warn),
        level.water ? createWater(level, level.water, assets, warn) : null,
      ]);
      if (textureUrl && !panorama) warn(`${textureUrl}: a generated sky is used`);
      terrain = ground;
      vegetation = plants;
      water = river;
      sky = createSky(renderer, level, panorama);
      lighting = createLighting(ctx, sky.environment);
      shadows = createShadowRig(renderer, lighting.sun);
      root.add(terrain.group, vegetation.group, sky.dome);
      if (water) root.add(water.mesh);
      scene.add(root);

      applyProfile();
      unsubscribe.push(
        ctx.events.on('settings', ({ changed }) => {
          if (changed.quality !== undefined) applyProfile();
        }),
        // three.js uploads meshes and pictures again by itself, but not what we drew into a texture.
        // (The shadow map is one too, but it is drawn anew every frame.)
        ctx.events.on('graphics:restored', () => {
          if (!sky || !lighting) return;
          sky.rebuildEnvironment();
          lighting.setEnvironment(sky.environment);
        }),
      );
      const previous = scene.onBeforeRender;
      scene.onBeforeRender = (r, s, camera, geometry, material, group) => {
        previous.call(scene, r, s, camera, geometry, material, group);
        if (camera instanceof PerspectiveCamera) beforeRender(camera);
      };
      ctx.registerTestExtension('world', {
        /** The live scene and renderer, for experiments and for finding out what costs time. */
        scenes: () => ({ world: scene, view: ctx.viewScene }),
        renderer: () => renderer,
        warnings: () => [...warnings],
        stats: () => vegetation?.stats(),
        memory: () => ({ ...renderer.info.memory, programs: renderer.info.programs?.length ?? 0 }),
        /** Top-down pictures are pure fog otherwise. */
        setFog: (on: boolean) => {
          if (scene.fog) (scene.fog as FogExp2).density = on ? level.fog.density : 0;
        },
        /** Hides or shows objects by name ('vegetation', 'terrain', 'water', 'sky', a model id). */
        setVisible: (name: string, on: boolean) => {
          const hidden = new Vector3().setScalar(on ? 1 : 0);
          root.traverse((child) => {
            if (child.name !== name) return;
            child.scale.copy(hidden);
            child.updateMatrix();
            child.updateMatrixWorld(true);
          });
        },
        /** Red dots along the trails, blue ones along the river, to compare with the ground. */
        showPaths: () => {
          markers ??= createMarkers(ctx);
          root.add(markers);
        },
      });
    },

    frameUpdate() {
      const t = ctx.time.visual;
      sky?.setTime(t);
      vegetation?.setTime(t);
      water?.setTime(t);
    },

    debugInfo() {
      const plants = vegetation?.stats();
      return {
        level: `${level.name} (${level.source})`,
        'terrain chunks': terrain?.chunks ?? 0,
        plants: `${plants?.instances ?? 0} in ${plants?.drawCalls ?? 0} calls, ${Math.round((plants?.triangles ?? 0) / 1000)}k tris`,
        'shadow casters': plants?.shadowInstances ?? 0,
        'stand-ins': plants?.standIns.length ?? 0,
      };
    },

    dispose() {
      for (const off of unsubscribe) off();
      scene.remove(root);
      for (const part of [terrain, vegetation, water, sky, lighting, shadows]) part?.dispose();
    },
  };
}

function createMarkers(ctx: GameContext): Group {
  const group = new Group();
  const geometry = new SphereGeometry(0.25, 8, 6);
  const dot = (color: number, x: number, z: number) => {
    const mesh = new Mesh(geometry, new MeshBasicMaterial({ color, fog: false }));
    mesh.position.set(x, Math.max(ctx.world.heightAt(x, z), ctx.world.waterLevel ?? -Infinity) + 0.4, z);
    group.add(mesh);
  };
  for (const path of ctx.level.paths) for (const p of path.points) dot(0xff2020, p.x, p.z);
  for (const p of ctx.level.water?.riverPath ?? []) dot(0x2040ff, p.x, p.z);
  return group;
}
