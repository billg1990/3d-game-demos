/**
 * Tracers: a thin streak of light that runs from the muzzle to where the bullet goes. The bullet
 * itself arrives at once; the streak only shows the way. One draw call for all.
 */
import {
  AdditiveBlending,
  Color,
  DoubleSide,
  DynamicDrawUsage,
  InstancedBufferAttribute,
  InstancedBufferGeometry,
  Mesh,
  PlaneGeometry,
  ShaderMaterial,
  UniformsLib,
  UniformsUtils,
  type Vector3,
} from 'three';
import type { Vec3Like } from '../../core/contracts';
import { Ring } from '../ring';

export const TRACER_TUNING = {
  /** Slower than a bullet: at the real 900 m/s no display frame would ever catch it. */
  speed: 420,
  /** Metres of streak, and how long after its arrival it still glows. */
  length: 14,
  afterglow: 0.02,
  /** Metres it stays away from the muzzle, so that the flash does not hide it. */
  gap: 0.3,
};

const SIZE = 8;

const VERTEX = /* glsl */ `
attribute vec3 iFrom;
attribute vec3 iTo;
attribute float iGlow;
varying vec2 vPlace;
varying float vGlow;
#include <common>
#include <fog_pars_vertex>
void main() {
	vec3 from = ( viewMatrix * vec4( iFrom, 1.0 ) ).xyz;
	vec3 to = ( viewMatrix * vec4( iTo, 1.0 ) ).xyz;
	vec3 mvPosition = mix( from, to, uv.x );
	vec3 side = normalize( cross( to - from, mvPosition ) + vec3( 1e-6, 0.0, 0.0 ) );
	// Never thinner than about a pixel and a half on screen, or it would crumble into dots.
	float halfWidth = max( 0.008, - mvPosition.z * 0.0014 );
	mvPosition += side * position.y * 2.0 * halfWidth;
	vPlace = vec2( uv.x, position.y * 2.0 );
	vGlow = iGlow;
	gl_Position = projectionMatrix * vec4( mvPosition, 1.0 );
	#ifdef USE_FOG
		vFogDepth = length( mvPosition ); // as in src/world/fog.ts
	#endif
}
`;

const FRAGMENT = /* glsl */ `
uniform vec3 color;
varying vec2 vPlace;
varying float vGlow;
#include <common>
#include <fog_pars_fragment>
void main() {
	float across = 1.0 - vPlace.y * vPlace.y;
	// Seen from behind the rifle the first two metres are most of its length on screen: no slow fade-in.
	float along = smoothstep( 0.0, 0.06, vPlace.x ) * smoothstep( 1.0, 0.94, vPlace.x );
	float heat = across * across * along * vGlow;
	#ifdef FOG_EXP2
		heat *= exp( - fogDensity * vFogDepth );
	#endif
	gl_FragColor = vec4( color * heat, 1.0 );
}
`;

export class Tracers {
  readonly mesh: Mesh<InstancedBufferGeometry, ShaderMaterial>;
  private readonly ring = new Ring(SIZE);
  private readonly from = new Float32Array(SIZE * 3);
  private readonly direction = new Float32Array(SIZE * 3);
  private readonly reach = new Float32Array(SIZE);
  private readonly bornAt = new Float64Array(SIZE).fill(-Infinity);
  private readonly start: InstancedBufferAttribute;
  private readonly end: InstancedBufferAttribute;
  private readonly glow: InstancedBufferAttribute;

  constructor() {
    const quad = new PlaneGeometry(1, 1);
    const geometry = new InstancedBufferGeometry();
    geometry.setIndex(quad.index);
    geometry.setAttribute('position', quad.getAttribute('position'));
    geometry.setAttribute('uv', quad.getAttribute('uv'));
    const attribute = (name: string, width: number) => {
      const buffer = new InstancedBufferAttribute(new Float32Array(SIZE * width), width);
      buffer.setUsage(DynamicDrawUsage);
      geometry.setAttribute(name, buffer);
      return buffer;
    };
    this.start = attribute('iFrom', 3);
    this.end = attribute('iTo', 3);
    this.glow = attribute('iGlow', 1);
    geometry.instanceCount = 0;
    const material = new ShaderMaterial({
      name: 'tracers',
      vertexShader: VERTEX,
      fragmentShader: FRAGMENT,
      uniforms: UniformsUtils.merge([UniformsLib.fog, { color: { value: new Color(2, 1.35, 0.6) } }]),
      fog: true,
      transparent: true,
      depthWrite: false,
      blending: AdditiveBlending,
      side: DoubleSide, // which side faces the camera depends on where the bullet goes
      toneMapped: false,
    });
    this.mesh = new Mesh(geometry, material);
    this.mesh.name = 'tracers';
    this.mesh.frustumCulled = false;
    this.mesh.visible = false;
    this.mesh.renderOrder = 21;
  }

  spawn(from: Vector3, to: Vec3Like, at: number): void {
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const dz = to.z - from.z;
    const distance = Math.hypot(dx, dy, dz);
    if (distance < 1.5) return; // point blank: nothing to see
    const slot = this.ring.next();
    from.toArray(this.from, slot * 3);
    this.direction.set([dx / distance, dy / distance, dz / distance], slot * 3);
    this.reach[slot] = distance;
    this.bornAt[slot] = at;
  }

  update(time: number): void {
    const { speed, length, afterglow, gap } = TRACER_TUNING;
    let n = 0;
    for (let i = 0; i < SIZE; i += 1) {
      const age = time - this.bornAt[i]!;
      const reach = this.reach[i]!;
      const flight = (reach + length) / speed;
      if (age < 0 || age > flight + afterglow) continue;
      const head = Math.min(age * speed + length, reach);
      const tail = Math.max(Math.min(age * speed, reach - 0.5), gap);
      if (head <= tail) continue;
      for (let k = 0; k < 3; k += 1) {
        const origin = this.from[i * 3 + k]!;
        const direction = this.direction[i * 3 + k]!;
        this.start.array[n * 3 + k] = origin + direction * tail;
        this.end.array[n * 3 + k] = origin + direction * head;
      }
      this.glow.array[n] = Math.min(1, (flight + afterglow - age) / afterglow);
      n += 1;
    }
    this.mesh.visible = n > 0;
    this.mesh.geometry.instanceCount = n;
    if (n > 0) this.start.needsUpdate = this.end.needsUpdate = this.glow.needsUpdate = true;
  }

  clear(): void {
    this.bornAt.fill(-Infinity);
  }

  dispose(): void {
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
}
