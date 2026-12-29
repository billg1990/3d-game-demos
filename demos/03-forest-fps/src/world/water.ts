/**
 * The river: one flat, see-through surface.
 *
 * Depth comes from the height grid, not from the depth buffer: colour, opacity and shore foam follow
 * it. Ripples are two scrolling copies of a normal map carried by a flow map baked from the river's
 * path. Reflections are a formula (sky above a ring of dark trees) instead of a second render of the
 * scene. Sunlight, its glint, shadows and fog are three.js' own.
 *
 * Texture reads per pixel: 8 with `surfaceDetail: 'full'` (depth 3, flow 1, ripples 4), 4 with 'simple',
 * which has one scale of ripples and no sun glint.
 */
import {
  type BufferGeometry,
  DataTexture,
  DataUtils,
  HalfFloatType,
  LinearFilter,
  type Material,
  Mesh,
  MeshLambertMaterial,
  MeshStandardMaterial,
  NoColorSpace,
  PlaneGeometry,
  RedFormat,
  RGBAFormat,
  type Texture,
  UnsignedByteType,
  Vector2,
} from 'three';
import type { AssetStore, Heightfield, LevelData, QualityProfile, WaterDef } from '../core/contracts';
import type { KitWaterDef } from '../level';
import { closestOnPolyline } from '../level/geometry';
import { GLSL_NOISE, patchMaterial, replaceOnce, setAnisotropy, toColor, type Uniforms } from './glsl';
import { createRippleTexture } from './pixels';
import { partsOfNode } from './vegetation';

export interface Water {
  mesh: Mesh;
  applyProfile(profile: QualityProfile): void;
  setTime(seconds: number): void;
  dispose(): void;
}

/** Water depth in metres at every height sample (negative on land), as a filterable half float. */
function depthTexture(field: Heightfield, level: number): DataTexture {
  const n = field.resolution;
  const data = new Uint16Array(n * n);
  for (let i = 0; i < data.length; i++) data[i] = DataUtils.toHalfFloat(level - field.data[i]!);
  const texture = new DataTexture(data, n, n, RedFormat, HalfFloatType);
  texture.colorSpace = NoColorSpace;
  texture.magFilter = LinearFilter;
  texture.minFilter = LinearFilter;
  texture.needsUpdate = true;
  return texture;
}

/** Direction (x, z) in which the water runs, 0..255 around 128. Same layout as the height grid. */
export function bakeFlow(
  path: WaterDef['riverPath'],
  worldSize: number,
  size: number,
): Uint8Array<ArrayBuffer> {
  const data = new Uint8Array(size * size * 4).fill(255);
  for (let j = 0; j < size; j++) {
    for (let i = 0; i < size; i++) {
      let dx = path.length > 1 ? 0 : 1;
      let dz = 0;
      if (path.length > 1) {
        const x = ((i + 0.5) / size - 0.5) * worldSize;
        const z = ((j + 0.5) / size - 0.5) * worldSize;
        const { segment, t } = closestOnPolyline(path, x, z);
        // Blend with the neighbouring segment, so the direction turns smoothly in the bends.
        const other = Math.min(Math.max(segment + (t > 0.5 ? 1 : -1), 0), path.length - 2);
        const weight = Math.abs(t - 0.5);
        for (const [s, w] of [
          [segment, 1 - weight],
          [other, weight],
        ] as const) {
          const a = path[s]!;
          const b = path[s + 1]!;
          const length = Math.hypot(b.x - a.x, b.z - a.z) || 1;
          dx += ((b.x - a.x) / length) * w;
          dz += ((b.z - a.z) / length) * w;
        }
      }
      const length = Math.hypot(dx, dz) || 1;
      const o = (j * size + i) * 4;
      data[o] = Math.round(128 + (dx / length) * 127);
      data[o + 1] = Math.round(128 + (dz / length) * 127);
    }
  }
  return data;
}

