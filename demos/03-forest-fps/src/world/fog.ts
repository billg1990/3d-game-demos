/**
 * Fog as the map means it: `1 - exp(-density * distance)`, the same formula as in Godot (demo 02) and in the
 * kit's Blender pictures.
 *
 * three.js' `FogExp2` differs in two ways. It squares the exponent, which leaves the first 100 m almost
 * clear (10 % instead of 28 % at 50 m) and then closes quickly. And it takes the depth straight ahead instead of
 * the distance, so a tree would gain haze while the player turns towards it. Both are one line
 * in three's shared shader text, changed here once for every material that has fog.
 */
import { ShaderChunk } from 'three';
import { replaceOnce } from './glsl';

export const THREE_FOG_LINE =
  'float fogFactor = 1.0 - exp( - fogDensity * fogDensity * vFogDepth * vFogDepth );';
export const THREE_FOG_DEPTH_LINE = 'vFogDepth = - mvPosition.z;';

let installed = false;

/** Must run before the first material is compiled. Throws when three.js no longer has these lines. */
export function installPlainFog(): void {
  if (installed) return;
  const fragment = replaceOnce(
    ShaderChunk.fog_fragment,
    THREE_FOG_LINE,
    'float fogFactor = 1.0 - exp( - fogDensity * vFogDepth );',
  );
  const vertex = replaceOnce(
    ShaderChunk.fog_vertex,
    THREE_FOG_DEPTH_LINE,
    'vFogDepth = length( mvPosition.xyz );',
  );
  ShaderChunk.fog_fragment = fragment;
  ShaderChunk.fog_vertex = vertex;
  installed = true;
}

/** Share of the fog colour at a distance. The formula of the shader, for tests and tools. */
export function fogAmount(density: number, distance: number): number {
  return 1 - Math.exp(-density * distance);
}
