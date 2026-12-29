/** Helpers for extending three.js materials through `onBeforeCompile`. */
import {
  Color,
  type IUniform,
  type Material,
  type Texture,
  type WebGLProgramParametersWithUniforms,
} from 'three';
import type { Rgb } from '../core/contracts';

export type Uniforms = Record<string, IUniform>;

/** A linear RGB triple as a three.js colour (the working colour space is linear sRGB). */
export function toColor(rgb: Rgb): Color {
  return new Color(rgb[0], rgb[1], rgb[2]);
}

/** Changes the anisotropic filtering of a texture. three.js applies it when it uploads the picture, so a
 *  texture that is in use is sent again. */
export function setAnisotropy(texture: Texture, value: number): void {
  if (texture.anisotropy === value) return;
  texture.anisotropy = value;
  texture.needsUpdate = true;
}

/** Replaces `search` in shader text and fails loudly when a three.js update has renamed it. */
export function replaceOnce(source: string, search: string, replacement: string): string {
  if (!source.includes(search)) {
    throw new Error(`shader patch: "${search.slice(0, 60)}" not found (three.js changed?)`);
  }
  return source.replace(search, () => replacement);
}

export interface ShaderPatch {
  /** Programs are shared between materials with the same key: same key means same patch. */
  key: string;
  uniforms: Uniforms;
  vertex?: (source: string) => string;
  fragment?: (source: string) => string;
}

export function patchMaterial(material: Material, patch: ShaderPatch): void {
  material.onBeforeCompile = (shader: WebGLProgramParametersWithUniforms) => {
    Object.assign(shader.uniforms, patch.uniforms);
    if (patch.vertex) shader.vertexShader = patch.vertex(shader.vertexShader);
    if (patch.fragment) shader.fragmentShader = patch.fragment(shader.fragmentShader);
  };
  material.customProgramCacheKey = () => patch.key;
}

/** Value noise and fbm for shaders (used by the sky and the water, no textures needed). */
export const GLSL_NOISE = /* glsl */ `
float worldHash( vec2 p ) {
	vec3 q = fract( vec3( p.xyx ) * 0.1031 );
	q += dot( q, q.yzx + 33.33 );
	return fract( ( q.x + q.y ) * q.z );
}
float worldNoise( vec2 p ) {
	vec2 i = floor( p );
	vec2 f = fract( p );
	f = f * f * ( 3.0 - 2.0 * f );
	return mix(
		mix( worldHash( i ), worldHash( i + vec2( 1.0, 0.0 ) ), f.x ),
		mix( worldHash( i + vec2( 0.0, 1.0 ) ), worldHash( i + vec2( 1.0, 1.0 ) ), f.x ),
		f.y );
}
float worldFbm( vec2 p ) {
	float sum = 0.0;
	float amplitude = 0.5;
	for ( int i = 0; i < 5; i ++ ) {
		sum += amplitude * worldNoise( p );
		p = mat2( 1.6, 1.2, -1.2, 1.6 ) * p;
		amplitude *= 0.5;
	}
	return sum;
}
`;
