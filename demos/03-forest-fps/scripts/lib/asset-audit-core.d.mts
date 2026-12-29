/** Types of `asset-audit-core.mjs` for the TypeScript files that import it. */
type Files = Map<string, Uint8Array>;
export interface ImageSize {
  type: 'png' | 'jpeg';
  width: number;
  height: number;
}
export interface GlbSummary {
  nodes: Map<string, number>;
  triangles: number;
  materials: string[];
  clips: Map<string, number>;
  images: Array<{ name?: string; external?: boolean; size?: ImageSize | null }>;
  extensions: string[];
}
export interface AuditResult {
  found: { errors: string[]; warnings: string[] };
  needed: Set<string>;
  models: Array<{ file: string; node: string; triangles: number; instances?: number }>;
}
export const BUDGET_MB: Readonly<Record<'forest' | 'weapons' | 'dist', number>>;
export function imageSize(bytes: Uint8Array): ImageSize | null;
export function readGlb(bytes: Uint8Array): GlbSummary;
export function auditForest(files: Files, game: { loadLevel: unknown }): Promise<AuditResult>;
export function auditWeapons(files: Files, game: { parseRifleMeta: unknown }): AuditResult;
export function compareFolders(
  copy: Files,
  source: Files,
): { equal: number; missing: string[]; stale: string[]; extra: string[] };
export function kindOf(path: string): string;
export function pageFiles(html: string): string[];
