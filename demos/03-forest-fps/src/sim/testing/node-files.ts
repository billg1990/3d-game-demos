/**
 * File access for tests that read the forest kit from disk. The project's `tsconfig.json` leaves
 * Node's types out on purpose (this is browser code), so the few functions needed are typed here
 * and the module is imported under a name TypeScript does not resolve.
 */
interface NodeFs {
  existsSync(path: URL): boolean;
  readFileSync(path: URL): Uint8Array;
}

const fsName = 'node:fs';
const fs = (await import(/* @vite-ignore */ fsName)) as NodeFs;

/** Files relative to this folder, for example `../../../public/assets/forest/map.json`. */
export function fileExists(relativePath: string): boolean {
  return fs.existsSync(new URL(relativePath, import.meta.url));
}

export function readBytes(relativePath: string): Uint8Array {
  return new Uint8Array(fs.readFileSync(new URL(relativePath, import.meta.url)));
}

export function readJson(relativePath: string): unknown {
  return JSON.parse(new TextDecoder().decode(readBytes(relativePath)));
}
