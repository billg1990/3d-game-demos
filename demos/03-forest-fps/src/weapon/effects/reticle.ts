/**
 * The red dot. A real reflex sight projects its dot to infinity, so it marks where the barrel points
 * wherever the eye is. Here it is a tiny glowing sprite far out on the line through the rifle's `aim`
 * node; it hangs on that node and so follows every movement of the rifle. Like the real one it can only
 * be seen through the glass: it goes out as it crosses the edge of the window.
 */
import {
  Box3,
  type Camera,
  type DataTexture,
  Matrix4,
  Mesh,
  type Object3D,
  Sprite,
  SpriteMaterial,
  Vector3,
} from 'three';
import { paintCells, type Pixel, ramp } from '../bitmap';

export const DOT_TUNING = {
  /** Metres in front of the eye, inside the view camera's 10 m far plane. */
  distance: 6,
  /** Angular width of the solid dot in radians: 8 of 720 lines through the rifle's 50 degree camera. */
  dot: 0.0104,
  /** Width of the whole picture with its halo, as a multiple of the dot. */
  halo: 4.5,
} as const;

function createDotTexture(): DataTexture {
  const edge = 1 / DOT_TUNING.halo;
  const soft = 0.12 * edge; // half a pixel at 720 lines
  return paintCells(1, 1, 128, (_cell, x, y): Pixel => {
    const r = Math.hypot(x, y);
    const core = ramp(edge + soft, edge - soft, r);
    const glow = 0.38 * Math.exp(-((r / (edge * 1.7)) ** 2)) * ramp(1, 0.7, r);
    // Over-bright in the middle, as the eye sees a light. It covers and does not add light: red added
    // to a sunlit meadow would come out yellow.
    const heat = ramp(edge * 0.75, 0, r);
    return [1, 0.03 + 0.42 * heat, 0.05 + 0.36 * heat, Math.max(core, glow)];
  });
}

/** The window of the sight in the space of the `aim` node's parent. */
interface Window {
  readonly min: Vector3;
  readonly max: Vector3;
}

export class RedDot {
  readonly sprite: Sprite;
  private readonly texture = createDotTexture();
  private readonly window: Window | null;

  /** `glass`: the pane of the sight, a sibling of `aim`; without it the dot is never cut off. */
  constructor(
    private readonly aim: Object3D,
    glass: Object3D | null,
    private readonly camera: Camera,
  ) {
    const material = new SpriteMaterial({
      map: this.texture,
      transparent: true,
      depthTest: false,
      depthWrite: false,
      toneMapped: false,
    });
    material.name = 'red-dot';
    this.sprite = new Sprite(material);
    this.sprite.name = 'red-dot';
    this.sprite.position.set(0, 0, -DOT_TUNING.distance);
    this.sprite.scale.setScalar(DOT_TUNING.dot * DOT_TUNING.halo * DOT_TUNING.distance);
    this.sprite.frustumCulled = false;
    this.sprite.renderOrder = 30;
    this.sprite.visible = false;
    this.window = glass && glass.parent === aim.parent ? windowOf(glass) : null;
    aim.add(this.sprite);
  }

  /** `aimed` 0..1: the dot comes up over the last part of raising the rifle. Call after posing it. */
  update(aimed: number): void {
    const strength = ramp(0.8, 1, aimed);
    const seen = strength > 0 ? strength * this.throughGlass() : 0;
    this.sprite.visible = seen > 0;
    this.sprite.material.opacity = seen;
  }

  /** 1 while the line from the eye to the dot passes through the window, 0 well outside. */
  private throughGlass(): number {
    const { aim, window } = this;
    const holder = aim.parent;
    if (!window || !holder) return 1;
    holder.updateWorldMatrix(true, false);
    eye
      .setFromMatrixPosition(this.camera.matrixWorld)
      .applyMatrix4(inverse.copy(holder.matrixWorld).invert());
    dot.copy(this.sprite.position).applyMatrix4(aim.matrix);
    const z = (window.min.z + window.max.z) / 2;
    const t = (z - eye.z) / (dot.z - eye.z);
    const x = eye.x + (dot.x - eye.x) * t;
    const y = eye.y + (dot.y - eye.y) * t;
    const inside = Math.min(x - window.min.x, window.max.x - x, y - window.min.y, window.max.y - y);
    // From fully inside to half cut off by the frame.
    const radius = (DOT_TUNING.dot / 2) * Math.abs(z - eye.z);
    return ramp(0, radius, inside);
  }

  dispose(): void {
    this.sprite.removeFromParent();
    this.sprite.material.dispose();
    this.texture.dispose();
  }
}

function windowOf(glass: Object3D): Window | null {
  const box = new Box3();
  glass.updateMatrix();
  glass.traverse((node) => {
    if (!(node instanceof Mesh)) return;
    node.geometry.computeBoundingBox();
    node.updateMatrix();
    const own = node.geometry.boundingBox!.clone();
    if (node !== glass) own.applyMatrix4(node.matrix);
    box.union(own.applyMatrix4(glass.matrix));
  });
  return box.isEmpty() ? null : { min: box.min, max: box.max };
}

const eye = new Vector3();
const dot = new Vector3();
const inverse = new Matrix4();
