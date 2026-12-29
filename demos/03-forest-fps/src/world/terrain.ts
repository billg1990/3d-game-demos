/**
 * The ground: the full height grid as chunks of mesh, and a material that blends four tiling layers by
 * the splat map.
 *
 * The material exists in two versions (`QualityProfile.surfaceDetail`), because the ground covers half
 * the screen and its pixels are the most expensive ones in the picture:
 *  - full: per layer two colour reads (near and enlarged) and one normal map read, PBR lighting;
 *  - simple: per layer one colour read, matte lighting, no normal maps.
 * Both read the splat map and the tint once per pixel, and only the layers present at that pixel.
 *
 * Texture units are the scarce resource (16 per material on Apple GPUs): four albedo, four normal,
 * splat, tint, plus three.js' shadow map, environment map and lighting table make 13.
 */
import {
  BufferAttribute,
  BufferGeometry,
  DataTexture,
  LinearFilter,
  LinearMipmapLinearFilter,
  Group,
  Mesh,
  MeshLambertMaterial,
  MeshStandardMaterial,
  NoColorSpace,
  RGBAFormat,
  type Material,
  type Texture,
  UnsignedByteType,
  Vector4,
} from 'three';
import type {
  AssetStore,
  GroundLayer,
  Heightfield,
  LevelData,
  QualityProfile,
  SplatMap,
} from '../core/contracts';
import { patchMaterial, replaceOnce, setAnisotropy, type Uniforms } from './glsl';
import { ENVIRONMENT_FILL, environmentFill } from './lighting';
import { createGroundTextures } from './pixels';

/** After the plants: the depth test then skips the ground they cover. (three.js would sort by material.) */
const GROUND_ORDER = 500;

export interface Terrain {
  group: Group;
  chunks: number;
  triangles: number;
  applyProfile(profile: QualityProfile): void;
  dispose(): void;
}

/** Cells per side of a terrain chunk: about `chunkSize` metres, and never a sliver at the border. */
export function chunkSpans(cells: number, cellsPerChunk: number): Array<[number, number]> {
  const count = Math.max(1, Math.round(cells / Math.max(1, cellsPerChunk)));
  const spans: Array<[number, number]> = [];
  for (let k = 0; k < count; k++) {
    spans.push([Math.round((k * cells) / count), Math.round(((k + 1) * cells) / count)]);
  }
  return spans;
}

/** Geometry of the cells [i0, i1) x [j0, j1). Normals come from the whole grid, so borders match. */
export function buildChunkGeometry(
  field: Heightfield,
  [i0, i1]: [number, number],
  [j0, j1]: [number, number],
): BufferGeometry {
  const n = field.resolution;
  const cell = field.size / (n - 1);
  const half = field.size / 2;
  const columns = i1 - i0 + 1;
  const rows = j1 - j0 + 1;
  const position = new Float32Array(columns * rows * 3);
  const normal = new Float32Array(columns * rows * 3);
  let p = 0;
  for (let j = j0; j <= j1; j++) {
    const up = Math.max(j - 1, 0);
    const down = Math.min(j + 1, n - 1);
    for (let i = i0; i <= i1; i++) {
      const left = Math.max(i - 1, 0);
      const right = Math.min(i + 1, n - 1);
      const slopeX = (field.data[j * n + right]! - field.data[j * n + left]!) / ((right - left) * cell);
      const slopeZ = (field.data[down * n + i]! - field.data[up * n + i]!) / ((down - up) * cell);
      const length = Math.hypot(slopeX, 1, slopeZ);
      position[p] = -half + i * cell;
      position[p + 1] = field.data[j * n + i]!;
      position[p + 2] = -half + j * cell;
      normal[p] = -slopeX / length;
      normal[p + 1] = 1 / length;
      normal[p + 2] = -slopeZ / length;
      p += 3;
    }
  }
  const index = new (columns * rows > 65535 ? Uint32Array : Uint16Array)((columns - 1) * (rows - 1) * 6);
  let k = 0;
  for (let j = 0; j < rows - 1; j++) {
    for (let i = 0; i < columns - 1; i++) {
      const a = j * columns + i;
      const b = a + 1;
      const c = a + columns;
      const d = c + 1;
      // The kit splits every cell along the diagonal from (i, j) to (i + 1, j + 1).
      index[k++] = a;
      index[k++] = c;
      index[k++] = d;
      index[k++] = a;
      index[k++] = d;
      index[k++] = b;
    }
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(position, 3));
  geometry.setAttribute('normal', new BufferAttribute(normal, 3));
  geometry.setIndex(new BufferAttribute(index, 1));
  geometry.computeBoundingSphere();
  return geometry;
}

