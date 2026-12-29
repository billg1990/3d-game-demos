/** Sun, sky fill, fog, exposure and environment light, all read from the level. */
import {
  type Color,
  DirectionalLight,
  FogExp2,
  HemisphereLight,
  type Scene,
  type Texture,
  Vector3,
} from 'three';
import type { GameContext, LevelData } from '../core/contracts';
import { toColor } from './glsl';

/**
 * The map's intensities are relative (sun 1.0, ambient 0.5 = "the intended look"). These factors turn
 * them into three.js light intensities. three.js divides by PI in its diffuse term, so an intensity
 * of PI shows a white surface facing the light as exactly white. Tuned by eye on the spawn, forest
 * and river pictures with ACES tone mapping at exposure 1.
 */
export const SUN_SCALE = 4.1;
export const AMBIENT_SCALE = 4.4;
/** How strongly the sky's environment map lights the world, and the rifle. */
export const WORLD_ENVIRONMENT = 0.35;
export const VIEW_ENVIRONMENT = 0.9;

/**
 * Light from the sky's environment map for materials that do not read it (`surfaceDetail: 'simple'`):
 * the light on a surface facing up. Keeps "low" as bright as the other levels.
 */
export function environmentFill(level: LevelData): Color {
  const { zenithColor, horizonColor } = level.sky;
  // Trees and ground hide about a third of the sky in the environment map.
  return toColor(horizonColor)
    .lerp(toColor(zenithColor), 0.5)
    .multiplyScalar(0.65 * WORLD_ENVIRONMENT);
}

/** Shader text for that light. Replaces `lights_fragment_end`; needs the uniform `uFill`. */
export const ENVIRONMENT_FILL = /* glsl */ `
#include <lights_fragment_end>
	reflectedLight.indirectDiffuse += uFill * ( 0.6 + 0.4 * dot( normal, viewMatrix[ 1 ].xyz ) ) * diffuseColor.rgb;
`;

/**
 * Factor on the map's fog density. 1 = exactly the haze the map describes (see fog.ts for the formula).
 */
export const FOG_DENSITY_SCALE = 1;

/** The density every shader reads, the effects' own ones too: `scene.fog.density`. */
export function sceneFogDensity(level: LevelData): number {
  return level.fog.density * FOG_DENSITY_SCALE;
}

export interface Lighting {
  sun: DirectionalLight;
  setEnvironment(environment: Texture): void;
  dispose(): void;
}

function hemisphere(level: LevelData): HemisphereLight {
  const light = new HemisphereLight(
    toColor(level.ambient.skyColor),
    toColor(level.ambient.groundColor),
    level.ambient.intensity * AMBIENT_SCALE,
  );
  light.name = 'sky-fill';
  return light;
}

export function createLighting(ctx: GameContext, environment: Texture): Lighting {
  const { level, scene, viewScene, renderer } = ctx;
  const direction = new Vector3(level.sun.direction.x, level.sun.direction.y, level.sun.direction.z);
  const color: Color = toColor(level.sun.color);
  const intensity = level.sun.intensity * SUN_SCALE;

  const sun = new DirectionalLight(color, intensity);
  sun.name = 'sun';
  sun.position.copy(direction).multiplyScalar(100);
  const fill = hemisphere(level);
  scene.add(sun, sun.target, fill);

  // The rifle's own pass gets the same light directions, without shadows.
  const viewSun = new DirectionalLight(color, intensity);
  viewSun.name = 'view-sun';
  viewSun.position.copy(sun.position);
  const viewFill = hemisphere(level);
  viewScene.add(viewSun, viewSun.target, viewFill);

  const setEnvironment = (texture: Texture) => {
    scene.environment = viewScene.environment = texture;
  };
  setEnvironment(environment);
  scene.environmentIntensity = WORLD_ENVIRONMENT;
  viewScene.environmentIntensity = VIEW_ENVIRONMENT;

  const density = sceneFogDensity(level);
  scene.fog = density > 0 ? new FogExp2(toColor(level.fog.color), density) : null;
  renderer.toneMappingExposure = level.exposure;

  const clear = (target: Scene, ...objects: Array<DirectionalLight | HemisphereLight>) => {
    target.environment = null;
    for (const object of objects) {
      target.remove(object);
      object.dispose();
    }
  };
  return {
    sun,
    setEnvironment,
    dispose() {
      clear(scene, sun, fill);
      clear(viewScene, viewSun, viewFill);
      scene.fog = null;
    },
  };
}
