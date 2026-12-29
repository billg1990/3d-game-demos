/**
 * The sky: drawn behind everything on the far plane, from the map's three sky colours or its panorama, with a
 * sun disc, and the environment map built from it (reflections on the rifle, soft ambient light).
 *
 * Sky and fog colours in the map are the colours to SEE, so the dome is not tone mapped. three.js
 * treats fog the same way (it is mixed in after tone mapping), which is what lets the far terrain
 * melt into the horizon.
 */
import {
  BufferAttribute,
  BufferGeometry,
  DoubleSide,
  LinearFilter,
  Mesh,
  PMREMGenerator,
  Scene,
  ShaderMaterial,
  type Texture,
  Vector3,
  type WebGLRenderer,
  type WebGLRenderTarget,
} from 'three';
import type { LevelData } from '../core/contracts';
import { GLSL_NOISE, toColor } from './glsl';

const VERTEX = /* glsl */ `
varying vec3 vDirection;
void main() {
	// One triangle that covers the screen, on the far plane. (A real dome has corners that can lie
	// exactly in the camera's plane, w = 0, and software renderers draw garbage then.)
	gl_Position = vec4( position.xy, 0.999999, 1.0 );
	vec2 eye = ( position.xy + projectionMatrix[ 2 ].xy ) / vec2( projectionMatrix[ 0 ][ 0 ], projectionMatrix[ 1 ][ 1 ] );
	vDirection = vec3( eye, -1.0 ) * mat3( viewMatrix ); // times the transpose: view to world
}
`;

const FRAGMENT = /* glsl */ `
#include <common>
varying vec3 vDirection;
uniform vec3 uZenith;
uniform vec3 uHorizon;
uniform vec3 uGround;
uniform vec3 uFog;
uniform vec3 uSunDirection;
uniform vec3 uSunColor;
uniform float uSunCos;
uniform float uTime;
#ifdef SKY_TEXTURE
	uniform sampler2D uPanorama;
#endif
${GLSL_NOISE}

void main() {
	vec3 d = normalize( vDirection );
	float sunDot = dot( d, uSunDirection );
	float height = max( d.y, 0.0 );

	#ifdef SKY_TEXTURE
		// Image centre = north (-Z), east (+X) at 3/4 of the width; three.js puts v = 1 at the top row.
		vec2 uv = vec2( 0.5 + atan( d.x, - d.z ) / PI2, 0.5 + asin( clamp( d.y, -1.0, 1.0 ) ) / PI );
		vec3 color = texture2D( uPanorama, uv ).rgb;
	#else
		vec3 color = mix( uHorizon, uZenith, pow( height, 0.55 ) );
		// Fair-weather clouds on a flat layer.
		vec2 layer = d.xz / ( height + 0.14 ) * 1.05 + uTime * 0.0035;
		float density = worldFbm( layer * 1.3 + 3.7 );
		float lit = worldFbm( layer * 1.3 + 3.7 + uSunDirection.xz * 0.22 );
		float cover = smoothstep( 0.5, 0.72, density ) * smoothstep( 0.03, 0.22, height );
		vec3 cloud = mix( vec3( 0.62, 0.68, 0.76 ), vec3( 0.98, 0.96, 0.92 ), saturate( 0.75 + ( density - lit ) * 3.5 ) );
		color = mix( color, cloud, cover * 0.88 );
	#endif

	// Haze: the horizon has exactly the fog colour, so distance and sky meet without a line.
	color = mix( uFog, color, smoothstep( 0.0, 0.2, d.y ) );

	// Sun glow and disc.
	float up = smoothstep( -0.02, 0.05, d.y );
	color += uSunColor * up * ( 0.10 * pow( saturate( sunDot ), 10.0 ) + 0.35 * pow( saturate( sunDot ), 260.0 ) );
	color = mix( color, vec3( 1.0, 0.99, 0.94 ), smoothstep( uSunCos - 0.00006, uSunCos + 0.00002, sunDot ) );

	#ifdef SKY_ENVIRONMENT
		// What the rifle and the leaves "see": a ring of dark trees around the sky, ground below.
		float treeline = 0.24 + 0.16 * worldNoise( vec2( atan( d.x, d.z ) * 5.0, 1.0 ) );
		vec3 trees = mix( uGround, vec3( 0.045, 0.075, 0.03 ), 0.6 );
		color = mix( trees, color, smoothstep( treeline - 0.08, treeline + 0.1, d.y ) );
		color = mix( uGround * 0.8, color, smoothstep( -0.1, 0.05, d.y ) );
	#endif

	gl_FragColor = vec4( color, 1.0 );
	#include <colorspace_fragment>
}
`;

