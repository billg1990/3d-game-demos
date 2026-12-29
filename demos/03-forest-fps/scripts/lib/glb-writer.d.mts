/** Types of `glb-writer.mjs` for the TypeScript files that import it. */
export interface Primitive {
  position: number[];
  normal: number[];
  uv?: number[];
  uv1?: number[];
  color?: number[];
  index: number[];
  material: string;
}
export interface MaterialSpec {
  name: string;
  color?: number[];
  roughness?: number;
  png?: Uint8Array;
  alphaCutoff?: number;
  doubleSided?: boolean;
}
export function writeGlb(scene: {
  nodes: Array<{ name: string; primitives?: Primitive[] }>;
  materials: MaterialSpec[];
  animations?: Array<{ name: string; duration: number }>;
}): Uint8Array;
