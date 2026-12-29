/**
 * All loose bits: dust, chips, sparks, droplets, leaves, smoke, splash rings. One pool, one draw call.
 *
 * A particle's place is a formula of its age (launch speed, linear drag, gravity), so nothing has to
 * be integrated: drawing any moment of simulated time gives the same picture. The quads are turned to
 * the camera in the vertex shader. Blending is "premultiplied", which lets sparks (light is added)
 * and dust (light is covered) share the draw call.
 */
import {
  CustomBlending,
  DynamicDrawUsage,
  InstancedBufferAttribute,
  InstancedBufferGeometry,
  Mesh,
  OneFactor,
  OneMinusSrcAlphaFactor,
  PlaneGeometry,
  ShaderMaterial,
  type Texture,
  UniformsLib,
  UniformsUtils,
} from 'three';
import type { Vec3Like } from '../../core/contracts';
import { clamp } from '../poseMath';
import { Ring } from '../ring';
import { SPRITE_COLUMNS, SPRITE_ROWS } from './sprites';

const GRAVITY = 9.81;

/** Describes one particle at launch. Callers reuse one object. */
export interface ParticleSpec {
  x: number;
  y: number;
  z: number;
  vx: number;
  vy: number;
  vz: number;
  /** Linear drag in 1/s; must be above 0. */
  drag: number;
  /** Multiple of gravity; negative rises like smoke. */
  gravity: number;
  life: number;
  /** Width in metres at the start and at the end. */
  size: number;
  grow: number;
  /** Linear colour as it is seen, light included; above 1 is allowed for sparks. */
  r: number;
  g: number;
  b: number;
  alpha: number;
  /** 0 = covers what is behind it, 1 = adds light. */
  glow: number;
  /** One of `SPRITE`. */
  sprite: number;
  angle: number;
  /** Radians per second. */
  spin: number;
  /** Seconds of flight the quad is stretched along (sparks, droplets). */
  stretch: number;
  /** Lies flat on the ground instead of facing the camera. */
  flat: boolean;
  /** It stops falling at this height. */
  floor: number;
}

export function createParticleSpec(): ParticleSpec {
  return {
    x: 0,
    y: 0,
    z: 0,
    vx: 0,
    vy: 0,
    vz: 0,
    drag: 1,
    gravity: 1,
    life: 1,
    size: 0.05,
    grow: 0.05,
    r: 1,
    g: 1,
    b: 1,
    alpha: 1,
    glow: 0,
    sprite: 0,
    angle: 0,
    spin: 0,
    stretch: 0,
    flat: false,
    floor: -Infinity,
  };
}

/** Field by field: `Object.assign` makes garbage for every number, and a shot launches 20 particles. */
function copySpec(from: ParticleSpec, to: ParticleSpec): void {
  to.x = from.x;
  to.y = from.y;
  to.z = from.z;
  to.vx = from.vx;
  to.vy = from.vy;
  to.vz = from.vz;
  to.drag = from.drag;
  to.gravity = from.gravity;
  to.life = from.life;
  to.size = from.size;
  to.grow = from.grow;
  to.r = from.r;
  to.g = from.g;
  to.b = from.b;
  to.alpha = from.alpha;
  to.glow = from.glow;
  to.sprite = from.sprite;
  to.angle = from.angle;
  to.spin = from.spin;
  to.stretch = from.stretch;
  to.flat = from.flat;
  to.floor = from.floor;
}

/** Place and velocity of a particle at `age` seconds. */
export function particleAt(spec: ParticleSpec, age: number, position: Vec3Like, velocity: Vec3Like): void {
  const { drag } = spec;
  const decay = Math.exp(-drag * age);
  const reach = (1 - decay) / drag;
  const fall = (-GRAVITY * spec.gravity) / drag; // speed it settles at
  position.x = spec.x + spec.vx * reach;
  position.y = spec.y + (spec.vy - fall) * reach + fall * age;
  position.z = spec.z + spec.vz * reach;
  velocity.x = spec.vx * decay;
  velocity.y = (spec.vy - fall) * decay + fall;
  velocity.z = spec.vz * decay;
  if (position.y < spec.floor) {
    position.y = spec.floor;
    velocity.x = velocity.y = velocity.z = 0;
  }
}

