/**
 * Small images computed in code for the effects and targets: bytes in, texture out, no canvas, so the
 * result is the same everywhere. Colours are given as sRGB 0..1, alpha 0..1.
 */
import {
  DataTexture,
  LinearFilter,
  LinearMipmapLinearFilter,
  NoColorSpace,
  RGBAFormat,
  SRGBColorSpace,
  UnsignedByteType,
} from 'three';

export type Pixel = [red: number, green: number, blue: number, alpha: number];

function hash(ix: number, iy: number, seed: number): number {
  let h = Math.imul(ix | 0, 374761393) ^ Math.imul(iy | 0, 668265263) ^ Math.imul(seed | 0, 1442695041);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

/** Smooth random pattern, 0..1, about one feature per unit. */
export function noise(x: number, y: number, seed: number): number {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const ease = (t: number) => t * t * (3 - 2 * t);
  const fx = ease(x - ix);
  const fy = ease(y - iy);
  const top = hash(ix, iy, seed) * (1 - fx) + hash(ix + 1, iy, seed) * fx;
  const low = hash(ix, iy + 1, seed) * (1 - fx) + hash(ix + 1, iy + 1, seed) * fx;
  return top * (1 - fy) + low * fy;
}

/** Several sizes of `noise` added up, 0..1. */
export function rough(x: number, y: number, seed: number, octaves = 4): number {
  let sum = 0;
  let weight = 0;
  for (let i = 0, amplitude = 1; i < octaves; i += 1, amplitude /= 2) {
    sum += noise(x * 2 ** i, y * 2 ** i, seed + i * 31) * amplitude;
    weight += amplitude;
  }
  return sum / weight;
}

/** 0 below `from`, 1 above `to`, smooth in between. `from` may be the larger one. */
export function ramp(from: number, to: number, x: number): number {
  const t = Math.min(Math.max((x - from) / (to - from), 0), 1);
  return t * t * (3 - 2 * t);
}

export function mix(a: Pixel, b: Pixel, t: number): Pixel {
  return [
    a[0] + (b[0] - a[0]) * t,
    a[1] + (b[1] - a[1]) * t,
    a[2] + (b[2] - a[2]) * t,
    a[3] + (b[3] - a[3]) * t,
  ];
}

/**
 * Paints a grid of square cells into one texture. `paint(cell, x, y)` gets coordinates from -1 to 1
 * within the cell, +y up. Cell 0 is at the bottom left, counting to the right, then upwards.
 */
export function paintCells(
  columns: number,
  rows: number,
  cellPixels: number,
  paint: (cell: number, x: number, y: number) => Pixel,
  srgb = true,
): DataTexture {
  const width = columns * cellPixels;
  const height = rows * cellPixels;
  const data = new Uint8Array(width * height * 4);
  for (let row = 0; row < rows; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      const cell = row * columns + column;
      for (let j = 0; j < cellPixels; j += 1) {
        for (let i = 0; i < cellPixels; i += 1) {
          const pixel = paint(cell, ((i + 0.5) / cellPixels) * 2 - 1, ((j + 0.5) / cellPixels) * 2 - 1);
          const at = ((row * cellPixels + j) * width + column * cellPixels + i) * 4;
          for (let k = 0; k < 4; k += 1) data[at + k] = Math.min(Math.max(pixel[k]!, 0), 1) * 255 + 0.5;
        }
      }
    }
  }
  const texture = new DataTexture(data, width, height, RGBAFormat, UnsignedByteType);
  texture.colorSpace = srgb ? SRGBColorSpace : NoColorSpace;
  texture.magFilter = LinearFilter;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.generateMipmaps = true;
  texture.needsUpdate = true;
  return texture;
}