/** The splat map as a texture. Built from the decoded bytes, so no browser colour handling or row
 *  flipping can touch it: v = 0 is the north edge, as in the file. */
function splatTexture(splat: SplatMap | null): DataTexture {
  const width = splat?.width ?? 1;
  const height = splat?.height ?? 1;
  const data = new Uint8Array(width * height * 4);
  if (splat) {
    for (let i = 0; i < width * height; i++) {
      data[i * 4] = splat.data[i * splat.stride]!;
      data[i * 4 + 1] = splat.data[i * splat.stride + 1]!;
      data[i * 4 + 2] = splat.data[i * splat.stride + 2]!;
      data[i * 4 + 3] = 255;
    }
  }
  const texture = new DataTexture(data, width, height, RGBAFormat, UnsignedByteType);
  texture.colorSpace = NoColorSpace;
  texture.magFilter = LinearFilter;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.needsUpdate = true;
  return texture;
}

const FRAGMENT_HEAD = /* glsl */ `
#include <common>
varying vec3 vGround;
varying vec3 vGroundNormal;
uniform sampler2D uSplat;
uniform sampler2D uAlbedo0;
uniform sampler2D uAlbedo1;
uniform sampler2D uAlbedo2;
uniform sampler2D uAlbedo3;
uniform vec4 uTile;
#ifdef GROUND_FULL
	uniform sampler2D uNormal0;
	uniform sampler2D uNormal1;
	uniform sampler2D uNormal2;
	uniform sampler2D uNormal3;
	uniform vec4 uRoughness;
#else
	uniform vec3 uFill;
#endif
uniform float uInverseSize;
uniform float uWaterLevel;
#ifdef GROUND_TINT
	uniform sampler2D uTint;
#endif

vec3 groundAlbedo( sampler2D map, vec2 uv, vec2 dx, vec2 dy, float far ) {
	vec3 near = textureGrad( map, uv, dx, dy ).rgb;
	#ifdef GROUND_FULL
		// A second, larger and turned copy: at a distance it breaks up the repetition of the first.
		mat2 turn = mat2( 0.21, 0.1, -0.1, 0.21 );
		vec3 large = textureGrad( map, turn * uv + 0.37, turn * dx, turn * dy ).rgb;
		return mix( near, large, far );
	#else
		return near;
	#endif
}
`;

/** `layer` 0..2 are the splat channels, 3 is the base layer. Skipping absent layers saves most of the
 *  texture reads; explicit gradients keep the mip levels right inside the branches. */
const sampleLayer = (k: number, channel: string) => /* glsl */ `
	if ( weight.${channel} > 0.01 ) {
		vec2 uv = p / uTile.${channel};
		vec2 dx = dFdxP / uTile.${channel};
		vec2 dy = dFdyP / uTile.${channel};
		vec3 a = groundAlbedo( uAlbedo${k}, uv, dx, dy, far );
		// Lighter texels win at the borders: blades and stones reach into the next layer.
		float w = weight.${channel} * ( 0.35 + dot( a, vec3( 0.8, 1.6, 0.6 ) ) );
		albedo += a * w;
		#ifdef GROUND_FULL
			groundNormal += ( textureGrad( uNormal${k}, uv, dx, dy ).xyz * 2.0 - 1.0 ) * w;
			groundRoughness += uRoughness.${channel} * w;
		#endif
		total += w;
	}
`;