const VERTEX = /* glsl */ `
attribute vec4 iPlace; // position, size
attribute vec4 iColor; // rgb, alpha
attribute vec4 iLook; // angle, sprite, glow, flat
attribute vec3 iStretch;
varying vec2 vUvCell;
varying vec4 vColor4;
varying float vGlow;
#include <common>
#include <fog_pars_vertex>
void main() {
	vec2 corner = position.xy;
	float c = cos( iLook.x );
	float s = sin( iLook.x );
	vec3 mvPosition;
	if ( iLook.w > 0.5 ) {
		vec2 turned = mat2( c, s, -s, c ) * corner * iPlace.w;
		mvPosition = ( modelViewMatrix * vec4( iPlace.xyz + vec3( turned.x, 0.0, - turned.y ), 1.0 ) ).xyz;
	} else {
		mvPosition = ( modelViewMatrix * vec4( iPlace.xyz, 1.0 ) ).xyz;
		vec2 along = ( modelViewMatrix * vec4( iStretch, 0.0 ) ).xy;
		float extra = length( along );
		if ( extra > 1e-5 ) {
			along /= extra;
			corner = along * corner.y * ( iPlace.w + extra ) + vec2( along.y, -along.x ) * corner.x * iPlace.w;
		} else {
			corner = mat2( c, s, -s, c ) * corner * iPlace.w;
		}
		mvPosition.xy += corner;
	}
	float cell = iLook.y;
	vec2 grid = vec2( ${SPRITE_COLUMNS.toFixed(1)}, ${SPRITE_ROWS.toFixed(1)} );
	vUvCell = ( vec2( mod( cell, grid.x ), floor( cell / grid.x ) ) + uv ) / grid;
	vColor4 = iColor;
	vGlow = iLook.z;
	gl_Position = projectionMatrix * vec4( mvPosition, 1.0 );
	#ifdef USE_FOG
		vFogDepth = length( mvPosition ); // as in src/world/fog.ts
	#endif
}
`;

const FRAGMENT = /* glsl */ `
uniform sampler2D map;
varying vec2 vUvCell;
varying vec4 vColor4;
varying float vGlow;
#include <common>
#include <fog_pars_fragment>
void main() {
	vec4 texel = texture2D( map, vUvCell );
	float alpha = texel.a * vColor4.a;
	if ( alpha < 0.004 ) discard;
	gl_FragColor = vec4( texel.rgb * vColor4.rgb, 1.0 );
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	float clear = 1.0;
	#ifdef USE_FOG
		#ifdef FOG_EXP2
			clear = exp( - fogDensity * vFogDepth );
		#else
			clear = 1.0 - smoothstep( fogNear, fogFar, vFogDepth );
		#endif
		gl_FragColor.rgb = mix( fogColor * ( 1.0 - vGlow ), gl_FragColor.rgb, clear );
	#endif
	gl_FragColor = vec4( gl_FragColor.rgb * alpha, alpha * ( 1.0 - vGlow ) );
}
`;

export class Particles {
  readonly mesh: Mesh<InstancedBufferGeometry, ShaderMaterial>;
  private readonly ring: Ring;
  private readonly specs: ParticleSpec[];
  private readonly bornAt: Float64Array;
  private readonly place: InstancedBufferAttribute;
  private readonly color: InstancedBufferAttribute;
  private readonly look: InstancedBufferAttribute;
  private readonly stretch: InstancedBufferAttribute;
  private readonly buffers: readonly InstancedBufferAttribute[];
  private readonly position = { x: 0, y: 0, z: 0 };
  private readonly velocity = { x: 0, y: 0, z: 0 };
  /** Nothing is alive after this moment, so idle frames cost nothing. */
  private quietAt = -Infinity;

