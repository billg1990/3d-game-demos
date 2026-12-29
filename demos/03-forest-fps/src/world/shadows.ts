/**
 * One shadow map that follows the camera.
 *
 * An orthographic box of half-size `shadowDistance` is centred a little ahead of the camera and moved
 * in whole shadow texels, so shadow edges stand still while the player walks. three.js r188 has no
 * `PCFSoftShadowMap` any more; `PCFShadowMap` is the filtered kind (hardware comparison, five rotated
 * taps).
 */
import {
  type DirectionalLight,
  Matrix4,
  PCFShadowMap,
  type PerspectiveCamera,
  ShaderChunk,
  Vector3,
  type WebGLRenderer,
} from 'three';
import type { QualityProfile } from '../core/contracts';
import { replaceOnce } from './glsl';

/** Objects on this layer cast shadows but are invisible to the player's camera. */
export const SHADOW_ONLY_LAYER = 1;

/** Distance from the box centre to the light: tall trees between the sun and the box still cast. */
const LIGHT_DISTANCE = 90;
const DEPTH_RANGE = 190;

let fadeInstalled = false;

/** Lets shadows fade out over the outer 15 % of the covered area instead of ending at a line. */
function installShadowFade(): void {
  if (fadeInstalled) return;
  fadeInstalled = true;
  // three turns the five taps by per-pixel noise, which shows as a dot pattern in wide shadow edges.
  // Unturned, the hardware's bilinear comparison already gives a smooth ramp at this radius.
  ShaderChunk.shadowmap_pars_fragment = replaceOnce(
    ShaderChunk.shadowmap_pars_fragment,
    'float phi = interleavedGradientNoise( gl_FragCoord.xy ) * PI2;',
    'float phi = 0.0;',
  );
  // `) * 0.2;` ends the five-tap average in `getShadow`. (Short on purpose: three's published build
  // strips comments and blank lines from the shader text its sources show.)
  ShaderChunk.shadowmap_pars_fragment = replaceOnce(
    ShaderChunk.shadowmap_pars_fragment,
    ') * 0.2;',
    `) * 0.2;
				vec2 fromCentre = abs( shadowCoord.xy * 2.0 - 1.0 );
				shadow = mix( shadow, 1.0, smoothstep( 0.85, 1.0, max( fromCentre.x, fromCentre.y ) ) );`,
  );
}

export interface ShadowRig {
  readonly enabled: boolean;
  /** Changes every time the covered area moves or changes size. */
  readonly version: number;
  /** Centre of the covered area. */
  readonly center: Vector3;
  applyProfile(profile: QualityProfile): void;
  /** Moves the box to the camera. Call before three.js draws the shadow map. */
  follow(camera: PerspectiveCamera): void;
  /** True when a sphere can throw a shadow into the covered area. */
  touches(x: number, y: number, z: number, radius: number): boolean;
  dispose(): void;
}

export function createShadowRig(renderer: WebGLRenderer, sun: DirectionalLight): ShadowRig {
  installShadowFade();
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;

  const direction = sun.position.clone().normalize();
  // Axes of the shadow box: the same ones three.js derives in `lookAt` for the shadow camera.
  const basis = new Matrix4().lookAt(direction, new Vector3(), new Vector3(0, 1, 0));
  const right = new Vector3().setFromMatrixColumn(basis, 0);
  const up = new Vector3().setFromMatrixColumn(basis, 1);
  const center = new Vector3();
  const wanted = new Vector3();
  const ahead = new Vector3();
  const shadow = sun.shadow;
  shadow.camera.near = 1;
  shadow.camera.far = DEPTH_RANGE;
  shadow.camera.layers.enable(SHADOW_ONLY_LAYER);
  shadow.bias = -0.0004;
  shadow.normalBias = 0.05;
  shadow.radius = 1.6;

  let half = 0;
  let size = 0;
  let version = 0;
  let lastU = NaN;
  let lastV = NaN;

  function releaseMap(): void {
    shadow.map?.depthTexture?.dispose();
    shadow.map?.dispose();
    shadow.map = null;
  }

  return {
    get enabled() {
      return size > 0;
    },
    get version() {
      return version;
    },
    center,
    applyProfile(profile) {
      const nextSize = profile.shadowMapSize;
      const nextHalf = profile.shadowDistance;
      if (nextSize === size && nextHalf === half) return;
      size = nextSize;
      half = nextHalf;
      version++;
      lastU = NaN;
      releaseMap();
      sun.castShadow = size > 0;
      if (size === 0) return;
      shadow.mapSize.set(size, size);
      shadow.camera.left = shadow.camera.bottom = -half;
      shadow.camera.right = shadow.camera.top = half;
      shadow.camera.updateProjectionMatrix();
    },
    follow(camera) {
      if (size === 0) return;
      camera.getWorldDirection(ahead);
      ahead.y = 0;
      // Looking straight down there is no "ahead"; the box then stays around the camera.
      if (ahead.lengthSq() > 1e-4) ahead.normalize();
      wanted.copy(camera.position).addScaledVector(ahead, half * 0.55);
      const texel = (2 * half) / size;
      const u = Math.round(wanted.dot(right) / texel);
      const v = Math.round(wanted.dot(up) / texel);
      const w = Math.round(wanted.dot(direction));
      if (u === lastU && v === lastV) return;
      lastU = u;
      lastV = v;
      version++;
      center
        .set(0, 0, 0)
        .addScaledVector(right, u * texel)
        .addScaledVector(up, v * texel)
        .addScaledVector(direction, w);
      sun.target.position.copy(center);
      sun.position.copy(center).addScaledVector(direction, LIGHT_DISTANCE);
      sun.updateMatrixWorld();
      sun.target.updateMatrixWorld();
    },
    touches(x, y, z, radius) {
      const dx = x - center.x;
      const dy = y - center.y;
      const dz = z - center.z;
      return (
        Math.abs(dx * right.x + dy * right.y + dz * right.z) < half + radius &&
        Math.abs(dx * up.x + dy * up.y + dz * up.z) < half + radius
      );
    },
    dispose() {
      releaseMap();
      sun.castShadow = false;
    },
  };
}
