/**
 * Bullet marks: quads laid on whatever was hit, all in one draw call. The oldest fades away when the
 * pool is full. A mark on a moving plate remembers its owner and its place on it, and moves along.
 *
 * Bullets are tested against simple shapes (a trunk is a cylinder, the ground is a smooth surface),
 * while the drawn surface is a mesh that may stand out a few centimetres. Every mark therefore gets
 * a "reach": it is drawn as if it were that much closer to the eye, so the bark cannot swallow it.
 */
import {
  DynamicDrawUsage,
  InstancedBufferAttribute,
  InstancedMesh,
  Matrix4,
  MeshLambertMaterial,
  PlaneGeometry,
  type Texture,
  type WebGLProgramParametersWithUniforms,
} from 'three';
import type { Vec3Like } from '../../core/contracts';
import { surfaceMatrix } from '../poseMath';
import { Ring } from '../ring';
import { MARK_COLUMNS, MARK_ROWS, type MarkKind } from './sprites';

/** The last marks before the pool wraps round are half gone already, so none pops away. */
const FADE_SLOTS = 6;

export interface MarkStyle {
  readonly kind: MarkKind;
  /** Width of the quad in metres; the hole in the middle is about a third of it. */
  readonly size: number;
  /** Metres above the surface along its normal. */
  readonly lift: number;
  /** Metres by which the drawn surface may stand out in front of the tested one. */
  readonly reach: number;
  /** Largest turn from upright in radians: wood keeps its grain direction. */
  readonly turn: number;
}

function insert(source: string, anchor: string, addition: string): string {
  if (!source.includes(anchor)) throw new Error(`bullet marks: "${anchor}" not found (three.js changed?)`);
  return source.replace(anchor, () => `${anchor}\n${addition}`);
}

/** Per mark: the cell of the texture, the fade and the reach. */
function patch(shader: WebGLProgramParametersWithUniforms): void {
  shader.vertexShader = insert(
    shader.vertexShader,
    '#include <common>',
    'attribute vec4 iMark; // column, row, fade, reach\nvarying vec2 vMarkUv;\nvarying float vMarkFade;',
  );
  shader.vertexShader = insert(
    shader.vertexShader,
    '#include <project_vertex>',
    `vMarkUv = ( iMark.xy + uv ) / vec2( ${MARK_COLUMNS.toFixed(1)}, ${MARK_ROWS.toFixed(1)} );
	vMarkFade = iMark.z;
	{
		// Same place on screen, but the depth of a point nearer to the eye.
		float distance = max( length( mvPosition.xyz ), 1e-3 );
		vec4 nearer = projectionMatrix * vec4( mvPosition.xyz * max( 1.0 - iMark.w / distance, 0.3 ), 1.0 );
		gl_Position.z = nearer.z / nearer.w * gl_Position.w;
	}`,
  );
  shader.fragmentShader = insert(
    shader.fragmentShader,
    '#include <common>',
    'uniform sampler2D markMap;\nvarying vec2 vMarkUv;\nvarying float vMarkFade;',
  );
  shader.fragmentShader = insert(
    shader.fragmentShader,
    '#include <map_fragment>',
    `{
		vec4 mark = texture2D( markMap, vMarkUv );
		diffuseColor.rgb *= mark.rgb;
		diffuseColor.a *= mark.a * vMarkFade;
		if ( diffuseColor.a < 0.01 ) discard;
	}`,
  );
}

export class Marks {
  readonly mesh: InstancedMesh<PlaneGeometry, MeshLambertMaterial>;
  private readonly ring: Ring;
  private readonly data: InstancedBufferAttribute;
  /** Index of the owner per slot, -1 for the world. */
  private readonly owners: Int16Array;
  private readonly local: Matrix4[];

  constructor(size: number, limit: number, texture: Texture) {
    this.ring = new Ring(size, limit);
    this.owners = new Int16Array(size).fill(-1);
    this.local = Array.from({ length: size }, () => new Matrix4());
    const material = new MeshLambertMaterial({ transparent: true, depthWrite: false });
    material.name = 'bullet-marks';
    material.onBeforeCompile = (shader) => {
      shader.uniforms.markMap = { value: texture };
      patch(shader);
    };
    material.customProgramCacheKey = () => 'bullet-marks';
    const geometry = new PlaneGeometry(1, 1);
    this.data = new InstancedBufferAttribute(new Float32Array(size * 4), 4);
    this.data.setUsage(DynamicDrawUsage);
    geometry.setAttribute('iMark', this.data);
    this.mesh = new InstancedMesh(geometry, material, size);
    this.mesh.instanceMatrix.setUsage(DynamicDrawUsage);
    this.mesh.name = 'bullet-marks';
    this.mesh.count = 0;
    this.mesh.frustumCulled = false;
    this.mesh.receiveShadow = true;
    this.mesh.renderOrder = 5;
  }

  get count(): number {
    return this.ring.count;
  }

  /** Marks on this owner (for tests). */
  countOn(owner: number): number {
    let n = 0;
    for (let i = 0; i < this.ring.count; i += 1) if (this.owners[i] === owner) n += 1;
    return n;
  }

  /**
   * Adds a mark. For an owner >= 0 `point` and `normal` are in the owner's space and `ownerMatrix`
   * is its current place in the world. `roll` and `variant` are random numbers from 0 to 1.
   */
  add(
    style: MarkStyle,
    point: Vec3Like,
    normal: Vec3Like,
    roll: number,
    variant: number,
    owner = -1,
    ownerMatrix: Matrix4 | null = null,
  ): void {
    const slot = this.ring.next();
    const local = this.local[slot]!;
    surfaceMatrix(point, normal, (roll * 2 - 1) * style.turn, style.size, style.lift, local);
    this.owners[slot] = owner;
    const values = this.data.array;
    values[slot * 4] = style.kind;
    values[slot * 4 + 1] = Math.min(Math.floor(variant * MARK_ROWS), MARK_ROWS - 1);
    values[slot * 4 + 3] = style.reach;
    for (let i = 0; i < this.ring.count; i += 1) {
      values[i * 4 + 2] = Math.min((this.ring.remaining(i) + 1) / FADE_SLOTS, 1);
    }
    this.data.needsUpdate = true;
    world.copy(local);
    if (ownerMatrix) world.premultiply(ownerMatrix);
    this.mesh.setMatrixAt(slot, world);
    this.mesh.instanceMatrix.needsUpdate = true;
    this.mesh.count = this.ring.count;
  }

  /** The owner has moved: carry its marks along. */
  follow(owner: number, ownerMatrix: Matrix4): void {
    let moved = false;
    for (let i = 0; i < this.ring.count; i += 1) {
      if (this.owners[i] !== owner) continue;
      this.mesh.setMatrixAt(i, world.multiplyMatrices(ownerMatrix, this.local[i]!));
      moved = true;
    }
    if (moved) this.mesh.instanceMatrix.needsUpdate = true;
  }

  setLimit(limit: number): void {
    if (this.ring.setLimit(limit)) this.clear();
  }

  clear(): void {
    this.ring.clear();
    this.mesh.count = 0;
  }

  dispose(): void {
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
    this.mesh.dispose();
  }
}

const world = new Matrix4();
