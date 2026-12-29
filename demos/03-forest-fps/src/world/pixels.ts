/**
 * Small generated images for the stand-ins: ground textures, leaves, grass blades, water ripples.
 * Everything is computed as numbers (no canvas), so it is deterministic and tiles seamlessly.
 */
import {
  DataTexture,
  LinearFilter,
  LinearMipmapLinearFilter,
  NoColorSpace,
  RepeatWrapping,
  RGBAFormat,
  SRGBColorSpace,
  UnsignedByteType,
} from 'three';
import type { Rgb } from '../core/contracts';
import { linearToSrgb } from '../level/colors';
import { clamp, fbm, seededRandom, smoothstep, valueNoise } from '../level/noise';

/** Wraps RGBA bytes in a texture. Row 0 is v = 0 (three.js does not flip data textures). */
export function bytesTexture(
  data: Uint8Array<ArrayBuffer>,
  size: number,
  options: { srgb: boolean; repeat: boolean; anisotropy?: number },
): DataTexture {
  const texture = new DataTexture(data, size, size, RGBAFormat, UnsignedByteType);
  texture.colorSpace = options.srgb ? SRGBColorSpace : NoColorSpace;
  if (options.repeat) texture.wrapS = texture.wrapT = RepeatWrapping;
  texture.magFilter = LinearFilter;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.anisotropy = options.anisotropy ?? 1;
  texture.needsUpdate = true;
  return texture;
}

/** Tangent-space normal map (OpenGL convention, v up) from a tiling height image. `strength` is the
 *  slope for a height difference of 1 between neighbouring pixels. */
export function normalsFromHeight(
  height: Float32Array,
  size: number,
  strength: number,
): Uint8Array<ArrayBuffer> {
  const out = new Uint8Array(size * size * 4);
  const at = (x: number, y: number) => height[((y + size) % size) * size + ((x + size) % size)]!;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const dx = (at(x + 1, y) - at(x - 1, y)) * strength;
      const dy = (at(x, y + 1) - at(x, y - 1)) * strength;
      const length = Math.hypot(dx, dy, 1);
      const o = (y * size + x) * 4;
      out[o] = (-dx / length) * 127.5 + 127.5;
      out[o + 1] = (-dy / length) * 127.5 + 127.5;
      out[o + 2] = (1 / length) * 127.5 + 127.5;
      out[o + 3] = 255;
    }
  }
  return out;
}

export interface GroundTextures {
  albedo: DataTexture;
  normal: DataTexture;
}

const GROUND_SIZE = 256;

/** Stand-in ground textures: the layer's colour with a pattern that suits its name. */
export function createGroundTextures(name: string, color: Rgb, seed: number): GroundTextures {
  const size = GROUND_SIZE;
  const height = new Float32Array(size * size);
  const light = new Float32Array(size * size).fill(1);
  const random = seededRandom(seed);
  const each = (fill: (u: number, v: number, i: number) => void) => {
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) fill(x / size, y / size, y * size + x);
    }
  };

  if (name === 'grass') {
    each((u, v, i) => (light[i] = 0.86 + 0.16 * fbm(u * 8, v * 8, seed, 3, 8)));
    // Thousands of short blades, later ones on top and lighter.
    const blades = 5200;
    for (let k = 0; k < blades; k++) {
      let x = random() * size;
      let y = random() * size;
      const a = random() * Math.PI * 2;
      const length = 5 + random() * 9;
      const shade = 0.72 + 0.55 * (k / blades) * random() + 0.12 * random();
      for (let t = 0; t < length; t++) {
        const i = (((y | 0) + size) % size) * size + (((x | 0) + size) % size);
        light[i] = shade * (0.8 + (0.35 * t) / length);
        height[i] = 0.3 + (k / blades) * 0.7;
        x += Math.cos(a);
        y += Math.sin(a);
        if (x < 0) x += size;
        if (y < 0) y += size;
      }
    }
  } else if (name === 'rock') {
    each((u, v, i) => {
      const ridge = 1 - Math.abs(fbm(u * 5, v * 5, seed, 4, 5));
      const crack = smoothstep(0.86, 0.99, ridge);
      height[i] = fbm(u * 6, v * 6, seed + 1, 5, 6) * 0.8 - crack * 0.9;
      light[i] = 0.98 + 0.22 * fbm(u * 6, v * 6, seed + 1, 5, 6) - crack * 0.35;
    });
  } else if (name === 'sand') {
    each((u, v, i) => {
      const ripple = Math.sin((v * 9 + 0.35 * fbm(u * 4, v * 4, seed, 2, 4)) * Math.PI * 2);
      height[i] = ripple * 0.18 + 0.3 * fbm(u * 32, v * 32, seed + 2, 2, 32);
      light[i] = 0.97 + 0.03 * ripple + 0.1 * fbm(u * 32, v * 32, seed + 2, 2, 32);
    });
    scatterPebbles(height, light, size, random, 90, 1.5, 4);
  } else {
    // Forest floor: crumbly soil with leaves and small stones.
    each((u, v, i) => {
      const n = fbm(u * 12, v * 12, seed, 4, 12);
      height[i] = n * 0.5;
      light[i] = 0.92 + 0.28 * n;
    });
    scatterPebbles(height, light, size, random, 900, 1.5, 4.5);
  }

  const data = new Uint8Array(size * size * 4);
  const srgb = color.map(linearToSrgb);
  each((u, v, i) => {
    // A slow drift of hue makes the colour look less like paint.
    const drift = 0.05 * valueNoise(u * 4, v * 4, seed + 9, 4);
    data[i * 4] = clamp(srgb[0]! * (light[i]! + drift), 0, 1) * 255;
    data[i * 4 + 1] = clamp(srgb[1]! * light[i]!, 0, 1) * 255;
    data[i * 4 + 2] = clamp(srgb[2]! * (light[i]! - drift), 0, 1) * 255;
    data[i * 4 + 3] = 255;
  });
  return {
    albedo: bytesTexture(data, size, { srgb: true, repeat: true, anisotropy: 4 }),
    normal: bytesTexture(normalsFromHeight(height, size, name === 'rock' ? 1.6 : 0.9), size, {
      srgb: false,
      repeat: true,
      anisotropy: 4,
    }),
  };
}

