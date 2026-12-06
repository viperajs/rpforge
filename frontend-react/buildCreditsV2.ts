/** The credits v2 catalog, read from the API when the site is built
 * (vite.config.ts), so the prerendered pages and head tags quote the new
 * pricing — the Starter pack, the three plans, what actions cost — only when
 * the server itself says it is live on credits v2 (backend credits_v2.py).
 * Until then, and whenever the API can't be read, the answer is null and the
 * static pages quote backend/pricing.py as before (buildPricing.ts); the page
 * in the browser reads GET /credits/packs for itself either way.
 *
 * Never fails the build. The site needs one build after the switch for its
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

export async function readBuildCatalogV2(
  apiUrl: string,
  fetchImpl: typeof fetch = fetch,
  timeoutMs = 30_000,
): Promise<unknown | null> {
  const url = `${apiUrl.replace(/\/+$/, '')}/credits/packs`;
  try {
    const res = await fetchImpl(url, { signal: AbortSignal.timeout(timeoutMs) });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data: unknown = await res.json();
    return buildV2Live(data) ? data : null;
  } catch (err) {
    console.warn(`[credits-v2] ${url}: ${(err as Error).message} — the static pages quote backend/pricing.py`);
    return null;
  }
}