export interface Sky {
  dome: Mesh;
  /** Prefiltered environment map made from the same sky. */
  readonly environment: Texture;
  /** Draws it again, into a new texture: its content is lost with the graphics context. */
  rebuildEnvironment(): void;
  setTime(seconds: number): void;
  dispose(): void;
}

export function createSky(renderer: WebGLRenderer, level: LevelData, panorama: Texture | null): Sky {
  const { sky, sun, fog } = level;
  if (panorama) {
    // One texel row and column of blur at most: mipmaps would draw a seam where u wraps around.
    panorama.generateMipmaps = false;
    panorama.minFilter = LinearFilter;
    panorama.needsUpdate = true;
  }
  const uniforms = {
    uZenith: { value: toColor(sky.zenithColor) },
    uHorizon: { value: toColor(sky.horizonColor) },
    uGround: { value: toColor(sky.groundColor) },
    uFog: { value: toColor(fog.density > 0 ? fog.color : sky.horizonColor) },
    uSunDirection: { value: new Vector3(sun.direction.x, sun.direction.y, sun.direction.z) },
    uSunColor: { value: toColor(sun.color) },
    uSunCos: { value: Math.cos(((sky.sunDiscDeg / 2) * Math.PI) / 180) },
    uTime: { value: 0 },
    uPanorama: { value: panorama },
  };
  const makeMaterial = (environment: boolean) =>
    new ShaderMaterial({
      name: environment ? 'sky-environment' : 'sky',
      uniforms,
      defines: {
        ...(panorama ? { SKY_TEXTURE: '' } : {}),
        ...(environment ? { SKY_ENVIRONMENT: '' } : {}),
      },
      vertexShader: VERTEX,
      fragmentShader: FRAGMENT,
      side: DoubleSide,
      depthWrite: false,
      toneMapped: false,
      fog: false,
    });

  const geometry = new BufferGeometry();
  geometry.setAttribute(
    'position',
    new BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3),
  );
  const material = makeMaterial(false);
  const dome = new Mesh(geometry, material);
  dome.name = 'sky';
  dome.frustumCulled = false;
  // After everything opaque: the depth test then skips the covered pixels.
  dome.renderOrder = 1000;

  /** Draws the sky into a texture and blurs it into an environment map. */
  function buildEnvironment(): WebGLRenderTarget {
    const envMaterial = makeMaterial(true);
    const envScene = new Scene();
    const envDome = new Mesh(geometry, envMaterial);
    envDome.frustumCulled = false;
    envScene.add(envDome);
    const pmrem = new PMREMGenerator(renderer);
    const result = pmrem.fromScene(envScene, 0.01, 0.1, 10);
    pmrem.dispose();
    envMaterial.dispose();
    return result;
  }
  let target = buildEnvironment();

  return {
    dome,
    get environment() {
      return target.texture;
    },
    rebuildEnvironment() {
      target.dispose();
      target = buildEnvironment();
    },
    setTime(seconds) {
      uniforms.uTime.value = seconds;
    },
    dispose() {
      geometry.dispose();
      material.dispose();
      target.dispose();
    },
  };
}