const FRAGMENT_ALBEDO = /* glsl */ `
	vec2 mapUv = vGround.xz * uInverseSize + 0.5;
	vec4 weight = vec4( texture2D( uSplat, mapUv ).rgb, 0.0 );
	weight.w = max( 0.0, 1.0 - weight.x - weight.y - weight.z );
	// Image right = east (+X), image up = north (-Z).
	vec2 p = vec2( vGround.x, - vGround.z );
	vec2 dFdxP = dFdx( p );
	vec2 dFdyP = dFdy( p );
	float far = 0.25 + 0.4 * smoothstep( 8.0, 45.0, length( vViewPosition ) );
	vec3 albedo = vec3( 0.0 );
	vec3 groundNormal = vec3( 0.0 );
	float groundRoughness = 0.0;
	float total = 0.0;
	${sampleLayer(0, 'x')}
	${sampleLayer(1, 'y')}
	${sampleLayer(2, 'z')}
	${sampleLayer(3, 'w')}
	albedo /= max( total, 1e-4 );
	#ifdef GROUND_TINT
		// Neutral is byte 128, so the factor applies to the stored (sRGB) values: hence the power.
		albedo *= pow( texture2D( uTint, vec2( mapUv.x, 1.0 - mapUv.y ) ).rgb * 2.0, vec3( 2.2 ) );
	#endif
	// Damp ground at the water line. The river bed itself stays light, or no water could look clear.
	float above = vGround.y - uWaterLevel;
	float wet = 1.0 - smoothstep( 0.02, 0.14, above );
	albedo *= 1.0 - 0.32 * wet * smoothstep( - 0.25, 0.0, above );
	diffuseColor.rgb = albedo;
`;

const FRAGMENT_ROUGHNESS = /* glsl */ `
	float roughnessFactor = mix( groundRoughness / max( total, 1e-4 ), 0.45, wet );
`;

const FRAGMENT_NORMAL = /* glsl */ `
	groundNormal /= max( total, 1e-4 );
	vec3 upward = normalize( vGroundNormal );
	vec3 eastward = normalize( vec3( upward.y, - upward.x, 0.0 ) );
	vec3 northward = cross( upward, eastward );
	vec3 worldNormal = eastward * groundNormal.x + northward * groundNormal.y + upward * groundNormal.z;
	normal = normalize( ( viewMatrix * vec4( worldNormal, 0.0 ) ).xyz );
`;

