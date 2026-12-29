/** Pure helpers of the asset store, separate so that unit tests need no browser. */

/** Absolute URL of an asset-relative path such as 'forest/map.json'. */
export function resolveAssetUrl(baseUrl: string, path: string): string {
  const url = new URL(path, baseUrl);
  if (path === '' || !url.href.startsWith(baseUrl)) {
    throw new Error(`asset path must stay below the asset root: "${path}"`);
  }
  return url.href;
}

/** Some servers answer 200 with a web page for a file that does not exist. */
export function isUsableResponse(path: string, ok: boolean, contentType: string | null): boolean {
  if (!ok) return false;
  const isPage = (contentType ?? '').toLowerCase().includes('text/html');
  return !isPage || /\.html?$/i.test(path);
}