function scatterPebbles(
  height: Float32Array,
  light: Float32Array,
  size: number,
  random: () => number,
  count: number,
  minRadius: number,
  maxRadius: number,
): void {
  for (let k = 0; k < count; k++) {
    const cx = random() * size;
    const cy = random() * size;
    const a = minRadius + random() ** 2 * (maxRadius - minRadius);
    const b = a * (0.45 + 0.5 * random());
    const turn = random() * Math.PI;
    const shade = 0.7 + random() * 0.65;
    const c = Math.cos(turn);
    const s = Math.sin(turn);
    const r = Math.ceil(a);
    for (let y = -r; y <= r; y++) {
      for (let x = -r; x <= r; x++) {
        const px = (x * c + y * s) / a;
        const py = (y * c - x * s) / b;
        const d = px * px + py * py;
        if (d > 1) continue;
        const i = (((cy + y) | 0) + size) % size;
        const j = (((cx + x) | 0) + size) % size;
        height[i * size + j] = 0.4 + 0.6 * Math.sqrt(1 - d);
        light[i * size + j] = shade * (0.85 + 0.2 * (1 - d));
      }
    }
  }
}

/** Tiling ripple normal map for the water when the kit has none. */
export function createRippleTexture(seed: number): DataTexture {
  const size = 256;
  const height = new Float32Array(size * size);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = x / size;
      const v = y / size;
      height[y * size + x] = fbm(u * 5, v * 5, seed, 4, 5) + 0.25 * fbm(u * 14, v * 14, seed + 3, 2, 14);
    }
  }
  return bytesTexture(normalsFromHeight(height, size, 3.2), size, {
    srgb: false,
    repeat: true,
    anisotropy: 4,
  });
}

/** A cut-out image: colour everywhere, alpha only inside the shapes, so filtering has no dark rims. */
class CutoutPainter {
  /** The image has twice the resolution of the coordinates given to `put`. */
  private readonly pixels: number;
  private readonly data: Uint8Array<ArrayBuffer>;
  constructor(size: number, base: readonly [number, number, number]) {
    this.pixels = size * 2;
    this.data = new Uint8Array(this.pixels ** 2 * 4);
    for (let i = 0; i < this.pixels ** 2; i++) this.data.set([base[0], base[1], base[2], 0], i * 4);
  }
  put(x: number, y: number, r: number, g: number, b: number): void {
    const n = this.pixels;
    for (let iy = Math.floor(y * 2); iy <= Math.floor(y * 2) + 1; iy++) {
      for (let ix = Math.floor(x * 2); ix <= Math.floor(x * 2) + 1; ix++) {
        if (ix < 0 || iy < 0 || ix >= n || iy >= n) continue;
        this.data.set([clamp(r, 0, 255), clamp(g, 0, 255), clamp(b, 0, 255), 255], (iy * n + ix) * 4);
      }
    }
  }
  /** Softens the alpha a little: a hard 0/255 mask shows stairs when it is seen from close by. */
  texture(): DataTexture {
    const n = this.pixels;
    const hard = this.data.slice();
    const at = (x: number, y: number) =>
      hard[(clamp(y, 0, n - 1) * n + clamp(x, 0, n - 1)) * 4 + 3]! * (y < 0 || y >= n ? 0 : 1);
    for (let y = 0; y < n; y++) {
      for (let x = 0; x < n; x++) {
        let sum = 4 * at(x, y);
        sum += 2 * (at(x - 1, y) + at(x + 1, y) + at(x, y - 1) + at(x, y + 1));
        sum += at(x - 1, y - 1) + at(x + 1, y - 1) + at(x - 1, y + 1) + at(x + 1, y + 1);
        this.data[(y * n + x) * 4 + 3] = sum / 16;
      }
    }
    return bytesTexture(this.data, n, { srgb: true, repeat: false, anisotropy: 4 });
  }
}