const FRAGMENT_HEAD = /* glsl */ `
#include <common>
varying vec3 vWater;
uniform sampler2D uDepth;
uniform sampler2D uFlow;
uniform sampler2D uRipples;
uniform vec3 uShallow;
uniform vec3 uDeep;
uniform vec3 uFoam;
uniform vec3 uZenith;
uniform vec3 uHorizon;
uniform float uInverseSize;
uniform float uDepthSamples;
uniform float uDepthFade;
uniform vec2 uOpacity;
uniform float uFoamWidth;
uniform float uFlowSpeed;
uniform float uTile;
uniform float uRippleStrength;
uniform float uWaterTime;
${GLSL_NOISE}

/** Ripple slope (east, north) of one scale, carried by the flow without stretching over time: two
 *  copies restart alternately while they are invisible. */
vec2 ripples( vec2 p, vec2 flow, float tile, float speed ) {
	const float period = 5.0;
	float a = fract( uWaterTime / period );
	float b = fract( uWaterTime / period + 0.5 );
	vec2 na = texture2D( uRipples, ( p - flow * speed * ( a - 0.5 ) * period ) / tile ).xy * 2.0 - 1.0;
	vec2 nb = texture2D( uRipples, ( p - flow * speed * ( b - 0.5 ) * period ) / tile + 0.37 ).xy * 2.0 - 1.0;
	return mix( na, nb, abs( 1.0 - 2.0 * a ) );
}

/** What the surface mirrors: sky, with dark trees along the banks. */
vec3 mirrored( vec3 d ) {
	float around = atan( d.x, d.z );
	float treeline = 0.2 + 0.24 * worldNoise( vec2( around * 7.0, 2.0 ) );
	#ifdef WATER_FULL
		treeline += 0.1 * worldNoise( vec2( around * 23.0, 9.0 ) );
		vec3 trees = mix( vec3( 0.05, 0.085, 0.035 ), vec3( 0.13, 0.19, 0.08 ), worldNoise( vec2( around * 16.0, d.y * 9.0 ) ) );
	#else
		vec3 trees = vec3( 0.09, 0.14, 0.06 );
	#endif
	vec3 sky = mix( uHorizon, uZenith, pow( max( d.y, 0.0 ), 0.55 ) );
	return mix( trees, sky, smoothstep( treeline - 0.12, treeline + 0.2, d.y ) );
}
`;

