/**
 * The muzzle flash: a star and two crossed tongues of flame at the muzzle (one draw call), a light on
 * the rifle itself, and a light in the world that makes nearby trunks and grass flare up.
 */
import {
  AdditiveBlending,
  BufferGeometry,
  DoubleSide,
  Float32BufferAttribute,
  Mesh,
  MeshBasicMaterial,
  type Object3D,
  PointLight,
  type Texture,
  type Vector3,
} from 'three';
import type { Rng } from '../../core/contracts';
import type { LoadedFlash } from '../extras';

export const FLASH_TUNING = {
  /** Seconds the flame is visible, and the light (it dies away more slowly to the eye). */
  flame: 0.05,
  light: 0.085,
  /** Metres: width of the star, length and width of the tongues. */
  star: 0.17,
  length: 0.24,
  width: 0.11,
  /** Size when aimed. The optic hides the middle; only the tips show, left, right and below. */
  aimedSize: 0.95,
  /** Candela at the peak: in the world, and on the rifle. */
  worldLight: 34,
  worldReach: 18,
  rifleLight: 0.55,
  /** Radians a picture that came with the rifle may be rolled; the game's own turns all the way round. */
  sheetRoll: 0.17,
} as const;

/** Four corners as two triangles; `cell` picks the half of the texture. */
function quad(positions: number[], uvs: number[], corners: number[][], cell: number): void {
  const at = [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ];
  for (const i of [0, 1, 2, 0, 2, 3]) {
    positions.push(...corners[i]!);
    uvs.push((cell + at[i]![0]!) / 2, at[i]![1]!);
  }
}

interface FlashSizes {
  star: number;
  length: number;
  width: number;
  /** Metres of the side view that lie behind the muzzle. */
  behind: number;
}

function createFlashGeometry({ star, length, width, behind }: FlashSizes): BufferGeometry {
  const s = star / 2;
  const w = width / 2;
  const near = behind;
  const far = behind - length;
  const positions: number[] = [];
  const uvs: number[] = [];
  quad(positions, uvs, [[-s, -s, -0.03], [s, -s, -0.03], [s, s, -0.03], [-s, s, -0.03]], 0); // prettier-ignore
  quad(positions, uvs, [[-w, 0, near], [-w, 0, far], [w, 0, far], [w, 0, near]], 1); // prettier-ignore
  quad(positions, uvs, [[0, -w, near], [0, -w, far], [0, w, far], [0, w, near]], 1); // prettier-ignore
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new Float32BufferAttribute(positions, 3));
  geometry.setAttribute('uv', new Float32BufferAttribute(uvs, 2));
  return geometry;
}

export class MuzzleFlash {
  readonly worldLight: PointLight;
  private readonly rifleLight: PointLight;
  private readonly flame: Mesh<BufferGeometry, MeshBasicMaterial>;
  private firedAt = -Infinity;
  private size = 1;
  private readonly roll: number;

  /** `sheet`: a picture with variants that came with the rifle, or null for the game's own `painted`. */
  constructor(
    painted: Texture,
    muzzle: Object3D,
    private readonly sheet: LoadedFlash | null = null,
  ) {
    const texture = sheet?.texture ?? painted;
    if (sheet) texture.repeat.y = 1 / sheet.rows;
    this.roll = sheet ? FLASH_TUNING.sheetRoll : Math.PI;
    const length = sheet?.sheet.length ?? FLASH_TUNING.length;
    const sizes: FlashSizes = {
      star: sheet?.sheet.front ?? FLASH_TUNING.star,
      length,
      width: sheet?.sheet.width ?? FLASH_TUNING.width,
      behind: length * (sheet?.sheet.muzzleAt ?? 0),
    };
    const material = new MeshBasicMaterial({
      map: texture,
      blending: AdditiveBlending,
      transparent: true,
      depthWrite: false,
      side: DoubleSide,
      toneMapped: false,
    });
    material.name = 'muzzle-flash';
    this.flame = new Mesh(createFlashGeometry(sizes), material);
    this.flame.name = 'muzzle-flash';
    this.flame.frustumCulled = false;
    this.flame.visible = false;
    this.flame.renderOrder = 10;
    // Both lights exist from the start with intensity 0: adding one later would make three.js build
    // every material's shader again, in the middle of the first burst.
    this.rifleLight = new PointLight(0xffb066, 0, 1.2, 2);
    this.rifleLight.name = 'muzzle-light';
    this.rifleLight.position.set(0, 0.05, -0.06);
    muzzle.add(this.flame, this.rifleLight);
    this.worldLight = new PointLight(0xffb469, 0, FLASH_TUNING.worldReach, 2);
    this.worldLight.name = 'muzzle-flash-light';
  }

  fire(at: number, rng: Rng, aimed: number): void {
    this.firedAt = at;
    this.size = rng.range(0.8, 1.15) * (1 + (FLASH_TUNING.aimedSize - 1) * aimed);
    this.flame.rotation.z = rng.range(-this.roll, this.roll);
    if (this.sheet) {
      const { rows, texture } = this.sheet;
      texture.offset.y = Math.min(Math.floor(rng.next() * rows), rows - 1) / rows;
    }
  }

  /** True while there is anything to see, so that the caller can skip finding the muzzle. */
  isLit(time: number): boolean {
    const age = time - this.firedAt;
    return age >= 0 && age < FLASH_TUNING.light;
  }

  /** `muzzleInWorld`: where the muzzle appears to be in the world. */
  update(time: number, muzzleInWorld: Vector3 | null): void {
    const { flame, light, worldLight, rifleLight } = FLASH_TUNING;
    const age = time - this.firedAt;
    const burning = age >= 0 && age < flame;
    this.flame.visible = burning;
    if (burning) {
      const t = age / flame;
      // Full at once, then it blows itself out: larger and fainter.
      this.flame.scale.setScalar(this.size * (0.85 + 0.5 * t));
      this.flame.material.color.setScalar(1.6 * (1 - t) ** 1.2);
    }
    const glow = this.isLit(time) ? (1 - age / light) ** 2 * this.size : 0;
    this.rifleLight.intensity = rifleLight * glow;
    this.worldLight.intensity = worldLight * glow;
    if (muzzleInWorld) this.worldLight.position.copy(muzzleInWorld);
  }

  dispose(): void {
    this.flame.geometry.dispose();
    this.flame.material.dispose();
    this.flame.removeFromParent();
    this.rifleLight.removeFromParent();
    this.rifleLight.dispose();
    this.worldLight.dispose();
  }
}
