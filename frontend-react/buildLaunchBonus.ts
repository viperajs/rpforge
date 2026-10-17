/** Whether the first-purchase bonus still has slots, read from the API when
 * the site is built (vite.config.ts) so the prerendered /pricing FAQ mentions
 * it only while it does (src/lib/launchBonus.ts). The browser reads the same
 * endpoint again once the page runs, so a slot taken after the build hides the
 * line there at once and in the static HTML on the next build.
 *
 * Never fails the build: an API that can't be reached, answers an error or
 * says anything but `active: true` leaves the line out. */

/** Whether GET /credits/launch-bonus says a slot is left — the same rule as
 * src/lib/launchBonus.ts `bonusOpen` (tests/launchBonus.test.mjs holds them
 * to it; this file is compiled for node and can't import from src/). */
export function buildBonusOpen(data: unknown): boolean {
  return typeof data === 'object' && data !== null && (data as { active?: unknown }).active === true;
}

export async function readBuildLaunchBonus(
  apiUrl: string,
  fetchImpl: typeof fetch = fetch,
  timeoutMs = 30_000,
): Promise<boolean> {
  const url = `${apiUrl.replace(/\/+$/, '')}/credits/launch-bonus`;
  try {
    const res = await fetchImpl(url, { signal: AbortSignal.timeout(timeoutMs) });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return buildBonusOpen(await res.json());
  } catch (err) {
    console.warn(`[launch-bonus] ${url}: ${(err as Error).message} — the /pricing FAQ leaves the bonus out`);
    return false;
  }
}
