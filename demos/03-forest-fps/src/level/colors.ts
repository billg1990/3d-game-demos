/** Colour helpers. Map colours are "#rrggbb" sRGB strings, `LevelData` holds linear triples. */
import type { Rgb } from '../core/contracts';

export function srgbToLinear(c: number): number {
  return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

export function linearToSrgb(c: number): number {
  return c <= 0.0031308 ? c * 12.92 : 1.055 * Math.pow(c, 1 / 2.4) - 0.055;
}

/** Parses "#rrggbb" to linear RGB, or returns null when the text is not a colour. */
export function parseHexColor(text: string): Rgb | null {
  const match = /^#([0-9a-f]{6})$/i.exec(text);
  if (!match) return null;
  const value = parseInt(match[1]!, 16);
  return [
    srgbToLinear(((value >> 16) & 255) / 255),
    srgbToLinear(((value >> 8) & 255) / 255),
    srgbToLinear((value & 255) / 255),
  ];
}

/** Same as `parseHexColor` for constants in code, where a typo is a programming error. */
export function hex(text: string): Rgb {
  const rgb = parseHexColor(text);
  if (!rgb) throw new Error(`not a colour: ${text}`);
  return rgb;
}

/** Colours of the usual ground layers, used when an albedo texture is missing. */
export const LAYER_COLORS: Readonly<Record<string, Rgb>> = {
  grass: hex('#5b8036'),
  dirt: hex('#6a543a'),
  rock: hex('#8a8a82'),
  sand: hex('#b3a077'),
};