/** A spray of broad leaves. White-ish green: the geometry's vertex colours tint it. */
export function createLeafTexture(seed: number): DataTexture {
  const size = 128;
  const paint = new CutoutPainter(size, [150, 172, 96]);
  const random = seededRandom(seed);
  for (let k = 0; k < 120; k++) {
    // Leaves cluster around the middle, none crosses the border of the image.
    const a = random() * Math.PI * 2;
    const r = Math.sqrt(random()) * 53;
    const cx = 64 + Math.cos(a) * r;
    const cy = 64 + Math.sin(a) * r;
    const turn = a + (random() - 0.5) * 1.6;
    const length = 5 + random() * 4;
    const width = length * (0.42 + random() * 0.14);
    const shade = 0.72 + 0.5 * random();
    for (let y = -length; y <= length; y += 0.7) {
      for (let x = -length; x <= length; x += 0.7) {
        const along = (x * Math.cos(turn) + y * Math.sin(turn)) / length;
        const across = (y * Math.cos(turn) - x * Math.sin(turn)) / width;
        // Pointed oval.
        if (Math.abs(across) > (1 - along * along) * 0.95) continue;
        const vein = Math.abs(across) < 0.09 ? 1.14 : 1;
        const s = shade * vein * (0.94 + 0.1 * along);
        paint.put(cx + x, cy + y, 158 * s, 182 * s, 92 * s);
      }
    }
  }
  return paint.texture();
}

/** A drooping conifer branch seen from above, stem at the bottom of the image (v = 0). */
export function createNeedleTexture(seed: number): DataTexture {
  const size = 128;
  const paint = new CutoutPainter(size, [120, 150, 104]);
  const random = seededRandom(seed);
  const stroke = (x: number, y: number, a: number, length: number, thick: number, shade: number) => {
    for (let t = 0; t < length; t += 0.6) {
      const w = thick * (1 - (t / length) ** 2);
      for (let s = -w; s <= w; s += 0.6) {
        paint.put(
          x + Math.cos(a) * t - Math.sin(a) * s,
          y + Math.sin(a) * t + Math.cos(a) * s,
          118 * shade,
          152 * shade,
          102 * shade,
        );
      }
    }
  };
  // Single needles with gaps between them: a filled shape would look like a leaf, not a fir.
  for (let t = 0; t < 1; t += 0.011) {
    const y = 3 + t * 112;
    const reach = 52 * Math.sin(Math.PI * Math.min(1, 0.25 + t * 0.72)) * (1 - t * 0.35);
    for (const side of [-1, 1]) {
      const a = Math.PI / 2 - side * (0.95 - t * 0.45) + (random() - 0.5) * 0.3;
      const length = Math.min(reach * (0.7 + random() * 0.45), (125 - y) / Math.max(0.2, Math.sin(a)));
      stroke(64, y, a, length, 1.15, 0.7 + random() * 0.6);
    }
  }
  stroke(64, 1, Math.PI / 2, 118, 1.6, 0.55);
  return paint.texture();
}

/** A clump of grass blades, roots at the bottom (v = 0). Tall clumps carry seed heads. */
export function createBladeTexture(seed: number, tall: boolean): DataTexture {
  const size = 128;
  const paint = new CutoutPainter(size, [128, 158, 78]);
  const random = seededRandom(seed);
  const blades = tall ? 24 : 34;
  for (let k = 0; k < blades; k++) {
    const foot = 64 + (random() - 0.5) * 66;
    const lean = (foot - 64) * 0.55 + (random() - 0.5) * 34;
    const height = (tall ? 74 : 60) + random() * (tall ? 48 : 58);
    const width = tall ? 1.5 + random() : 2.1 + random() * 1.6;
    const shade = 0.7 + random() * 0.5;
    const seedHead = tall && random() < 0.45;
    for (let t = 0; t <= 1; t += 0.004) {
      const x = foot + lean * t * t;
      const y = t * height;
      const head = seedHead && t > 0.8;
      const w = head ? 2.6 * Math.sin(((t - 0.8) / 0.2) * Math.PI) + 0.5 : width * (1 - t * 0.85);
      for (let s = -w; s <= w; s += 0.5) {
        const lit = shade * (0.62 + 0.5 * t);
        if (head) paint.put(x + s, y, 196 * lit, 176 * lit, 112 * lit);
        else paint.put(x + s, y, 142 * lit, 172 * lit, 78 * lit);
      }
    }
  }
  return paint.texture();
}