  constructor(size: number, limit: number, sprites: Texture) {
    this.ring = new Ring(size, limit);
    this.specs = Array.from({ length: size }, createParticleSpec);
    this.bornAt = new Float64Array(size).fill(-Infinity);
    const quad = new PlaneGeometry(1, 1);
    const geometry = new InstancedBufferGeometry();
    geometry.setIndex(quad.index);
    geometry.setAttribute('position', quad.getAttribute('position'));
    geometry.setAttribute('uv', quad.getAttribute('uv'));
    const attribute = (name: string, width: number) => {
      const buffer = new InstancedBufferAttribute(new Float32Array(size * width), width);
      buffer.setUsage(DynamicDrawUsage);
      geometry.setAttribute(name, buffer);
      return buffer;
    };
    this.place = attribute('iPlace', 4);
    this.color = attribute('iColor', 4);
    this.look = attribute('iLook', 4);
    this.stretch = attribute('iStretch', 3);
    this.buffers = [this.place, this.color, this.look, this.stretch];
    geometry.instanceCount = 0;
    const material = new ShaderMaterial({
      name: 'particles',
      vertexShader: VERTEX,
      fragmentShader: FRAGMENT,
      uniforms: UniformsUtils.merge([UniformsLib.fog, { map: { value: null } }]),
      fog: true,
      transparent: true,
      depthWrite: false,
      blending: CustomBlending,
      blendSrc: OneFactor,
      blendDst: OneMinusSrcAlphaFactor,
      premultipliedAlpha: true,
    });
    material.uniforms.map!.value = sprites;
    this.mesh = new Mesh(geometry, material);
    this.mesh.name = 'particles';
    this.mesh.frustumCulled = false;
    this.mesh.visible = false;
    this.mesh.renderOrder = 20;
  }

  /** Launches a copy of `spec` at simulated time `at`. */
  spawn(spec: ParticleSpec, at: number): void {
    const slot = this.ring.next();
    copySpec(spec, this.specs[slot]!);
    this.bornAt[slot] = at;
    this.quietAt = Math.max(this.quietAt, at + spec.life);
  }

  setLimit(limit: number): void {
    if (this.ring.setLimit(limit)) this.clear();
  }

  clear(): void {
    this.ring.clear();
    this.bornAt.fill(-Infinity);
    this.quietAt = -Infinity;
  }

  alive(time: number): number {
    if (time >= this.quietAt) return 0;
    let count = 0;
    for (let i = 0; i < this.ring.count; i += 1) {
      const age = time - this.bornAt[i]!;
      if (age >= 0 && age < this.specs[i]!.life) count += 1;
    }
    return count;
  }

  /** Fills the instance buffers for simulated time `time`. */
  update(time: number): void {
    const { mesh, position, velocity } = this;
    if (time >= this.quietAt) {
      mesh.visible = false;
      return;
    }
    const place = this.place.array;
    const color = this.color.array;
    const look = this.look.array;
    const stretch = this.stretch.array;
    let n = 0;
    for (let i = 0; i < this.ring.count; i += 1) {
      const spec = this.specs[i]!;
      const age = time - this.bornAt[i]!;
      if (age < 0 || age >= spec.life) continue;
      particleAt(spec, age, position, velocity);
      const t = age / spec.life;
      const a = n * 4;
      place[a] = position.x;
      place[a + 1] = position.y;
      place[a + 2] = position.z;
      // Clouds shoot out and then hang.
      place[a + 3] = spec.size + (spec.grow - spec.size) * (1 - (1 - t) * (1 - t));
      color[a] = spec.r;
      color[a + 1] = spec.g;
      color[a + 2] = spec.b;
      color[a + 3] = spec.alpha * clamp((1 - t) * 1.6, 0, 1);
      look[a] = spec.angle + spec.spin * age;
      look[a + 1] = spec.sprite;
      look[a + 2] = spec.glow;
      look[a + 3] = spec.flat ? 1 : 0;
      const s = n * 3;
      stretch[s] = velocity.x * spec.stretch;
      stretch[s + 1] = velocity.y * spec.stretch;
      stretch[s + 2] = velocity.z * spec.stretch;
      n += 1;
    }
    mesh.visible = n > 0;
    mesh.geometry.instanceCount = n;
    for (const buffer of this.buffers) {
      buffer.clearUpdateRanges();
      buffer.addUpdateRange(0, n * buffer.itemSize);
      buffer.needsUpdate = true;
    }
  }

  dispose(): void {
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
}