export async function createTerrain(
  level: LevelData,
  assets: AssetStore,
  warn: (text: string) => void,
  mark: (name: string) => void,
): Promise<Terrain> {
  const owned: Texture[] = [];
  const layers: readonly GroundLayer[] = [...level.terrain.channelLayers, level.terrain.baseLayer];
  const { tintUrl } = level.terrain;
  const tintLoad = tintUrl ? assets.texture(tintUrl, { srgb: false }).catch(() => null) : null;
  const maps = await Promise.all(
    layers.map(async (layer, k) => {
      const load = (url: string | null, srgb: boolean) =>
        url === null ? null : assets.texture(url, { srgb, repeat: true }).catch(() => null);
      const [albedo, normal] = await Promise.all([load(layer.albedoUrl, true), load(layer.normalUrl, false)]);
      if (albedo && normal) return { albedo, normal };
      if (layer.albedoUrl) warn(`ground layer "${layer.name}": generated stand-in texture`);
      const generated = createGroundTextures(layer.name, layer.color, 100 + k);
      owned.push(generated.albedo, generated.normal);
      return { albedo: albedo ?? generated.albedo, normal: normal ?? generated.normal };
    }),
  );
  const tint = await tintLoad;
  mark('ground files');
  const splat = splatTexture(level.terrain.splat);
  owned.push(splat);

  const uniforms: Uniforms = {
    uFill: { value: environmentFill(level) },
    uSplat: { value: splat },
    uTint: { value: tint },
    uTile: { value: new Vector4(...layers.map((l) => l.tileSize)) },
    uRoughness: { value: new Vector4(...layers.map((l) => l.roughness)) },
    uInverseSize: { value: 1 / level.bounds.size },
    uWaterLevel: { value: level.water?.level ?? -1e6 },
  };
  maps.forEach((map, k) => {
    uniforms[`uAlbedo${k}`] = { value: map.albedo };
    uniforms[`uNormal${k}`] = { value: map.normal };
  });

  /** Built on first use and kept: switching quality back and forth compiles nothing twice. */
  const materials: Partial<Record<QualityProfile['surfaceDetail'], Material>> = {};
  function createMaterial(full: boolean): Material {
    const material = full
      ? new MeshStandardMaterial({ name: 'ground', metalness: 0 })
      : new MeshLambertMaterial({ name: 'ground-simple' });
    material.defines = {
      ...material.defines,
      ...(tint ? { GROUND_TINT: '' } : {}),
      ...(full ? { GROUND_FULL: '' } : {}),
    };
    patchMaterial(material, {
      key: `ground-${full ? 'full' : 'simple'}${tint ? '-tint' : ''}`,
      uniforms,
      vertex: (source) =>
        replaceOnce(
          replaceOnce(
            source,
            '#include <common>',
            '#include <common>\nvarying vec3 vGround;\nvarying vec3 vGroundNormal;',
          ),
          '#include <begin_vertex>',
          '#include <begin_vertex>\n\tvGround = position;\n\tvGroundNormal = normal;',
        ),
      fragment: (source) => {
        let s = replaceOnce(source, '#include <common>', FRAGMENT_HEAD);
        s = replaceOnce(s, '#include <map_fragment>', FRAGMENT_ALBEDO);
        if (!full) return replaceOnce(s, '#include <lights_fragment_end>', ENVIRONMENT_FILL);
        s = replaceOnce(s, '#include <roughnessmap_fragment>', FRAGMENT_ROUGHNESS);
        return replaceOnce(s, '#include <normal_fragment_maps>', FRAGMENT_NORMAL);
      },
    });
    return material;
  }

  const field = level.heightfield;
  const cells = field.resolution - 1;
  const spans = chunkSpans(cells, Math.round((level.bounds.chunkSize / field.size) * cells));
  const group = new Group();
  group.name = 'terrain';
  const meshes: Mesh[] = [];
  for (const rows of spans) {
    for (const columns of spans) {
      const geometry = buildChunkGeometry(field, columns, rows);
      const mesh = new Mesh(geometry);
      mesh.name = `terrain_${columns[0]}_${rows[0]}`;
      mesh.receiveShadow = true;
      mesh.matrixAutoUpdate = false;
      mesh.renderOrder = GROUND_ORDER;
      meshes.push(mesh);
      group.add(mesh);
    }
  }
  mark('ground mesh');
  return {
    group,
    chunks: meshes.length,
    triangles: cells * cells * 2,
    applyProfile(profile) {
      const full = profile.surfaceDetail === 'full';
      const material = (materials[profile.surfaceDetail] ??= createMaterial(full));
      for (const mesh of meshes) mesh.material = material;
      for (const { albedo, normal } of maps) {
        setAnisotropy(albedo, profile.textureAnisotropy);
        // The simple ground never reads the normal maps, so they need not be sent again for it.
        if (full) setAnisotropy(normal, profile.textureAnisotropy);
      }
    },
    dispose() {
      for (const mesh of meshes) mesh.geometry.dispose();
      for (const texture of owned) texture.dispose();
      for (const material of Object.values(materials)) material.dispose();
    },
  };
}
