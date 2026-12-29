/**
 * Material patches for plants: wind, fading out with distance, and softer light on leaves.
 *
 * The wind formula is the reference code in section 6.3 of the kit's schema. The same vertex code goes
 * into the depth material of the shadow pass, so shadows sway with the trees.
 */
import {
  DoubleSide,
  type Color,
  type Material,
  MeshDepthMaterial,
  MeshLambertMaterial,
  type MeshStandardMaterial,
  RGBADepthPacking,
  ShaderChunk,
  Vector2,
} from 'three';
import type { WindDef } from '../core/contracts';
import { patchMaterial, replaceOnce, type Uniforms } from './glsl';
import { ENVIRONMENT_FILL } from './lighting';

export interface WindUniforms {
  uWindTime: { value: number };
  /** Horizontal wind direction times strength. */
  uWind: { value: Vector2 };
}

export function createWindUniforms(wind: WindDef): WindUniforms {
  return {
    uWindTime: { value: 0 },
    uWind: {
      value: new Vector2(wind.direction.x, wind.direction.z).multiplyScalar(wind.strength),
    },
  };
}

export interface PlantOptions {
  wind: 'tree' | 'plant' | 'none';
  /** True when the geometry carries weights in `uv1` (x = bend, y = flutter). */
  hasWeights: boolean;
  /** Height at scale 1, for the weights of geometry that has none. */
  height: number;
  /** Shrink to nothing towards `uFade.y`, starting at `uFade.x`, instead of popping. */
  fade: { value: Vector2 } | null;
}

/** Sway in metres for bend = 1, by kind of plant (schema: 0.25 trees, 0.08 plants). */
const SWAY = { tree: 0.25, plant: 0.08, none: 0 } as const;
const FLUTTER = 0.03;

const vertexHead = (o: PlantOptions) => /* glsl */ `
#include <common>
uniform float uWindTime;
uniform vec2 uWind;
${o.fade ? 'uniform vec2 uFade;' : ''}
${o.hasWeights ? '#ifndef USE_UV1\n\tattribute vec2 uv1;\n#endif' : ''}
`;

/** Replaces `project_vertex`: the wind works in world space, after the instance matrix. */
const vertexProject = (o: PlantOptions) => /* glsl */ `
	vec3 plantOrigin = vec3( 0.0 );
	vec4 plantPosition = vec4( transformed, 1.0 );
	vec3 plantNormal = normal;
	#ifdef USE_INSTANCING
		plantOrigin = instanceMatrix[ 3 ].xyz;
		plantPosition = instanceMatrix * plantPosition;
		plantNormal = mat3( instanceMatrix ) * plantNormal;
	#endif
	${
    o.fade
      ? /* glsl */ `
	float plantFar = distance( plantOrigin, cameraPosition ) + fract( dot( plantOrigin.xz, vec2( 7.13, 3.71 ) ) ) * 4.0;
	plantPosition.xyz = mix( plantPosition.xyz, plantOrigin, smoothstep( uFade.x, uFade.y, plantFar ) );`
      : ''
  }
	${
    o.wind === 'none'
      ? ''
      : /* glsl */ `
	vec2 windWeight = ${
    o.hasWeights ? 'uv1' : `vec2( clamp( position.y / ${o.height.toFixed(3)}, 0.0, 1.0 ), 0.0 )`
  };
	float windPhase = dot( plantOrigin.xz, vec2( 0.13, 0.17 ) ) + fract( plantOrigin.x * 0.731 + plantOrigin.z * 0.417 ) * 6.283;
	float windSway = sin( uWindTime * 1.1 + windPhase ) * 0.6 + sin( uWindTime * 2.3 + windPhase * 1.7 ) * 0.4;
	float windFlutter = sin( uWindTime * 7.0 + dot( plantPosition.xyz, vec3( 3.1, 2.3, 2.7 ) ) );
	plantPosition.xz += uWind * ( ( windSway + 0.35 ) * windWeight.x * windWeight.x * ${SWAY[o.wind].toFixed(3)} );
	plantPosition.xyz += normalize( plantNormal ) * ( windFlutter * windWeight.y * ${FLUTTER} * min( length( uWind ), 1.5 ) );`
  }
	// Batches stand at the origin, so instance space is world space.
	vec4 mvPosition = modelViewMatrix * plantPosition;
	gl_Position = projectionMatrix * mvPosition;
`;

const WORLD_POSITION = /* glsl */ `
#if defined( USE_ENVMAP ) || defined( DISTANCE ) || defined ( USE_SHADOWMAP ) || defined ( USE_TRANSMISSION ) || NUM_SPOT_LIGHT_COORDS > 0
	vec4 worldPosition = modelMatrix * plantPosition;
#endif
`;

function plantKey(o: PlantOptions): string {
  return `plant-${o.wind}-${o.hasWeights ? 'w' : o.height.toFixed(3)}-${o.fade ? 'f' : ''}`;
}

function plantVertex(o: PlantOptions, withWorldPosition: boolean) {
  return (source: string): string => {
    let s = replaceOnce(source, '#include <common>', vertexHead(o));
    s = replaceOnce(s, '#include <project_vertex>', vertexProject(o));
    return withWorldPosition ? replaceOnce(s, '#include <worldpos_vertex>', WORLD_POSITION) : s;
  };
}

function plantUniforms(o: PlantOptions, wind: WindUniforms): Uniforms {
  return { ...wind, ...(o.fade ? { uFade: o.fade } : {}) };
}

