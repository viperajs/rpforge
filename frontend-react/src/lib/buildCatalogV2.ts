import { parseCatalogV2, type CatalogV2 } from './creditsV2';

/** The credits v2 catalog the API sent when this bundle was built
 * (buildCreditsV2.ts → vite.config.ts `define`) — null unless the server said
 * it was live on credits v2 then, and null for a payload that does not parse:
 * a static page never quotes a number it could not read. Like BUILD_CATALOG it
 * is only for text that must exist before any request; the page in the
 * browser reads GET /credits/packs and GET /credits/prices itself. */
function read(): CatalogV2 | null {
  try {
    return __BUILD_CATALOG_V2__ === null ? null : parseCatalogV2(__BUILD_CATALOG_V2__);
  } catch {
    return null;
  }
}

export const BUILD_CATALOG_V2: CatalogV2 | null = read();

/** Whether the build saw the server on credits v2. */
export const BUILD_V2 = BUILD_CATALOG_V2 !== null;

/** What an action cost in that catalog (its `actions` table), or null. */
export function buildActionCredits(key: string): number | null {
  return BUILD_CATALOG_V2?.actions.find((a) => a.key === key)?.credits ?? null;
}