const FRAGMENT_COLOR = /* glsl */ `
	vec2 mapUv = vWater.xz * uInverseSize + 0.5;
	vec2 depthUv = ( mapUv * ( uDepthSamples - 1.0 ) + 0.5 ) / uDepthSamples;
	float waterDepth = texture2D( uDepth, depthUv ).r;
	if ( waterDepth < - 0.05 ) discard;

	// World layout of the ripple map: image right = east, image up = north.
	vec2 p = vec2( vWater.x, - vWater.z );
	vec2 flow = ( texture2D( uFlow, mapUv ).xy * 255.0 - 128.0 ) / 127.0;
	flow.y = - flow.y;
	float away = length( vViewPosition );
	vec2 slope = ripples( p, flow, uTile, uFlowSpeed );
	#ifdef WATER_FULL
		slope += 0.7 * ripples( p.yx, flow.yx, uTile * 0.37, uFlowSpeed * 1.25 ).yx;
	#endif
	// Shallow water runs over stones; far away the ripples would only flicker.
	slope *= uRippleStrength * ( 1.0 + 0.8 * ( 1.0 - smoothstep( 0.1, 0.5, waterDepth ) ) ) / ( 1.0 + away * 0.025 );
	vec3 waterNormal = normalize( vec3( slope.x, 1.0, - slope.y ) );

	vec3 toEye = normalize( cameraPosition - vWater );
	float facing = max( dot( waterNormal, toEye ), 0.0 );
	// A flat look crosses more water than a steep one.
	float path = max( waterDepth, 0.0 ) * mix( 1.0, 1.0 / max( toEye.y, 0.35 ), 0.35 );
	float deep = 1.0 - exp( - 1.15 * path / uDepthFade );
	// The shallows stay clear enough to show the bed.
	float cover = mix( uOpacity.x * 0.45, uOpacity.y, deep ) * smoothstep( 0.0, 0.12, waterDepth );
	vec3 tint = mix( uShallow, uDeep, deep );

	// Metres to the bank: the depth divided by the slope of the bed.
	#ifdef WATER_FULL
		float bedStep = 1.0 / uDepthSamples;
		vec2 bedSlope = vec2( texture2D( uDepth, depthUv + vec2( bedStep, 0.0 ) ).r, texture2D( uDepth, depthUv + vec2( 0.0, bedStep ) ).r ) - waterDepth;
		float toShore = waterDepth / max( length( bedSlope ) * uInverseSize * uDepthSamples, 0.12 );
	#else
		float toShore = waterDepth * 3.0;
	#endif
	// Thin broken foam where the water meets the bank.
	float lace = worldNoise( ( p - flow * uWaterTime * uFlowSpeed * 0.4 ) * 5.0 );
	#ifdef WATER_FULL
		lace = lace * 0.55 + worldNoise( p * 14.0 + slope * 2.0 ) * 0.45;
	#endif
	float shore = 1.0 - smoothstep( 0.25, 1.0, toShore / uFoamWidth + lace * 0.9 - 0.45 );
	float foam = shore * smoothstep( 0.2, 0.55, lace + shore * 0.25 ) * 0.7;

	// White here: the lights then give the brightness of the place, and FRAGMENT_OUTPUT the colour.
	diffuseColor.rgb = vec3( 1.0 );
`;

const FRAGMENT_OUTPUT = /* glsl */ `
	vec3 light = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse;
	// Light spreads inside water, so its body is darkened by a shadow only half as much as the ground.
	vec3 body = tint * mix( vec3( 0.62 ), light, 0.4 );
	body = mix( body, uFoam * min( light, 1.0 ) * 0.85, foam );
	cover = max( cover, foam * smoothstep( - 0.03, 0.02, waterDepth ) );
	float fresnel = 0.03 + 0.97 * pow( 1.0 - facing, 5.0 );
	vec3 mirrorDirection = reflect( - toEye, waterNormal );
	mirrorDirection.y = abs( mirrorDirection.y );
	#ifdef WATER_FULL
		vec3 glint = reflectedLight.directSpecular;
	#else
		vec3 glint = vec3( 0.0 );
	#endif
	float open = 1.0 - cover;
	float mirror = fresnel * smoothstep( 0.0, 0.05, waterDepth ) * ( 1.0 - foam );
	// Mirror and glint add light on top of what shines through, so they also raise the opacity.
	float opacityOut = max( 1.0 - open * ( 1.0 - mirror ), min( 1.0, dot( glint, vec3( 0.4 ) ) ) );
	outgoingLight = ( body * cover * ( 1.0 - mirror ) + mirrored( normalize( mirrorDirection ) ) * mirror + glint )
		/ max( opacityOut, 1e-3 );
	diffuseColor.a = opacityOut;
	#include <opaque_fragment>
`;