/** Light on leaves: no dark back sides, a soft terminator, and sunlight shining through. */
const LEAF_LIGHT = /* glsl */ `
#include <lights_lambert_pars_fragment>
void RE_Direct_Leaf( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in LambertMaterial material, inout ReflectedLight reflectedLight ) {
	float facing = dot( geometryNormal, directLight.direction );
	float wrapped = saturate( ( facing + 0.4 ) / 1.4 );
	reflectedLight.directDiffuse += wrapped * directLight.color * BRDF_Lambert( material.diffuseColor );
	float through = pow( saturate( dot( - geometryViewDir, directLight.direction ) ), 4.0 );
	reflectedLight.directDiffuse += through * 0.5 * directLight.color * vec3( 1.1, 1.0, 0.45 ) * BRDF_Lambert( material.diffuseColor );
}
#undef RE_Direct
#define RE_Direct RE_Direct_Leaf
`;

/** Averaging alpha over mip levels makes cut-outs thinner with distance; this grows them back. */
const LEAF_MAP = /* glsl */ `
#include <map_fragment>
#if defined( USE_MAP ) && defined( USE_ALPHATEST )
	vec2 leafTexel = vMapUv * vec2( textureSize( map, 0 ) );
	vec2 leafDx = dFdx( leafTexel );
	vec2 leafDy = dFdy( leafTexel );
	float leafLevel = max( 0.0, 0.5 * log2( max( dot( leafDx, leafDx ), dot( leafDy, leafDy ) ) ) );
	diffuseColor.a *= 1.0 + leafLevel * 0.22;
#endif
`;

function leafFragment(source: string): string {
  let s = replaceOnce(source, '#include <lights_lambert_pars_fragment>', LEAF_LIGHT);
  s = replaceOnce(s, '#include <map_fragment>', LEAF_MAP);
  // Crown and tuft normals point outwards, not along the card: do not flip them on back faces.
  return replaceOnce(
    s,
    '#include <normal_fragment_begin>',
    replaceOnce(ShaderChunk.normal_fragment_begin, 'gl_FrontFacing', 'true'),
  );
}

/** Leaves, needles, grass: a matte two-sided cut-out material made from the file's material. */
export function createLeafMaterial(
  source: MeshStandardMaterial,
  options: PlantOptions,
  wind: WindUniforms,
  alphaToCoverage: boolean,
): MeshLambertMaterial {
  const material = new MeshLambertMaterial({
    name: source.name,
    color: source.color,
    map: source.map,
    normalMap: source.normalMap,
    vertexColors: source.vertexColors,
    alphaTest: source.alphaTest > 0 ? source.alphaTest : 0.5,
    side: DoubleSide,
    transparent: false,
    alphaToCoverage,
  });
  patchMaterial(material, {
    key: `${plantKey(options)}-leaf`,
    uniforms: plantUniforms(options, wind),
    vertex: plantVertex(options, true),
    fragment: leafFragment,
  });
  return material;
}

/** Bark, rock, wood: the file's own material, plus wind when the plant bends. */
export function createSolidMaterial<T extends Material>(
  source: T,
  options: PlantOptions,
  wind: WindUniforms,
): T {
  const material = source.clone();
  if (options.wind === 'none' && !options.fade) return material;
  patchMaterial(material, {
    key: `${plantKey(options)}-solid`,
    uniforms: plantUniforms(options, wind),
    vertex: plantVertex(options, true),
  });
  return material;
}

/** The same surfaces for `surfaceDetail: 'simple'`: colour only, matte, no normal or environment map. */
export function createSimpleSolidMaterial(
  source: MeshStandardMaterial,
  options: PlantOptions,
  wind: WindUniforms,
  fill: Color,
): MeshLambertMaterial {
  const material = new MeshLambertMaterial({
    name: `${source.name}-simple`,
    color: source.color,
    map: source.map,
    vertexColors: source.vertexColors,
    side: source.side,
  });
  patchMaterial(material, {
    key: `${plantKey(options)}-solid-simple`,
    uniforms: { ...plantUniforms(options, wind), uFill: { value: fill } },
    vertex: plantVertex(options, true),
    fragment: (source_) =>
      replaceOnce(
        replaceOnce(source_, '#include <common>', '#include <common>\nuniform vec3 uFill;'),
        '#include <lights_fragment_end>',
        ENVIRONMENT_FILL,
      ),
  });
  return material;
}

/** Depth material for the shadow pass with the same motion. three.js fills in `map` and `alphaTest`
 *  from the visible material before each draw, so every visible material needs its own. */
export function createShadowMaterial(
  visible: Material & { map?: unknown },
  options: PlantOptions,
  wind: WindUniforms,
): MeshDepthMaterial {
  const material = new MeshDepthMaterial({ depthPacking: RGBADepthPacking });
  material.name = `${visible.name}-shadow`;
  const still: PlantOptions = { ...options, fade: null };
  if (options.wind !== 'none') {
    patchMaterial(material, {
      key: `${plantKey(still)}-shadow`,
      uniforms: plantUniforms(still, wind),
      vertex: plantVertex(still, false),
    });
  }
  return material;
}

/** Scratch-free helper: distance at which plants start to shrink for a given limit. */
export function setFade(fade: Vector2, limit: number): void {
  fade.set(limit * 0.72, limit);
}
