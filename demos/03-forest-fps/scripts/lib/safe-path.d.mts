/** Types of `safe-path.mjs` for the TypeScript files that import it. */
export function mimeType(file: string): string;
export function resolveInside(root: string, urlPath: string): string | null;
export function normalizePrefix(prefix: string): string;
