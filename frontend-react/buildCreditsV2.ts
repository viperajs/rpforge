/** The credits v2 catalog, read from the API when the site is built
 * (vite.config.ts), so the prerendered pages and head tags quote the new
 * pricing — the Starter pack, the three plans, what actions cost — only when
 * the server itself says it is live on credits v2 (backend credits_v2.py).
 * Until then, and whenever the API can't be read, the answer is null and the
 * static pages quote backend/pricing.py as before (buildPricing.ts, whose
 * fetchServerCatalog makes the one request and never fails the build); the
 * page in the browser reads GET /credits/packs for itself either way.
 * The site needs one build after the switch for its
 * static HTML to follow; until that build the browser still shows the
 * server's prices a moment after the page loads. */

/** Whether GET /credits/packs answered with the live v2 catalog — the same
 * rule as src/lib/creditsV2.ts `isV2Catalog` (tests/creditsV2.test.mjs holds
 * them to it; this file is compiled for node and can't import from src/). */
export function buildV2Live(data: unknown): boolean {
  const block = typeof data === 'object' && data !== null
    ? (data as { credits_v2?: { live?: unknown; status?: unknown } }).credits_v2 : null;
  return !!block && block.live === true && block.status === 'live';
}

/** The live v2 catalog out of what the build already asked the API
 * (buildPricing.ts `fetchServerCatalog`: one request serves the 2027 prices
 * and this), or null: not live, or the API could not be read. */
export function liveCatalogV2(serverCatalog: unknown): unknown | null {
  return buildV2Live(serverCatalog) ? serverCatalog : null;
}