export async function createWater(
  level: LevelData,
  water: WaterDef,
  assets: AssetStore,
  warn: (text: string) => void,
): Promise<Water> {
  const owned: Array<{ dispose(): void }> = [];
  const { size } = level.bounds;
  const { normalMapUrl = null, normalTileSize = 3 } = water as Partial<KitWaterDef>;

  let ripples: Texture | null = null;
  if (normalMapUrl) {
    ripples = await assets.texture(normalMapUrl, { srgb: false, repeat: true }).catch(() => null);
    if (!ripples) warn(`${normalMapUrl}: generated water ripples are used`);
  }
  if (!ripples) owned.push((ripples = createRippleTexture(31)));

  const depth = depthTexture(level.heightfield, water.level);
  const flowSize = 128;
  const flow = new DataTexture(
    bakeFlow(water.riverPath, size, flowSize),
    flowSize,
    flowSize,
    RGBAFormat,
    UnsignedByteType,
  );
  flow.magFilter = flow.minFilter = LinearFilter;
  flow.needsUpdate = true;
  owned.push(depth, flow);

  let geometry: BufferGeometry | null = null;
  if (water.surfaceMesh) {
    const { url, node } = water.surfaceMesh;
    const file = await assets.gltf(url).catch(() => null);
    geometry = (file && partsOfNode(file.scene, node, owned)[0]?.geometry) ?? null;
    if (!geometry) warn(`${url}: no "${node}" in it, a flat plane is used for the water`);
  }
  if (!geometry) {
    geometry = new PlaneGeometry(size, size).rotateX(-Math.PI / 2);
    owned.push(geometry);
  }

  const uniforms: Uniforms = {
    uDepth: { value: depth },
    uFlow: { value: flow },
    uRipples: { value: ripples },
    uShallow: { value: toColor(water.shallowColor) },
    uDeep: { value: toColor(water.deepColor) },
    uFoam: { value: toColor(water.foamColor) },
    uZenith: { value: toColor(level.sky.zenithColor) },
    uHorizon: { value: toColor(level.sky.horizonColor) },
    uInverseSize: { value: 1 / size },
    uDepthSamples: { value: level.heightfield.resolution },
    uDepthFade: { value: water.depthFade },
    uOpacity: { value: new Vector2(water.opacityShallow, water.opacityDeep) },
    uFoamWidth: { value: water.foamShoreWidth },
    uFlowSpeed: { value: water.flowSpeed },
    uTile: { value: normalTileSize },
    // 0.03 m high waves of 1.6 m length are the "normal" river.
    uRippleStrength: { value: 0.55 * Math.min(3, water.waveHeight / water.waveLength / (0.03 / 1.6)) },
    uWaterTime: { value: 0 },
  };
  const materials: Partial<Record<QualityProfile['surfaceDetail'], Material>> = {};
  function createMaterial(full: boolean): Material {
    const look = { name: full ? 'water' : 'water-simple', transparent: true, depthWrite: false };
    const material = full
      ? new MeshStandardMaterial({ ...look, roughness: Math.max(0.12, water.roughness), metalness: 0 })
      : new MeshLambertMaterial(look);
    if (full) material.defines = { ...material.defines, WATER_FULL: '' };
    patchMaterial(material, {
      key: look.name,
      uniforms,
      vertex: (source) =>
        replaceOnce(
          replaceOnce(source, '#include <common>', '#include <common>\nvarying vec3 vWater;'),
          '#include <project_vertex>',
          '#include <project_vertex>\n\tvWater = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;',
        ),
      fragment: (source) => {
        let s = replaceOnce(source, '#include <common>', FRAGMENT_HEAD);
        s = replaceOnce(s, '#include <map_fragment>', FRAGMENT_COLOR);
        s = replaceOnce(
          s,
          '#include <normal_fragment_maps>',
          'normal = normalize( ( viewMatrix * vec4( waterNormal, 0.0 ) ).xyz );',
        );
        return replaceOnce(s, '#include <opaque_fragment>', FRAGMENT_OUTPUT);
      },
    });
    owned.push(material);
    return material;
  }

  const mesh = new Mesh(geometry);
  mesh.name = 'water';
  mesh.position.y = water.level;
  mesh.receiveShadow = true;
  mesh.updateMatrix();
  mesh.matrixAutoUpdate = false;
  return {
    mesh,
    applyProfile({ surfaceDetail, textureAnisotropy }) {
      mesh.material = materials[surfaceDetail] ??= createMaterial(surfaceDetail === 'full');
      setAnisotropy(ripples, textureAnisotropy);
    },
    setTime(seconds) {
      uniforms.uWaterTime!.value = seconds;
    },
    dispose() {
      for (const thing of owned) thing.dispose();
    },
  };
}
